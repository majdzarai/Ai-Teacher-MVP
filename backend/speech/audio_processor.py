"""
Audio Processing Utilities for AI Teacher Phase 1.

Handles audio format conversion, buffering, and processing:
- Format conversion between different sample rates and bit depths
- Audio resampling for STT/TTS compatibility
- Buffer management for streaming audio
- Audio level analysis for basic VAD fallback

Audio Format Standards:
- LiveKit typically provides: 48kHz, 16-bit, stereo
- STT/TTS typically require: 16kHz, 16-bit, mono
- This module handles all necessary conversions.

Usage:
    processor = AudioProcessor(settings.audio)

    # Convert incoming audio
    converted = processor.convert_to_standard(raw_audio)

    # Buffer management
    processor.add_to_buffer(audio_chunk)
    if processor.has_complete_frame():
        frame = processor.get_frame()
"""

import asyncio
import time
import struct
import numpy as np
from typing import Optional, List, AsyncGenerator, Callable, Awaitable
from collections import deque
from dataclasses import dataclass

from config.settings import AudioSettings, get_settings
from models.enums import AudioChunk
from utils.logger import get_logger
from utils.exceptions import AudioFormatError, AudioBufferOverflowError

logger = get_logger(__name__)


@dataclass
class AudioFormat:
    """
    Describes an audio format with all relevant parameters.

    Used to specify input/output formats for conversion.
    """

    sample_rate: int
    """Sample rate in Hz."""

    channels: int
    """Number of channels (1=mono, 2=stereo)."""

    sample_width: int
    """Sample width in bytes (2=16-bit, 4=32-bit)."""

    @property
    def bytes_per_sample(self) -> int:
        """Total bytes per sample (including all channels)."""
        return self.channels * self.sample_width

    @property
    def bytes_per_second(self) -> int:
        """Bytes per second of audio."""
        return self.sample_rate * self.bytes_per_sample

    def frames_to_bytes(self, frames: int) -> int:
        """Convert number of frames to bytes."""
        return frames * self.bytes_per_sample

    def bytes_to_frames(self, num_bytes: int) -> int:
        """Convert bytes to number of frames."""
        return num_bytes // self.bytes_per_sample

    def duration_to_bytes(self, duration_ms: float) -> int:
        """Convert duration in ms to bytes."""
        return int(self.bytes_per_second * duration_ms / 1000)

    def bytes_to_duration(self, num_bytes: int) -> float:
        """Convert bytes to duration in ms."""
        return (num_bytes / self.bytes_per_second) * 1000


class AudioResampler:
    """
    Resamples audio between different sample rates.

    Uses linear interpolation for simple, fast resampling.
    For production quality, consider using librosa or scipy.
    """

    @staticmethod
    def resample(
        audio_data: bytes,
        source_rate: int,
        target_rate: int,
        channels: int = 1,
        sample_width: int = 2
    ) -> bytes:
        """
        Resample audio data from source_rate to target_rate.

        Args:
            audio_data: Raw audio bytes
            source_rate: Original sample rate
            target_rate: Target sample rate
            channels: Number of channels
            sample_width: Bytes per sample

        Returns:
            Resampled audio bytes
        """
        if source_rate == target_rate:
            return audio_data

        # Convert bytes to numpy array
        if sample_width == 2:
            dtype = np.int16
        elif sample_width == 4:
            dtype = np.int32
        else:
            raise AudioFormatError(
                f"Unsupported sample width: {sample_width}",
                expected_format={"sample_width": [2, 4]},
                actual_format={"sample_width": sample_width}
            )

        samples = np.frombuffer(audio_data, dtype=dtype)

        # Reshape for multi-channel
        if channels > 1:
            samples = samples.reshape(-1, channels)

        # Calculate resampling ratio
        ratio = target_rate / source_rate
        new_length = int(len(samples) * ratio)

        # Use numpy's interpolation
        if channels > 1:
            # Resample each channel
            resampled_channels = []
            for ch in range(channels):
                x_old = np.linspace(0, 1, len(samples))
                x_new = np.linspace(0, 1, new_length)
                resampled = np.interp(x_new, x_old, samples[:, ch])
                resampled_channels.append(resampled)
            resampled = np.column_stack(resampled_channels)
        else:
            x_old = np.linspace(0, 1, len(samples))
            x_new = np.linspace(0, 1, new_length)
            resampled = np.interp(x_new, x_old, samples)

        # Convert back to bytes
        return resampled.astype(dtype).tobytes()


