"""
Utility modules for AI Teacher.

Provides logging, exceptions, and common utilities.
"""

from utils.logger import (
    get_logger,
    setup_logging,
    log_timing,
    LatencyTracker,
    log_latency_report
)
from utils.exceptions import (
    AITeacherError,
    LiveKitError,
    RoomConnectionError,
    RoomDisconnectedError,
    TrackSubscriptionError,
    TrackPublishError,
    AudioError,
    AudioFormatError,
    AudioBufferOverflowError,
    STTError,
    STTConnectionError,
    STTTranscriptionError,
    TTSError,
    TTSConnectionError,
    TTSSynthesisError,
    TTSInterruptedError,
    VADError,
    VADModelLoadError,
    BotStateError,
    InvalidStateTransitionError,
    BotNotReadyError,
    ResponseError,
    ResponseGenerationError
)

__all__ = [
    # Logger
    "get_logger",
    "setup_logging",
    "log_timing",
    "LatencyTracker",
    "log_latency_report",
    # Exceptions
    "AITeacherError",
    "LiveKitError",
    "RoomConnectionError",
    "RoomDisconnectedError",
    "TrackSubscriptionError",
    "TrackPublishError",
    "AudioError",
    "AudioFormatError",
    "AudioBufferOverflowError",
    "STTError",
    "STTConnectionError",
    "STTTranscriptionError",
    "TTSError",
    "TTSConnectionError",
    "TTSSynthesisError",
    "TTSInterruptedError",
    "VADError",
    "VADModelLoadError",
    "BotStateError",
    "InvalidStateTransitionError",
    "BotNotReadyError",
    "ResponseError",
    "ResponseGenerationError"
]
