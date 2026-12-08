"""
Universal PDF Form Geometry & Slot Analyzer.

Automatically parses ANY Government of India PDF form (digital vector/text,
AcroForm widgets, or flat scanned images via RapidOCR + numpy line detection)
and detects every fillable slot cleanly:
  - AcroForm widgets
  - Comb-box character/digit grids (e.g. Aadhaar 12-box, DOB 8-box, PIN 6-box)
  - Square checkboxes matched to nearby option tokens
  - Key-value table cells AND data rows below multi-column table headers
  - Standalone bordered boxes
  - Inline dotted/underscore blanks (`......` / `______`) and below-label underlines

Computes obstacle-subtracted writable rectangles so rendered text never collides
with pre-printed labels, helper notes, or cell borders.
"""
import io
import logging
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pymupdf
from PIL import Image

logger = logging.getLogger(__name__)

_OCR_ENGINE = None
_TESS_PATH = shutil.which("tesseract")


def _detect_installed_tess_langs() -> set:
    if not _TESS_PATH:
        return set()
    try:
        res = subprocess.run([_TESS_PATH, "--list-langs"], capture_output=True, timeout=5)
        lines = res.stdout.decode("utf-8", "ignore").splitlines()[1:]
        return {ln.strip() for ln in lines if ln.strip()}
    except Exception:
        return {"eng", "hin"}


_INSTALLED_TESS_LANGS = _detect_installed_tess_langs()


def _select_tess_lang(script_name: str = "") -> str:
    """Pick optimal installed Tesseract language bundle for the detected script + English."""
    pref_map = {
        "Gujarati": ["guj", "eng"],
        "Kannada": ["kan", "eng"],
        "Tamil": ["tam", "eng"],
        "Bengali": ["ben", "eng"],
        "Devanagari": ["hin", "mar", "eng"],
    }
    wanted = pref_map.get(script_name, ["hin", "eng"])
    avail = [l for l in wanted if l in _INSTALLED_TESS_LANGS]
    if "eng" in _INSTALLED_TESS_LANGS and "eng" not in avail:
        avail.append("eng")
    return "+".join(avail) if avail else "eng"


def _get_ocr():
    global _OCR_ENGINE
    if _OCR_ENGINE is None:
        try:
            from rapidocr_onnxruntime import RapidOCR
            _OCR_ENGINE = RapidOCR()
        except Exception as exc:
            logger.warning("RapidOCR unavailable: %s", exc)
            _OCR_ENGINE = False
    return _OCR_ENGINE if _OCR_ENGINE is not False else None


def _snap(val: float, grid: float = 2.0) -> float:
    return round(val / grid) * grid


def _cluster_coords(vals: List[float], tol: float = 3.0) -> List[float]:
    if not vals:
        return []
    s = sorted(vals)
    groups: List[List[float]] = [[s[0]]]
    for v in s[1:]:
        if v - groups[-1][-1] <= tol:
            groups[-1].append(v)
        else:
            groups.append([v])
    return [round(sum(g) / len(g), 1) for g in groups]


def _tesseract_osd(png_bytes: bytes) -> Tuple[int, str]:
    """Use Tesseract OSD (--psm 0) to detect rotation (0/90/180/270 CW) and dominant script."""
    if not _TESS_PATH:
        return 0, _select_tess_lang("")
    try:
        res = subprocess.run(
            [_TESS_PATH, "stdin", "stdout", "--psm", "0"],
            input=png_bytes,
            capture_output=True,
            timeout=10,
        )
        txt = res.stdout.decode("utf-8", "ignore")
        m_rot = re.search(r"Rotate:\s*(\d+)", txt)
        m_conf = re.search(r"Orientation confidence:\s*([0-9.]+)", txt)
        m_script = re.search(r"Script:\s*([A-Za-z]+)", txt)
        rot = 0
        if m_rot and m_conf and float(m_conf.group(1)) >= 3.0:
            r = int(m_rot.group(1)) % 360
            rot = r if r in (90, 180, 270) else 0
        script = m_script.group(1) if m_script else ""
        return rot, _select_tess_lang(script)
    except Exception:
        pass
    return 0, _select_tess_lang("")


def _words_are_garbled(words: List[Dict[str, Any]]) -> bool:
    """Detect corrupted ToUnicode CID fonts (control bytes / Latin-1 mojibake / non-word symbol noise)."""
    if not words:
        return False
    all_txt = "".join(w["text"] for w in words)
    if not all_txt:
        return True
    ctrl_or_bad = sum(1 for ch in all_txt if ord(ch) < 32 or ord(ch) == 0xFFFD)
    if ctrl_or_bad / len(all_txt) > 0.03:
        return True
    has_indic = any("\u0900" <= ch <= "\u0d7f" for ch in all_txt)
    if not has_indic:
        latin1_ext = sum(1 for ch in all_txt if 160 <= ord(ch) <= 255)
        if latin1_ext / len(all_txt) > 0.04:
            return True
        alpha_tokens = [re.sub(r"[^A-Za-z]", "", w["text"]) for w in words]
        multi = [t for t in alpha_tokens if len(t) >= 3]
        if len(multi) >= 8:
            readable = sum(1 for t in multi if re.search(r"[aeiouyAEIOUY]", t))
            if (readable / len(multi)) < 0.30:
                return True
    normal_letters = sum(
        1 for ch in all_txt
        if ch.isalnum() or ("\u0900" <= ch <= "\u0d7f") or ch in " .,:;/-()*%&#+@'\"?![]_…·–—="
    )
    if (normal_letters / len(all_txt)) < 0.65:
        return True
    return False


def _clean_ocr_token(txt: str) -> str:
    t = txt.strip()
    if not t:
        return ""
    if all(ch in "|~_=\\/`'\"•·" for ch in t):
        return ""
    return t


