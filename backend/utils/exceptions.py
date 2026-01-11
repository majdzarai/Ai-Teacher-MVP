"""
Custom Exceptions for AI Teacher Phase 1.

Defines a hierarchy of exceptions for clear error handling across:
- LiveKit connection and room management
- Audio processing pipeline
- Speech-to-Text (STT) operations
- Text-to-Speech (TTS) operations
- Voice Activity Detection (VAD)
- Bot state management

Each exception includes:
- Descriptive message
- Error code for programmatic handling
- Context data for debugging

Usage:
    try:
        await room_manager.connect(room_id)
    except RoomConnectionError as e:
        logger.error(f"Connection failed: {e.message}", code=e.code)
"""

from typing import Any, Optional


class AITeacherError(Exception):
    """
    Base exception for all AI Teacher errors.

    All custom exceptions inherit from this, allowing catch-all handling:
        try:
            ...
        except AITeacherError as e:
            # Handle any AI Teacher error
    """

    def __init__(
        self,
        message: str,
        code: str = "UNKNOWN_ERROR",
        context: Optional[dict[str, Any]] = None
    ):
        """
        Initialize the exception.

        Args:
            message: Human-readable error description
            code: Machine-readable error code
            context: Additional context for debugging
        """
        super().__init__(message)
        self.message = message
        self.code = code
        self.context = context or {}

    def __str__(self) -> str:
        """Return formatted error string."""
        base = f"[{self.code}] {self.message}"
        if self.context:
            context_str = ", ".join(f"{k}={v}" for k, v in self.context.items())
            return f"{base} ({context_str})"
        return base

    def to_dict(self) -> dict[str, Any]:
        """Convert exception to dictionary for logging/API responses."""
        return {
            "error": self.code,
            "message": self.message,
            "context": self.context
        }


# =============================================================================
# LiveKit & Room Errors
# =============================================================================

class LiveKitError(AITeacherError):
    """Base exception for LiveKit-related errors."""

    def __init__(
        self,
        message: str,
        code: str = "LIVEKIT_ERROR",
        context: Optional[dict[str, Any]] = None
    ):
        super().__init__(message, code, context)


