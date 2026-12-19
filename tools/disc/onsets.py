"""Audio-to-chart alignment from the music itself.

lag_ms(audio, csq_bytes) finds the shift L (ms) at which the chart's note times best line up
with the audio's onsets (spectral flux): onsets sit at note_time + L. It's an independent
check on a chart's sync, because it doesn't use the chart's own offset bookkeeping.

Measured 2026-12-19 on the raw MPEG decode (what the arcade's decoder plays):
  stock songs   238 of 241 with a clear peak: median +38 ms, 25th-75th percentile +32..+38 ms
  StepMania     12 of 13 TreadmillGenerator songs: median -14 ms (-26..+9); Butterfly +186 ms
                (its .sm has no #OFFSET)

python onsets.py <full.mp3> <all.csq>
"""
import subprocess
import sys

import numpy as np

import csq

SR = 11025
HOP = 32                      # ~2.9 ms per flux frame
STOCK_LAG_MS = 38.0           # Konami's convention (median over the stock songs)


def _pcm(path):
    raw = subprocess.run(["ffmpeg", "-v", "quiet", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def _flux(x):
    n = 256
    frames = (len(x) - n) // HOP
    if frames <= 0:
        return np.zeros(1)
    win = np.hanning(n).astype(np.float32)
    out = np.empty(frames - 1, np.float32)
    prev = None
    for k0 in range(0, frames, 4096):            # in blocks, to bound memory
        k1 = min(frames, k0 + 4096)
        idx = np.arange(n)[None, :] + HOP * np.arange(k0, k1)[:, None]
        S = np.log1p(100 * np.abs(np.fft.rfft(x[idx] * win, axis=1)))
        if prev is not None:
            S = np.vstack([prev, S])
            out[k0 - 1:k1 - 1] = np.maximum(0, np.diff(S, axis=0)).sum(1)
        else:
            out[0:k1 - 1] = np.maximum(0, np.diff(S, axis=0)).sum(1)
        prev = S[-1:]
    d = out - np.convolve(out, np.ones(64) / 64, "same")
    return np.maximum(d, 0)


def lag_ms(audio, csq_bytes, search_ms=250):
    """(lag in ms, peak strength). Strength under ~3 means no clear answer."""
    c = csq.parse(csq_bytes)
    times = sorted({csq.position_to_seconds(c, p) for ch in c.charts for p, s in ch.notes if s})
    times = np.array(times)
    f = _flux(_pcm(audio))
    fr = SR / HOP
    lags = np.arange(-search_ms / 1000, search_ms / 1000, 1 / fr)
    score = np.empty(len(lags))
    for k, L in enumerate(lags):
        i = np.round((times + L) * fr).astype(int)
        i = i[(i >= 0) & (i < len(f))]
        score[k] = f[i].mean() if len(i) else 0
    k = int(np.argmax(score))
    return float(lags[k] * 1000), float(score[k] / (np.median(score) + 1e-9))


if __name__ == "__main__":
    L, strength = lag_ms(sys.argv[1], open(sys.argv[2], "rb").read())
    print(f"onsets at notes {L:+.1f} ms (strength {strength:.1f}); stock songs: {STOCK_LAG_MS:+.0f} ms")