class AudioConverter:
    """
    Converts audio between different formats.

    Handles:
    - Sample rate conversion
    - Channel mixing (stereo to mono)
    - Bit depth conversion
    """

    @staticmethod
    def stereo_to_mono(audio_data: bytes, sample_width: int = 2) -> bytes:
        """
        Convert stereo audio to mono by averaging channels.

        Args:
            audio_data: Stereo audio bytes
            sample_width: Bytes per sample

        Returns:
            Mono audio bytes
        """
        if sample_width == 2:
            dtype = np.int16
        elif sample_width == 4:
            dtype = np.int32
        else:
            raise AudioFormatError(f"Unsupported sample width: {sample_width}")

        samples = np.frombuffer(audio_data, dtype=dtype)

        # Reshape to stereo (2 channels)
        stereo = samples.reshape(-1, 2)

        # Average channels to create mono
        # Use float for averaging to avoid integer overflow
        mono = stereo.astype(np.float32).mean(axis=1).astype(dtype)

        return mono.tobytes()

    @staticmethod
    def mono_to_stereo(audio_data: bytes, sample_width: int = 2) -> bytes:
        """
        Convert mono audio to stereo by duplicating the channel.

        Args:
            audio_data: Mono audio bytes
            sample_width: Bytes per sample

        Returns:
            Stereo audio bytes
        """
        if sample_width == 2:
            dtype = np.int16
        else:
            dtype = np.int32

        samples = np.frombuffer(audio_data, dtype=dtype)

        # Duplicate to create stereo
        stereo = np.column_stack([samples, samples])

        return stereo.tobytes()

    @staticmethod
    def convert(
        audio_data: bytes,
        source_format: AudioFormat,
        target_format: AudioFormat
    ) -> bytes:
        """
        Convert audio from one format to another.

        Handles sample rate, channel, and bit depth conversion.

        Args:
            audio_data: Source audio bytes
            source_format: Source audio format
            target_format: Target audio format

        Returns:
            Converted audio bytes
        """
        result = audio_data

        # Channel conversion first (before resampling for efficiency)
        if source_format.channels != target_format.channels:
            if source_format.channels == 2 and target_format.channels == 1:
                result = AudioConverter.stereo_to_mono(result, source_format.sample_width)
            elif source_format.channels == 1 and target_format.channels == 2:
                result = AudioConverter.mono_to_stereo(result, source_format.sample_width)
            else:
                raise AudioFormatError(
                    f"Unsupported channel conversion: {source_format.channels} -> {target_format.channels}"
                )

        # Sample rate conversion
        if source_format.sample_rate != target_format.sample_rate:
            result = AudioResampler.resample(
                result,
                source_format.sample_rate,
                target_format.sample_rate,
                channels=target_format.channels,
                sample_width=source_format.sample_width
            )

        # Bit depth conversion (if needed)
        if source_format.sample_width != target_format.sample_width:
            result = AudioConverter._convert_bit_depth(
                result,
                source_format.sample_width,
                target_format.sample_width
            )

        return result

    @staticmethod
    def _convert_bit_depth(
        audio_data: bytes,
        source_width: int,
        target_width: int
    ) -> bytes:
        """Convert between different bit depths."""
        if source_width == 2 and target_width == 4:
            # 16-bit to 32-bit
            samples = np.frombuffer(audio_data, dtype=np.int16)
            return (samples.astype(np.int32) * 65536).tobytes()
        elif source_width == 4 and target_width == 2:
            # 32-bit to 16-bit
            samples = np.frombuffer(audio_data, dtype=np.int32)
            return (samples // 65536).astype(np.int16).tobytes()
        else:
            raise AudioFormatError(
                f"Unsupported bit depth conversion: {source_width*8} -> {target_width*8}"
            )


class AudioBuffer:
    """
    Thread-safe buffer for streaming audio data.

    Manages audio chunks with overflow protection and
    provides methods for accumulating and retrieving audio.
    """

    def __init__(
        self,
        max_duration_ms: float = 5000,
        sample_rate: int = 16000,
        channels: int = 1,
        sample_width: int = 2
    ):
        """
        Initialize the audio buffer.

        Args:
            max_duration_ms: Maximum buffer duration before overflow
            sample_rate: Audio sample rate
            channels: Number of channels
            sample_width: Bytes per sample
        """
        self._format = AudioFormat(sample_rate, channels, sample_width)
        self._max_bytes = self._format.duration_to_bytes(max_duration_ms)
        self._buffer: bytearray = bytearray()
        self._lock = asyncio.Lock()
        self._total_received: int = 0
        self._total_dropped: int = 0

    @property
    def duration_ms(self) -> float:
        """Current buffer duration in milliseconds."""
        return self._format.bytes_to_duration(len(self._buffer))

    @property
    def size_bytes(self) -> int:
        """Current buffer size in bytes."""
        return len(self._buffer)

    async def add(self, audio_data: bytes) -> bool:
        """
        Add audio data to the buffer.

        Args:
            audio_data: Audio bytes to add

        Returns:
            True if added successfully, False if overflow occurred

        Raises:
            AudioBufferOverflowError: If buffer overflows and can't recover
        """
        async with self._lock:
            self._total_received += len(audio_data)

            # Check for overflow
            if len(self._buffer) + len(audio_data) > self._max_bytes:
                # Drop oldest data to make room
                excess = len(self._buffer) + len(audio_data) - self._max_bytes
                self._buffer = self._buffer[excess:]
                self._total_dropped += excess
                # Only log occasionally to reduce noise
                if self._total_dropped % 10000 < excess:
                    logger.debug(
                        "Audio buffer overflow, dropped oldest data",
                        dropped_bytes=self._total_dropped
                    )

            self._buffer.extend(audio_data)
            return True

    async def get(self, duration_ms: float) -> Optional[bytes]:
        """
        Get audio data of specified duration from buffer.

        Args:
            duration_ms: Duration of audio to retrieve

        Returns:
            Audio bytes or None if insufficient data
        """
        needed_bytes = self._format.duration_to_bytes(duration_ms)

        async with self._lock:
            if len(self._buffer) < needed_bytes:
                return None

            result = bytes(self._buffer[:needed_bytes])
            self._buffer = self._buffer[needed_bytes:]
            return result

    async def get_all(self) -> bytes:
        """
        Get all buffered audio and clear the buffer.

        Returns:
            All buffered audio bytes
        """
        async with self._lock:
            result = bytes(self._buffer)
            self._buffer.clear()
            return result

    async def peek(self, duration_ms: float) -> Optional[bytes]:
        """
        Peek at audio data without removing it from buffer.

        Args:
            duration_ms: Duration of audio to peek

        Returns:
            Audio bytes or None if insufficient data
        """
        needed_bytes = self._format.duration_to_bytes(duration_ms)

        async with self._lock:
            if len(self._buffer) < needed_bytes:
                return None
            return bytes(self._buffer[:needed_bytes])

    async def clear(self) -> None:
        """Clear all buffered audio."""
        async with self._lock:
            self._buffer.clear()

    def get_stats(self) -> dict:
        """Get buffer statistics."""
        return {
            "current_size_bytes": len(self._buffer),
            "current_duration_ms": self.duration_ms,
            "max_bytes": self._max_bytes,
            "total_received": self._total_received,
            "total_dropped": self._total_dropped,
            "drop_rate": self._total_dropped / max(1, self._total_received)
        }


class AudioProcessor:
    """
    Main audio processor for the AI Teacher pipeline.

    Coordinates format conversion, buffering, and analysis
    for incoming and outgoing audio streams.
    """

    def __init__(self, settings: Optional[AudioSettings] = None):
        """
        Initialize the audio processor.

        Args:
            settings: Audio settings (uses defaults if None)
        """
        self._settings = settings or get_settings().audio

        # Standard format for processing (what STT/TTS expect)
        self._standard_format = AudioFormat(
            sample_rate=self._settings.sample_rate,
            channels=self._settings.channels,
            sample_width=self._settings.sample_width
        )

        # Buffer for incoming audio
        self._input_buffer = AudioBuffer(
            max_duration_ms=self._settings.max_buffer_duration_ms,
            sample_rate=self._settings.sample_rate,
            channels=self._settings.channels,
            sample_width=self._settings.sample_width
        )

        # Buffer for outgoing audio (TTS)
        self._output_buffer = AudioBuffer(
            max_duration_ms=self._settings.max_buffer_duration_ms * 2,  # Larger for TTS
            sample_rate=self._settings.sample_rate,
            channels=self._settings.channels,
            sample_width=self._settings.sample_width
        )

        logger.info(
            "AudioProcessor initialized",
            sample_rate=self._settings.sample_rate,
            channels=self._settings.channels,
            sample_width=self._settings.sample_width
        )

    @property
    def standard_format(self) -> AudioFormat:
        """Get the standard audio format used for processing."""
        return self._standard_format

    async def process_incoming(
        self,
        audio_data: bytes,
        source_format: AudioFormat,
        participant_id: Optional[str] = None
    ) -> AudioChunk:
        """
        Process incoming audio from a student.

        Converts to standard format and adds to buffer.

        Args:
            audio_data: Raw audio bytes
            source_format: Format of the incoming audio
            participant_id: ID of the speaking participant

        Returns:
            Processed AudioChunk
        """
        timestamp = time.time() * 1000

        # Convert to standard format
        if (source_format.sample_rate != self._standard_format.sample_rate or
            source_format.channels != self._standard_format.channels or
            source_format.sample_width != self._standard_format.sample_width):

            converted = AudioConverter.convert(
                audio_data,
                source_format,
                self._standard_format
            )
        else:
            converted = audio_data

        # Calculate duration
        duration_ms = self._standard_format.bytes_to_duration(len(converted))

        # Add to buffer
        await self._input_buffer.add(converted)

        return AudioChunk(
            data=converted,
            sample_rate=self._standard_format.sample_rate,
            channels=self._standard_format.channels,
            sample_width=self._standard_format.sample_width,
            timestamp_ms=timestamp,
            duration_ms=duration_ms,
            participant_id=participant_id
        )

    async def get_input_audio(self, duration_ms: float) -> Optional[bytes]:
        """
        Get audio from the input buffer.

        Args:
            duration_ms: Duration of audio to retrieve

        Returns:
            Audio bytes or None if insufficient data
        """
        return await self._input_buffer.get(duration_ms)

    async def get_all_input_audio(self) -> bytes:
        """Get all buffered input audio."""
        return await self._input_buffer.get_all()

    async def clear_input_buffer(self) -> None:
        """Clear the input audio buffer."""
        await self._input_buffer.clear()

    async def add_output_audio(self, audio_data: bytes) -> None:
        """
        Add audio to the output buffer (for TTS playback).

        Args:
            audio_data: Audio bytes to add
        """
        await self._output_buffer.add(audio_data)

    async def get_output_audio(self, duration_ms: float) -> Optional[bytes]:
        """
        Get audio from the output buffer for playback.

        Args:
            duration_ms: Duration of audio to retrieve

        Returns:
            Audio bytes or None if insufficient data
        """
        return await self._output_buffer.get(duration_ms)

    async def clear_output_buffer(self) -> None:
        """Clear the output audio buffer."""
        await self._output_buffer.clear()
        logger.debug("Output buffer cleared")

    async def clear_all_buffers(self) -> None:
        """Clear both input and output buffers."""
        await self._input_buffer.clear()
        await self._output_buffer.clear()
        logger.debug("All audio buffers cleared")

    @staticmethod
    def calculate_rms(audio_data: bytes, sample_width: int = 2) -> float:
        """
        Calculate RMS (Root Mean Square) energy of audio.

        Useful for simple energy-based voice activity detection.

        Args:
            audio_data: Audio bytes
            sample_width: Bytes per sample

        Returns:
            RMS value (higher = louder)
        """
        if not audio_data:
            return 0.0

        if sample_width == 2:
            samples = np.frombuffer(audio_data, dtype=np.int16)
        else:
            samples = np.frombuffer(audio_data, dtype=np.int32)

        # Calculate RMS
        rms = np.sqrt(np.mean(samples.astype(np.float64) ** 2))
        return float(rms)

    @staticmethod
    def normalize_audio(
        audio_data: bytes,
        target_db: float = -20.0,
        sample_width: int = 2
    ) -> bytes:
        """
        Normalize audio to a target dB level.

        Args:
            audio_data: Audio bytes
            target_db: Target dB level
            sample_width: Bytes per sample

        Returns:
            Normalized audio bytes
        """
        if not audio_data:
            return audio_data

        if sample_width == 2:
            dtype = np.int16
            max_val = 32767
        else:
            dtype = np.int32
            max_val = 2147483647

        samples = np.frombuffer(audio_data, dtype=dtype).astype(np.float64)

        # Calculate current level
        rms = np.sqrt(np.mean(samples ** 2))
        if rms < 1:
            return audio_data

        current_db = 20 * np.log10(rms / max_val)

        # Calculate gain
        gain_db = target_db - current_db
        gain_linear = 10 ** (gain_db / 20)

        # Apply gain with clipping protection
        normalized = np.clip(samples * gain_linear, -max_val, max_val)

        return normalized.astype(dtype).tobytes()

    def get_stats(self) -> dict:
        """Get processor statistics."""
        return {
            "input_buffer": self._input_buffer.get_stats(),
            "output_buffer": self._output_buffer.get_stats(),
            "format": {
                "sample_rate": self._standard_format.sample_rate,
                "channels": self._standard_format.channels,
                "sample_width": self._standard_format.sample_width
            }
        }
