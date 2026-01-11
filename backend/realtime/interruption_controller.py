"""
Interruption Controller for AI Teacher Phase 1.

This is THE MOST CRITICAL component for a natural-feeling AI teacher.
An AI that can't be interrupted feels robotic.

Interruption Requirements (from phase1.md):
- Detection to silence: < 100ms total
- TTS must stop mid-word if needed
- Audio buffer must be flushed
- State must transition to LISTENING
- No audio overlap EVER

Interruption Response Sequence:
1. [0ms]   VAD fires speech_started
2. [10ms]  interruption_controller receives event
3. [20ms]  TTS.stop() called
4. [30ms]  Audio buffer flushed
5. [40ms]  State changed to INTERRUPTED
6. [50ms]  Transition to LISTENING
7. [100ms] AI is completely silent

Usage:
    controller = InterruptionController(tts, audio_processor, state_machine)

    # Register with VAD
    vad.on_speech_started(controller.on_speech_detected)

    # The controller handles everything else automatically
"""

import asyncio
import time
from typing import Optional, Callable, Awaitable, List
from dataclasses import dataclass

from models.enums import (
    BotState,
    VADEvent,
    InterruptionEvent,
    InterruptionReason
)
from speech.tts_streamer import TTSStreamer
from speech.audio_processor import AudioProcessor
from utils.logger import get_logger

logger = get_logger(__name__)


# Callback type for interruption events
InterruptionCallback = Callable[[InterruptionEvent], Awaitable[None]]


@dataclass
class InterruptionMetrics:
    """
    Tracks interruption performance metrics.

    Used to ensure we're meeting the <100ms target.
    """

    total_interruptions: int = 0
    """Total number of interruptions handled."""

    successful_interruptions: int = 0
    """Interruptions completed within target time."""

    failed_interruptions: int = 0
    """Interruptions that took too long."""

    average_latency_ms: float = 0.0
    """Average interruption latency."""

    max_latency_ms: float = 0.0
    """Maximum observed latency."""

    min_latency_ms: float = float('inf')
    """Minimum observed latency."""


