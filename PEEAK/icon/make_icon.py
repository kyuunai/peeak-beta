r"""peeak.'s icon: two eyes peeking over a ledge, brows up, glancing aside; the right pupil is peeak.'s red
(user, 2026-11-20: picked "F5: side-glancing peeking eyes, keep the eyebrows but for the pupils use the f1 version").

Drawn here on a 100x100 grid (the same shapes as icon\peeak_icon.svg), 10x oversampled, then scaled down, and written to:
  web\peeak.ico     16-256 px: the window, taskbar, tray, favicon and (later) peeak.exe and the installer
  web\peeak.png     256 px: the logo inside the app (/icon.png) and the start screen
  web\peeak_96.png  96 px
usage: python icon\make_icon.py [--preview out.png]   (the old icons are in backup\icons-before-2026-11-20)
"""
import os, sys
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(os.path.dirname(HERE), "web")
S = 1024                       # the drawing size; the 100-grid is scaled by K
K = S / 100.0
INK, RED, LEDGE, WHITE = (17, 17, 17, 255), (255, 77, 90, 255), (35, 35, 35, 255), (255, 255, 255, 255)


def P(x, y):
    return x * K, y * K


def circle(d, cx, cy, r, fill):
    d.ellipse([ (cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K ], fill=fill)


def quad(p0, p1, p2, n=64):
    """Points along a quadratic Bezier (the SVG's Q command)."""
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c = (1 - t) ** 2, 2 * (1 - t) * t, t * t
        out.append(P(a * p0[0] + b * p1[0] + c * p2[0], a * p0[1] + b * p1[1] + c * p2[1]))
    return out


def brow(d, p0, p1, p2, width):
    """A round-ended stroke along the curve, stamped as dense discs (Pillow's thick curved lines come out jagged)."""
    r = width * K / 2
    for x, y in quad(p0, p1, p2, n=400):
        d.ellipse([x - r, y - r, x + r, y + r], fill=WHITE)


def draw():
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([P(4, 4), P(96, 96)], radius=22 * K, fill=INK)                 # the tile
    brow(d, (22, 36), (34, 30), (46, 36), 4.5)                                           # the brows, raised
    brow(d, (54, 36), (66, 30), (78, 36), 4.5)
    circle(d, 34, 57, 14, WHITE)                                                         # the eyes
    circle(d, 66, 57, 14, WHITE)
    circle(d, 37, 52, 6.5, INK)                                                          # the pupils (F1)
    circle(d, 69, 52, 6.5, RED)
    circle(d, 35, 50, 1.8, WHITE)                                                        # their glints
    circle(d, 67, 50, 1.8, WHITE)
    ledge = Image.new("RGBA", (S, S), (0, 0, 0, 0))                                      # the ledge: the tile's lower part
    ImageDraw.Draw(ledge).rounded_rectangle([P(4, 4), P(96, 96)], radius=22 * K, fill=LEDGE)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rectangle([0, int(64 * K), S, S], fill=255)
    img.paste(ledge, (0, 0), Image.composite(ledge.getchannel("A"), mask, mask))
    return img


def main():
    big = draw()
    sizes = [16, 20, 24, 32, 40, 48, 64, 96, 128, 256]
    frames = {n: big.resize((n, n), Image.Resampling.LANCZOS) for n in sizes}
    if "--preview" in sys.argv:
        out = sys.argv[sys.argv.index("--preview") + 1]
        sheet = Image.new("RGBA", (40 + sum(n + 24 for n in (256, 64, 32, 24, 16)), 300), (242, 242, 242, 255))
        x = 20
        for n in (256, 64, 32, 24, 16):
            sheet.alpha_composite(frames[n] if n in frames else big.resize((n, n), Image.Resampling.LANCZOS), (x, 22 + (256 - n) // 2))
            x += n + 24
        sheet.save(out)
        print("preview", out)
        return
    frames[256].save(os.path.join(WEB, "peeak.png"))
    frames[96].save(os.path.join(WEB, "peeak_96.png"))
    ico = [frames[n] for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)]
    ico[-1].save(os.path.join(WEB, "peeak.ico"), sizes=[(f.width, f.height) for f in ico], append_images=ico[:-1])
    print("wrote web\\peeak.ico (16-256), web\\peeak.png, web\\peeak_96.png")


if __name__ == "__main__":
    main()
