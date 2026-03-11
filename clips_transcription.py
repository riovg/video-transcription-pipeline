import os, re, subprocess, argparse, time
from dotenv import load_dotenv
import pandas as pd
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import Manager
from rich.progress import (
    Progress, SpinnerColumn, BarColumn, TextColumn,
    TimeElapsedColumn, TimeRemainingColumn, MofNCompleteColumn,
)
from rich.console import Console

# --- CONFIGURATION ---
BASE_DIR = os.getcwd()
CLIPS_DIR = os.path.join(BASE_DIR, "clips_output") # Matches the extraction script output
AUDIO_DIR = os.path.join(BASE_DIR, "audio_16k")
TR_DIR    = os.path.join(BASE_DIR, "transcripts")
EXCEL_PATH = os.path.join(BASE_DIR, "movieclips.xlsx")

# Load environment variables
load_dotenv()
HF_TOKEN = os.getenv("HF_TOKEN")

os.makedirs(AUDIO_DIR, exist_ok=True)
os.makedirs(TR_DIR, exist_ok=True)

def run(cmd):
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    return r.returncode, r.stdout, r.stderr

def safe_filename(s: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)

def extract_audio16k(mp4_path, wav_path, force=False):
    if (not force) and os.path.exists(wav_path) and os.path.getsize(wav_path) > 0:
        return
    # Extract mono 16kHz audio with loudness normalization for better AI accuracy
    cmd = ["ffmpeg","-y","-i", mp4_path, "-vn", "-ac", "1", "-ar", "16000", "-af", "loudnorm", wav_path]
    rc, _, err = run(cmd)
    if rc != 0:
        raise RuntimeError(f"FFmpeg extraction failed: {err}")

def whisperx_transcribe(mp4_basename, wav_path, out_dir, model, language=None, diarize=True, force=False):
    out_json = os.path.join(out_dir, f"{mp4_basename}.json")
    if (not force) and os.path.exists(out_json) and os.path.getsize(out_json) > 0:
        return out_json

    cmd = [
        "whisperx", wav_path,
        "--model", model, 
        "--output_dir", out_dir, 
        "--output_format", "json",
        "--compute_type", "float16",
        "--device", "cuda"           
    ]
    
    if language:
        cmd += ["--language", language]
    
    if diarize:
        if HF_TOKEN:
            cmd += ["--diarize", "--hf_token", HF_TOKEN]
        else:
            # Fallback if no token is found
            cmd += ["--diarize"]

    rc, _, err = run(cmd)
    if rc != 0:
        raise RuntimeError(f"WhisperX failed: {err}")

    # WhisperX output cleanup
    wav_base = os.path.splitext(os.path.basename(wav_path))[0]
    produced = os.path.join(out_dir, f"{wav_base}.json")

    if os.path.exists(produced) and not os.path.exists(out_json):
        os.rename(produced, out_json)

    if not os.path.exists(out_json):
        raise RuntimeError(f"Output JSON missing for {mp4_basename}")

    return out_json

def process_one(mp4_path, model, language=None, diarize=True, force=False, status_queue=None):
    mp4_name = os.path.basename(mp4_path)
    mp4_base = os.path.splitext(mp4_name)[0]
    pid = os.getpid()

    if status_queue:
        status_queue.put(("STEP", pid, mp4_name, "Audio Extraction"))

    wav_path = os.path.join(AUDIO_DIR, f"{mp4_base}_16k.wav")
    extract_audio16k(mp4_path, wav_path, force=force)

    # Subfolder organization
    movie = mp4_base.split("_clip_")[0]
    out_dir = os.path.join(TR_DIR, safe_filename(movie))
    os.makedirs(out_dir, exist_ok=True)

    if status_queue:
        status_queue.put(("STEP", pid, mp4_name, "Transcription"))

    out_json = whisperx_transcribe(mp4_base, wav_path, out_dir, model, language=language, diarize=diarize, force=force)

    return mp4_name, wav_path, out_json

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--model", type=str, default="small")
    ap.add_argument("--language", type=str, default=None)
    ap.add_argument("--no-diarize", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--update-excel", action="store_true")
    ap.add_argument("--clip", type=str, default=None)
    args = ap.parse_args()

    console = Console()
    
    if HF_TOKEN:
        console.print("[green]✓ HF_TOKEN loaded successfully.[/green]")
    else:
        console.print("[yellow]! HF_TOKEN not found. Diarization might fail.[/yellow]")

    diarize = not args.no_diarize

    # Select clips
    if args.clip:
        clip_path = args.clip if os.path.isabs(args.clip) else os.path.join(CLIPS_DIR, args.clip)
        if not os.path.exists(clip_path):
            raise SystemExit(f"Clip not found: {clip_path}")
        clips = [clip_path]
        args.workers = 1
    else:
        if not os.path.exists(CLIPS_DIR):
            raise SystemExit(f"Clips directory missing: {CLIPS_DIR}")
        clips = sorted([os.path.join(CLIPS_DIR, f) for f in os.listdir(CLIPS_DIR) if f.lower().endswith(".mp4")])

    if not clips:
        raise SystemExit(f"No .mp4 files found in {CLIPS_DIR}")

    manager = Manager()
    status_queue = manager.Queue()
    results = {}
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
        overall_task = progress.add_task("Total Progress", total=len(clips), status="Starting...")
        worker_tasks = {}

        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            futs = {ex.submit(process_one, p, args.model, args.language, diarize, args.force, status_queue): p for p in clips}
            done_count = 0
            pending = set(futs.keys())

            while pending:
                while not status_queue.empty():
                    msg = status_queue.get()
                    msg_type, pid, clip_name, step = msg
                    if pid not in worker_tasks:
                        worker_tasks[pid] = progress.add_task(f"  Worker {pid}", total=None, status="")
                    progress.update(worker_tasks[pid], description=f"  [dim]{clip_name}[/dim]", status=step)

                newly_done = {f for f in pending if f.done()}
                for fut in newly_done:
                    pending.discard(fut)
                    clip_path = futs[fut]
                    try:
                        mp4_name, wav_path, out_json = fut.result()
                        results[mp4_name] = (wav_path, out_json)
                    except Exception as exc:
                        errors.append((os.path.basename(clip_path), str(exc)))

                    done_count += 1
                    progress.update(overall_task, completed=done_count, status="Processing...")

                if pending:
                    time.sleep(0.1)

        for tid in worker_tasks.values():
            progress.remove_task(tid)

    # Error Reporting
    if errors:
        console.print(f"\n[yellow]Finished with {len(errors)} error(s):[/yellow]")
        for name, err in errors:
            console.print(f"  [red]{name}[/red]: {err}")
    else:
        console.print("\n[green]Transcription completed successfully.[/green]")

    # Excel Update
    if args.update_excel and os.path.exists(EXCEL_PATH):
        df = pd.read_excel(EXCEL_PATH)
        df.columns = [c.strip().lower() for c in df.columns]
        
        for col in ["audio_path", "transcript_json"]:
            if col not in df.columns:
                df[col] = ""

        updated = 0
        for i, row in df.iterrows():
            cn = str(row.get("clip_name", "")).strip()
            if cn in results:
                wav_path, out_json = results[cn]
                df.at[i, "audio_path"] = wav_path
                df.at[i, "transcript_json"] = out_json
                updated += 1

        df.to_excel(EXCEL_PATH, index=False)
        console.print(f"[green]Excel updated:[/green] {updated} rows matched.")

if __name__ == "__main__":
    main()