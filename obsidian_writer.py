"""
Obsidian output generator — takes Claude's structured analysis and writes markdown files to the vault.

Creates:
1. Atomic notes in ~/vault/Resources/Voice Notes/YYYY-MM/
2. Source recording index note in ~/vault/Resources/Voice Notes/Recordings/
3. Action items appended to ~/vault/Inbox/Actions - YYYY-MM-DD.md
4. MOC update in ~/vault/MOC - Voice Notes.md
"""

from pathlib import Path
from datetime import datetime


def _slugify(text: str) -> str:
    """Convert text to a safe filename."""
    safe = text.replace("/", "-").replace("\\", "-").replace(":", "-")
    safe = "".join(c for c in safe if c.isalnum() or c in " -_").strip()
    return safe[:80]


def _frontmatter(metadata: dict) -> str:
    """Generate YAML frontmatter string."""
    lines = ["---"]
    for key, value in metadata.items():
        if isinstance(value, list):
            formatted = "[" + ", ".join(f'"{v}"' for v in value) + "]"
            lines.append(f"{key}: {formatted}")
        elif isinstance(value, bool):
            lines.append(f"{key}: {'true' if value else 'false'}")
        else:
            lines.append(f'{key}: "{value}"')
    lines.append("---")
    return "\n".join(lines)


def write_atomic_notes(analysis: dict, vault_dir: Path) -> list[Path]:
    """Write individual atomic notes extracted from the recording."""
    created = []
    date = analysis.get("date", datetime.now().strftime("%Y-%m-%d"))
    month_dir = vault_dir / "Resources" / "Voice Notes" / date[:7]
    month_dir.mkdir(parents=True, exist_ok=True)

    recording_title = analysis.get("title", "Untitled Recording")
    recording_link = f"[[Recording - {date} - {recording_title}]]"

    for note in analysis.get("atomic_notes", []):
        title = note.get("title", "Untitled Note")
        filename = _slugify(title) + ".md"
        filepath = month_dir / filename

        tags = note.get("tags", [])
        tags.append("voice-note")
        tags = list(set(tags))

        fm = _frontmatter({
            "title": title,
            "type": "voice-note-extract",
            "source_recording": recording_link,
            "date": date,
            "recording_type": analysis.get("recording_type", "unknown"),
            "language": analysis.get("language", "english"),
            "category": note.get("type", "insight"),
            "tags": tags,
            "status": "unreviewed",
        })

        content = note.get("content", "")
        links = note.get("links_to", [])

        body = f"""{fm}

{content}

---
**Source:** {recording_link}
**MOC:** [[MOC - Voice Notes]]
"""
        if links:
            body += "**Related:** " + " | ".join(links) + "\n"

        filepath.write_text(body, encoding="utf-8")
        created.append(filepath)

    return created


def write_recording_index(analysis: dict, vault_dir: Path) -> Path:
    """Write the source recording index note."""
    date = analysis.get("date", datetime.now().strftime("%Y-%m-%d"))
    title = analysis.get("title", "Untitled Recording")
    filename = f"Recording - {date} - {_slugify(title)}.md"

    recordings_dir = vault_dir / "Resources" / "Voice Notes" / "Recordings"
    recordings_dir.mkdir(parents=True, exist_ok=True)
    filepath = recordings_dir / filename

    fm = _frontmatter({
        "title": f"Recording - {date} - {title}",
        "type": "voice-note-recording",
        "date": date,
        "recording_type": analysis.get("recording_type", "unknown"),
        "language": analysis.get("language", "english"),
        "tags": ["voice-note", "recording-index"],
        "status": "processed",
    })

    summary = analysis.get("summary", "No summary available.")
    excerpt = analysis.get("raw_transcript_excerpt", "")

    # Build atomic notes links
    note_links = []
    for note in analysis.get("atomic_notes", []):
        note_links.append(f"- [[{note.get('title', 'Untitled')}]]")
    notes_section = "\n".join(note_links) if note_links else "- No atomic notes extracted"

    # Build insights section
    insights = []
    for ins in analysis.get("key_insights", []):
        insights.append(f"- **{ins.get('category', 'observation')}:** {ins.get('insight', '')}")
    insights_section = "\n".join(insights) if insights else "- No key insights"

    # Entities
    entities = analysis.get("entities_mentioned", [])
    entities_section = ", ".join(f"[[{e}]]" for e in entities) if entities else "None"

    # Topics
    topics = analysis.get("topics", [])
    topics_section = " | ".join(f"#{t.replace(' ', '-')}" for t in topics) if topics else "None"

    body = f"""{fm}

## Summary
{summary}

## Key Insights
{insights_section}

## Extracted Notes
{notes_section}

## Action Items
See [[Actions - {date}]]

## People Mentioned
{entities_section}

## Topics
{topics_section}

## Transcript Excerpt
> {excerpt}

---
**MOC:** [[MOC - Voice Notes]]
"""
    filepath.write_text(body, encoding="utf-8")
    return filepath


