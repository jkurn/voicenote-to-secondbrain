"""
Transcription module — sends audio to Deepgram Nova-2 and returns raw transcript text.
Diarization enabled to identify speakers. Smart formatting for clean output.
"""

import os
import httpx
from pathlib import Path
from deepgram import DeepgramClient, PrerecordedOptions, FileSource, DeepgramClientOptions


def transcribe_audio(file_path: Path) -> str:
    """
    Transcribe an audio file using Deepgram Nova-2 with speaker diarization.

    Args:
        file_path: Path to the audio file (.m4a, .mp3, .wav, etc.)

    Returns:
        Formatted transcript text with speaker labels and paragraphs.

    Raises:
        ValueError: If DEEPGRAM_API_KEY is not set.
        Exception: If the Deepgram API call fails.
    """
    api_key = os.environ.get("DEEPGRAM_API_KEY")
    if not api_key:
        raise ValueError("DEEPGRAM_API_KEY environment variable is not set.")

    config = DeepgramClientOptions(
        options={"keepalive": "true"}
    )
    client = DeepgramClient(api_key, config)

    with open(file_path, "rb") as f:
        buffer_data = f.read()

    payload: FileSource = {"buffer": buffer_data}

    options = PrerecordedOptions(
        model="nova-2",
        language="multi",           # auto-detect English / Bahasa Indonesia
        punctuate=True,             # add punctuation
        paragraphs=True,            # group into paragraphs
        utterances=True,            # segment by speaker turns
        smart_format=True,          # numbers, dates, etc. formatted nicely
        diarize=True,               # identify different speakers
    )

    # Scale timeout based on file size: large coaching sessions need more time
    file_size_mb = len(buffer_data) / (1024 * 1024)
    timeout_seconds = max(300, int(120 + file_size_mb * 8))

    response = client.listen.rest.v("1").transcribe_file(
        payload,
        options,
        timeout=httpx.Timeout(timeout_seconds, connect=30.0),
    )

    result = response.results
    if not result or not result.channels:
        raise Exception("Deepgram returned empty results.")

    channel = result.channels[0]
    alt = channel.alternatives[0]

    # Build speaker-labelled transcript from paragraphs if available
    if hasattr(alt, "paragraphs") and alt.paragraphs:
        paragraphs = alt.paragraphs.paragraphs
        parts = []
        for para in paragraphs:
            speaker = f"Speaker {para.speaker}" if hasattr(para, "speaker") and para.speaker is not None else None
            sentences = " ".join(s.text for s in para.sentences)
            if speaker:
                parts.append(f"**{speaker}:** {sentences}")
            else:
                parts.append(sentences)
        return "\n\n".join(parts)

    # Fallback: build from utterances (speaker turns) if available
    if hasattr(result, "utterances") and result.utterances:
        parts = []
        for utt in result.utterances:
            speaker = f"Speaker {utt.speaker}" if hasattr(utt, "speaker") and utt.speaker is not None else "Unknown"
            parts.append(f"**{speaker}:** {utt.transcript}")
        return "\n\n".join(parts)

    # Final fallback: plain transcript
    return alt.transcript
