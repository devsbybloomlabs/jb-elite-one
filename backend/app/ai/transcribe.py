"""Speech-to-text for visit recordings (SAL-08).

Claude takes text, not audio, so transcription is its own adapter. TRANSCRIBE_PROVIDER=mock (default) returns a
deterministic transcript so tests and demos never need a speech service. The real provider is not chosen yet
(PLACEHOLDER, see docs/CLIENT-BLOCKERS.md); the stub raises until one is wired in.
"""

from app.core.settings_store import get_setting

class TranscriptionError(Exception):
    pass


def mock_transcript(customer_name: str, hint: str | None = None) -> str:
    """Same text every time. A hint (e.g. from the file name or a typed note) is appended so tests can steer it."""
    base = (
        f"Met the equipment engineering team at {customer_name}. They are ramping a new QFN line next month. "
        "They need a quotation for 4 units of KIT-CHG-QFN55 and 2 units of CON-KLV-0457 by Friday. "
        "Please follow up with the purchasing lead on the open quotation next week. "
        "They asked about the delivery date of their last order, logistics should confirm the shipment. "
        "Budget is planned for one new TH-5800 handler next quarter."
    )
    return f"{base} {hint.strip()}" if hint and hint.strip() else base


async def transcribe(audio: bytes, content_type: str, *, customer_name: str, hint: str | None = None) -> dict:
    if not audio:
        raise TranscriptionError("Empty recording")
    provider = get_setting("TRANSCRIBE_PROVIDER", "mock")  # mock | <provider TBD>
    if provider == "mock":
        return {"text": mock_transcript(customer_name, hint), "provider": "mock", "language": "en"}
    raise TranscriptionError(f"Transcription provider '{provider}' is not wired in yet")
