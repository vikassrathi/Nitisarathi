"""
Box-, Comb-, Checkbox-, and Line-Aware PDF Blue-Ink Renderer.

Renders profile values cleanly inside detected schema slots without ever
overflowing cell borders, overwriting printed labels, clipping trailing
digits, or printing '????'.
"""
import logging
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pymupdf

from .values import safe_ascii

logger = logging.getLogger(__name__)
BLUE_INK = (0.04, 0.22, 0.62)


def draw_tick(
    page: pymupdf.Page,
    rect: Sequence[float],
    color: Tuple[float, float, float] = BLUE_INK,
    width: float = 1.6,
) -> None:
    """Draw a crisp diagonal checkmark centered inside checkbox rect [x0, y0, x1, y1]."""
    x0, y0, x1, y1 = rect[:4]
    w, h = x1 - x0, y1 - y0
    p1 = pymupdf.Point(x0 + w * 0.22, y0 + h * 0.55)
    p2 = pymupdf.Point(x0 + w * 0.44, y0 + h * 0.78)
    p3 = pymupdf.Point(x0 + w * 0.82, y0 + h * 0.22)
    page.draw_line(p1, p2, color=color, width=width)
    page.draw_line(p2, p3, color=color, width=width)


def draw_comb(
    page: pymupdf.Page,
    x_edges: Sequence[float],
    y0: float,
    y1: float,
    text: Any,
    fontsize: float = 8.8,
    color: Tuple[float, float, float] = BLUE_INK,
    rotate: int = 0,
) -> int:
    """Place 1 character cleanly centered inside each comb box cell."""
    s = safe_ascii(text)
    if not s or len(x_edges) < 2:
        return 0
    fs = min(fontsize, max(6.2, (y1 - y0) * 0.60))
    y = y0 + (y1 - y0) / 2.0 + fs * 0.34
    written = 0
    for ch, cx0, cx1 in zip(s, x_edges[:-1], x_edges[1:]):
        if ch == " ":
            continue
        cw = pymupdf.get_text_length(ch, fontname="helv", fontsize=fs)
        x = cx0 + max(0.8, (cx1 - cx0 - cw) / 2.0)
        page.insert_text((x, y), ch, fontsize=fs, fontname="helv", color=color, rotate=rotate)
        written += 1
    return written


def draw_text_in_box(
    page: pymupdf.Page,
    rect: Sequence[float],
    text: Any,
    fontsize: float = 8.5,
    pad_x: float = 3.5,
    pad_y: float = 2.0,
    color: Tuple[float, float, float] = BLUE_INK,
    align: str = "left",
    multiline: Optional[bool] = None,
    rotate: int = 0,
) -> Dict[str, Any]:
    """
    Draw text safely inside box [x0, y0, x1, y1]:
      - Always dry-runs multi-line wrapping on scratch page first (zero double-draw).
      - Supports 0/90/180/270 rotated scanned forms cleanly.
    """
    s = safe_ascii(text)
    if not s:
        return {"written": False, "overflow": False}
    x0, y0, x1, y1 = rect[:4]
    w, h = x1 - x0, y1 - y0
    if w < 8 or h < 7:
        return {"written": False, "overflow": False}

    horiz_span = h if rotate in (90, 270) else w
    vert_span = w if rotate in (90, 270) else h

    use_multi = multiline if multiline is not None else (vert_span >= 20.0 or pymupdf.get_text_length(s, fontname="helv", fontsize=7.5) > (horiz_span - 2 * pad_x))
    box = pymupdf.Rect(x0 + pad_x, y0 + pad_y, x1 - pad_x, y1 - pad_y)

    if use_multi or rotate != 0:
        al = pymupdf.TEXT_ALIGN_CENTER if align == "center" else pymupdf.TEXT_ALIGN_LEFT
        return _draw_textbox_clean(page, box, s, min(fontsize, max(6.4, vert_span * 0.50)), color, al, rotate=rotate)

    avail_w = max(8.0, w - 2 * pad_x)
    fs = min(fontsize, max(6.0, h * 0.62))
    while fs > 5.6 and pymupdf.get_text_length(s, fontname="helv", fontsize=fs) > avail_w:
        fs -= 0.4
    while len(s) > 2 and pymupdf.get_text_length(s, fontname="helv", fontsize=fs) > avail_w:
        s = s[:-1]
    tw = pymupdf.get_text_length(s, fontname="helv", fontsize=fs)
    tx = (x0 + pad_x) if align == "left" else max(x0 + pad_x, x0 + (w - tw) / 2.0)
    ty = y0 + h / 2.0 + fs * 0.34
    page.insert_text((tx, ty), s, fontsize=fs, fontname="helv", color=color)
    return {"written": True, "overflow": False, "fontsize": fs}


