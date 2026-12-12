"""Milestone 1 verification script: local CPU text-to-speech with Kokoro ONNX."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf
from kokoro_onnx import Kokoro

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MODELS_DIR = PROJECT_ROOT / "models" / "kokoro"
MODEL_PATH = MODELS_DIR / "kokoro-v1.0.onnx"
VOICES_PATH = MODELS_DIR / "voices-v1.0.bin"
OUTPUT_DIR = PROJECT_ROOT / "generated_audio"

DEFAULT_TEXT = (
    "Hello! AI Voice Studio is running locally on your computer with zero paid APIs."
)
DEFAULT_VOICE = "af_heart"
DEFAULT_SPEED = 1.0
DEFAULT_LANG = "en-us"
DEFAULT_OUTPUT = OUTPUT_DIR / "milestone1_test.wav"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Generate a local WAV test file with Kokoro-82M (ONNX)."
    )
    parser.add_argument("--text", default=DEFAULT_TEXT, help="Text to convert to speech.")
    parser.add_argument("--voice", default=DEFAULT_VOICE, help="Voice ID (e.g. af_heart).")
    parser.add_argument(
        "--speed",
        type=float,
        default=DEFAULT_SPEED,
        help="Speech speed between 0.5 and 2.0.",
    )
    parser.add_argument("--lang", default=DEFAULT_LANG, help="Language code (e.g. en-us).")
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help="Output WAV file path.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    if not args.text.strip():
        print("ERROR: Text must not be empty.", file=sys.stderr)
        return 1

    if not (0.5 <= args.speed <= 2.0):
        print("ERROR: Speed must be between 0.5 and 2.0.", file=sys.stderr)
        return 1

    if not MODEL_PATH.is_file():
        print(f"ERROR: Missing model file: {MODEL_PATH}", file=sys.stderr)
        return 1

    if not VOICES_PATH.is_file():
        print(f"ERROR: Missing voices file: {VOICES_PATH}", file=sys.stderr)
        return 1

    print("Loading Kokoro ONNX model on CPU...")
    load_start = time.perf_counter()
    kokoro = Kokoro(str(MODEL_PATH), str(VOICES_PATH))
    load_elapsed = time.perf_counter() - load_start

    voices = kokoro.get_voices()
    print(f"Model loaded in {load_elapsed:.2f}s ({len(voices)} voices available).")

    if args.voice not in voices:
        print(
            f"ERROR: Voice '{args.voice}' not found. Sample voices: {', '.join(voices[:10])}",
            file=sys.stderr,
        )
        return 1

    print(f"Generating speech with voice='{args.voice}', speed={args.speed}, lang='{args.lang}'...")
    gen_start = time.perf_counter()
    samples, sample_rate = kokoro.create(
        args.text,
        voice=args.voice,
        speed=args.speed,
        lang=args.lang,
    )
    gen_elapsed = time.perf_counter() - gen_start

    if len(samples) == 0:
        print("ERROR: Generated audio is empty.", file=sys.stderr)
        return 1

    if not np.all(np.isfinite(samples)):
        print("ERROR: Generated audio contains NaN or infinite values.", file=sys.stderr)
        return 1

    peak = float(np.max(np.abs(samples)))
    if peak == 0.0:
        print("ERROR: Generated audio is completely silent.", file=sys.stderr)
        return 1

    output_path: Path = args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(output_path), samples, sample_rate)

    info = sf.info(str(output_path))
    file_size_kb = output_path.stat().st_size / 1024.0
    rtf = gen_elapsed / info.duration if info.duration > 0 else 0.0

    print("\n=== Milestone 1 Verification PASSED ===")
    print(f"Output WAV : {output_path}")
    print(f"Duration   : {info.duration:.2f}s")
    print(f"Sample rate: {info.samplerate} Hz ({info.channels} ch, {info.subtype})")
    print(f"File size  : {file_size_kb:.1f} KB")
    print(f"Peak level : {peak:.4f}")
    print(f"Gen time   : {gen_elapsed:.2f}s (RTF: {rtf:.2f}x)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
