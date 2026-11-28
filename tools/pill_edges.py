r"""Place CapCut text pills by their edge, not their centre.

CR-061 review (2026-11-19): CapCut positions a text box by its centre. render_job measured each pill in the MP4 font
(CapCut Sans Bold at pill_size), but CapCut draws the white-box style in its own font and size, so pills meant to share
a left or right edge landed 0-33 px apart ("align the FREE lines to the 61% OFF edge"). This measures the box the way
CapCut lays it out (the PEEAK\review_render.py model, calibrated against a CapCut export: font px = size x 6.25
on the 1920 canvas, background box = text width + 2 x background_width x px, times the clip scale) and returns the
transform x that puts the box edge on the wanted canvas pixel.
"""
import glob, json, os
from PIL import ImageFont

TEXT_PX_PER_SIZE = 6.25   # same as review_render.py
_F = {}


def _font(path, px):
    k = (path, px)
    if k not in _F:
        cands = [path] if path and os.path.exists(path) else []
        base = os.path.basename(path or "") or "en.ttf"
        cands += sorted(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "Apps", "*", "Resources", "Font", "SystemFont", base)))[::-1]
        if not cands:
            raise FileNotFoundError("CapCut font not found: " + str(path))
        _F[k] = ImageFont.truetype(cands[0], px)
    return _F[k]


def box_width(material, scale=1.0, canvas_h=1920):
    """Width in canvas px of a CapCut text material's box (text plus its background padding)."""
    c = json.loads(material["content"])
    st = c["styles"][0]
    px = int(round((st.get("size") or material.get("font_size") or 15) * TEXT_PX_PER_SIZE * canvas_h / 1920))
    f = _font((st.get("font") or {}).get("path") or material.get("font_path"), px)
    w = max(f.getlength(l) for l in c["text"].split("\n"))
    bg = material.get("background_alpha", 0) and material.get("background_color") and material.get("background_style", 0)
    pad = int(round((material.get("background_width") or 0.14) * px)) if bg else 0
    return (w + 2 * pad) * scale


def edge_x(material, align, edge_px, scale=1.0, canvas_w=1080, canvas_h=1920):
    """CapCut transform x (-1..1) that puts the box's left (align "l") or right ("r") edge on edge_px; "c" centres on it."""
    w = box_width(material, scale, canvas_h)
    cx = edge_px + w / 2 if align == "l" else edge_px - w / 2 if align == "r" else edge_px
    return (cx / canvas_w - .5) * 2