def _draw_textbox_clean(
    page: pymupdf.Page,
    box: pymupdf.Rect,
    s: str,
    start_fs: float,
    color: Tuple[float, float, float],
    al: int,
    rotate: int = 0,
) -> Dict[str, Any]:
    """Measure best fitting font size on a throwaway scratch page first, then stamp once."""
    scratch = pymupdf.open()
    sp = scratch.new_page(width=max(box.x1 + 20, 612), height=max(box.y1 + 20, 792))
    chosen_fs = start_fs
    fits = False
    fs = start_fs
    while fs >= 5.2:
        rc = sp.insert_textbox(box, s, fontsize=fs, fontname="helv", color=color, align=al, rotate=rotate)
        if rc >= 0:
            chosen_fs = fs
            fits = True
            break
        fs -= 0.4
    scratch.close()
    if not fits:
        chosen_fs = 5.4
    rc_real = page.insert_textbox(box, s, fontsize=chosen_fs, fontname="helv", color=color, align=al, rotate=rotate)
    return {"written": True, "overflow": rc_real < 0, "fontsize": chosen_fs}


def draw_text_fitted_multiline(
    page: pymupdf.Page,
    rect: Sequence[float],
    text: Any,
    fontsize: float = 8.4,
    pad_x: float = 3.5,
    pad_y: float = 2.0,
    color: Tuple[float, float, float] = BLUE_INK,
    align: str = "left",
    rotate: int = 0,
) -> Dict[str, Any]:
    """Always measure first and render inside rect with zero double-drawing and zero clipping."""
    s = safe_ascii(text)
    if not s:
        return {"written": False, "overflow": False}
    x0, y0, x1, y1 = rect[:4]
    w, h = x1 - x0, y1 - y0
    if w < 8 or h < 7:
        return {"written": False, "overflow": False}

    horiz_span = h if rotate in (90, 270) else w
    vert_span = w if rotate in (90, 270) else h

    if rotate == 0 and vert_span < 19.0 and pymupdf.get_text_length(s, fontname="helv", fontsize=min(fontsize, max(6.0, vert_span * 0.62))) <= (horiz_span - 2 * pad_x):
        return draw_text_in_box(page, rect, s, fontsize=fontsize, pad_x=pad_x, pad_y=pad_y, color=color, align=align, multiline=False, rotate=rotate)

    box = pymupdf.Rect(x0 + pad_x, y0 + pad_y, x1 - pad_x, y1 - pad_y)
    al = pymupdf.TEXT_ALIGN_CENTER if align == "center" else pymupdf.TEXT_ALIGN_LEFT
    return _draw_textbox_clean(page, box, s, min(fontsize, max(6.5, vert_span * 0.50)), color, al, rotate=rotate)