class InterruptionController:
    """
    Controls the interruption of AI speech when students speak.

    This controller is the critical path for natural conversation.
    It must be FAST - under 100ms from detection to silence.

    Responsibilities:
    1. Detect when interruption is needed (bot speaking + student speech)
    2. Stop TTS immediately
    3. Flush audio buffers
    4. Transition state machine
    5. Log and track metrics
    """

    def __init__(
        self,
        tts_streamer: TTSStreamer,
        audio_processor: AudioProcessor,
        get_state: Callable[[], BotState],
        set_state: Callable[[BotState], Awaitable[None]],
        target_latency_ms: float = 100.0
    ):
        """
        Initialize the interruption controller.

        Args:
            tts_streamer: TTS streamer to stop on interruption
            audio_processor: Audio processor to flush buffers
            get_state: Function to get current bot state
            set_state: Async function to set bot state
            target_latency_ms: Target latency for interruptions
        """
        self._tts = tts_streamer
        self._audio_processor = audio_processor
        self._get_state = get_state
        self._set_state = set_state
        self._target_latency_ms = target_latency_ms

        # Callbacks
        self._on_interruption: List[InterruptionCallback] = []

        # Metrics
        self._metrics = InterruptionMetrics()

        # State
        self._is_processing = False
        self._last_interruption_time: Optional[float] = None
        self._speaking_start_time: Optional[float] = None

        # Lock to prevent concurrent interruption handling
        self._lock = asyncio.Lock()

        logger.info(
            "InterruptionController initialized",
            target_latency_ms=target_latency_ms
        )

    def on_interruption(self, callback: InterruptionCallback) -> None:
        """
        Register callback for interruption events.

        Args:
            callback: Async function that receives InterruptionEvent
        """
        self._on_interruption.append(callback)

    def mark_speaking_start(self) -> None:
        """
        Mark the start of AI speaking.

        Call this when TTS starts to track speaking duration.
        """
        self._speaking_start_time = time.time()

    async def on_speech_detected(
        self,
        event: VADEvent,
        timestamp: float
    ) -> bool:
        """
        Handle speech detection from VAD.

        This is the main entry point - called when VAD detects speech.
        Determines if this is an interruption and handles it.

        Args:
            event: The VAD event (should be SPEECH_STARTED)
            timestamp: When the speech was detected

        Returns:
            True if interruption was handled, False otherwise
        """
        # Only handle speech_started events
        if event != VADEvent.SPEECH_STARTED:
            return False

        # Check if we're in a state that can be interrupted
        current_state = self._get_state()
        if current_state != BotState.SPEAKING:
            logger.debug(
                "Speech detected but not interrupting",
                state=current_state.value
            )
            return False

        # We're speaking and student started talking - INTERRUPT!
        logger.info("INTERRUPTION DETECTED - Student spoke while AI speaking")

        return await self.handle_interruption(
            reason=InterruptionReason.STUDENT_SPOKE,
            detection_time=timestamp
        )

    async def handle_interruption(
        self,
        reason: InterruptionReason = InterruptionReason.STUDENT_SPOKE,
        detection_time: Optional[float] = None
    ) -> bool:
        """
        Handle an interruption event.

        This is the critical path - must complete in <100ms.

        Args:
            reason: Why the interruption occurred
            detection_time: When the interruption was detected

        Returns:
            True if interruption was successful
        """
        # Prevent concurrent interruption handling
        if self._is_processing:
            logger.debug("Interruption already being processed")
            return False

        async with self._lock:
            self._is_processing = True
            start_time = time.perf_counter()
            detection_time = detection_time or time.time()

            try:
                # === STEP 1: Stop TTS (target: 20ms) ===
                tts_stop_start = time.perf_counter()
                played_duration = await self._tts.stop()
                tts_stop_time = (time.perf_counter() - tts_stop_start) * 1000

                logger.debug(
                    "TTS stopped",
                    latency_ms=tts_stop_time,
                    played_duration_ms=played_duration
                )

                # === STEP 2: Flush audio buffers (target: 10ms) ===
                buffer_flush_start = time.perf_counter()
                await self._audio_processor.clear_output_buffer()
                buffer_flush_time = (time.perf_counter() - buffer_flush_start) * 1000

                logger.debug(
                    "Audio buffer flushed",
                    latency_ms=buffer_flush_time
                )

                # === STEP 3: Transition state (target: 10ms) ===
                state_change_start = time.perf_counter()
                await self._set_state(BotState.INTERRUPTED)
                # Immediately transition to LISTENING
                await self._set_state(BotState.LISTENING)
                state_change_time = (time.perf_counter() - state_change_start) * 1000

                logger.debug(
                    "State transitioned to LISTENING",
                    latency_ms=state_change_time
                )

                # === Calculate total latency ===
                total_latency_ms = (time.perf_counter() - start_time) * 1000

                # Calculate AI speaking duration before interruption
                ai_spoken_duration_ms = 0.0
                if self._speaking_start_time:
                    ai_spoken_duration_ms = (detection_time - self._speaking_start_time) * 1000

                # Get remaining text that wasn't spoken
                remaining_text = self._tts.get_remaining_text()

                # Create interruption event
                event = InterruptionEvent(
                    reason=reason,
                    timestamp_ms=detection_time * 1000,
                    ai_spoken_duration_ms=ai_spoken_duration_ms,
                    ai_remaining_text=remaining_text,
                    student_audio_detected=(reason == InterruptionReason.STUDENT_SPOKE),
                    response_latency_ms=total_latency_ms
                )

                # Update metrics
                self._update_metrics(total_latency_ms)

                # Log result
                if total_latency_ms <= self._target_latency_ms:
                    logger.info(
                        "Interruption handled successfully",
                        total_latency_ms=total_latency_ms,
                        tts_stop_ms=tts_stop_time,
                        buffer_flush_ms=buffer_flush_time,
                        state_change_ms=state_change_time,
                        target_met=True
                    )
                else:
                    logger.warning(
                        "Interruption latency exceeded target",
                        total_latency_ms=total_latency_ms,
                        target_ms=self._target_latency_ms,
                        tts_stop_ms=tts_stop_time,
                        buffer_flush_ms=buffer_flush_time,
                        state_change_ms=state_change_time,
                        target_met=False
                    )

                # Notify callbacks
                await self._notify_callbacks(event)

                self._last_interruption_time = time.time()
                return True

            except Exception as e:
                logger.error(
                    "Error handling interruption",
                    error=str(e),
                    latency_ms=(time.perf_counter() - start_time) * 1000
                )
                return False

            finally:
                self._is_processing = False
                self._speaking_start_time = None

    async def force_stop(self) -> None:
        """
        Force stop any ongoing speech without full interruption handling.

        Used for emergency stops or cleanup.
        """
        await self._tts.stop()
        await self._audio_processor.clear_output_buffer()
        logger.debug("Force stop completed")

    def _update_metrics(self, latency_ms: float) -> None:
        """Update interruption metrics."""
        self._metrics.total_interruptions += 1

        if latency_ms <= self._target_latency_ms:
            self._metrics.successful_interruptions += 1
        else:
            self._metrics.failed_interruptions += 1

        # Update average using running average formula
        n = self._metrics.total_interruptions
        prev_avg = self._metrics.average_latency_ms
        self._metrics.average_latency_ms = prev_avg + (latency_ms - prev_avg) / n

        # Update min/max
        self._metrics.max_latency_ms = max(self._metrics.max_latency_ms, latency_ms)
        self._metrics.min_latency_ms = min(self._metrics.min_latency_ms, latency_ms)

    async def _notify_callbacks(self, event: InterruptionEvent) -> None:
        """Notify all registered callbacks about the interruption."""
        for callback in self._on_interruption:
            try:
                await callback(event)
            except Exception as e:
                logger.error(
                    "Error in interruption callback",
                    error=str(e)
                )

    def get_metrics(self) -> InterruptionMetrics:
        """Get interruption performance metrics."""
        return self._metrics

    def get_stats(self) -> dict:
        """Get controller statistics as dictionary."""
        return {
            "total_interruptions": self._metrics.total_interruptions,
            "successful_interruptions": self._metrics.successful_interruptions,
            "failed_interruptions": self._metrics.failed_interruptions,
            "success_rate": (
                self._metrics.successful_interruptions /
                max(1, self._metrics.total_interruptions)
            ),
            "average_latency_ms": round(self._metrics.average_latency_ms, 2),
            "max_latency_ms": round(self._metrics.max_latency_ms, 2),
            "min_latency_ms": (
                round(self._metrics.min_latency_ms, 2)
                if self._metrics.min_latency_ms != float('inf')
                else 0.0
            ),
            "target_latency_ms": self._target_latency_ms,
            "is_processing": self._is_processing,
            "last_interruption": (
                time.time() - self._last_interruption_time
                if self._last_interruption_time
                else None
            )
        }

    def reset_metrics(self) -> None:
        """Reset all metrics."""
        self._metrics = InterruptionMetrics()
        logger.debug("Interruption metrics reset")