def write_action_items(analysis: dict, vault_dir: Path) -> Path | None:
    """Append action items to the daily actions file."""
    actions = analysis.get("action_items", [])
    if not actions:
        return None

    date = analysis.get("date", datetime.now().strftime("%Y-%m-%d"))
    date_formatted = datetime.strptime(date, "%Y-%m-%d").strftime("%B %d, %Y")
    title = analysis.get("title", "Untitled Recording")
    recording_link = f"[[Recording - {date} - {title}]]"

    inbox_dir = vault_dir / "Inbox"
    inbox_dir.mkdir(parents=True, exist_ok=True)
    filepath = inbox_dir / f"Actions - {date}.md"

    # Group by urgency
    grouped = {"today": [], "this_week": [], "someday": []}
    for item in actions:
        urgency = item.get("urgency", "this_week")
        task_line = f"- [ ] {item['task']} — *from: {recording_link}*"
        if item.get("context"):
            task_line += f"\n  - Context: {item['context']}"
        grouped.setdefault(urgency, []).append(task_line)

    # Build content to append
    new_content = f"\n### From: {title}\n"
    for urgency_label, display in [("today", "Today"), ("this_week", "This Week"), ("someday", "Someday")]:
        items = grouped.get(urgency_label, [])
        if items:
            new_content += f"\n#### {display}\n" + "\n".join(items) + "\n"

    if filepath.exists():
        existing = filepath.read_text(encoding="utf-8")
        filepath.write_text(existing + new_content, encoding="utf-8")
    else:
        header = f"""---
title: "Actions - {date}"
type: "voice-note-actions"
date: "{date}"
tags: ["voice-note", "action-items"]
---

# Voice Note Actions — {date_formatted}
"""
        filepath.write_text(header + new_content, encoding="utf-8")

    return filepath


def update_moc(analysis: dict, vault_dir: Path) -> Path:
    """Update the Voice Notes MOC with the new recording."""
    moc_path = vault_dir / "MOC - Voice Notes.md"
    date = analysis.get("date", datetime.now().strftime("%Y-%m-%d"))
    title = analysis.get("title", "Untitled Recording")
    recording_type = analysis.get("recording_type", "unknown")
    recording_link = f"[[Recording - {date} - {title}]]"

    entry = f"- {recording_link} — *{recording_type}*\n"

    if moc_path.exists():
        existing = moc_path.read_text(encoding="utf-8")
        # Insert new entry after the month header, or create one
        month_header = f"## {date[:7]}"
        if month_header in existing:
            existing = existing.replace(month_header, f"{month_header}\n{entry}", 1)
        else:
            # Add new month section at the top of recordings list
            marker = "## Recordings by Month"
            if marker in existing:
                existing = existing.replace(marker, f"{marker}\n\n{month_header}\n{entry}", 1)
            else:
                existing += f"\n{month_header}\n{entry}"
        moc_path.write_text(existing, encoding="utf-8")
    else:
        content = f"""---
title: "MOC - Voice Notes"
type: "moc"
tags: ["voice-note", "moc"]
---

# Voice Notes — Map of Content

## Recordings by Month

{date[:7]}
{entry}
"""
        moc_path.write_text(content, encoding="utf-8")

    return moc_path


def write_obsidian_output(analysis: dict, vault_dir: Path) -> list[Path]:
    """
    Write all Obsidian output files from a single recording analysis.

    Returns list of all created/updated file paths.
    """
    created = []

    # 1. Atomic notes
    created.extend(write_atomic_notes(analysis, vault_dir))

    # 2. Recording index note
    created.append(write_recording_index(analysis, vault_dir))

    # 3. Action items
    actions_path = write_action_items(analysis, vault_dir)
    if actions_path:
        created.append(actions_path)

    # 4. MOC update
    created.append(update_moc(analysis, vault_dir))

    return created
