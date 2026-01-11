"""
Enums and Constants for AI Teacher Phase 1.

Defines all enumerations used across the audio pipeline:
- BotState: State machine states (IDLE, LISTENING, SPEAKING, INTERRUPTED)
- VADEvent: Voice activity detection events
- AudioEventType: Events in the audio pipeline
- TransitionResult: State transition outcomes

State Machine Diagram:
    ┌───────────────────────────────────────────────────────┐
    │                                                       │
    │    ┌─────────┐         ┌────────────┐                │
    │    │  IDLE   │────────>│ LISTENING  │<──────┐        │
    │    └─────────┘         └──────┬─────┘       │        │
    │                               │             │        │
    │                               v             │        │
    │                        ┌────────────┐       │        │
    │                        │  SPEAKING  │───────┤        │
    │                        └──────┬─────┘       │        │
    │                               │             │        │
    │                               v             │        │
    │                       ┌─────────────┐       │        │
    │                       │ INTERRUPTED │───────┘        │
    │                       └─────────────┘                │
    │                                                       │
    └───────────────────────────────────────────────────────┘

Transitions:
    IDLE -> LISTENING:       First student speech detected
    LISTENING -> SPEAKING:   AI response ready, TTS starts
    SPEAKING -> LISTENING:   AI finishes speaking naturally
    SPEAKING -> INTERRUPTED: Student speaks during AI output
    INTERRUPTED -> LISTENING: Immediate transition (no delay)
"""

from enum import Enum, auto
from typing import Set, Dict, Optional
from dataclasses import dataclass


class BotState(str, Enum):
    """
    State machine states for the AI Teacher bot.

    The bot is always in exactly one of these states.
    State transitions are controlled by audio events.
    """

    IDLE = "idle"
    """
    Initial state when bot joins room.
    Bot is connected but not actively teaching.
    Waiting for first student speech to start session.
    """

    LISTENING = "listening"
    """
    Actively receiving and transcribing student speech.
    VAD has detected speech; STT is running.
    Waiting for speech to end to process and respond.
    """

    SPEAKING = "speaking"
    """
    Bot is outputting audio via TTS.
    Audio is being streamed to LiveKit room.
    Can be interrupted at any time by student speech.
    """

    INTERRUPTED = "interrupted"
    """
    Bot was speaking but student started talking.
    TTS has been stopped, audio buffer cleared.
    Transitioning immediately to LISTENING state.
    This is a transient state (< 100ms).
    """


# Valid state transitions: from_state -> set of valid to_states
VALID_TRANSITIONS: Dict[BotState, Set[BotState]] = {
    BotState.IDLE: {BotState.LISTENING},
    BotState.LISTENING: {BotState.SPEAKING, BotState.IDLE},
    BotState.SPEAKING: {BotState.LISTENING, BotState.INTERRUPTED},
    BotState.INTERRUPTED: {BotState.LISTENING},
}


def is_valid_transition(from_state: BotState, to_state: BotState) -> bool:
    """
    Check if a state transition is valid.

    Args:
        from_state: Current state
        to_state: Target state

    Returns:
        True if transition is allowed, False otherwise
    """
    valid_targets = VALID_TRANSITIONS.get(from_state, set())
    return to_state in valid_targets


class VADEvent(str, Enum):
    """
    Voice Activity Detection (VAD) events.

    These events are emitted by the VAD handler when
    it detects changes in speech activity.
    """

    SPEECH_STARTED = "speech_started"
    """
    Student began speaking.
    Triggers:
    - Start STT streaming
    - Check for interruption (if bot was SPEAKING)
    """

    SPEECH_ONGOING = "speech_ongoing"
    """
    Student is still speaking.
    Continuous signal during active speech.
    Used for STT streaming and interruption detection.
    """

    SPEECH_ENDED = "speech_ended"
    """
    Student stopped speaking.
    Triggers:
    - Finalize STT transcript
    - Generate AI response
    """

    SILENCE_DETECTED = "silence_detected"
    """
    Extended silence detected (beyond min_silence_duration).
    May indicate end of student's turn.
    """


