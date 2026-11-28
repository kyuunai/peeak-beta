r"""Set the look of a CapCut text material: font, size, outline, drop shadow.

CR-061 final QC (2026-11-19): the brief and the INSPO want "large white bold subtitles with a black drop shadow" and bold
black-on-white pills. The MP4 test render drew that, but the CapCut presets gave regular en.ttf captions with a black
outline and no shadow, and regular-weight pills. This applies the look to a text material in place (both the material
fields and the rich-text style CapCut reads), so build_capcut_seg and in-place fixes share one definition.

Shadow fields: material has_shadow / shadow_color / shadow_alpha / shadow_angle / shadow_distance / shadow_smoothing
(CapCut's own field names, already present on every text material) plus a "shadows" entry in the content style.
"""
import glob, json, os


def bold_font():
    """CapCut's own CapCut Sans Text Bold (the font the user picked for bolder captions on CR-059), newest app version."""
    c = sorted(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "CapCut", "Apps", "*", "Resources", "Font", "SystemFont", "CapCutSansText-Bold.otf")))
    if not c:
        raise FileNotFoundError("CapCutSansText-Bold.otf not found in the CapCut install")
    return c[-1].replace("\\", "/")


def apply(m, font=None, size=None, stroke=None, shadow=None):
    """font: path; size: CapCut size units; stroke: False removes the outline; shadow: dict(color, alpha, angle, distance, smoothing) or None."""
    c = json.loads(m["content"])
    for st in c["styles"]:
        if font:
            st.setdefault("font", {})["path"] = font
        if size:
            st["size"] = size
        if stroke is False:
            st["strokes"] = []
        if shadow:
            rgb = [int(shadow["color"][i:i + 2], 16) / 255 for i in (1, 3, 5)]
            st["shadows"] = [{"diffuse": shadow["smoothing"] / 3, "alpha": shadow["alpha"], "distance": shadow["distance"],
                              "content": {"solid": {"color": rgb}}, "angle": shadow["angle"]}]
    m["content"] = json.dumps(c, ensure_ascii=False)
    if font:
        m["font_path"] = font
    if size:
        m["font_size"] = size
    if stroke is False:
        m["border_width"] = 0.0
    if shadow:
        m.update({"has_shadow": True, "shadow_color": shadow["color"], "shadow_alpha": shadow["alpha"], "shadow_angle": shadow["angle"],
                  "shadow_distance": shadow["distance"], "shadow_smoothing": shadow["smoothing"]})
    return m


# the INSPO look (CR-061): soft black drop shadow down-right, like the MP4 render (3,4 px offset, 4 px blur)
DROP_SHADOW = {"color": "#000000", "alpha": 0.9, "angle": -45.0, "distance": 5.0, "smoothing": 0.45}


def key_colors(m, ranges, rgb):
    """CR-052 (2026-11-23, brief: "one key word per line in colour"): split the material's first text style into ranges
    and give each (start, end) range in `ranges` (Python character offsets in the text) the fill colour rgb (0-255).
    CapCut counts ranges in UTF-16 units: converted here, so text with emoji or accents stays right."""
    import copy
    c = json.loads(m["content"])
    text = c["text"]
    u = lambda i: len(text[:i].encode("utf-16-le")) // 2
    base = c["styles"][0]
    keys = {(u(a), u(b)) for a, b in ranges}
    cuts = sorted({0, u(len(text))} | {v for k in keys for v in k})
    styles = []
    for a, b in zip(cuts, cuts[1:]):
        st = copy.deepcopy(base)
        st["range"] = [a, b]
        if (a, b) in keys:
            st["fill"] = {"content": {"render_type": "solid", "solid": {"color": [v / 255 for v in rgb]}}}
        styles.append(st)
    c["styles"] = styles
    m["content"] = json.dumps(c, ensure_ascii=False)
    return m