def _tesseract_tsv_words(png_bytes: bytes, scale: float, conf_thresh: int = 22, lang: str = "hin+eng") -> List[Dict[str, Any]]:
    """Run script-aware Tesseract TSV OCR."""
    if not _TESS_PATH:
        return []
    words: List[Dict[str, Any]] = []
    try:
        res = subprocess.run(
            [_TESS_PATH, "stdin", "stdout", "-l", lang, "--psm", "11", "tsv"],
            input=png_bytes,
            capture_output=True,
            timeout=25,
        )
        for line in res.stdout.decode("utf-8", "ignore").splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) < 12:
                continue
            txt = _clean_ocr_token(parts[11])
            if not txt:
                continue
            try:
                conf = float(parts[10])
            except ValueError:
                continue
            if conf < conf_thresh:
                continue
            left, top, width, height = int(parts[6]), int(parts[7]), int(parts[8]), int(parts[9])
            if width <= 2 or height <= 3:
                continue
            if height > width * 6 and width < 10:
                continue
            words.append({
                "x0": left * scale,
                "y0": top * scale,
                "x1": (left + width) * scale,
                "y1": (top + height) * scale,
                "text": txt,
            })
    except Exception as exc:
        logger.warning("Tesseract TSV failed: %s", exc)
    return words


def _ocr_scanned_cell(img_pil: Image.Image, cell_rect: Tuple[float, float, float, float], scale: float, lang: str = "hin+eng") -> List[Dict[str, Any]]:
    """Crop padded interior of a scanned cell and run border-free script+English OCR (`--psm 6`)."""
    if not _TESS_PATH:
        return []
    x0, y0, x1, y1 = cell_rect
    pad_pt = 2.6
    px0 = max(0, int((x0 + pad_pt) / scale))
    py0 = max(0, int((y0 + pad_pt) / scale))
    px1 = min(img_pil.width, int((x1 - pad_pt) / scale))
    py1 = min(img_pil.height, int((y1 - pad_pt) / scale))
    if px1 - px0 < 22 or py1 - py0 < 12:
        return []
    crop = img_pil.crop((px0, py0, px1, py1))
    up = crop.resize((crop.width * 2, crop.height * 2), Image.Resampling.BILINEAR)
    buf = io.BytesIO()
    up.save(buf, format="PNG")
    try:
        res = subprocess.run(
            [_TESS_PATH, "stdin", "stdout", "-l", lang, "--psm", "6", "tsv"],
            input=buf.getvalue(),
            capture_output=True,
            timeout=6,
        )
        out: List[Dict[str, Any]] = []
        up_scale = scale / 2.0
        for line in res.stdout.decode("utf-8", "ignore").splitlines()[1:]:
            parts = line.split("\t")
            if len(parts) < 12:
                continue
            txt = _clean_ocr_token(parts[11])
            if not txt:
                continue
            try:
                if float(parts[10]) < 15:
                    continue
            except ValueError:
                continue
            lx, ty, w, h = int(parts[6]), int(parts[7]), int(parts[8]), int(parts[9])
            if w <= 2 or h <= 3:
                continue
            out.append({
                "x0": (x0 + pad_pt) + lx * up_scale,
                "y0": (y0 + pad_pt) + ty * up_scale,
                "x1": (x0 + pad_pt) + (lx + w) * up_scale,
                "y1": (y0 + pad_pt) + (ty + h) * up_scale,
                "text": txt,
            })
        return out
    except Exception:
        return []


def _to_page_rect(rect: Sequence[float], ocr_rot: int, pw: float, ph: float) -> Tuple[List[float], int]:
    """Convert upright OCR/geometry coords back to raw PDF page coords & PyMuPDF text rotation."""
    ux0, uy0, ux1, uy1 = rect[0], rect[1], rect[2], rect[3]
    if ocr_rot == 90:
        return [round(uy0, 1), round(ph - ux1, 1), round(uy1, 1), round(ph - ux0, 1)], 90
    if ocr_rot == 270:
        return [round(pw - uy1, 1), round(ux0, 1), round(pw - uy0, 1), round(ux1, 1)], 270
    if ocr_rot == 180:
        return [round(pw - ux1, 1), round(ph - uy1, 1), round(pw - ux0, 1), round(ph - uy0, 1)], 180
    return [round(ux0, 1), round(uy0, 1), round(ux1, 1), round(uy1, 1)], 0


