"""Did the game play a song's preview and full track? Finds each clip in a MAME recording.

    python tools/mixes/newer_audiocheck.py <play.wav> <song built folder or export folder>

Decodes preview.mp3 / full.mp3 and the recording to 8 kHz mono, then cross-correlates a few
seconds of each clip against the recording (FFT). Prints where each clip was found and how
strongly (normalized correlation; ~0.5+ is a clear match, noise sits near 0.05).
"""
import os
import subprocess
import sys

import numpy as np

SR = 8000


def pcm(path, start=0.0, length=None):
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start:.3f}"]
    if length:
        cmd += ["-t", f"{length:.3f}"]
    cmd += ["-i", path, "-ac", "1", "-ar", str(SR), "-f", "s16le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.int16).astype(np.float32)


def find(rec, clip):
    n = len(rec) + len(clip)
    size = 1 << (n - 1).bit_length()
    R = np.fft.rfft(rec, size)
    C = np.fft.rfft(clip[::-1], size)
    corr = np.fft.irfft(R * C, size)[len(clip) - 1:len(rec)]
    # normalize by the local energy of the recording
    c2 = np.concatenate(([0.0], np.cumsum(rec.astype(np.float64) ** 2)))
    e = np.sqrt(np.maximum(c2[len(clip):] - c2[:-len(clip)], 0)) * np.sqrt((clip.astype(np.float64) ** 2).sum()) + 1e-9
    e[e < 0.05 * np.median(e[e > 1]) if (e > 1).any() else e < 1] = np.inf   # ignore silence
    k = min(len(corr), len(e))
    score = corr[:k] / e[:k]
    i = int(np.argmax(score))
    return i / SR, float(score[i])


def main():
    wav, folder = sys.argv[1], sys.argv[2]
    rec = pcm(wav)
    print(f"recording {len(rec) / SR:.1f} s")
    for name, start, length in (("preview.mp3", 1.0, 4.0), ("full.mp3", 20.0, 6.0), ("full.mp3", 60.0, 6.0)):
        p = os.path.join(folder, name)
        if not os.path.isfile(p):
            continue
        t, s = find(rec, pcm(p, start, length))
        print(f"{name} @ {start:5.1f}s of the clip: found at {t - start:8.2f} s (clip start), score {s:.2f}")


if __name__ == "__main__":
    main()
