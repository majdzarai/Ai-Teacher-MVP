"""
Audio Listener for AI Teacher Phase 1.

Manages the reception and processing of student audio:
- Receives audio frames from LiveKit room
- Converts audio to the standard format for processing
- Routes audio to VAD and STT components
- Handles multiple simultaneous speakers (focuses on active speaker)

The audio listener bridges the gap between LiveKit's raw audio
and the processing pipeline (VAD -> STT -> Response).

Usage:
    listener = AudioListener(room_manager, audio_processor)
    listener.on_speech_audio(handle_speech_audio)
    await listener.start()
    ...
    await listener.stop()
"""

import asyncio
import time
from typing import Optional, Callable, Awaitable, Dict, List
from dataclasses import dataclass
from collections import deque

from livekit import rtc

from config.settings import get_settings, AudioSettings
from speech.audio_processor import AudioProcessor, AudioFormat
from models.enums import AudioChunk
from utils.logger import get_logger

logger = get_logger(__name__)


# Callback type for audio data
AudioCallback = Callable[[AudioChunk], Awaitable[None]]


@dataclass
class SpeakerState:
    """
    Tracks the state of an individual speaker.

    Used to manage multiple simultaneous speakers
    and determine the active speaker.
    """

    participant_id: str
    """The speaker's participant ID."""

    last_audio_time: float
    """Timestamp of last received audio."""

    total_audio_duration_ms: float = 0.0
    """Total duration of audio received from this speaker."""

    is_active: bool = False
    """Whether this speaker is currently active."""

    audio_level: float = 0.0
    """Recent audio level (for prioritization)."""


