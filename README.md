# Voice Note → Second Brain

Pipeline that turns Samsung S23 voice recordings into organized Obsidian notes — transcribed, categorized, and cross-linked automatically.

## What it does

1. **Transcribes** audio via Deepgram Nova-2 (English + Bahasa Indonesia, speaker diarization)
2. **Analyzes** transcripts with an LLM to extract insights, action items, and atomic notes
3. **Writes** Obsidian-compatible markdown with frontmatter, tags, and `[[wikilinks]]`

### Output per recording

| File | Location |
|------|----------|
| Atomic notes (5-8 per session) | `vault/Resources/Voice Notes/YYYY-MM/` |
| Recording index | `vault/Resources/Voice Notes/Recordings/` |
| Action items (grouped by urgency) | `vault/Inbox/Actions - YYYY-MM-DD.md` |
| Map of Content | `vault/MOC - Voice Notes.md` |

## Setup

```bash
# Install dependencies (requires Python 3.11)
pip3.11 install -r requirements.txt

# Add API keys
cp .env.example .env
# Edit .env with your Deepgram and OpenRouter keys
```

## Usage

### Process voice notes

```bash
# Drop audio files into ./inbox/, then:
python3.11 process_voice_notes.py

# Process a single file
python3.11 process_voice_notes.py --file "recording.m4a"

# Choose model tier
python3.11 process_voice_notes.py --model fast      # Gemini Flash (cheapest)
python3.11 process_voice_notes.py --model balanced   # Claude Sonnet (default)
python3.11 process_voice_notes.py --model quality    # Claude Opus (best)
```

### Upload from phone

```bash
python3.11 upload_server.py
# Opens a web server — visit the URL on your phone's browser to upload recordings
```

## Architecture

```
process_voice_notes.py    # Entry point — batch or single file
├── transcriber.py        # Deepgram Nova-2 (diarization, smart formatting)
├── processor.py          # LLM via OpenRouter (structured JSON extraction)
└── obsidian_writer.py    # Markdown generation (atomic notes, actions, MOC)

upload_server.py          # Local HTTP server for phone → Mac file transfer
```

## Pipeline flow

```
[Phone] → upload_server.py → ./inbox/
                                 ↓
                          Deepgram Nova-2 (transcribe + diarize)
                                 ↓
                          ./transcripts/ (cached)
                                 ↓
                          LLM analysis (OpenRouter)
                                 ↓
                          Obsidian vault (atomic notes, actions, MOC)
                                 ↓
                          ./processed/YYYY-MM/ (archived)
```

## Supported formats

`.m4a` `.mp3` `.wav` `.ogg` `.webm`

## Cost

- Deepgram: ~$0.0043/min (~$0.26/hour)
- LLM: varies by model tier, typically <$0.05 per recording

## License

Personal project — not intended for redistribution.
