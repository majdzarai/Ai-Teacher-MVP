"""
Data models and enums for AI Teacher.

Defines all data structures used across the application.
"""

from models.enums import (
    BotState,
    VADEvent,
    AudioEventType,
    TransitionResult,
    AudioChunk,
    TranscriptResult,
    TTSChunk,
    InterruptionReason,
    InterruptionEvent,
    VALID_TRANSITIONS,
    is_valid_transition
)

__all__ = [
    "BotState",
    "VADEvent",
    "AudioEventType",
    "TransitionResult",
    "AudioChunk",
    "TranscriptResult",
    "TTSChunk",
    "InterruptionReason",
    "InterruptionEvent",
    "VALID_TRANSITIONS",
    "is_valid_transition"
]