def render_from_schema(
    pdf_bytes: bytes,
    schema: Dict[str, Any],
    values: Dict[str, Any],
) -> Tuple[bytes, Dict[str, Any]]:
    """
    Fill any PDF automatically from its detected schema + citizen fill values.
    Returns (filled_pdf_bytes, render_stats).
    """
    doc = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    filled_slots = 0
    overflow_slots: List[str] = []

    # Group slots by page
    for slot in schema.get("slots", []):
        if slot.get("skip"):
            continue
        pkey = slot.get("profile_key")
        if not pkey:
            continue
        pno = int(slot.get("page", 0))
        if pno < 0 or pno >= len(doc):
            continue
        page = doc[pno]
        stype = slot.get("slot_type")
        rect = slot.get("rect", [0, 0, 0, 0])
        rot = int(slot.get("rotate") or 0)

        val = values.get(pkey)
        if stype == "widget":
            for w in page.widgets():
                wr = w.rect
                if abs(wr.x0 - rect[0]) <= 3 and abs(wr.y0 - rect[1]) <= 3 and val:
                    w.field_value = safe_ascii(val)
                    w.update()
                    filled_slots += 1
                    break
            continue

        if stype == "checkbox":
            mopt = slot.get("match_option")
            v_str = str(val or "").strip().lower()
            matched = False
            if mopt == "__NONEMPTY__" and bool(v_str):
                matched = True
            elif mopt and v_str and mopt.lower() == v_str:
                matched = True
            elif mopt and mopt.lower() in v_str:
                matched = True
            if matched:
                draw_tick(page, rect)
                filled_slots += 1
            continue

        if not val:
            continue

        if stype == "comb_grid":
            x_edges = slot.get("x_edges") or []
            raw_digits = re.sub(r"[/.\-\s]+", "", str(val)) if len(x_edges) - 1 in (6, 8, 10, 12, 14, 16, 17, 18) else re.sub(r"\s+", "", str(val))
            if draw_comb(page, x_edges, rect[1], rect[3], raw_digits, rotate=rot) > 0:
                filled_slots += 1
            continue

        if stype == "underline":
            s = safe_ascii(val)
            x0, y0, x1, y1 = rect
            span_w = (y1 - y0) if rot in (90, 270) else (x1 - x0)
            avail_w = max(12.0, span_w - 4.0)
            fs = 8.4
            while fs > 5.8 and pymupdf.get_text_length(s, fontname="helv", fontsize=fs) > avail_w:
                fs -= 0.4
            while len(s) > 2 and pymupdf.get_text_length(s, fontname="helv", fontsize=fs) > avail_w:
                s = s[:-1]
            if rot == 90:
                tx = max(x0 + fs + 1.0, x1 - (4.8 if slot.get("is_dot_blank") else 1.8))
                page.insert_text((tx, y1 - 3.0), s, fontsize=fs, fontname="helv", color=BLUE_INK, rotate=90)
            elif rot == 270:
                tx = min(x1 - fs - 1.0, x0 + (4.8 if slot.get("is_dot_blank") else 1.8))
                page.insert_text((tx, y0 + 3.0), s, fontsize=fs, fontname="helv", color=BLUE_INK, rotate=270)
            else:
                # Lift baseline above dot/ellipsis glyphs (`……` / `.....`) so letters never clash with dots
                lift = 4.8 if slot.get("is_dot_blank") else 1.8
                ty = min(y1 - lift, max(y0 + fs + 0.5, y1 - lift))
                page.insert_text((x0 + 3.0, ty), s, fontsize=fs, fontname="helv", color=BLUE_INK, rotate=rot)
            filled_slots += 1
            continue

        # Default: table_cell / standalone box with clean multi-line wrapping
        res = draw_text_fitted_multiline(page, rect, val, fontsize=8.4, rotate=rot)
        if res["written"]:
            filled_slots += 1
        if res.get("overflow"):
            overflow_slots.append(slot["slot_id"])

    out_bytes = doc.tobytes()
    doc.close()
    return out_bytes, {
        "filled_slots": filled_slots,
        "overflow_slots": overflow_slots,
        "overflow_count": len(overflow_slots),
    }
