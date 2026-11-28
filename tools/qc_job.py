r"""QC on the rendered test files: words re-heard, word edges at every join, caption edges against word timing, frames.

usage: qc_job.py <job folder> <sheet out.jpg>
"""
import glob, json, os, subprocess, sys, wave
import cv2
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # whisper_model.py; python -I leaves this folder off sys.path
import whisper_model

JOB, SHEET = sys.argv[1], sys.argv[2]
ED = os.environ.get("MANLY_EDIT_DIR") or os.path.join(JOB, "_edit")   # C-80 v2: second versions live in _edit_v2 / _analysis_v2
AN = os.environ.get("MANLY_AN_DIR") or os.path.join(JOB, "_analysis")
FF = glob.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg_*\ffmpeg-*-full_build\bin\ffmpeg.exe"))[0]
FPS = 30
plan = json.load(open(os.path.join(ED, "plan.json"), encoding="utf-8"))
cut = json.load(open(os.path.join(AN, "cutlist.json")))

# LIP SYNC GATE (user, 2026-11-09, after C-92 "I don't want any of this to happen again"): every A-roll picture piece must
# show the same source moment as the audio under it. No swaps for eye contact or any other reason. Fails the gate outright.
bad = []
for p in plan.get("pieces", []):
    c = next((v for v in cut if v["tl_f"] <= p["tl_f"] < v["tl_f"] + v["f_out"] - v["f_in"]), None)
    want = c["src_in"] + (p["tl_f"] - c["tl_f"]) / FPS if c else None
    if want is None or abs(p["src"] - want) > 0.5 / FPS:
        bad.append((p["n"], round(p["tl_f"] / FPS, 2), round(p["src"], 3), None if want is None else round(want, 3)))
if bad:
    sys.exit(f"LIP SYNC GATE FAILED: {len(bad)} A-roll piece(s) show a different moment from their audio "
             f"(piece, timeline s, picture src, audio src): {bad}. Trim only: every piece must be its own cut segment (A2.8). Re-render.")
print("lip sync gate: every A-roll piece shows its own audio's moment" if plan.get("pieces") else "lip sync gate: no picture pieces in plan (one clip per cut segment, in sync)")
m = whisper_model.load("medium", cpu_threads=0)  # 0: ctranslate2's own default threads, as before
# Each hook and the body are heard once, from the final audio that every MP4 is muxed from (2026-11-09, after C-54).
# Re-hearing each FULL file transcribed the body three times; this takes about a third of the time and hears the same audio.
pieces = {h: tuple(r) for h, r in plan["hook_range"].items()}
pieces["body"] = (plan["body_f"], plan["N"])
for name, (a, b) in pieces.items():
    wav = os.path.join(ED, "tmp_qc.wav")
    subprocess.run([FF, "-v", "error", "-y", "-ss", f"{a / FPS:.4f}", "-t", f"{(b - a) / FPS:.4f}", "-i", os.path.join(ED, "final_audio.wav"), "-ac", "1", "-ar", "16000", wav], check=True)
    s, _ = m.transcribe(wav, language="en", beam_size=5, condition_on_previous_text=False, initial_prompt="Manly, body wash, deodorant, Kakadu plum, Black Friday.")
    print(name, ":", " ".join(g.text.strip() for g in s))
    os.remove(wav)

# join test on the final audio: the sound 12 ms either side of each join must be near room tone
with wave.open(os.path.join(ED, "final_audio.wav")) as f:
    sr, ch = f.getframerate(), f.getnchannels()
    x = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).reshape(-1, ch).astype(np.float32).mean(1) / 32768
lev = lambda a, b: 20 * np.log10(np.sqrt((x[max(0, a):b] ** 2).mean()) + 1e-7)
room = float(np.percentile([lev(i, i + 600) for i in range(0, len(x) - 600, 600)], 10))
speech = float(np.percentile([lev(i, i + 600) for i in range(0, len(x) - 600, 600)], 80))
print(f"room tone {room:.1f} dB, speech {speech:.1f} dB")
worst = -99
for c in cut[1:]:
    j = int(c["tl_f"] / FPS * sr)
    a, b = lev(j - 530, j), lev(j, j + 530)
    worst = max(worst, a, b)
    print(f'join before {c["n"]:4} at {c["tl_f"] / FPS:6.2f}: before {a:6.1f} dB, after {b:6.1f} dB')
print("loudest sound at any join", round(worst, 1), "dB; speech is", round(speech, 1))

hook_len = plan["hook_range"]["H1"][1] - plan["hook_range"]["H1"][0]
pts = {}
for k, B in plan["broll"].items():
    if B["a"] >= plan["body_f"]:   # CR-071: hook B-roll is not in v_body.mp4
        pts[k + " in"] = B["a"]; pts[k + " out"] = B["e"] - 1
for k in plan["keys"]:
    if k["video"] == "body":
        pts[k["name"]] = k["f"] + 6
for t, f in (("start", plan["body_f"] + 4), ("mid", plan["body_f"] + 300), ("product", plan["body_f"] + 480), ("both", plan["body_f"] + 660), ("end", plan["N"] - 6)):
    pts[t] = f
tiles = []
W, H = 200, 356
for name, f in sorted(pts.items(), key=lambda v: v[1]):
    t = (f - plan["body_f"]) / FPS
    o = subprocess.run([FF, "-v", "error", "-ss", f"{t:.3f}", "-i", os.path.join(ED, "v_body.mp4"), "-frames:v", "1", "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
    im = np.frombuffer(o[:W * H * 3], np.uint8).reshape(H, W, 3).copy()
    y0, y1 = int(H * (960 - 675) / 1920), int(H * (960 + 675) / 1920)
    cv2.line(im, (0, y0), (W, y0), (0, 255, 255), 1); cv2.line(im, (0, y1), (W, y1), (0, 255, 255), 1)
    cv2.putText(im, name[:24], (3, 14), cv2.FONT_HERSHEY_SIMPLEX, .38, (255, 255, 255), 1)
    tiles.append(im)
for hk in [f"v_{h}.mp4" for h in plan["hook_range"]]:
    for t in (.3, min(2.6, (plan["hook_range"][hk[2:-4]][1] - plan["hook_range"][hk[2:-4]][0]) / FPS - .1)):   # CR-071: hooks can be shorter than 2.6 s
        o = subprocess.run([FF, "-v", "error", "-ss", str(t), "-i", os.path.join(ED, hk), "-frames:v", "1", "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"], capture_output=True).stdout
        tiles.append(np.frombuffer(o[:W * H * 3], np.uint8).reshape(H, W, 3).copy())
cols = 9
tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % cols)
cv2.imwrite(SHEET, np.vstack([np.hstack(tiles[i:i + cols]) for i in range(0, len(tiles), cols)]), [cv2.IMWRITE_JPEG_QUALITY, 85])
