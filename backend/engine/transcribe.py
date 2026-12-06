#!/usr/bin/env python3
"""Transcribe con faster-whisper alimentando el audio como array numpy
(ffmpeg decodifica a 16 kHz mono float32). Sin vad_filter.
Uso: transcribe.py --audio fuente.mp4 --model base --out transcript.json
     --energy-out energy.json
"""
import argparse
import json
import subprocess

import numpy as np
from faster_whisper import WhisperModel


def decode_audio(path, sr=16000):
    cmd = ["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr),
           "-f", "f32le", "-"]
    out = subprocess.run(cmd, capture_output=True)
    if out.returncode != 0:
        raise RuntimeError(f"ffmpeg no pudo decodificar el audio: "
                           f"{out.stderr.decode()[-500:]}")
    return np.frombuffer(out.stdout, dtype=np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio", required=True)
    ap.add_argument("--model", default="base")
    ap.add_argument("--out", required=True)
    ap.add_argument("--energy-out", required=True)
    args = ap.parse_args()

    audio = decode_audio(args.audio)
    sr = 16000
    # energía RMS por segundo
    energy = []
    for i in range(0, len(audio), sr):
        chunk = audio[i:i + sr]
        energy.append(float(np.sqrt(np.mean(chunk ** 2))) if len(chunk)
                      else 0.0)
    with open(args.energy_out, "w") as f:
        json.dump(energy, f)

    model = WhisperModel(args.model, device="cpu", compute_type="int8")
    segments, info = model.transcribe(audio, language="es",
                                      word_timestamps=True,
                                      vad_filter=False)
    out_segs = []
    for seg in segments:
        out_segs.append({
            "start": seg.start, "end": seg.end, "text": seg.text,
            "words": [{"word": w.word, "start": w.start, "end": w.end}
                      for w in (seg.words or [])],
        })
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"language": info.language, "duration": info.duration,
                   "segments": out_segs}, f, ensure_ascii=False)


if __name__ == "__main__":
    main()