def _extract_page_words_and_lines(page: pymupdf.Page, pno: int) -> Tuple[List[Dict[str, Any]], List[Tuple[float, float, float]], List[Tuple[float, float, float]], List[Tuple[float, float, float, float]], bool, int, Optional[Image.Image], float]:
    """
    Return:
      words, hlines, vlines, rects, is_scanned, ocr_rot_cw, upright_pil_image, scale
    """
    raw_words = page.get_text("words")
    words: List[Dict[str, Any]] = [
        {"x0": w[0], "y0": w[1], "x1": w[2], "y1": w[3], "text": w[4]}
        for w in raw_words
        if str(w[4]).strip()
    ]

    hlines: List[Tuple[float, float, float]] = []
    vlines: List[Tuple[float, float, float]] = []
    rects: List[Tuple[float, float, float, float]] = []

    for d in page.get_drawings():
        for item in d.get("items", []):
            kind = item[0]
            if kind == "l":
                p1, p2 = item[1], item[2]
                if abs(p1.y - p2.y) <= 2.5 and abs(p2.x - p1.x) >= 6.0:
                    hlines.append((round((p1.y + p2.y) / 2, 1), round(min(p1.x, p2.x), 1), round(max(p1.x, p2.x), 1)))
                elif abs(p1.x - p2.x) <= 2.5 and abs(p2.y - p1.y) >= 6.0:
                    vlines.append((round((p1.x + p2.x) / 2, 1), round(min(p1.y, p2.y), 1), round(max(p1.y, p2.y), 1)))
            elif kind == "re":
                r = item[1]
                # Word / LibreOffice PDFs emit thin horizontal/vertical table borders & underlines as filled thin rects
                if r.height <= 4.0 and r.width >= 6.0:
                    hlines.append((round((r.y0 + r.y1) / 2, 1), round(r.x0, 1), round(r.x1, 1)))
                elif r.width <= 4.0 and r.height >= 6.0:
                    vlines.append((round((r.x0 + r.x1) / 2, 1), round(r.y0, 1), round(r.y1, 1)))
                elif r.width >= 4.0 and r.height >= 4.0:
                    rects.append((round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1)))
                    hlines.append((round(r.y0, 1), round(r.x0, 1), round(r.x1, 1)))
                    hlines.append((round(r.y1, 1), round(r.x0, 1), round(r.x1, 1)))
                    vlines.append((round(r.x0, 1), round(r.y0, 1), round(r.y1, 1)))
                    vlines.append((round(r.x1, 1), round(r.y0, 1), round(r.y1, 1)))

    # Scanned OR corrupted-CID-font fallback: script-aware Tesseract OCR + RapidOCR + numpy line detector
    is_garbled = _words_are_garbled(words)
    if is_garbled:
        words = []
    is_scanned = (len(words) < 15 and bool(page.get_images())) or is_garbled
    ocr_rot = 0
    tess_lang = _select_tess_lang("")
    upright_pil: Optional[Image.Image] = None
    scale = 72.0 / 180.0
    if is_scanned:
        dpi = 180 if _TESS_PATH else 144
        scale = 72.0 / dpi
        pix = page.get_pixmap(dpi=dpi)
        png_bytes = pix.tobytes("png")
        img_pil = Image.open(io.BytesIO(png_bytes)).convert("RGB")

        ocr_rot, tess_lang = _tesseract_osd(png_bytes)
        if ocr_rot in (90, 180, 270):
            img_pil = img_pil.rotate(-ocr_rot, expand=True)
            buf = io.BytesIO()
            img_pil.save(buf, format="PNG")
            png_bytes = buf.getvalue()
        upright_pil = img_pil
        img_arr = np.asarray(img_pil)

        tess_words = _tesseract_tsv_words(png_bytes, scale=scale, lang=tess_lang)
        if tess_words:
            words.extend(tess_words)
        else:
            ocr = _get_ocr()
            if ocr is not None:
                try:
                    res, _ = ocr(img_arr)
                    if res:
                        for item in res:
                            box, txt = item[0], str(item[1]).strip()
                            if not txt:
                                continue
                            xs = [pt[0] * scale for pt in box]
                            ys = [pt[1] * scale for pt in box]
                            words.append({"x0": min(xs), "y0": min(ys), "x1": max(xs), "y1": max(ys), "text": txt})
                except Exception as exc:
                    logger.warning("RapidOCR failed on page %d: %s", pno, exc)

        # Detect dark horizontal & vertical rules from grayscale array
        gray = img_arr.mean(axis=2) < 185
        h_mask = gray.mean(axis=1) > 0.13
        row_idx = 0
        while row_idx < len(h_mask):
            if h_mask[row_idx]:
                start = row_idx
                while row_idx < len(h_mask) and h_mask[row_idx]:
                    row_idx += 1
                if row_idx - start <= 7:
                    band = gray[start:row_idx, :].any(axis=0)
                    c = 0
                    while c < len(band):
                        if band[c]:
                            c0 = c
                            while c < len(band) and band[c]:
                                c += 1
                            if c - c0 >= 32:
                                hlines.append((round(((start + row_idx) / 2) * scale, 1), round(c0 * scale, 1), round(c * scale, 1)))
                        c += 1
            row_idx += 1

        v_mask = gray.mean(axis=0) > 0.09
        col_idx = 0
        while col_idx < len(v_mask):
            if v_mask[col_idx]:
                start = col_idx
                while col_idx < len(v_mask) and v_mask[col_idx]:
                    col_idx += 1
                if col_idx - start <= 7:
                    band = gray[:, start:col_idx].any(axis=1)
                    r = 0
                    while r < len(band):
                        if band[r]:
                            r0 = r
                            while r < len(band) and band[r]:
                                r += 1
                            if r - r0 >= 20:
                                vlines.append((round(((start + col_idx) / 2) * scale, 1), round(r0 * scale, 1), round(r * scale, 1)))
                        r += 1
            col_idx += 1

    return words, hlines, vlines, rects, is_scanned, ocr_rot, upright_pil, scale, tess_lang


def _words_in_rect(words: List[Dict[str, Any]], rect: Tuple[float, float, float, float], pad: float = 1.5) -> List[Dict[str, Any]]:
    x0, y0, x1, y1 = rect
    out = []
    for w in words:
        cx = (w["x0"] + w["x1"]) / 2.0
        cy = (w["y0"] + w["y1"]) / 2.0
        if (x0 - pad) <= cx <= (x1 + pad) and (y0 - pad) <= cy <= (y1 + pad):
            out.append(w)
    return sorted(out, key=lambda w: (round(w["y0"] / 5), w["x0"]))


def _join_words(words: List[Dict[str, Any]]) -> str:
    return re.sub(r"\s+", " ", " ".join(w["text"] for w in words)).strip()


def _is_dot_or_line_token(txt: str) -> bool:
    return bool(re.match(r"^[.\u2026\u00b7_\-–—\s]{2,}$", txt.strip()))


_BLANK_RUN_RE = re.compile(r"([\.\u2026\u00b7]{3,}|_{3,}|-{4,}|–{3,}|—{3,})")


