"""
LLM processing module — takes raw transcript and returns structured analysis as JSON.
Uses OpenRouter API (OpenAI-compatible) for model flexibility.
"""

import json
import os
from openai import OpenAI

# Model options (OpenRouter IDs) — pick based on cost/quality tradeoff
MODELS = {
    "fast": "google/gemini-3.1-flash-lite-preview",   # cheapest, good for short notes
    "balanced": "anthropic/claude-sonnet-4-6",         # best balance
    "quality": "anthropic/claude-opus-4.6",            # highest quality for complex sessions
}

DEFAULT_MODEL = "balanced"

SYSTEM_PROMPT = """You are a personal knowledge management assistant processing voice note transcripts.

Your job is to extract structured information from raw transcripts of voice recordings.
The recordings may be in English, Bahasa Indonesia, or a mix of both.

Rules:
- Be conservative with action items — only extract genuine commitments or explicit to-dos, not vague wishes
- Create one atomic note per distinct idea — don't smash multiple ideas into one note
- All tags and note titles must be in English, even if the content is in Bahasa Indonesia
- Infer urgency from language cues ("I need to do this today" = today, "at some point" = someday, default = this_week)
- For the summary, write 2-3 sentences capturing the essence of the recording
- For atomic notes, write the content in the language of the original recording but keep titles in English
- If the recording is a conversation, note the dynamics (who said what themes) without requiring speaker labels
- Be generous with cross-linking suggestions — link to topics that would logically connect
- For long recordings, limit to the 5-8 most important atomic notes — don't try to capture everything
- Keep atomic note content concise (2-4 sentences each) — these are distilled insights, not full summaries

Return ONLY valid JSON matching the schema below. No markdown, no explanation, just JSON."""

OUTPUT_SCHEMA = """{
  "title": "Short descriptive title (5-8 words)",
  "date": "YYYY-MM-DD",
  "recording_type": "solo_reflection | family_conversation | coaching_session | work_discussion | unknown",
  "language": "english | bahasa | mixed",
  "summary": "2-3 sentence summary of what this recording is about",
  "key_insights": [
    {
      "insight": "The actual insight in one sentence",
      "category": "idea | decision | observation | framework | question",
      "tags": ["tag1", "tag2"]
    }
  ],
  "action_items": [
    {
      "task": "Specific actionable task",
      "context": "Why this matters / where it came from",
      "urgency": "today | this_week | someday"
    }
  ],
  "entities_mentioned": ["name1", "name2"],
  "topics": ["topic1", "topic2", "topic3"],
  "atomic_notes": [
    {
      "title": "Note title in English",
      "content": "The actual note content in markdown (can be in original language)",
      "type": "insight | idea | reflection | decision | framework",
      "tags": ["tag1", "tag2"],
      "links_to": ["[[Other Note]]", "[[Topic MOC]]"]
    }
  ],
  "raw_transcript_excerpt": "First 200 chars of transcript for reference"
}"""


def process_transcript(transcript: str, file_metadata: dict, model_tier: str = DEFAULT_MODEL) -> dict:
    """
    Send transcript to an LLM via OpenRouter for structured analysis.

    Args:
        transcript: Raw transcript text from Deepgram.
        file_metadata: Dict with 'filename' and 'date' keys.
        model_tier: "fast", "balanced", or "quality".

    Returns:
        Parsed JSON dict matching the output schema.
    """
    api_key = os.environ.get("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY environment variable is not set.")

    model_id = MODELS.get(model_tier, MODELS[DEFAULT_MODEL])

    client = OpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=api_key,
    )

    user_message = f"""Process this voice note transcript.

File: {file_metadata['filename']}
Date: {file_metadata['date']}

Expected output schema:
{OUTPUT_SCHEMA}

--- TRANSCRIPT START ---
{transcript}
--- TRANSCRIPT END ---"""

    response = client.chat.completions.create(
        model=model_id,
        max_tokens=8192,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_message},
        ],
        extra_headers={
            "HTTP-Referer": "https://github.com/jonathankurniawan/voicenote-pipeline",
            "X-Title": "Voice Note Pipeline",
        },
    )

    raw_text = response.choices[0].message.content.strip()

    # Handle potential markdown code block wrapping
    if raw_text.startswith("```"):
        raw_text = raw_text.split("\n", 1)[1]
        if raw_text.endswith("```"):
            raw_text = raw_text[:-3]
        raw_text = raw_text.strip()

    try:
        analysis = json.loads(raw_text)
    except json.JSONDecodeError as e:
        raise Exception(f"LLM returned invalid JSON: {e}\nModel: {model_id}\nRaw response:\n{raw_text[:500]}")

    # Ensure date is set from metadata if not provided
    if not analysis.get("date"):
        analysis["date"] = file_metadata["date"]

    return analysis