class RoomConnectionError(LiveKitError):
    """
    Failed to connect to a LiveKit room.

    Causes:
    - Network issues
    - Invalid room ID
    - Authentication failure
    - Room doesn't exist
    """

    def __init__(
        self,
        message: str = "Failed to connect to room",
        room_id: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if room_id:
            ctx["room_id"] = room_id
        super().__init__(message, "ROOM_CONNECTION_ERROR", ctx)


class RoomDisconnectedError(LiveKitError):
    """
    Unexpectedly disconnected from a LiveKit room.

    Causes:
    - Network interruption
    - Server restart
    - Room closed by admin
    - Inactivity timeout
    """

    def __init__(
        self,
        message: str = "Disconnected from room",
        room_id: Optional[str] = None,
        reason: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if room_id:
            ctx["room_id"] = room_id
        if reason:
            ctx["reason"] = reason
        super().__init__(message, "ROOM_DISCONNECTED", ctx)


class TrackSubscriptionError(LiveKitError):
    """
    Failed to subscribe to an audio/video track.

    Causes:
    - Track no longer available
    - Permission denied
    - Codec not supported
    """

    def __init__(
        self,
        message: str = "Failed to subscribe to track",
        track_id: Optional[str] = None,
        participant_id: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if track_id:
            ctx["track_id"] = track_id
        if participant_id:
            ctx["participant_id"] = participant_id
        super().__init__(message, "TRACK_SUBSCRIPTION_ERROR", ctx)


class TrackPublishError(LiveKitError):
    """
    Failed to publish an audio/video track.

    Causes:
    - Permission denied
    - Codec not supported
    - Room at capacity
    """

    def __init__(
        self,
        message: str = "Failed to publish track",
        track_type: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if track_type:
            ctx["track_type"] = track_type
        super().__init__(message, "TRACK_PUBLISH_ERROR", ctx)


# =============================================================================
# Audio Processing Errors
# =============================================================================

class AudioError(AITeacherError):
    """Base exception for audio processing errors."""

    def __init__(
        self,
        message: str,
        code: str = "AUDIO_ERROR",
        context: Optional[dict[str, Any]] = None
    ):
        super().__init__(message, code, context)


class AudioFormatError(AudioError):
    """
    Invalid or unsupported audio format.

    Causes:
    - Wrong sample rate
    - Wrong channel count
    - Unsupported codec
    """

    def __init__(
        self,
        message: str = "Invalid audio format",
        expected_format: Optional[dict] = None,
        actual_format: Optional[dict] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if expected_format:
            ctx["expected"] = expected_format
        if actual_format:
            ctx["actual"] = actual_format
        super().__init__(message, "AUDIO_FORMAT_ERROR", ctx)


class AudioBufferOverflowError(AudioError):
    """
    Audio buffer exceeded maximum size.

    Indicates processing is not keeping up with incoming audio.
    May need to drop frames or optimize processing.
    """

    def __init__(
        self,
        message: str = "Audio buffer overflow",
        buffer_size: Optional[int] = None,
        max_size: Optional[int] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if buffer_size:
            ctx["buffer_size"] = buffer_size
        if max_size:
            ctx["max_size"] = max_size
        super().__init__(message, "AUDIO_BUFFER_OVERFLOW", ctx)


# =============================================================================
# Speech-to-Text Errors
# =============================================================================

class STTError(AITeacherError):
    """Base exception for Speech-to-Text errors."""

    def __init__(
        self,
        message: str,
        code: str = "STT_ERROR",
        provider: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if provider:
            ctx["provider"] = provider
        super().__init__(message, code, ctx)


class STTConnectionError(STTError):
    """
    Failed to connect to STT service.

    Causes:
    - Network issues
    - Invalid API key
    - Service unavailable
    """

    def __init__(
        self,
        message: str = "Failed to connect to STT service",
        provider: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        super().__init__(message, "STT_CONNECTION_ERROR", provider, context)


class STTTranscriptionError(STTError):
    """
    Failed to transcribe audio.

    Causes:
    - Audio too quiet
    - Unsupported language
    - Service error
    """

    def __init__(
        self,
        message: str = "Failed to transcribe audio",
        provider: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        super().__init__(message, "STT_TRANSCRIPTION_ERROR", provider, context)


# =============================================================================
# Text-to-Speech Errors
# =============================================================================

class TTSError(AITeacherError):
    """Base exception for Text-to-Speech errors."""

    def __init__(
        self,
        message: str,
        code: str = "TTS_ERROR",
        provider: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if provider:
            ctx["provider"] = provider
        super().__init__(message, code, ctx)


class TTSConnectionError(TTSError):
    """
    Failed to connect to TTS service.

    Causes:
    - Network issues
    - Invalid API key
    - Service unavailable
    """

    def __init__(
        self,
        message: str = "Failed to connect to TTS service",
        provider: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        super().__init__(message, "TTS_CONNECTION_ERROR", provider, context)


class TTSSynthesisError(TTSError):
    """
    Failed to synthesize speech.

    Causes:
    - Invalid text input
    - Voice not available
    - Quota exceeded
    """

    def __init__(
        self,
        message: str = "Failed to synthesize speech",
        provider: Optional[str] = None,
        text_length: Optional[int] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if text_length:
            ctx["text_length"] = text_length
        super().__init__(message, "TTS_SYNTHESIS_ERROR", provider, ctx)


class TTSInterruptedError(TTSError):
    """
    TTS playback was interrupted.

    Not necessarily an error - this is expected when a student
    interrupts the AI teacher. Used for flow control.
    """

    def __init__(
        self,
        message: str = "TTS playback interrupted",
        provider: Optional[str] = None,
        played_duration_ms: Optional[float] = None,
        total_duration_ms: Optional[float] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if played_duration_ms is not None:
            ctx["played_duration_ms"] = played_duration_ms
        if total_duration_ms is not None:
            ctx["total_duration_ms"] = total_duration_ms
        super().__init__(message, "TTS_INTERRUPTED", provider, ctx)


# =============================================================================
# VAD Errors
# =============================================================================

class VADError(AITeacherError):
    """Base exception for Voice Activity Detection errors."""

    def __init__(
        self,
        message: str,
        code: str = "VAD_ERROR",
        context: Optional[dict[str, Any]] = None
    ):
        super().__init__(message, code, context)


class VADModelLoadError(VADError):
    """
    Failed to load VAD model.

    Causes:
    - Model file not found
    - Insufficient memory
    - PyTorch not available (for Silero)
    """

    def __init__(
        self,
        message: str = "Failed to load VAD model",
        model_name: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if model_name:
            ctx["model"] = model_name
        super().__init__(message, "VAD_MODEL_LOAD_ERROR", ctx)


# =============================================================================
# Bot State Errors
# =============================================================================

class BotStateError(AITeacherError):
    """Base exception for bot state machine errors."""

    def __init__(
        self,
        message: str,
        code: str = "BOT_STATE_ERROR",
        current_state: Optional[str] = None,
        target_state: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if current_state:
            ctx["current_state"] = current_state
        if target_state:
            ctx["target_state"] = target_state
        super().__init__(message, code, ctx)


class InvalidStateTransitionError(BotStateError):
    """
    Attempted an invalid state transition.

    The state machine only allows specific transitions.
    See models/enums.py for valid transitions.
    """

    def __init__(
        self,
        current_state: str,
        target_state: str,
        context: Optional[dict[str, Any]] = None
    ):
        message = f"Invalid transition from {current_state} to {target_state}"
        super().__init__(
            message,
            "INVALID_STATE_TRANSITION",
            current_state,
            target_state,
            context
        )


class BotNotReadyError(BotStateError):
    """
    Bot is not ready to perform the requested action.

    Causes:
    - Bot not connected to room
    - Bot still initializing
    - Required services not available
    """

    def __init__(
        self,
        message: str = "Bot is not ready",
        current_state: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        super().__init__(message, "BOT_NOT_READY", current_state, None, context)


# =============================================================================
# Configuration Errors
# =============================================================================

class ConfigurationError(AITeacherError):
    """
    Invalid or missing configuration.

    Causes:
    - Missing required environment variable
    - Invalid configuration value
    - Unsupported provider specified
    """

    def __init__(
        self,
        message: str = "Invalid configuration",
        setting_name: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if setting_name:
            ctx["setting"] = setting_name
        super().__init__(message, "CONFIGURATION_ERROR", ctx)


# =============================================================================
# Response Generation Errors
# =============================================================================

class ResponseError(AITeacherError):
    """Base exception for response generation errors."""

    def __init__(
        self,
        message: str,
        code: str = "RESPONSE_ERROR",
        context: Optional[dict[str, Any]] = None
    ):
        super().__init__(message, code, context)


class ResponseGenerationError(ResponseError):
    """
    Failed to generate a response.

    Causes:
    - LLM service error
    - Invalid input
    - Timeout
    """

    def __init__(
        self,
        message: str = "Failed to generate response",
        input_text: Optional[str] = None,
        context: Optional[dict[str, Any]] = None
    ):
        ctx = context or {}
        if input_text:
            # Truncate for logging
            ctx["input_preview"] = input_text[:100] + "..." if len(input_text) > 100 else input_text
        super().__init__(message, "RESPONSE_GENERATION_ERROR", ctx)
