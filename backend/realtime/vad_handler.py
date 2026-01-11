"""
Voice Activity Detection (VAD) Handler for AI Teacher Phase 1.

Detects when students are speaking using the Silero VAD model.
This is CRITICAL for:
- Triggering Speech-to-Text when speech starts
- Detecting interruptions when AI is speaking
- Knowing when to finalize transcripts

VAD Requirements (from phase1.md):
- Detection latency: < 100ms
- False positive rate: < 5%
- Must handle various microphones
- Must handle background noise

Usage:
    vad = VADHandler(settings.vad)
    vad.on_speech_started(handle_start)
    vad.on_speech_ended(handle_end)

    # Feed audio continuously
    await vad.process_audio(audio_chunk)
"""

import asyncio
import time
import numpy as np
from typing import Optional, Callable, Awaitable, List
from dataclasses import dataclass
from collections import deque

from config.settings import VADSettings, get_settings
from models.enums import VADEvent, AudioChunk
from utils.logger import get_logger
from utils.exceptions import VADModelLoadError

logger = get_logger(__name__)


# Callback types
VADEventCallback = Callable[[VADEvent, float], Awaitable[None]]


@dataclass
class SpeechSegment:
    """
    Represents a detected speech segment.

    Tracks the start and end of a speech segment
    with all audio data captured during that time.
    """

    start_time_ms: float
    """When speech started (timestamp in ms)."""

    end_time_ms: Optional[float] = None
    """When speech ended (None if still speaking)."""

    audio_data: bytes = b""
    """Accumulated audio data for this segment."""

    peak_probability: float = 0.0
    """Highest speech probability seen in this segment."""

    @property
    def duration_ms(self) -> float:
        """Get the duration of this segment."""
        if self.end_time_ms is None:
            return time.time() * 1000 - self.start_time_ms
        return self.end_time_ms - self.start_time_ms

    @property
    def is_complete(self) -> bool:
        """Check if this segment is complete (ended)."""
        return self.end_time_ms is not None


class SileroVAD:
    """
    Wrapper for the Silero VAD model.

    Silero VAD is a lightweight, accurate voice activity detector
    that works well with various audio conditions.
    """

    def __init__(self, threshold: float = 0.5):
        """
        Initialize Silero VAD.

        Args:
            threshold: Speech probability threshold (0-1)
        """
        self._threshold = threshold
        self._model = None
        self._sample_rate = 16000  # Silero expects 16kHz

        # State for streaming
        self._h = None  # Hidden state for LSTM
        self._c = None  # Cell state for LSTM

        # Audio buffer for accumulating small chunks
        # Silero needs at least 512 samples (16000 / 31.25)
        self._audio_buffer = b""
        self._min_samples = 512  # Minimum samples needed for Silero
        self._min_bytes = self._min_samples * 2  # 16-bit = 2 bytes per sample

    async def load_model(self) -> None:
        """
        Load the Silero VAD model.

        Raises:
            VADModelLoadError: If model loading fails
        """
        try:
            import torch

            # Load Silero VAD from torch hub
            self._model, utils = torch.hub.load(
                repo_or_dir='snakers4/silero-vad',
                model='silero_vad',
                force_reload=False,
                trust_repo=True
            )

            logger.info("Silero VAD model loaded successfully")

        except ImportError:
            raise VADModelLoadError(
                "PyTorch not installed. Install with: pip install torch",
                model_name="silero_vad"
            )
        except Exception as e:
            raise VADModelLoadError(
                f"Failed to load Silero VAD: {str(e)}",
                model_name="silero_vad"
            )

    def reset_state(self) -> None:
        """Reset the model's internal state."""
        self._h = None
        self._c = None
        self._audio_buffer = b""

    def process(self, audio_data: bytes) -> float:
        """
        Process audio and return speech probability.

        Buffers small chunks until we have exactly 512 samples for Silero.

        Args:
            audio_data: 16kHz, 16-bit, mono audio bytes

        Returns:
            Speech probability (0.0 to 1.0)
        """
        if self._model is None:
            return 0.0

        # Add to buffer
        self._audio_buffer += audio_data

        # Silero requires EXACTLY 512 samples (1024 bytes) at 16kHz
        required_bytes = 1024  # 512 samples * 2 bytes per sample

        # Check if we have enough samples
        if len(self._audio_buffer) < required_bytes:
            return 0.0

        import torch

        # Extract exactly 512 samples (1024 bytes)
        audio_to_process = self._audio_buffer[:required_bytes]

        # Keep the remainder for next time
        self._audio_buffer = self._audio_buffer[required_bytes:]

        # Convert bytes to tensor
        audio_array = np.frombuffer(audio_to_process, dtype=np.int16)
        audio_float = audio_array.astype(np.float32) / 32768.0  # Normalize
        audio_tensor = torch.from_numpy(audio_float)

        # Run VAD
        with torch.no_grad():
            speech_prob = self._model(
                audio_tensor,
                self._sample_rate
            ).item()

        return speech_prob


