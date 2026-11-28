r"""Whisper models for the tools: float16 on the NVIDIA GPU when this PC can, else int8 on the CPU as before (2026-11-27).

join_rehear.py, words_final.py, rehear.py, break_fix.py, caption_words.py and (later on 2026-11-27) analyse_audio.py,
prep_job.py, qc_job.py, revision_locate.py and study_ads.py load their models here. The GPU needs cuBLAS
(pip nvidia-cublas-cu12 12.9.1.4 in the Python user packages, which are on PHAT BOI; ctranslate2 needs no cuDNN). With no
NVIDIA GPU, no cuBLAS (a friend's laptop) or a GPU that can't run the model (out of memory), the tools hear on the CPU
exactly as before. CUDA_VISIBLE_DEVICES=-1 forces the CPU. The GPU hears slightly differently from the CPU (float16, not
int8), so the caches keep GPU hearings apart (how()).
CR-055, CPU -> RTX 5060 Laptop GPU: join_rehear first pass 100 -> 25 s, words_final 34 -> 9 s, break_fix 163 -> 29 s,
rehear 21-27 -> 5-13 s, caption_words (empty cache) 13 -> 7-11 s; the same verdicts but for 2 of 38 joins and 2 of 27
breaks (one better, one worse each), GPU runs repeat exactly. Medium takes about 2.4 GB of the GPU's 8 GB, small 1.1 GB.
analyse_audio CR-055 121 -> 21 s; against float32 its GPU word starts sit within 1 frame on 99-100%, the CPU's int8 76-99%.
"""
import glob, os, sys

import numpy as np

_gpu = None


def gpu():
    """True when an NVIDIA GPU and cuBLAS are here (checked once; loads no model)."""
    global _gpu
    if _gpu is None:
        try:
            import ctranslate2
            dll = [p for d in sys.path for p in glob.glob(os.path.join(d, "nvidia", "cublas", "bin", "cublas64_12.dll"))]
            _gpu = bool(dll) and ctranslate2.get_cuda_device_count() > 0
            if _gpu:
                import ctypes
                ctypes.CDLL(dll[0])  # ctranslate2 loads cublas64_12.dll by name; pip's nvidia\cublas\bin isn't on the DLL path
        except Exception:
            _gpu = False
    return _gpu


def how(cpu_threads=4):
    """How load() hears, for cache keys: "float16|cuda", or "int8|4 threads" (the CPU's words depend on its threads)."""
    return "float16|cuda" if gpu() else f"int8|{cpu_threads} threads"


def load(name, cpu_threads=4, num_workers=1):
    """faster-whisper's WhisperModel on the GPU when gpu(), else int8 on the CPU with cpu_threads per hearing."""
    global _gpu
    from faster_whisper import WhisperModel
    if gpu():
        try:
            m = WhisperModel(name, device="cuda", compute_type="float16", num_workers=num_workers)
            list(m.transcribe(np.zeros(16000, np.float32), language="en", beam_size=1, temperature=0)[0])  # fails here, not mid-run
            return m
        except Exception as e:
            print(f"(Whisper on the CPU: the GPU failed: {type(e).__name__}: {str(e)[:200]})", file=sys.stderr, flush=True)
            _gpu = False  # shortcut: cache keys made before this still say float16|cuda (rare: GPU out of memory); harmless
    return WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=cpu_threads, num_workers=num_workers)


if __name__ == "__main__":  # self-check: python -E -X utf8 tools\whisper_model.py (CUDA_VISIBLE_DEVICES=-1 tries the CPU)
    m = load("base")
    assert (m.model.device == "cuda") == gpu(), (m.model.device, gpu())
    print(f"Whisper hears on the {'GPU' if gpu() else 'CPU'}: {how()}")
