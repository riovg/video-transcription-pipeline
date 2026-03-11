#!/usr/bin/env python3
"""Convert whisperx JSON transcripts to SRT subtitles with speaker labels."""

import json
import argparse
import os
import glob
from pathlib import Path


def seconds_to_srt_time(s):
    """Convert seconds (float) to SRT timestamp: HH:MM:SS,mmm"""
    h = int(s // 3600)
    m = int((s % 3600) // 60)
    sec = int(s % 60)
    ms = int(round((s - int(s)) * 1000))
    return f"{h:02d}:{m:02d}:{sec:02d},{ms:03d}"


def json_to_srt(data, word_level=False):
    """Convert whisperx JSON data to SRT string with speaker labels.

    If word_level=True, each word gets its own subtitle entry with
    precise timestamps instead of one entry per segment.
    """
    lines = []

    if word_level:
        counter = 1
        for seg in data["segments"]:
            speaker = seg.get("speaker", "UNKNOWN")
            for w in seg.get("words", []):
                if w.get("start") is None or w.get("end") is None:
                    continue
                start = seconds_to_srt_time(w["start"])
                end = seconds_to_srt_time(w["end"])
                word_speaker = w.get("speaker", speaker)
                lines.append(f"{counter}")
                lines.append(f"{start} --> {end}")
                lines.append(f"[{word_speaker}] {w['word']}")
                lines.append("")
                counter += 1
    else:
        for i, seg in enumerate(data["segments"], start=1):
            start = seconds_to_srt_time(seg["start"])
            end = seconds_to_srt_time(seg["end"])
            speaker = seg.get("speaker", "UNKNOWN")
            text = seg.get("text", "").strip()

            lines.append(f"{i}")
            lines.append(f"{start} --> {end}")
            lines.append(f"[{speaker}] {text}")
            lines.append("")

    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser(description="Convert whisperx JSON to SRT with speaker labels")
    ap.add_argument("input", help="JSON file or directory of JSON files")
    ap.add_argument("-o", "--output-dir", default=None,
                    help="Output directory (default: same as input)")
    ap.add_argument("-w", "--words", action="store_true",
                    help="Word-level subtitles (one entry per word with precise timestamps)")
    args = ap.parse_args()

    # Collect input files
    if os.path.isdir(args.input):
        files = sorted(glob.glob(os.path.join(args.input, "*.json")))
    else:
        files = [args.input]

    if not files:
        raise SystemExit(f"No JSON files found in {args.input}")

    for path in files:
        with open(path) as f:
            data = json.load(f)

        srt_content = json_to_srt(data, word_level=args.words)

        out_dir = args.output_dir or os.path.dirname(path) or "."
        os.makedirs(out_dir, exist_ok=True)
        out_path = os.path.join(out_dir, Path(path).stem + ".srt")

        with open(out_path, "w") as f:
            f.write(srt_content)

        print(f"{Path(path).name} -> {out_path}")

    print(f"\nDone: {len(files)} file(s) converted.")


if __name__ == "__main__":
    main()