class EnergyVAD:
    """
    Simple energy-based VAD as fallback.

    Uses RMS energy to detect speech. Less accurate than
    Silero but doesn't require PyTorch.
    """

    def __init__(
        self,
        threshold: float = 0.02,
        min_energy: float = 0.001
    ):
        """
        Initialize energy-based VAD.

        Args:
            threshold: Energy threshold for speech detection
            min_energy: Minimum energy to consider (noise floor)
        """
        self._threshold = threshold
        self._min_energy = min_energy

        # Adaptive threshold based on recent history
        self._energy_history: deque = deque(maxlen=50)
        self._noise_floor = min_energy

    def process(self, audio_data: bytes) -> float:
        """
        Process audio and return speech probability based on energy.

        Args:
            audio_data: 16-bit audio bytes

        Returns:
            Speech probability (0.0 to 1.0)
        """
        # Calculate RMS energy
        audio_array = np.frombuffer(audio_data, dtype=np.int16)
        if len(audio_array) == 0:
            return 0.0

        energy = np.sqrt(np.mean(audio_array.astype(np.float32) ** 2))
        normalized_energy = energy / 32768.0  # Normalize to 0-1

        # Update history for adaptive threshold
        self._energy_history.append(normalized_energy)

        # Update noise floor (20th percentile of recent energy)
        if len(self._energy_history) > 10:
            sorted_energy = sorted(self._energy_history)
            self._noise_floor = sorted_energy[len(sorted_energy) // 5]

        # Calculate speech probability
        if normalized_energy < self._noise_floor + self._min_energy:
            return 0.0

        # Scale energy above noise floor to probability
        speech_energy = normalized_energy - self._noise_floor
        probability = min(1.0, speech_energy / self._threshold)

        return probability

    def reset_state(self) -> None:
        """Reset the energy history."""
        self._energy_history.clear()
        self._noise_floor = self._min_energy


class VADHandler:
    """
    Voice Activity Detection handler for the AI Teacher.

    Coordinates VAD processing and emits events when speech
    starts or ends. Handles the critical timing requirements
    for interruption detection.
    """

    def __init__(self, settings: Optional[VADSettings] = None):
        """
        Initialize the VAD handler.

        Args:
            settings: VAD configuration (uses defaults if None)
        """
        self._settings = settings or get_settings().vad

        # VAD engine
        self._use_silero = self._settings.use_silero
        self._silero_vad: Optional[SileroVAD] = None
        self._energy_vad = EnergyVAD(threshold=self._settings.threshold)

        # State
        self._is_speaking = False
        self._speech_start_time: Optional[float] = None
        self._silence_start_time: Optional[float] = None
        self._current_segment: Optional[SpeechSegment] = None

        # Timing parameters (in seconds for internal use)
        self._min_speech_duration = self._settings.min_speech_duration_ms / 1000
        self._min_silence_duration = self._settings.min_silence_duration_ms / 1000
        self._speech_pad = self._settings.speech_pad_ms / 1000

        # Probability history for smoothing
        self._prob_history: deque = deque(maxlen=5)

        # Callbacks
        self._on_speech_started: List[VADEventCallback] = []
        self._on_speech_ended: List[VADEventCallback] = []
        self._on_speech_ongoing: List[VADEventCallback] = []

        # Statistics
        self._total_chunks_processed = 0
        self._total_speech_segments = 0
        self._false_positives = 0  # Short segments that were likely noise

        # Initialization flag
        self._initialized = False

        logger.info(
            "VADHandler created",
            use_silero=self._use_silero,
            threshold=self._settings.threshold,
            min_speech_ms=self._settings.min_speech_duration_ms,
            min_silence_ms=self._settings.min_silence_duration_ms
        )

    async def initialize(self) -> None:
        """
        Initialize the VAD handler (load models if needed).

        Should be called before processing audio.
        """
        if self._initialized:
            return

        if self._use_silero:
            try:
                self._silero_vad = SileroVAD(threshold=self._settings.threshold)
                await self._silero_vad.load_model()
                logger.info("Using Silero VAD")
            except VADModelLoadError as e:
                logger.warning(
                    "Failed to load Silero VAD, falling back to energy-based",
                    error=str(e)
                )
                self._use_silero = False

        if not self._use_silero:
            logger.info("Using energy-based VAD")

        self._initialized = True

    @property
    def is_speaking(self) -> bool:
        """Check if speech is currently detected."""
        return self._is_speaking

    @property
    def current_segment(self) -> Optional[SpeechSegment]:
        """Get the current speech segment (if speaking)."""
        return self._current_segment

    def on_speech_started(self, callback: VADEventCallback) -> None:
        """Register callback for speech start events."""
        self._on_speech_started.append(callback)

    def on_speech_ended(self, callback: VADEventCallback) -> None:
        """Register callback for speech end events."""
        self._on_speech_ended.append(callback)

    def on_speech_ongoing(self, callback: VADEventCallback) -> None:
        """Register callback for ongoing speech events."""
        self._on_speech_ongoing.append(callback)

    async def process_audio(self, chunk: AudioChunk) -> float:
        """
        Process an audio chunk and detect voice activity.

        This is the main entry point for audio processing.
        Emits events when speech starts or ends.

        Args:
            chunk: The audio chunk to process

        Returns:
            Speech probability (0.0 to 1.0)
        """
        if not self._initialized:
            await self.initialize()

        current_time = time.time()
        self._total_chunks_processed += 1

        # Get speech probability
        if self._use_silero and self._silero_vad:
            probability = self._silero_vad.process(chunk.data)
        else:
            probability = self._energy_vad.process(chunk.data)

        # Smooth probability
        self._prob_history.append(probability)
        smoothed_prob = sum(self._prob_history) / len(self._prob_history)

        # Determine if this is speech
        is_speech = smoothed_prob >= self._settings.threshold

        # Detailed logging for debugging (every 25 chunks to avoid spam)
        if self._total_chunks_processed % 25 == 0:
            logger.debug(
                "VAD processing",
                chunk_num=self._total_chunks_processed,
                raw_prob=probability,
                smoothed_prob=smoothed_prob,
                threshold=self._settings.threshold,
                is_speech=is_speech,
                currently_speaking=self._is_speaking,
                speech_start_time_ms=f"{self._speech_start_time * 1000:.0f}" if self._speech_start_time else None,
                silence_start_time_ms=f"{self._silence_start_time * 1000:.0f}" if self._silence_start_time else None
            )

        # State machine for speech detection
        await self._update_state(
            is_speech,
            smoothed_prob,
            chunk,
            current_time
        )

        return smoothed_prob

    async def _update_state(
        self,
        is_speech: bool,
        probability: float,
        chunk: AudioChunk,
        current_time: float
    ) -> None:
        """
        Update the VAD state machine.

        Handles transitions between speaking and silence states
        with appropriate timing for debouncing.
        """
        if not self._is_speaking:
            # Currently in silence
            if is_speech:
                # Potential speech start
                if self._speech_start_time is None:
                    self._speech_start_time = current_time

                # Check if speech duration threshold met
                speech_duration = current_time - self._speech_start_time
                if speech_duration >= self._min_speech_duration:
                    # Confirmed speech start
                    await self._handle_speech_start(chunk, current_time, probability)
            else:
                # Reset potential speech start
                self._speech_start_time = None
        else:
            # Currently speaking
            if not is_speech:
                # Potential speech end (silence detected)
                if self._silence_start_time is None:
                    self._silence_start_time = current_time

                # Check if silence duration threshold met
                silence_duration = current_time - self._silence_start_time
                if silence_duration >= self._min_silence_duration:
                    # Confirmed speech end
                    await self._handle_speech_end(current_time)
            else:
                # Still speaking
                self._silence_start_time = None

                # Accumulate audio in current segment
                if self._current_segment:
                    self._current_segment.audio_data += chunk.data
                    self._current_segment.peak_probability = max(
                        self._current_segment.peak_probability,
                        probability
                    )

                # Emit ongoing event
                await self._emit_event(
                    VADEvent.SPEECH_ONGOING,
                    self._on_speech_ongoing,
                    current_time
                )

    async def _handle_speech_start(
        self,
        chunk: AudioChunk,
        current_time: float,
        probability: float
    ) -> None:
        """Handle confirmed speech start."""
        self._is_speaking = True
        self._silence_start_time = None
        self._total_speech_segments += 1

        # Create new speech segment
        self._current_segment = SpeechSegment(
            start_time_ms=current_time * 1000,
            audio_data=chunk.data,
            peak_probability=probability
        )

        logger.info(
            ">>> SPEECH STARTED <<<",
            probability=probability,
            segment_number=self._total_speech_segments,
            threshold=self._settings.threshold,
            min_speech_ms=self._settings.min_speech_duration_ms
        )

        # Emit event
        await self._emit_event(
            VADEvent.SPEECH_STARTED,
            self._on_speech_started,
            current_time
        )

    async def _handle_speech_end(self, current_time: float) -> None:
        """Handle confirmed speech end."""
        self._is_speaking = False
        self._speech_start_time = None

        # Complete current segment
        if self._current_segment:
            self._current_segment.end_time_ms = current_time * 1000

            # Check if segment was too short (likely false positive)
            if self._current_segment.duration_ms < self._min_speech_duration * 1000 * 2:
                self._false_positives += 1
                logger.warning(
                    "SHORT SPEECH SEGMENT (likely false positive)",
                    duration_ms=self._current_segment.duration_ms,
                    min_required_ms=int(self._min_speech_duration * 1000),
                    false_positive_count=self._false_positives
                )

            logger.info(
                ">>> SPEECH ENDED <<<",
                duration_ms=self._current_segment.duration_ms,
                peak_probability=self._current_segment.peak_probability,
                min_silence_ms=self._settings.min_silence_duration_ms
            )

        # Emit event
        await self._emit_event(
            VADEvent.SPEECH_ENDED,
            self._on_speech_ended,
            current_time
        )

        # Clear segment after emitting event
        self._current_segment = None

    async def _emit_event(
        self,
        event: VADEvent,
        callbacks: List[VADEventCallback],
        timestamp: float
    ) -> None:
        """Emit a VAD event to all registered callbacks."""
        for callback in callbacks:
            try:
                await callback(event, timestamp)
            except Exception as e:
                logger.error(
                    "Error in VAD callback",
                    event=event.value,
                    error=str(e)
                )

    def reset(self) -> None:
        """Reset VAD state (e.g., at start of new session)."""
        self._is_speaking = False
        self._speech_start_time = None
        self._silence_start_time = None
        self._current_segment = None
        self._prob_history.clear()

        if self._silero_vad:
            self._silero_vad.reset_state()
        self._energy_vad.reset_state()

        logger.debug("VAD state reset")

    def get_current_speech_audio(self) -> Optional[bytes]:
        """
        Get the audio data from the current speech segment.

        Returns:
            Audio bytes or None if not speaking
        """
        if self._current_segment:
            return self._current_segment.audio_data
        return None

    def get_stats(self) -> dict:
        """Get VAD statistics."""
        return {
            "is_speaking": self._is_speaking,
            "use_silero": self._use_silero,
            "total_chunks_processed": self._total_chunks_processed,
            "total_speech_segments": self._total_speech_segments,
            "false_positives": self._false_positives,
            "current_segment_duration_ms": (
                self._current_segment.duration_ms
                if self._current_segment else 0
            ),
            "threshold": self._settings.threshold,
            "min_speech_duration_ms": self._settings.min_speech_duration_ms,
            "min_silence_duration_ms": self._settings.min_silence_duration_ms
        }
