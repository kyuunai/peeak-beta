"""Study the top AI ads: duration, format, cut rhythm, speech timing, transcript, and a contact sheet per ad.
Usage: python analyze_ads.py <video dir> <out dir>"""
import os, sys, json, re, subprocess
import numpy as np, cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # whisper_model.py; python -I leaves this folder off sys.path
import whisper_model

VD, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
vids = sorted(f for f in os.listdir(VD) if f.endswith(".mp4"))

def probe(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,r_frame_rate:format=duration",
                        "-of", "json", p], capture_output=True, text=True)
    j = json.loads(r.stdout); v = [s for s in j["streams"] if s["codec_type"] == "video"][0]
    a, b = v["r_frame_rate"].split("/")
    return float(j["format"]["duration"]), v["width"], v["height"], float(a) / float(b), any(s["codec_type"] == "audio" for s in j["streams"])

def cuts(p):
    # hard cuts, two rules (2026-11-27 re-measure of the 15 AI winners): (1) the hue-sat histogram jumps (Bhattacharyya
    # > 0.45); (2) PySceneDetect's adaptive rule: mean |dHSV| on a 90x160 frame >= 3x its 2-frame neighbours' average and
    # >= 15, 8+ frames apart. (1) alone missed cuts between same-colour shots, so story and song ads read 30-55% low.
    cap = cv2.VideoCapture(p); fps = cap.get(cv2.CAP_PROP_FPS) or 30
    prev_h = prev_s = None; bh, cv = [], []
    while True:
        ok, f = cap.read()
        if not ok: break
        s = cv2.resize(f, (64, 114)); h = cv2.calcHist([cv2.cvtColor(s, cv2.COLOR_BGR2HSV)], [0, 1], None, [16, 16], [0, 180, 0, 256])
        h = cv2.normalize(h, h).flatten()
        hsv = cv2.cvtColor(cv2.resize(f, (90, 160), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2HSV).astype(np.int16)
        bh.append(cv2.compareHist(prev_h, h, cv2.HISTCMP_BHATTACHARYYA) if prev_h is not None else 0.0)
        cv.append(float(np.abs(hsv - prev_s).mean()) if prev_s is not None else 0.0)
        prev_h, prev_s = h, hsv
    cap.release()
    hist, adapt, last = [], [], -10 ** 9
    for i in range(1, len(cv)):
        if bh[i] > 0.45 and (not hist or i / fps - hist[-1] > 0.25): hist.append(round(i / fps, 2))
        nb = [cv[j] for j in range(max(1, i - 2), min(len(cv), i + 3)) if j != i]
        avg = float(np.mean(nb))
        if (cv[i] / avg if avg > 1e-6 else 255.0) >= 3.0 and cv[i] >= 15.0 and i - last >= 8:
            adapt.append(round(i / fps, 2)); last = i
    out = []
    for t in sorted(set(hist) | set(adapt)):
        if not out or t - out[-1] > 0.25: out.append(t)
    return out

def sheet(p, dur, path, n=24):
    cap = cv2.VideoCapture(p); tiles = []
    for k in range(n):
        t = dur * (k + 0.5) / n; cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, f = cap.read()
        if not ok: f = np.zeros((480, 270, 3), np.uint8)
        f = cv2.resize(f, (216, int(216 * f.shape[0] / f.shape[1])))
        cv2.putText(f, f"{t:.1f}s", (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 4); cv2.putText(f, f"{t:.1f}s", (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1)
        tiles.append(f)
    cap.release()
    hmax = max(t.shape[0] for t in tiles); tiles = [cv2.copyMakeBorder(t, 0, hmax - t.shape[0], 0, 0, cv2.BORDER_CONSTANT) for t in tiles]
    rows = [np.hstack(tiles[r * 8:(r + 1) * 8]) for r in range(n // 8)]
    cv2.imwrite(path, np.vstack(rows), [cv2.IMWRITE_JPEG_QUALITY, 80])

model = whisper_model.load("small", cpu_threads=0)  # 0: ctranslate2's own default threads, as before
report = {}
for f in vids:
    p = os.path.join(VD, f); key = f[:-4]
    dur, w, h, fps, has_a = probe(p)
    c = cuts(p)
    words, text = [], ""
    if has_a:
        segs, _ = model.transcribe(p, language="en", word_timestamps=True, vad_filter=False)
        for s in segs:
            text += s.text
            words += [(round(x.start, 2), round(x.end, 2), x.word.strip()) for x in s.words]
    first = words[0][0] if words else None
    speech = sum(e - s for s, e, _ in words)
    shots = np.diff([0] + c + [dur])
    # editing measures (added 2026-11-18 for the UGC study): gaps between words, head and tail air, loudness
    gaps = [round(words[i + 1][0] - words[i][1], 2) for i in range(len(words) - 1)]
    lufs = None
    if has_a:
        r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", p, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True)
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
        lufs = float(m[-1]) if m else None
    edit = dict(head_air=first, tail_air=round(dur - words[-1][1], 2) if words else None,
                gaps_015=sum(1 for g in gaps if g >= 0.15), gaps_030=sum(1 for g in gaps if g >= 0.30), gaps_060=sum(1 for g in gaps if g >= 0.60),
                longest_gap=max(gaps) if gaps else None, speech_share=round(speech / dur, 2) if dur else None, lufs=lufs,
                cuts_per_min=round(len(c) / dur * 60, 1) if dur else None, words=words)
    sheet(p, dur, os.path.join(OUT, key + "_sheet.jpg"))
    report[key] = dict(duration=round(dur, 1), size=f"{w}x{h}", fps=round(fps, 2), cuts=len(c), avg_shot=round(float(np.mean(shots)), 2),
                       first_cut=c[0] if c else None, cuts_first_5s=sum(1 for x in c if x < 5), first_word=first,
                       words=len(words), wps=round(len(words) / dur, 2) if dur else 0,
                       first_3s=" ".join(x[2] for x in words if x[0] < 3.0), transcript=text.strip(), cut_times=c, edit=edit)
    print(key, report[key]["duration"], "s,", len(c), "cuts,", len(words), "words", flush=True)
json.dump(report, open(os.path.join(OUT, "report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("done")