class AudioEventType(str, Enum):
    """
    Events in the audio processing pipeline.

    These events flow through the system to coordinate
    between different components.
    """

    # Audio input events
    AUDIO_RECEIVED = "audio_received"
    """Raw audio chunk received from LiveKit."""

    AUDIO_PROCESSED = "audio_processed"
    """Audio chunk processed and ready for VAD/STT."""

    # Transcription events
    TRANSCRIPT_PARTIAL = "transcript_partial"
    """Partial transcript received (real-time update)."""

    TRANSCRIPT_FINAL = "transcript_final"
    """Final transcript received (student finished speaking)."""

    # Response events
    RESPONSE_GENERATED = "response_generated"
    """AI response text generated."""

    RESPONSE_CANCELLED = "response_cancelled"
    """AI response generation cancelled (e.g., due to interruption)."""

    # TTS events
    TTS_STARTED = "tts_started"
    """TTS audio generation started."""

    TTS_CHUNK_READY = "tts_chunk_ready"
    """TTS audio chunk ready for playback."""

    TTS_COMPLETED = "tts_completed"
    """TTS finished generating all audio."""

    TTS_CANCELLED = "tts_cancelled"
    """TTS cancelled due to interruption."""

    # Playback events
    AUDIO_PLAYING = "audio_playing"
    """Audio is currently being played to student."""

    AUDIO_STOPPED = "audio_stopped"
    """Audio playback stopped (naturally or interrupted)."""

    # Error events
    ERROR_OCCURRED = "error_occurred"
    """An error occurred in the pipeline."""


class TransitionResult(str, Enum):
    """
    Result of a state transition attempt.

    Used by the state machine to report what happened
    when a transition was requested.
    """

    SUCCESS = "success"
    """Transition completed successfully."""

    INVALID = "invalid"
    """Transition not allowed from current state."""

    ALREADY_IN_STATE = "already_in_state"
    """Already in the target state (no-op)."""


@dataclass
class AudioChunk:
    """
    Represents a chunk of audio data with metadata.

    Used throughout the pipeline to pass audio between components.
    """

    data: bytes
    """Raw audio data in bytes."""

    sample_rate: int
    """Sample rate in Hz (e.g., 16000)."""

    channels: int
    """Number of channels (1 for mono)."""

    sample_width: int
    """Sample width in bytes (2 for 16-bit)."""

    timestamp_ms: float
    """Timestamp when chunk was created/received."""

    duration_ms: float
    """Duration of this chunk in milliseconds."""

    participant_id: Optional[str] = None
    """ID of the participant who produced this audio."""

    @property
    def samples(self) -> int:
        """Calculate number of samples in this chunk."""
        return len(self.data) // (self.channels * self.sample_width)


@dataclass
class TranscriptResult:
    """
    Result from speech-to-text transcription.

    Contains both the transcript text and metadata
    about the transcription process.
    """

    text: str
    """The transcribed text."""

    is_final: bool
    """True if this is the final transcript, False for partial."""

    confidence: float
    """Confidence score (0.0 to 1.0)."""

    start_time_ms: float
    """Start time of this speech segment."""

    end_time_ms: float
    """End time of this speech segment."""

    language: Optional[str] = None
    """Detected language code (e.g., 'en')."""

    @property
    def duration_ms(self) -> float:
        """Calculate duration of this transcript segment."""
        return self.end_time_ms - self.start_time_ms


@dataclass
class TTSChunk:
    """
    A chunk of TTS-generated audio.

    TTS audio is streamed in chunks for low latency.
    Each chunk can be played immediately upon receipt.
    """

    audio_data: bytes
    """Audio data in the configured format."""

    chunk_index: int
    """Index of this chunk in the sequence (0-based)."""

    is_last: bool
    """True if this is the final chunk."""

    text_segment: str
    """The text that was synthesized for this chunk."""

    duration_ms: float
    """Duration of this audio chunk in milliseconds."""


class InterruptionReason(str, Enum):
    """
    Reason why the bot was interrupted.

    Used for logging and analytics to understand
    how students interact with the AI teacher.
    """

    STUDENT_SPOKE = "student_spoke"
    """Student started speaking while AI was talking."""

    MANUAL_STOP = "manual_stop"
    """Stop was triggered manually (e.g., by API call)."""

    ERROR = "error"
    """An error caused the interruption."""

    TIMEOUT = "timeout"
    """Speaking exceeded maximum duration."""


@dataclass
class InterruptionEvent:
    """
    Details about an interruption event.

    Captures all relevant information when the AI
    is interrupted by a student.
    """

    reason: InterruptionReason
    """Why the interruption occurred."""

    timestamp_ms: float
    """When the interruption was detected."""

    ai_spoken_duration_ms: float
    """How long the AI had been speaking before interruption."""

    ai_remaining_text: str
    """Text that was not spoken due to interruption."""

    student_audio_detected: bool
    """Whether student audio triggered the interruption."""

    response_latency_ms: float
    """Time taken to fully stop AI speech after detection."""
