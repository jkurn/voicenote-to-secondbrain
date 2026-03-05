#!/usr/bin/env python3.11
"""
Voice Note Pipeline — Phase 1: Manual Batch Processing
Processes voice recordings from inbox → transcription → AI analysis → Obsidian notes.

Usage:
    python process_voice_notes.py              # process all files in inbox
    python process_voice_notes.py --file X.m4a # process a single file
"""

import argparse
import logging
import sys
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv
load_dotenv()

from transcriber import transcribe_audio
from processor import process_transcript
from obsidian_writer import write_obsidian_output

# Paths — all relative to this project directory
PROJECT_DIR = Path(__file__).resolve().parent
INBOX_DIR = PROJECT_DIR / "inbox"
PROCESSED_DIR = PROJECT_DIR / "processed"
TRANSCRIPTS_DIR = PROJECT_DIR / "transcripts"
ERROR_LOG = PROJECT_DIR / "errors.log"
VAULT_DIR = Path.home() / "Documents" / "Claude Cowork" / "Second Brain"

SUPPORTED_EXTENSIONS = {".m4a", ".mp3", ".wav", ".ogg", ".webm"}

# Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(ERROR_LOG),
    ],
)
log = logging.getLogger(__name__)


def get_audio_files(inbox: Path) -> list[Path]:
    """Return all supported audio files in inbox, sorted by modification time."""
    files = [
        f for f in inbox.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    ]
    return sorted(files, key=lambda f: f.stat().st_mtime)


def archive_file(file_path: Path) -> Path:
    """Move processed file to processed/YYYY-MM/ directory."""
    now = datetime.now()
    dest_dir = PROCESSED_DIR / now.strftime("%Y-%m")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / file_path.name

    # Handle duplicate filenames
    if dest.exists():
        stem = file_path.stem
        suffix = file_path.suffix
        counter = 1
        while dest.exists():
            dest = dest_dir / f"{stem}_{counter}{suffix}"
            counter += 1

    file_path.rename(dest)
    return dest


def process_single_file(file_path: Path, model_tier: str = "balanced") -> bool:
    """Process a single audio file through the full pipeline. Returns True on success."""
    log.info(f"Processing: {file_path.name}")

    # Step 1: Transcribe (skip if transcript already exists to save API cost)
    transcript_path = TRANSCRIPTS_DIR / f"{file_path.stem}.txt"
    if transcript_path.exists() and transcript_path.stat().st_size > 0:
        log.info(f"Using cached transcript: {transcript_path.name}")
        transcript = transcript_path.read_text(encoding="utf-8")
    else:
        try:
            transcript = transcribe_audio(file_path)
        except Exception as e:
            log.error(f"Transcription failed for {file_path.name}: {e}")
            return False
        transcript_path.write_text(transcript, encoding="utf-8")
        log.info(f"Transcript saved: {transcript_path.name}")

    # Step 2: LLM processing via OpenRouter
    try:
        file_metadata = {
            "filename": file_path.name,
            "date": datetime.fromtimestamp(file_path.stat().st_mtime).strftime("%Y-%m-%d"),
        }
        analysis = process_transcript(transcript, file_metadata, model_tier=model_tier)
    except Exception as e:
        log.error(f"LLM processing failed for {file_path.name}: {e}")
        return False

    # Step 3: Write Obsidian output
    try:
        created_files = write_obsidian_output(analysis, VAULT_DIR)
        for f in created_files:
            log.info(f"Created: {f}")
    except Exception as e:
        log.error(f"Obsidian output failed for {file_path.name}: {e}")
        return False

    # Step 4: Archive the original file
    archived = archive_file(file_path)
    log.info(f"Archived: {archived}")

    return True


def main():
    parser = argparse.ArgumentParser(description="Process voice notes into Obsidian.")
    parser.add_argument("--file", type=str, help="Process a single file by name (in inbox)")
    parser.add_argument("--model", type=str, default="balanced",
                        choices=["fast", "balanced", "quality"],
                        help="LLM tier: fast (Gemini Flash), balanced (Claude Sonnet), quality (Claude Opus)")
    args = parser.parse_args()

    # Ensure directories exist
    for d in [INBOX_DIR, PROCESSED_DIR, TRANSCRIPTS_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    if args.file:
        target = INBOX_DIR / args.file
        if not target.exists():
            log.error(f"File not found: {target}")
            sys.exit(1)
        success = process_single_file(target, model_tier=args.model)
        sys.exit(0 if success else 1)

    # Batch mode: process everything in inbox
    files = get_audio_files(INBOX_DIR)
    if not files:
        log.info("No audio files in inbox. Nothing to process.")
        return

    log.info(f"Found {len(files)} file(s) to process. Model: {args.model}")
    successes = 0
    failures = 0

    for f in files:
        if process_single_file(f, model_tier=args.model):
            successes += 1
        else:
            failures += 1

    log.info(f"Done. {successes} processed, {failures} failed.")
    if failures > 0:
        log.warning(f"Check {ERROR_LOG} for details on failures.")


if __name__ == "__main__":
    main()