class AudioListener:
    """
    Listens for and processes incoming audio from the LiveKit room.

    Responsibilities:
    - Subscribe to audio tracks from participants
    - Convert audio to standard format
    - Track multiple speakers and determine active speaker
    - Route audio to registered callbacks (VAD, STT)
    """

    def __init__(
        self,
        audio_processor: AudioProcessor,
        settings: Optional[AudioSettings] = None
    ):
        """
        Initialize the audio listener.

        Args:
            audio_processor: Audio processor for format conversion
            settings: Audio settings (uses defaults if None)
        """
        self._audio_processor = audio_processor
        self._settings = settings or get_settings().audio

        # Speaker management
        self._speakers: Dict[str, SpeakerState] = {}
        self._active_speaker_id: Optional[str] = None
        self._speaker_timeout_s = 2.0  # Consider speaker inactive after 2s silence

        # Audio callbacks
        self._audio_callbacks: List[AudioCallback] = []

        # State
        self._is_running = False
        self._total_frames_received = 0
        self._total_audio_duration_ms = 0.0

        # Audio format from LiveKit (typically 48kHz stereo)
        # We'll detect this from incoming frames
        self._detected_format: Optional[AudioFormat] = None

        logger.info("AudioListener initialized")

    @property
    def is_running(self) -> bool:
        """Check if the listener is currently running."""
        return self._is_running

    @property
    def active_speaker(self) -> Optional[str]:
        """Get the ID of the current active speaker."""
        return self._active_speaker_id

    def on_audio(self, callback: AudioCallback) -> None:
        """
        Register a callback for processed audio chunks.

        The callback will be called for each audio chunk from
        the active speaker, converted to standard format.

        Args:
            callback: Async function that receives AudioChunk
        """
        self._audio_callbacks.append(callback)
        logger.debug("Registered audio callback", total_callbacks=len(self._audio_callbacks))

    async def start(self) -> None:
        """Start listening for audio."""
        if self._is_running:
            logger.warning("AudioListener already running")
            return

        self._is_running = True
        logger.info("AudioListener started")

    async def stop(self) -> None:
        """Stop listening for audio."""
        self._is_running = False
        self._speakers.clear()
        self._active_speaker_id = None
        logger.info("AudioListener stopped")

    async def process_audio_frame(
        self,
        frame: rtc.AudioFrame,
        participant_id: str
    ) -> None:
        """
        Process an incoming audio frame from LiveKit.

        This is called by the RoomManager when audio frames arrive.

        Args:
            frame: The audio frame from LiveKit
            participant_id: ID of the participant who sent this audio
        """
        if not self._is_running:
            return

        current_time = time.time()
        self._total_frames_received += 1

        # Detect audio format from first frame
        if self._detected_format is None:
            self._detected_format = AudioFormat(
                sample_rate=frame.sample_rate,
                channels=frame.num_channels,
                sample_width=2  # LiveKit uses 16-bit audio
            )
            logger.info(
                "Detected LiveKit audio format",
                sample_rate=frame.sample_rate,
                channels=frame.num_channels
            )

        # Update speaker state
        await self._update_speaker_state(participant_id, frame, current_time)

        # Only process audio from active speaker
        if participant_id != self._active_speaker_id:
            return

        # Convert frame to bytes
        audio_bytes = frame.data.tobytes()

        # Calculate frame duration
        frame_samples = len(frame.data) // frame.num_channels
        frame_duration_ms = (frame_samples / frame.sample_rate) * 1000

        # Convert to standard format using audio processor
        source_format = AudioFormat(
            sample_rate=frame.sample_rate,
            channels=frame.num_channels,
            sample_width=2
        )

        try:
            chunk = await self._audio_processor.process_incoming(
                audio_bytes,
                source_format,
                participant_id
            )

            self._total_audio_duration_ms += chunk.duration_ms

            # Forward to callbacks
            await self._notify_callbacks(chunk)

        except Exception as e:
            logger.error(
                "Error processing audio frame",
                participant=participant_id,
                error=str(e)
            )

    async def _update_speaker_state(
        self,
        participant_id: str,
        frame: rtc.AudioFrame,
        current_time: float
    ) -> None:
        """
        Update the state for a speaker and determine active speaker.

        Args:
            participant_id: The speaker's ID
            frame: The audio frame
            current_time: Current timestamp
        """
        # Calculate audio level
        audio_level = self._calculate_audio_level(frame)

        # Update or create speaker state
        if participant_id not in self._speakers:
            self._speakers[participant_id] = SpeakerState(
                participant_id=participant_id,
                last_audio_time=current_time
            )
            logger.debug("New speaker detected", participant=participant_id)

        speaker = self._speakers[participant_id]
        speaker.last_audio_time = current_time
        speaker.audio_level = audio_level
        speaker.is_active = True

        frame_samples = len(frame.data) // frame.num_channels
        frame_duration = (frame_samples / frame.sample_rate) * 1000
        speaker.total_audio_duration_ms += frame_duration

        # Clean up inactive speakers
        await self._cleanup_inactive_speakers(current_time)

        # Determine active speaker
        await self._determine_active_speaker()

    def _calculate_audio_level(self, frame: rtc.AudioFrame) -> float:
        """
        Calculate the audio level (RMS) of a frame.

        Args:
            frame: The audio frame

        Returns:
            RMS audio level (0.0 to 1.0 normalized)
        """
        import numpy as np

        # Convert to numpy array
        samples = np.frombuffer(frame.data.tobytes(), dtype=np.int16)

        if len(samples) == 0:
            return 0.0

        # Calculate RMS
        rms = np.sqrt(np.mean(samples.astype(np.float32) ** 2))

        # Normalize to 0-1 range (max for 16-bit is 32767)
        normalized = min(1.0, rms / 32767.0)

        return float(normalized)

    async def _cleanup_inactive_speakers(self, current_time: float) -> None:
        """Remove speakers who haven't sent audio recently."""
        inactive_threshold = current_time - self._speaker_timeout_s
        inactive_speakers = [
            sid for sid, state in self._speakers.items()
            if state.last_audio_time < inactive_threshold
        ]

        for sid in inactive_speakers:
            del self._speakers[sid]
            logger.debug("Speaker marked inactive", participant=sid)

            if self._active_speaker_id == sid:
                self._active_speaker_id = None

    async def _determine_active_speaker(self) -> None:
        """
        Determine which speaker should be the active speaker.

        Strategy: Focus on the speaker with the highest recent audio level.
        This handles multiple simultaneous speakers by prioritizing
        the loudest/most active one.
        """
        if not self._speakers:
            self._active_speaker_id = None
            return

        # If only one speaker, they're active
        if len(self._speakers) == 1:
            self._active_speaker_id = list(self._speakers.keys())[0]
            return

        # Multiple speakers: choose by audio level
        loudest_speaker = max(
            self._speakers.values(),
            key=lambda s: s.audio_level
        )

        if self._active_speaker_id != loudest_speaker.participant_id:
            old_speaker = self._active_speaker_id
            self._active_speaker_id = loudest_speaker.participant_id
            logger.info(
                "Active speaker changed",
                old=old_speaker,
                new=self._active_speaker_id,
                audio_level=loudest_speaker.audio_level
            )

    async def _notify_callbacks(self, chunk: AudioChunk) -> None:
        """
        Notify all registered callbacks with the audio chunk.

        Args:
            chunk: The processed audio chunk
        """
        for callback in self._audio_callbacks:
            try:
                await callback(chunk)
            except Exception as e:
                logger.error(
                    "Error in audio callback",
                    error=str(e)
                )

    def get_speaker_info(self, participant_id: str) -> Optional[SpeakerState]:
        """
        Get information about a specific speaker.

        Args:
            participant_id: The speaker's ID

        Returns:
            SpeakerState or None if not found
        """
        return self._speakers.get(participant_id)

    def get_all_speakers(self) -> List[SpeakerState]:
        """Get information about all current speakers."""
        return list(self._speakers.values())

    def get_stats(self) -> dict:
        """Get audio listener statistics."""
        return {
            "is_running": self._is_running,
            "total_frames_received": self._total_frames_received,
            "total_audio_duration_ms": self._total_audio_duration_ms,
            "active_speaker": self._active_speaker_id,
            "total_speakers": len(self._speakers),
            "speakers": {
                sid: {
                    "audio_level": state.audio_level,
                    "total_duration_ms": state.total_audio_duration_ms,
                    "is_active": state.is_active
                }
                for sid, state in self._speakers.items()
            },
            "detected_format": {
                "sample_rate": self._detected_format.sample_rate if self._detected_format else None,
                "channels": self._detected_format.channels if self._detected_format else None
            } if self._detected_format else None
        }