def _nonblank_word_boxes(w: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Split a mixed token like 'Kumari......who' into true printed sub-boxes, excluding the blank run."""
    t = w["text"].strip()
    m = _BLANK_RUN_RE.search(t)
    if not m:
        return [w]
    n = max(1, len(t))
    wx0, wy0, wx1, wy1 = w["x0"], w["y0"], w["x1"], w["y1"]
    span = wx1 - wx0
    parts: List[Dict[str, Any]] = []
    if m.start() > 0 and t[:m.start()].strip():
        parts.append({"x0": wx0, "y0": wy0, "x1": wx0 + span * (m.start() / n), "y1": wy1, "text": t[:m.start()]})
    if m.end() < len(t) and t[m.end():].strip():
        parts.append({"x0": wx0 + span * (m.end() / n), "y0": wy0, "x1": wx1, "y1": wy1, "text": t[m.end():]})
    return parts


def _intersecting_words(
    rect: Tuple[float, float, float, float],
    words: List[Dict[str, Any]],
    pad: float = 1.0,
) -> List[Dict[str, Any]]:
    x0, y0, x1, y1 = rect
    hits: List[Dict[str, Any]] = []
    for raw_w in words:
        if _is_dot_or_line_token(raw_w["text"]):
            continue
        for w in _nonblank_word_boxes(raw_w):
            if w["x1"] > (x0 - pad) and w["x0"] < (x1 + pad) and w["y1"] > (y0 - pad) and w["y0"] < (y1 + pad):
                hits.append(w)
    return hits


def _clip_slot_clear_of_words(
    rect: Sequence[float],
    words: List[Dict[str, Any]],
    min_w: float = 24.0,
) -> Optional[Tuple[float, float, float, float]]:
    """Trim left/right bounds away from intersecting printed words so rendered text has zero collisions."""
    x0, y0, x1, y1 = float(rect[0]), float(rect[1]), float(rect[2]), float(rect[3])
    hits = _intersecting_words((x0, y0, x1, y1), words, pad=0.5)
    if not hits:
        return (round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1))

    mid_x = x0 + (x1 - x0) * 0.45
    left_hits = [w for w in hits if w["x0"] < mid_x and w["x1"] < x1 - min_w]
    if left_hits:
        x0 = max(x0, max(w["x1"] for w in left_hits) + 4.0)

    hits_after = _intersecting_words((x0, y0, x1, y1), words, pad=0.5)
    if hits_after:
        right_hits = [w for w in hits_after if w["x0"] > x0 + min_w]
        if len(right_hits) == len(hits_after):
            x1 = min(x1, min(w["x0"] for w in right_hits) - 3.5)

    if (x1 - x0) < min_w or (y1 - y0) < 7.5:
        return None
    if _intersecting_words((x0, y0, x1, y1), words, pad=0.0):
        # Last resort inside tall boxes: step below blocking words
        max_wy1 = max(w["y1"] for w in _intersecting_words((x0, y0, x1, y1), words, pad=0.0))
        if (y1 - max_wy1) >= 12.0:
            cand = (round(x0, 1), round(max_wy1 + 3.0, 1), round(x1, 1), round(y1, 1))
            if not _intersecting_words(cand, words, pad=0.0):
                return cand
        return None
    return (round(x0, 1), round(y0, 1), round(x1, 1), round(y1, 1))


def _stitch_segments(segs: List[Tuple[float, float, float]], coord_tol: float = 2.0, gap_tol: float = 3.0) -> List[Tuple[float, float, float]]:
    """Merge collinear touching/overlapping line segments (e.g. Word segmented cell borders)."""
    if not segs:
        return []
    ordered = sorted(segs, key=lambda s: (s[0], s[1]))
    merged: List[Tuple[float, float, float]] = []
    for c, a, b in ordered:
        matched = False
        for i in range(len(merged) - 1, max(-1, len(merged) - 15), -1):
            mc, ma, mb = merged[i]
            if abs(mc - c) <= coord_tol and a <= mb + gap_tol and b >= ma - gap_tol:
                merged[i] = (round((mc + c) / 2, 1), min(ma, a), max(mb, b))
                matched = True
                break
        if not matched:
            merged.append((c, a, b))
    return merged


def _rect_ioa(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    inter = (x1 - x0) * (y1 - y0)
    min_area = max(1.0, min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])))
    return inter / min_area


def _reconstruct_cells(
    hlines: List[Tuple[float, float, float]],
    vlines: List[Tuple[float, float, float]],
    rects: List[Tuple[float, float, float, float]],
    page_w: float,
    page_h: float,
    is_scanned: bool = False,
) -> List[Tuple[float, float, float, float]]:
    """Reconstruct closed & merged grid cells from horizontal + vertical line segments."""
    coord_tol = 3.5 if is_scanned else 2.0
    hlines = _stitch_segments(hlines, coord_tol=coord_tol)
    vlines = _stitch_segments(vlines, coord_tol=coord_tol)
    if len(hlines) < 2 or len(vlines) < 2:
        return rects

    ys = _cluster_coords([y for y, _, _ in hlines], tol=4.5 if is_scanned else 3.0)
    xs = _cluster_coords([x for x, _, _ in vlines], tol=4.5 if is_scanned else 3.0)
    if len(xs) < 2 or len(ys) < 2:
        return rects

    def has_h(y_target: float, x0: float, x1: float) -> bool:
        span = x1 - x0
        if span < 5:
            return False
        for hy, hx0, hx1 in hlines:
            if abs(hy - y_target) <= 3.8:
                ov = min(x1, hx1) - max(x0, hx0)
                if ov >= span * 0.72:
                    return True
        return False

    def has_v(x_target: float, y0: float, y1: float) -> bool:
        span = y1 - y0
        if span < 5:
            return False
        for vx, vy0, vy1 in vlines:
            if abs(vx - x_target) <= 3.8:
                ov = min(y1, vy1) - max(y0, vy0)
                if ov >= span * 0.72:
                    return True
        return False

    cells: List[Tuple[float, float, float, float]] = []
    # Trace minimal closed AND vertically-merged cells (up to 4 spanned rows, e.g. Nominee rows)
    for yi in range(len(ys) - 1):
        y0 = ys[yi]
        for yj in range(yi + 1, min(len(ys), yi + 5)):
            y1 = ys[yj]
            if y1 - y0 < 9.5 or y1 - y0 > page_h * 0.35:
                continue
            valid_xs = [x for x in xs if has_v(x, y0, y1)]
            if len(valid_xs) < 2:
                continue
            for xi in range(len(valid_xs) - 1):
                x0, x1 = valid_xs[xi], valid_xs[xi + 1]
                if x1 - x0 < 7 or x1 - x0 > page_w * 0.92:
                    continue
                if has_h(y0, x0, x1) and has_h(y1, x0, x1):
                    # Ensure no horizontal rule cuts strictly across the middle of this merged span
                    if any(has_h(ys[ym], x0, x1) for ym in range(yi + 1, yj)):
                        continue
                    cells.append((x0, y0, x1, y1))

    # Merge explicit small rectangles not already captured (e.g. standalone boxes)
    for r in rects:
        rx0, ry0, rx1, ry1 = r
        if rx1 - rx0 > page_w * 0.88 and ry1 - ry0 > page_h * 0.4:
            continue
        if not any(_rect_ioa(c, r) > 0.72 for c in cells):
            cells.append(r)

    # Deduplicate substantially overlapping cells (keeps smaller inner cell first)
    cells.sort(key=lambda c: (c[2] - c[0]) * (c[3] - c[1]))
    deduped: List[Tuple[float, float, float, float]] = []
    for c in cells:
        if not any(_rect_ioa(c, d) > 0.65 for d in deduped):
            deduped.append(c)

    return deduped


def _detect_comb_grids(
    cells: List[Tuple[float, float, float, float]],
    words: List[Dict[str, Any]],
) -> Tuple[List[Dict[str, Any]], set]:
    """Group contiguous horizontal strips of >= 4 clean empty small boxes into character comb grids."""
    small = [c for c in cells if 7.5 <= (c[2] - c[0]) <= 28.0 and 9.0 <= (c[3] - c[1]) <= 28.0]
    by_row: Dict[Tuple[float, float], List[Tuple[float, float, float, float]]] = {}
    for c in small:
        by_row.setdefault((_snap(c[1], 4.0), _snap(c[3], 4.0)), []).append(c)

    used_cells = set()
    combs: List[Dict[str, Any]] = []
    for _, row_cells in sorted(by_row.items()):
        row_cells.sort(key=lambda c: c[0])
        run: List[Tuple[float, float, float, float]] = []

        def _flush_run(r: List[Tuple[float, float, float, float]]) -> None:
            if len(r) < 4:
                return
            # Filter out sub-cells already containing pre-printed non-dot glyphs (e.g. 'P O A', 'First', 'ddmmyyyy')
            clean_r = [rc for rc in r if not _intersecting_words(rc, words, pad=-0.8)]
            if len(clean_r) < 4 or len(clean_r) < len(r) * 0.75:
                used_cells.update(r)
                return
            x_edges = [clean_r[0][0]] + [rc[2] for rc in clean_r]
            y0 = min(rc[1] for rc in clean_r)
            y1 = max(rc[3] for rc in clean_r)
            combs.append({
                "rect": (x_edges[0], y0, x_edges[-1], y1),
                "x_edges": x_edges,
                "cell_count": len(clean_r),
                "preprinted": _join_words(_words_in_rect(words, (x_edges[0], y0, x_edges[-1], y1))),
            })
            used_cells.update(r)

        for c in row_cells:
            if not run or abs(c[0] - run[-1][2]) <= 4.0:
                run.append(c)
            else:
                _flush_run(run)
                run = [c]
        _flush_run(run)
    return combs, used_cells


def _find_nearest_label(
    rect: Tuple[float, float, float, float],
    words: List[Dict[str, Any]],
    max_dx: float = 350.0,
    max_dy: float = 24.0,
) -> str:
    """Find label text immediately to the LEFT (same row) or ABOVE this box."""
    x0, y0, x1, y1 = rect
    yc = (y0 + y1) / 2.0

    # Same row to the left
    left_words = [
        w for w in words
        if not _is_dot_or_line_token(w["text"])
        and w["x1"] <= x0 + 6.0
        and (x0 - w["x1"]) <= max_dx
        and abs(((w["y0"] + w["y1"]) / 2.0) - yc) <= max(9.5, (y1 - y0) * 0.6)
    ]
    if left_words:
        # Keep words belonging strictly to this row band (avoid bleeding vertically)
        best_y = min(left_words, key=lambda w: abs(((w["y0"] + w["y1"]) / 2.0) - yc))
        band_y = (best_y["y0"] + best_y["y1"]) / 2.0
        row_words = sorted(
            [w for w in left_words if abs(((w["y0"] + w["y1"]) / 2.0) - band_y) <= 8.0],
            key=lambda w: w["x0"],
        )
        txt = _join_words(row_words[-12:])
        if txt:
            return txt

    # Otherwise look directly ABOVE within max_dy (including wrapped sentence preceding line)
    above_words = [
        w for w in words
        if not _is_dot_or_line_token(w["text"])
        and w["y1"] <= y0 + 3.0
        and (y0 - w["y1"]) <= max_dy
        and (w["x1"] >= x0 - 20.0 or x0 <= 90.0)
        and (w["x0"] <= x1 + 40.0 or x0 <= 90.0)
    ]
    if above_words:
        above_words.sort(key=lambda w: (round(w["y0"] / 6), w["x0"]))
        return _join_words(above_words[-8:])
    return ""


def _cell_has_ink(gray_dark: Optional[np.ndarray], rect: Sequence[float], scale: float, thresh: float = 0.055) -> bool:
    """Return True if interior of scanned cell already contains printed ink/cross-marks (>5.5% dark pixels)."""
    if gray_dark is None:
        return False
    x0, y0, x1, y1 = rect[:4]
    pad = 2.8
    px0 = max(0, int((x0 + pad) / scale))
    py0 = max(0, int((y0 + pad) / scale))
    px1 = min(gray_dark.shape[1], int((x1 - pad) / scale))
    py1 = min(gray_dark.shape[0], int((y1 - pad) / scale))
    if px1 - px0 < 6 or py1 - py0 < 6:
        return False
    return float(gray_dark[py0:py1, px0:px1].mean()) > thresh


def _nearest_section(y0: float, words: List[Dict[str, Any]]) -> str:
    """Grab section heading or nearby contextual keyword above y0."""
    candidates = [
        w for w in words
        if w["y1"] <= y0
        and (y0 - w["y1"]) <= 150.0
        and any(k in w["text"].lower() for k in (
            "nominee", "guardian", "husband", "wife", "father", "proposer", "applicant",
            "bank", "address", "employer", "enterprise", "declar", "acknowledg", "office",
            "pension", "personal", "पेंशन", "व्यक्तिगत", "बैंक", "कार्यालय", "पावती",
            "नामिति", "नामिती", "संरक्षक",
        ))
    ]
    if candidates:
        candidates.sort(key=lambda w: -w["y1"])
        top_y = candidates[0]["y1"]
        same_line = sorted([w for w in words if abs(w["y1"] - top_y) <= 5.0], key=lambda w: w["x0"])
        return _join_words(same_line)[:90]
    return ""


def analyze_pdf(pdf_bytes: bytes, form_name: str = "form.pdf") -> Dict[str, Any]:
    """
    Parse all pages of any PDF and extract every structured input Slot:
      - widget, comb_grid, checkbox, table_cell, box, underline
    """
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    slots: List[Dict[str, Any]] = []
    pages_meta: List[Dict[str, Any]] = []
    slot_seq = 0

    for pno, page in enumerate(doc):
        pw, ph = page.rect.width, page.rect.height
        words, hlines, vlines, rects, is_scanned, ocr_rot, upright_pil, scale, tess_lang = _extract_page_words_and_lines(page, pno)
        pw_up, ph_up = (ph, pw) if ocr_rot in (90, 270) else (pw, ph)
        pages_meta.append({"page": pno, "width": round(pw, 1), "height": round(ph, 1), "is_scanned": is_scanned, "ocr_rotation": ocr_rot, "tess_lang": tess_lang, "word_count": len(words)})
        page_slots_upright: List[Dict[str, Any]] = []

        # 1. Native AcroForm widgets
        for widget in page.widgets():
            wr = widget.rect
            slot_seq += 1
            slots.append({
                "slot_id": f"p{pno}_w_{slot_seq}",
                "page": pno,
                "slot_type": "widget",
                "rect": [round(wr.x0, 1), round(wr.y0, 1), round(wr.x1, 1), round(wr.y1, 1)],
                "rotate": 0,
                "label": (widget.field_name or widget.field_label or "").strip(),
                "section": _nearest_section(wr.y0, words),
                "preprinted": "",
            })

        # 2. Reconstruct all grid cells & combs in upright coords
        cells = _reconstruct_cells(hlines, vlines, rects, pw_up, ph_up, is_scanned=is_scanned)

        # On scanned pages, crop-OCR table cells with missing/poor regional/Devanagari text so table borders never corrupt labels
        gray_dark: Optional[np.ndarray] = None
        if is_scanned and upright_pil is not None:
            gray_dark = np.asarray(upright_pil).mean(axis=2) < 175
        if is_scanned and upright_pil is not None and _TESS_PATH:
            for c in cells:
                cw, ch = c[2] - c[0], c[3] - c[1]
                if cw < 38.0 or ch < 11.0 or cw > pw_up * 0.65:
                    continue
                cur = [w for w in _words_in_rect(words, c, pad=0.0) if not _is_dot_or_line_token(w["text"])]
                cur_txt = _join_words(cur)
                if len(cur_txt) <= 2 or not any(ch.isalpha() or ("\u0900" <= ch <= "\u0d7f") for ch in cur_txt):
                    boosted = _ocr_scanned_cell(upright_pil, c, scale, lang=tess_lang)
                    if boosted:
                        words = [w for w in words if w not in cur] + boosted

        combs, used_comb_cells = _detect_comb_grids(cells, words)

        for comb in combs:
            rect = comb["rect"]
            # Skip crossed-out / pre-filled comb strips (e.g. X-marked boxes)
            if _cell_has_ink(gray_dark, rect, scale, thresh=0.075):
                continue
            label = _find_nearest_label(rect, words)
            slot_seq += 1
            page_slots_upright.append({
                "slot_id": f"p{pno}_comb_{slot_seq}",
                "page": pno,
                "slot_type": "comb_grid",
                "rect": list(rect),
                "x_edges": comb["x_edges"],
                "cell_count": comb["cell_count"],
                "label": label,
                "section": _nearest_section(rect[1], words),
                "preprinted": comb["preprinted"],
            })

        # 3. Checkboxes (small square rects NOT inside comb grids)
        seen_cb: List[Tuple[float, float, float, float]] = []
        for c in cells:
            if c in used_comb_cells:
                continue
            w, h = c[2] - c[0], c[3] - c[1]
            if 6.5 <= w <= 22.0 and 6.5 <= h <= 22.0 and abs(w - h) <= 6.5:
                if any(abs(sc[0] - c[0]) <= 3 and abs(sc[1] - c[1]) <= 3 for sc in seen_cb):
                    continue
                seen_cb.append(c)
                yc = (c[1] + c[3]) / 2.0
                opt_right = _join_words([
                    wd for wd in words
                    if not _is_dot_or_line_token(wd["text"])
                    and wd["x0"] >= c[2] - 2.0 and (wd["x0"] - c[2]) <= 95.0
                    and abs(((wd["y0"] + wd["y1"]) / 2.0) - yc) <= 10.0
                ])
                grp = _find_nearest_label(c, words, max_dx=200.0, max_dy=20.0)
                slot_seq += 1
                page_slots_upright.append({
                    "slot_id": f"p{pno}_cb_{slot_seq}",
                    "page": pno,
                    "slot_type": "checkbox",
                    "rect": list(c),
                    "label": grp,
                    "option_text": opt_right,
                    "section": _nearest_section(c[1], words),
                    "preprinted": "",
                })

        # 4. Table & bordered empty cells -> match to left-cell label or column header above
        normal_cells = [c for c in cells if c not in used_comb_cells and (c[2] - c[0]) > 24.0 and (c[3] - c[1]) >= 10.0]
        labeled_cells = []
        empty_cells = []
        self_sub_candidates = []
        for c in normal_cells:
            inside = [wd for wd in _words_in_rect(words, c, pad=0.0) if not _is_dot_or_line_token(wd["text"])]
            if not inside:
                # Ignore shaded/preprinted scanned bands that already contain ink (headings/crossed boxes)
                if _cell_has_ink(gray_dark, c, scale, thresh=0.055):
                    continue
                empty_cells.append((c, ""))
            else:
                txt = _join_words(inside)
                labeled_cells.append((c, txt))
                free_sub = _clip_slot_clear_of_words(c, words, min_w=70.0)
                if free_sub and not is_scanned and (c[2] - c[0]) >= 220.0 and (free_sub[2] - free_sub[0]) >= 80.0 and (free_sub[3] - free_sub[1]) >= 12.0 and len(txt) <= 38:
                    self_sub_candidates.append((c, free_sub, txt))

        # Two-pass table matching:
        #   Pass 1: Key Label -> Right Empty Value Cell FIRST
        #   Pass 2: Remaining unclaimed Column Header -> Below Empty Row Cell
        claimed_empty = set()
        claimed_labels = set()
        for c, label_txt in sorted(labeled_cells, key=lambda x: (x[0][1], x[0][0])):
            cx0, cy0, cx1, cy1 = c
            right_candidates = [
                (ec, pre) for (ec, pre) in empty_cells
                if ec not in claimed_empty
                and not pre
                and abs(ec[0] - cx1) <= 12.0
                and (min(ec[3], cy1) - max(ec[1], cy0)) >= min(8.0, (cy1 - cy0) * 0.45)
            ]
            if right_candidates:
                target_ec, _ = min(right_candidates, key=lambda item: (item[0][0], item[0][1]))
                claimed_empty.add(target_ec)
                claimed_labels.add(c)
                if not any(_rect_ioa(tuple(s["rect"]), target_ec) > 0.25 for s in page_slots_upright):
                    slot_seq += 1
                    page_slots_upright.append({
                        "slot_id": f"p{pno}_cell_{slot_seq}",
                        "page": pno,
                        "slot_type": "table_cell",
                        "rect": list(target_ec),
                        "label": label_txt,
                        "section": _nearest_section(target_ec[1], words),
                        "preprinted": "",
                    })

        for c, label_txt in sorted(labeled_cells, key=lambda x: (x[0][1], x[0][0])):
            if c in claimed_labels:
                continue
            cx0, cy0, cx1, cy1 = c
            below_candidates = [
                (ec, pre) for (ec, pre) in empty_cells
                if ec not in claimed_empty
                and not pre
                and abs(ec[0] - cx0) <= 10.0 and abs(ec[2] - cx1) <= 10.0
                and 0 <= (ec[1] - cy1) <= 22.0
            ]
            if below_candidates:
                target_ec, _ = min(below_candidates, key=lambda item: item[0][1])
                claimed_empty.add(target_ec)
                claimed_labels.add(c)
                if not any(_rect_ioa(tuple(s["rect"]), target_ec) > 0.25 for s in page_slots_upright):
                    slot_seq += 1
                    page_slots_upright.append({
                        "slot_id": f"p{pno}_col_{slot_seq}",
                        "page": pno,
                        "slot_type": "table_cell",
                        "rect": list(target_ec),
                        "label": label_txt,
                        "section": _nearest_section(cy0, words),
                        "preprinted": "",
                    })

        # Unclaimed empty standalone boxes -> attach nearest left/above label
        for ec, embedded_label in empty_cells:
            if ec in claimed_empty:
                continue
            if (ec[2] - ec[0]) > pw_up * 0.85 and (ec[3] - ec[1]) > 80:
                continue
            max_lbl_dx = 350.0
            for other_ec, _ in empty_cells:
                if other_ec != ec and other_ec[2] <= ec[0] + 4.0 and min(other_ec[3], ec[3]) - max(other_ec[1], ec[1]) >= 6.0:
                    max_lbl_dx = min(max_lbl_dx, ec[0] - other_ec[2] + 6.0)
            lbl = embedded_label or _find_nearest_label(ec, words, max_dx=max(12.0, max_lbl_dx))
            if not lbl:
                continue
            if any(_rect_ioa(tuple(s["rect"]), ec) > 0.25 for s in page_slots_upright):
                continue
            slot_seq += 1
            page_slots_upright.append({
                "slot_id": f"p{pno}_box_{slot_seq}",
                "page": pno,
                "slot_type": "table_cell",
                "rect": list(ec),
                "label": lbl,
                "section": _nearest_section(ec[1], words),
                "preprinted": embedded_label,
            })

        # Self-labeled boxes ONLY if label cell itself did NOT claim a neighbor AND has clear zero-overlap space
        for orig_c, sub_ec, emb_lbl in self_sub_candidates:
            if orig_c in claimed_labels:
                continue
            if any(abs(ec[0] - orig_c[2]) <= 15.0 and min(ec[3], orig_c[3]) - max(ec[1], orig_c[1]) >= 8.0 for ec, _ in empty_cells):
                continue
            if any(_rect_ioa(tuple(s["rect"]), sub_ec) > 0.25 for s in page_slots_upright):
                continue
            slot_seq += 1
            page_slots_upright.append({
                "slot_id": f"p{pno}_sub_{slot_seq}",
                "page": pno,
                "slot_type": "table_cell",
                "rect": list(sub_ec),
                "label": emb_lbl,
                "section": _nearest_section(sub_ec[1], words),
                "preprinted": emb_lbl,
            })

        # 5. Dotted / underscore / hyphen inline blanks (`......`, `………`, `_____`, `-----`) not inside existing table slots
        dot_runs: List[Tuple[float, float, float, float, str, bool]] = []
        for wd in words:
            t = wd["text"].strip()
            m = re.search(r"([\.\u2026\u00b7]{3,}|_{3,}|-{4,}|–{3,}|—{3,})", t)
            if m:
                frac = m.start() / max(1, len(t))
                end_frac = m.end() / max(1, len(t))
                bx0 = wd["x0"] + (wd["x1"] - wd["x0"]) * frac
                bx1 = wd["x0"] + (wd["x1"] - wd["x0"]) * end_frac
                prefix = t[:m.start()].strip(":. -")
                is_dots = "." in m.group(1) or "\u2026" in m.group(1) or "-" in m.group(1)
                dot_runs.append((bx0, wd["y0"], max(bx1, bx0 + 8.0), wd["y1"], prefix, is_dots))

        # Group horizontally adjacent pure dot/dash runs on same baseline (up to 36pt gap when no real word sits in gap)
        dot_runs.sort(key=lambda r: (round(r[1] / 5), r[0]))
        merged_dots: List[Tuple[float, float, float, float, str, bool]] = []
        for r in dot_runs:
            can_merge = False
            if merged_dots and abs(r[1] - merged_dots[-1][1]) <= 5.0 and (r[0] - merged_dots[-1][2]) <= 36.0 and not r[4]:
                gap_words = _intersecting_words((merged_dots[-1][2], min(r[1], merged_dots[-1][1]), r[0], max(r[3], merged_dots[-1][3])), words, pad=0.0)
                can_merge = len(gap_words) == 0
            if can_merge:
                prev = merged_dots[-1]
                merged_dots[-1] = (prev[0], min(prev[1], r[1]), max(prev[2], r[2]), max(prev[3], r[3]), prev[4], prev[5] or r[5])
            else:
                merged_dots.append(r)

        # Add free horizontal vector underlines not belonging to closed cells/tables, ONLY on text-free segments
        for hy, hx0, hx1 in hlines:
            if (hx1 - hx0) < 35.0 or (hx1 - hx0) > pw_up * 0.65:
                continue
            if any(abs(c[1] - hy) <= 6.5 or abs(c[3] - hy) <= 6.5 for c in cells if c[0] - 8 <= hx0 and c[2] + 8 >= hx1):
                continue
            above_words = _intersecting_words((hx0 - 2.0, hy - 14.0, hx1 + 2.0, hy + 1.5), words, pad=0.0)
            if not above_words:
                merged_dots.append((hx0, hy - 11.0, hx1, hy, "", False))
            else:
                max_wx1 = max(w["x1"] for w in above_words)
                if (hx1 - max_wx1) >= 42.0:
                    merged_dots.append((round(max_wx1 + 4.0, 1), hy - 11.0, hx1, hy, _join_words(above_words[-8:]), False))

        # On scanned forms with dotted lines missed by OCR (e.g. faint dot scans), detect clean blank bands after numbered/colon prompts
        if is_scanned and gray_dark is not None and len(merged_dots) < 4:
            row_buckets: Dict[int, List[Dict[str, Any]]] = {}
            for w in words:
                if not _is_dot_or_line_token(w["text"]):
                    row_buckets.setdefault(round(w["y0"] / 7.0), []).append(w)
            for _, row_ws in sorted(row_buckets.items()):
                row_ws.sort(key=lambda w: w["x0"])
                row_txt = _join_words(row_ws)
                if len(row_txt) < 4 or not (re.match(r"^[\d\u0966-\u096f\u0ae6-\u0aef]+[.)]", row_txt) or row_txt.endswith((":", ":-", ".."))):
                    continue
                rx1 = row_ws[-1]["x1"]
                ry0 = min(w["y0"] for w in row_ws)
                ry1 = max(w["y1"] for w in row_ws)
                if (pw_up - 42.0) - (rx1 + 10.0) >= 75.0:
                    cand_box = (round(rx1 + 8.0, 1), round(ry0, 1), round(pw_up - 42.0, 1), round(ry1, 1))
                    if not _intersecting_words(cand_box, words, pad=1.0) and not _cell_has_ink(gray_dark, cand_box, scale, thresh=0.025):
                        merged_dots.append((cand_box[0], cand_box[1], cand_box[2], cand_box[3], row_txt, True))

        for dx0, dy0, dx1, dy1, inline_prefix, is_dots in merged_dots:
            if (dx1 - dx0) < 28.0:
                continue
            clipped = _clip_slot_clear_of_words((dx0, max(12.0, dy0 - 3.0), dx1, dy1 - 1.5), words, min_w=24.0)
            if not clipped:
                continue
            cx0, cy0, cx1, cy1 = clipped
            if any(_rect_ioa(tuple(s["rect"]), clipped) > 0.25 for s in page_slots_upright):
                continue
            lbl = inline_prefix or _find_nearest_label(clipped, words, max_dx=210.0, max_dy=18.0)
            hint_words = [
                wd for wd in words
                if not _is_dot_or_line_token(wd["text"])
                and (
                    (abs(wd["y0"] - dy0) <= 6.0 and wd["x0"] >= cx1 - 2.0 and (wd["x0"] - cx1) <= 130.0)
                    or (0.0 <= (wd["y0"] - dy1) <= 12.0 and wd["x1"] >= cx0 - 10.0 and wd["x0"] <= cx1 + 15.0 and ("(" in wd["text"] or ")" in wd["text"]))
                )
            ]
            hint = _join_words(hint_words)
            if not lbl and not hint:
                continue
            if hint and any(k in hint.lower() for k in ("insurer", "bank", "branch", "word", "name", "spouse", "nominee", "relation", "course", "daughter", "college", "institute")):
                full_label = f"{lbl} {hint}".strip()
            else:
                full_label = lbl or hint
            slot_seq += 1
            page_slots_upright.append({
                "slot_id": f"p{pno}_line_{slot_seq}",
                "page": pno,
                "slot_type": "underline",
                "is_dot_blank": is_dots,
                "rect": list(clipped),
                "label": full_label,
                "section": _nearest_section(dy0, words),
                "preprinted": "",
            })

        # Final zero-overlap pass on ALL table_cell slots in upright coordinates
        cleaned_slots: List[Dict[str, Any]] = []
        for ps in page_slots_upright:
            if ps["slot_type"] == "table_cell":
                clipped = _clip_slot_clear_of_words(ps["rect"], words, min_w=22.0)
                if not clipped:
                    continue
                ps["rect"] = list(clipped)
            cleaned_slots.append(ps)

        # Convert all upright slots back to PDF page coordinates + rotation
        for ps in cleaned_slots:
            conv_rect, trot = _to_page_rect(ps["rect"], ocr_rot, pw, ph)
            ps["rect"] = conv_rect
            ps["rotate"] = trot
            if "x_edges" in ps and ocr_rot != 0:
                ps["slot_type"] = "table_cell"
                ps.pop("x_edges", None)
            slots.append(ps)

    doc.close()
    return {"form_name": form_name, "page_count": len(pages_meta), "pages": pages_meta, "slots": slots}
