#!/usr/bin/env python3
"""Convert whisperx JSON transcripts to Excel files.

Produces two sheets:
  - segments: one row per sentence (start, end, speaker, text, duration, avg_logprob)
  - words:    one row per word (start, end, speaker, word, score)
"""

import json
import argparse
import os
import glob
from pathlib import Path
import pandas as pd


def json_to_dataframes(data, clip_name=None):
    """Convert whisperx JSON data into segment and word DataFrames."""
    segments = []
    words = []

    for i, seg in enumerate(data.get("segments", [])):
        segments.append({
            "clip": clip_name,
            "segment": i,
            "start": seg["start"],
            "end": seg["end"],
            "duration": round(seg["end"] - seg["start"], 3),
            "speaker": seg.get("speaker", ""),
            "text": seg.get("text", "").strip(),
            "avg_logprob": seg.get("avg_logprob"),
        })

        for w in seg.get("words", []):
            w_start = w.get("start")
            w_end = w.get("end")
            words.append({
                "clip": clip_name,
                "segment": i,
                "start": w_start,
                "end": w_end,
                "duration": round(w_end - w_start, 3) if w_start is not None and w_end is not None else None,
                "speaker": w.get("speaker", ""),
                "word": w.get("word", ""),
                "score": w.get("score"),
            })

    seg_df = pd.DataFrame(segments)
    word_df = pd.DataFrame(words)
    return seg_df, word_df


def main():
    ap = argparse.ArgumentParser(description="Convert whisperx JSON to Excel")
    ap.add_argument("input", help="JSON file or directory of JSON files")
    ap.add_argument("-o", "--output", default=None,
                    help="Output .xlsx path (default: <input_stem>.xlsx or transcripts.xlsx for dirs)")
    ap.add_argument("--merge", action="store_true",
                    help="Merge all JSON files into a single Excel (default when input is a directory)")
    args = ap.parse_args()

    # Collect input files
    if os.path.isdir(args.input):
        files = sorted(glob.glob(os.path.join(args.input, "**/*.json"), recursive=True))
        args.merge = True
    else:
        files = [args.input]

    if not files:
        raise SystemExit(f"No JSON files found in {args.input}")

    if args.merge:
        all_segs = []
        all_words = []

        for path in files:
            clip_name = Path(path).stem
            with open(path) as f:
                data = json.load(f)
            seg_df, word_df = json_to_dataframes(data, clip_name)
            all_segs.append(seg_df)
            all_words.append(word_df)

        seg_df = pd.concat(all_segs, ignore_index=True)
        word_df = pd.concat(all_words, ignore_index=True)

        out_path = args.output or "transcripts.xlsx"
        with pd.ExcelWriter(out_path) as writer:
            seg_df.to_excel(writer, sheet_name="segments", index=False)
            word_df.to_excel(writer, sheet_name="words", index=False)

        print(f"{len(files)} file(s) -> {out_path}")
        print(f"  segments: {len(seg_df)} rows")
        print(f"  words:    {len(word_df)} rows")

    else:
        for path in files:
            clip_name = Path(path).stem
            with open(path) as f:
                data = json.load(f)
            seg_df, word_df = json_to_dataframes(data, clip_name)

            out_path = args.output or str(Path(path).with_suffix(".xlsx"))
            with pd.ExcelWriter(out_path) as writer:
                seg_df.to_excel(writer, sheet_name="segments", index=False)
                word_df.to_excel(writer, sheet_name="words", index=False)

            print(f"{Path(path).name} -> {out_path}  ({len(seg_df)} segments, {len(word_df)} words)")

    print("Done.")


if __name__ == "__main__":
    main()
