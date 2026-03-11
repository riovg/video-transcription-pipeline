import os
import subprocess
import pandas as pd
from rich.progress import (
    Progress, SpinnerColumn, BarColumn, TextColumn,
    TimeElapsedColumn, TimeRemainingColumn, MofNCompleteColumn,
)
from rich.console import Console

# --- CONFIGURATION ---
# Uses the current directory where the script is located
BASE_DIR = os.getcwd()
VIDEOS_DIR = os.path.join(BASE_DIR, "videos")
OUTPUT_DIR = os.path.join(BASE_DIR, "clips_output")
EXCEL_PATH = os.path.join(BASE_DIR, "movieclips.xlsx")

os.makedirs(OUTPUT_DIR, exist_ok=True)
console = Console()

def format_time(t):
    if isinstance(t, (int, float)):
        return str(t)
    return str(t).strip()

def has_nvenc():
    """Checks for NVIDIA GPU encoder support."""
    try:
        r = subprocess.run(
            ["ffmpeg", "-encoders"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        return "h264_nvenc" in r.stdout
    except FileNotFoundError:
        return False

def build_cmd(input_path, output_path, start, end, use_gpu=False):
    if use_gpu:
        return [
            "ffmpeg", "-y", "-hwaccel", "cuda", "-hwaccel_output_format", "cuda",
            "-ss", str(start), "-to", str(end), "-i", input_path,
            "-c:v", "h264_nvenc", "-preset", "p4", "-cq", "20", "-c:a", "aac",
            output_path,
        ]
    return [
        "ffmpeg", "-y", "-ss", str(start), "-to", str(end), "-i", input_path,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac",
        output_path,
    ]

# --- EXECUTION ---
if not os.path.exists(EXCEL_PATH):
    console.print(f"[red]Error: {EXCEL_PATH} not found.[/red]")
    exit(1)

df = pd.read_excel(EXCEL_PATH)
df.columns = [c.strip().lower() for c in df.columns]

# Validate core columns
if not {"source", "start", "end"}.issubset(df.columns):
    console.print("[red]Error: Excel must contain 'source', 'start', and 'end' columns.[/red]")
    exit(1)

use_gpu = has_nvenc()
console.print(f"Mode: {'[green]GPU (NVENC)[/green]' if use_gpu else '[yellow]CPU (libx264)[/yellow]'}")

errors = []

with Progress(
    SpinnerColumn(),
    TextColumn("[bold blue]{task.description}"),
    BarColumn(),
    MofNCompleteColumn(),
    TextColumn("[cyan]{task.fields[status]}"),
    TimeElapsedColumn(),
    console=console,
) as progress:
    task = progress.add_task("Extracting...", total=len(df), status="Initializing")

    for idx, row in df.iterrows():
        source = str(row["source"]).strip()
        start, end = format_time(row["start"]), format_time(row["end"])
        
        input_path = os.path.join(VIDEOS_DIR, source)
        output_name = f"{os.path.splitext(source)[0]}_clip_{idx:03d}.mp4"
        output_path = os.path.join(OUTPUT_DIR, output_name)

        progress.update(task, status=f"Processing {source}")

        if not os.path.exists(input_path):
            errors.append((source, "Source file missing"))
            progress.advance(task)
            continue

        cmd = build_cmd(input_path, output_path, start, end, use_gpu)
        result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        if result.returncode != 0:
            errors.append((source, "FFmpeg error"))
        else:
            df.at[idx, "clip_name"] = output_name
        
        progress.advance(task)

    progress.update(task, status="Done")

df.to_excel(EXCEL_PATH, index=False)

if errors:
    console.print(f"\n[yellow]Finished with {len(errors)} error(s):[/yellow]")
    for item, err in errors:
        console.print(f"  - [red]{item}[/red]: {err}")
else:
    console.print("\n[green]Success: All clips processed.[/green]")