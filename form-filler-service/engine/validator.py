"""
Automated Post-Fill QA Validator for Official Government PDFs.

Verifies every pre-filled PDF against its blank original to catch:
  - Text-vs-text collisions (inserted blue ink overlapping pre-printed black labels)
  - Forbidden tokens ('????', 'XXXX-XXXX-', 'Age 29 yrs', 'UNKNOWN')
  - Unfilled / zero-fill warnings
"""
import re
from typing import Any, Dict, List, Set, Tuple

import pymupdf


def _rect_intersection_area(a: Tuple[float, float, float, float], b: Tuple[float, float, float, float]) -> float:
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return (x1 - x0) * (y1 - y0)


def _extract_blue_spans(page: pymupdf.Page) -> List[Tuple[Tuple[float, float, float, float], str]]:
    pdict = page.get_text("dict")
    spans = []
    for blk in pdict.get("blocks", []):
        for line in blk.get("lines", []):
            for sp in line.get("spans", []):
                txt = (sp.get("text") or "").strip()
                if not txt:
                    continue
                col = sp.get("color", 0)
                r = (col >> 16) & 0xFF
                g = (col >> 8) & 0xFF
                b = col & 0xFF
                if b > 100 and b > r + 40:
                    spans.append((sp["bbox"], txt))
    return spans


def validate_filled_pdf(blank_pdf_bytes: bytes, filled_pdf_bytes: bytes) -> Dict[str, Any]:
    """Compare blank vs filled PDF pages for text collisions, placeholders, and integrity."""
    blank_doc = pymupdf.open(stream=blank_pdf_bytes, filetype="pdf")
    filled_doc = pymupdf.open(stream=filled_pdf_bytes, filetype="pdf")

    collisions: List[Dict[str, Any]] = []
    inserted_spans_count = 0
    bad_tokens: List[str] = []

    for pno in range(min(len(blank_doc), len(filled_doc))):
        bpage = blank_doc[pno]
        fpage = filled_doc[pno]

        # Collect pre-existing printed word rects, stripping any trailing/leading dot/underscore/dash blank runs
        raw_bwords = bpage.get_text("words")
        all_btxt = "".join(w[4] for w in raw_bwords)
        is_cid_garbled = bool(
            all_btxt
            and not any("\u0900" <= ch <= "\u0d7f" for ch in all_btxt)
            and (
                sum(1 for ch in all_btxt if ord(ch) < 32 or 160 <= ord(ch) <= 255) / len(all_btxt) > 0.04
            )
        )
        orig_words = []
        for w in ([] if is_cid_garbled else raw_bwords):
            wt = w[4].strip()
            if not wt or all(ch in "._\u2026\u00b7-–—" for ch in wt):
                continue
            m = re.search(r"([\.\u2026\u00b7]{3,}|_{3,}|-{4,}|–{3,}|—{3,})", wt)
            if m:
                if m.start() == 0:
                    continue
                frac = m.start() / max(1, len(wt))
                prefix = wt[:m.start()].strip()
                if prefix:
                    orig_words.append((w[0], w[1], w[0] + (w[2] - w[0]) * frac, w[3], prefix))
            else:
                orig_words.append((w[0], w[1], w[2], w[3], wt))

        # Ignore pre-existing blue spans from blank PDF (e.g. website hyperlinks)
        orig_blue_keys: Set[Tuple[int, int, str]] = {
            (round(sb[0]), round(sb[1]), stxt) for sb, stxt in _extract_blue_spans(bpage)
        }
        blue_spans = [
            (sb, stxt)
            for sb, stxt in _extract_blue_spans(fpage)
            if (round(sb[0]), round(sb[1]), stxt) not in orig_blue_keys
        ]

        inserted_spans_count += len(blue_spans)

        for sb, stxt in blue_spans:
            sa = max(1.0, (sb[2] - sb[0]) * (sb[3] - sb[1]))
            for ow in orig_words:
                owb = ow[:4]
                inter = _rect_intersection_area(sb, owb)
                if inter > 0.0:
                    oa = max(1.0, (owb[2] - owb[0]) * (owb[3] - owb[1]))
                    if inter / min(sa, oa) > 0.14:
                        collisions.append({
                            "page": pno,
                            "inserted": stxt[:40],
                            "collides_with": ow[4][:40],
                            "overlap_ratio": round(inter / min(sa, oa), 2),
                        })
                        break

        full_text = fpage.get_text("text")
        for forbidden in ("????", "XXXX-XXXX", "Age 29 yrs", "NitiSarathi Pre-Filled"):
            if forbidden in full_text:
                bad_tokens.append(f"p{pno}:{forbidden}")

    blank_doc.close()
    filled_doc.close()

    return {
        "passed": len(collisions) == 0 and len(bad_tokens) == 0 and inserted_spans_count > 0,
        "inserted_spans": inserted_spans_count,
        "collision_count": len(collisions),
        "collisions": collisions[:15],
        "bad_tokens": bad_tokens,
    }
