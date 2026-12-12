"""listen.py - turn a clip's sound into text Claude can read (2026-12-11).

  python -X utf8 tools\\listen.py <video or audio> [--out DIR] [--win 5] [--no-stems]

Writes into --out (default D:\\LAPTOP STORAGE\\listen\\<file name>, or %LOCALAPPDATA%\\peeak\\listen on a PC without it):
  report.md     overview, music timeline (level, mood, style, sound events) and every spoken line
                with its emotion, pitch, contour, loudness and pace
  report.json   the same numbers
  music.png     mel spectrogram of the music stem (white tick every 10 s)
  stems\\vocals.wav, stems\\music.wav  (Demucs split)

Tools: Demucs (split), librosa (tempo, key, level), CLAP (music mood/style, zero-shot),
AST (AudioSet sound events), faster-whisper medium.en (words), emotion2vec+ (voice emotion),
Parselmouth/Praat (pitch). Models cache on PHAT BOI (.cache\\huggingface junction).
Run without -I (user packages).
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path
import numpy as np
import soundfile as sf

AUTHOR_STORE = Path(r"D:\LAPTOP STORAGE")    # the author's big drive; a friend's PC doesn't have it (2026-12-12)
DEF_ROOT = (AUTHOR_STORE / "listen") if AUTHOR_STORE.is_dir() else \
    Path(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")) / "peeak" / "listen"

MOODS = ["happy", "sad", "tense", "suspenseful", "romantic", "calm", "energetic", "epic",
         "playful", "melancholic", "scary", "hopeful", "angry", "mysterious", "triumphant", "dreamy"]
STYLES = ["orchestral score", "solo piano", "acoustic guitar", "electronic", "hip hop beat", "pop",
          "rock", "jazz", "ambient drone", "strings", "choir", "synth pads", "percussion only",
          "lo-fi", "R&B", "country"]


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def extract(src, wav):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "2", "-ar", "44100",
                    str(wav)], check=True)


def split_stems(wav, stems_dir, device):
    import torch
    from demucs.pretrained import get_model
    from demucs.apply import apply_model
    stems_dir.mkdir(parents=True, exist_ok=True)
    v, m = stems_dir / "vocals.wav", stems_dir / "music.wav"
    if v.exists() and m.exists():
        return v, m
    model = get_model("htdemucs")
    model.eval()
    x, sr = sf.read(str(wav), dtype="float32", always_2d=True)
    t = torch.from_numpy(x.T.copy())
    ref = t.mean(0)
    t = (t - ref.mean()) / (ref.std() + 1e-8)
    with torch.no_grad():
        out = apply_model(model, t[None], device=device, split=True, overlap=0.25, progress=False)[0]
    out = out * (ref.std() + 1e-8) + ref.mean()
    names = model.sources
    voc = out[names.index("vocals")]
    rest = sum(out[i] for i, n in enumerate(names) if n != "vocals")
    sf.write(str(v), voc.cpu().numpy().T, sr)
    sf.write(str(m), rest.cpu().numpy().T, sr)
    return v, m


def mono(path, sr):
    import librosa
    y, _ = librosa.load(str(path), sr=sr, mono=True)
    return y


def db(x):
    return float(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-9))


KS_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KS_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])
NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def key_of(y, sr):
    import librosa
    if np.sqrt(np.mean(y ** 2)) < 1e-4:
        return None, 0.0
    c = librosa.feature.chroma_cqt(y=y, sr=sr).mean(1)
    best = (None, -2.0)
    for i in range(12):
        for prof, kind in ((KS_MAJ, "major"), (KS_MIN, "minor")):
            r = np.corrcoef(c, np.roll(prof, i))[0, 1]
            if r > best[1]:
                best = (f"{NOTES[i]} {kind}", float(r))
    return best


def _feat(o):
    # newer transformers return an output object instead of the embedding tensor
    if hasattr(o, "norm"):
        return o
    return o.pooler_output if getattr(o, "pooler_output", None) is not None else o[0]


def music_analysis(music, sr, win, device):
    import librosa, torch
    from transformers import ClapModel, ClapProcessor
    dur = len(music) / sr
    tempo, beats = librosa.beat.beat_track(y=music, sr=sr)
    tempo = float(np.atleast_1d(tempo)[0])
    key, kconf = key_of(music, sr)
    proc = ClapProcessor.from_pretrained("laion/larger_clap_music_and_speech")
    model = ClapModel.from_pretrained("laion/larger_clap_music_and_speech").to(device).eval()
    y48 = librosa.resample(music, orig_sr=sr, target_sr=48000)
    with torch.no_grad():
        def temb(labels, fmt):
            ti = proc(text=[fmt.format(l) for l in labels], return_tensors="pt", padding=True).to(device)
            e = _feat(model.get_text_features(**ti))
            return e / e.norm(dim=-1, keepdim=True)
        tm, ts = temb(MOODS, "{} music"), temb(STYLES, "{}")
        rows, n = [], int(np.ceil(dur / win))
        for i in range(n):
            a, b = i * win, min(dur, (i + 1) * win)
            seg = music[int(a * sr):int(b * sr)]
            lvl = db(seg)
            row = {"t0": round(a, 2), "t1": round(b, 2), "music_db": round(lvl, 1)}
            if lvl > -45:
                ai = proc(audio=[y48[int(a * 48000):int(b * 48000)]], sampling_rate=48000,
                          return_tensors="pt").to(device)
                ae = _feat(model.get_audio_features(**ai))
                ae = ae / ae.norm(dim=-1, keepdim=True)
                for name, te, labels in (("mood", tm, MOODS), ("style", ts, STYLES)):
                    p = (100 * ae @ te.T).softmax(-1)[0].cpu().numpy()
                    top = p.argsort()[::-1][:2]
                    row[name] = [(labels[j], round(float(p[j]), 2)) for j in top]
                # onset density = how busy the music is
                on = librosa.onset.onset_detect(y=seg, sr=sr, units="time")
                row["onsets_per_s"] = round(len(on) / max(b - a, 0.1), 1)
            else:
                row["mood"] = row["style"] = None
            rows.append(row)
    del model
    torch.cuda.empty_cache() if device == "cuda" else None
    return {"tempo_bpm": round(tempo, 1), "beats": len(beats), "key": key, "key_conf": round(kconf, 2),
            "windows": rows}


def sound_events(mix16, win, device):
    from transformers import pipeline
    clf = pipeline("audio-classification", model="MIT/ast-finetuned-audioset-10-10-0.4593",
                   device=0 if device == "cuda" else -1)
    out, n = [], int(np.ceil(len(mix16) / 16000 / win))
    for i in range(n):
        seg = mix16[int(i * win * 16000):int((i + 1) * win * 16000)]
        r = clf({"raw": seg, "sampling_rate": 16000}, top_k=5)
        out.append([(d["label"], round(d["score"], 2)) for d in r if d["score"] >= 0.08
                    and d["label"] not in ("Music", "Speech")][:3])
    return out


def load_emotion():
    try:
        from funasr import AutoModel
        m = AutoModel(model="emotion2vec/emotion2vec_plus_large", hub="hf", disable_update=True)

        def f(y16):
            r = m.generate(y16, granularity="utterance", extract_embedding=False)[0]
            lab = [l.split("/")[-1] for l in r["labels"]]
            sc = list(r["scores"])
            k = int(np.argmax(sc))
            two = sorted(zip(lab, sc), key=lambda z: -z[1])[:2]
            return [(l, round(float(s), 2)) for l, s in two]
        return f
    except Exception as e:
        log("emotion2vec unavailable:", e)
        return None


def pitch_stats(y16, a, b):
    import parselmouth
    seg = y16[int(a * 16000):int(b * 16000)].astype(np.float64)
    if len(seg) < 1600:
        return {}
    snd = parselmouth.Sound(seg, sampling_frequency=16000)
    f0 = snd.to_pitch(time_step=0.01, pitch_floor=70, pitch_ceiling=500).selected_array["frequency"]
    f0 = f0[f0 > 0]
    if len(f0) < 5:
        return {"loud_db": round(db(seg), 1)}
    st = 12 * np.log2(f0 / np.median(f0))
    third = max(1, len(f0) // 3)
    slope = 12 * np.log2(np.median(f0[-third:]) / np.median(f0[:third]))
    contour = "rising" if slope > 1.5 else "falling" if slope < -1.5 else "flat"
    rng = float(np.percentile(st, 95) - np.percentile(st, 5))
    return {"pitch_hz": int(np.median(f0)), "range_st": round(rng, 1),
            "contour": contour, "slope_st": round(float(slope), 1),
            "expressive": "animated" if rng > 8 else "monotone" if rng < 3 else "normal",
            "loud_db": round(db(seg), 1)}


def voice_analysis(vocals_path, y16):
    from faster_whisper import WhisperModel
    wm = WhisperModel("medium.en", device="cpu", compute_type="int8")
    segs, _ = wm.transcribe(y16.astype(np.float32), word_timestamps=True, vad_filter=True)
    emo = load_emotion()
    lines = []
    for s in segs:
        words = len(s.words or []) or len(s.text.split())
        row = {"t0": round(s.start, 2), "t1": round(s.end, 2), "text": s.text.strip(),
               "words_per_s": round(words / max(s.end - s.start, 0.1), 1)}
        row.update(pitch_stats(y16, s.start, s.end))
        if emo:
            try:
                row["emotion"] = emo(y16[int(s.start * 16000):int(s.end * 16000)])
            except Exception as e:
                row["emotion"] = [("?", 0.0)]
        lines.append(row)
    return lines


def spectrogram_png(music, sr, path):
    import librosa, cv2
    S = librosa.power_to_db(librosa.feature.melspectrogram(y=music, sr=sr, n_mels=128, hop_length=512),
                            ref=np.max)
    img = ((S - S.min()) / (S.max() - S.min() + 1e-9) * 255).astype(np.uint8)[::-1]
    px_per_s = sr / 512
    w = int(min(2400, max(600, img.shape[1])))
    img = cv2.resize(img, (w, 256), interpolation=cv2.INTER_AREA)
    img = cv2.applyColorMap(img, cv2.COLORMAP_MAGMA)
    dur = len(music) / sr
    for t in range(10, int(dur) + 1, 10):
        x = int(t / dur * w)
        cv2.line(img, (x, 0), (x, 12), (255, 255, 255), 1)
        cv2.putText(img, f"{t}s", (x + 2, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (255, 255, 255), 1)
    cv2.imencode(".png", img)[1].tofile(str(path))


def fmt_t(t):
    return f"{int(t // 60)}:{t % 60:05.2f}"


def write_report(out, src, dur, mus, events, lines):
    L = [f"# Listen report: {Path(src).name}", "",
         f"Length {fmt_t(dur)} · tempo {mus['tempo_bpm']} bpm · key {mus['key']} (fit {mus['key_conf']})", ""]
    moods = {}
    for w in mus["windows"]:
        if w.get("mood"):
            moods[w["mood"][0][0]] = moods.get(w["mood"][0][0], 0) + 1
    with_music = sum(1 for w in mus["windows"] if w.get("mood"))
    L += [f"Music under {with_music}/{len(mus['windows'])} windows · main moods: " +
          ", ".join(f"{k} ×{v}" for k, v in sorted(moods.items(), key=lambda z: -z[1])[:4]), "",
          "## Music and sound timeline", "",
          "| time | music dB | mood | style | busy (onsets/s) | sound events |",
          "|---|---|---|---|---|---|"]
    prev = None
    for w, ev in zip(mus["windows"], events):
        arrow = "" if prev is None else (" ↑" if w["music_db"] - prev > 4 else " ↓" if prev - w["music_db"] > 4 else "")
        prev = w["music_db"]
        md = "; ".join(f"{a} {b}" for a, b in w["mood"]) if w.get("mood") else "(no music)"
        st = "; ".join(f"{a} {b}" for a, b in w["style"]) if w.get("style") else ""
        L.append(f"| {fmt_t(w['t0'])}–{fmt_t(w['t1'])} | {w['music_db']}{arrow} | {md} | {st} | "
                 f"{w.get('onsets_per_s', '')} | {', '.join(f'{a} {b}' for a, b in ev)} |")
    L += ["", "## Voice lines", "",
          "| time | line | emotion | pitch | range | contour | delivery | loud dB | words/s |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in lines:
        emo = "; ".join(f"{a} {b}" for a, b in r.get("emotion", [])) or ""
        L.append(f"| {fmt_t(r['t0'])} | {r['text']} | {emo} | {r.get('pitch_hz', '')} Hz | "
                 f"{r.get('range_st', '')} st | {r.get('contour', '')} | {r.get('expressive', '')} | "
                 f"{r.get('loud_db', '')} | {r['words_per_s']} |")
    (out / "report.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--out")
    ap.add_argument("--win", type=float, default=5.0)
    ap.add_argument("--cpu", action="store_true")
    a = ap.parse_args()
    import torch
    device = "cuda" if torch.cuda.is_available() and not a.cpu else "cpu"
    src = Path(a.src)
    out = Path(a.out) if a.out else DEF_ROOT / src.stem[-60:]
    if AUTHOR_STORE.is_dir() and str(out).upper().startswith("C:") and "LAPTOP STORAGE" not in str(out).upper():
        sys.exit("listen.py: write output on PHAT BOI (D:), not C:")   # only where that drive exists
    out.mkdir(parents=True, exist_ok=True)
    wav = out / "mix.wav"
    log("device", device, "->", out)
    extract(src, wav)
    log("split stems (Demucs)")
    vocals, music_p = split_stems(wav, out / "stems", device)
    sr = 22050
    music = mono(music_p, sr)
    mix16 = mono(wav, 16000)
    voc16 = mono(vocals, 16000)
    dur = len(mix16) / 16000
    log("music (librosa + CLAP)")
    mus = music_analysis(music, sr, a.win, device)
    log("sound events (AST)")
    events = sound_events(mix16, a.win, device)
    log("voice (whisper + emotion2vec + pitch)")
    lines = voice_analysis(vocals, voc16)
    spectrogram_png(music, sr, out / "music.png")
    json.dump({"src": str(src), "duration": dur, "music": mus, "events": events, "lines": lines},
              open(out / "report.json", "w", encoding="utf-8"), indent=1)
    write_report(out, src, dur, mus, events, lines)
    wav.unlink(missing_ok=True)
    log("done:", out / "report.md")


if __name__ == "__main__":
    main()
