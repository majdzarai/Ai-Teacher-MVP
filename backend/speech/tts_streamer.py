"""
Text-to-Speech (TTS) Streaming for AI Teacher Phase 1.

Provides streaming text-to-speech synthesis with support for:
- ElevenLabs (highest quality, streaming - recommended)
- Azure TTS (enterprise grade)
- Cartesia (low latency)

TTS Requirements (from phase1.md):
- Mode: Streaming (not batch)
- First byte latency: < 300ms
- Voice quality: Natural, not robotic
- Interruption: Must be stoppable mid-word

Usage:
    tts = TTSStreamer(settings.tts)

    async for chunk in tts.synthesize("Hello, how are you?"):
        # Stream audio to LiveKit
        await publish_audio(chunk)

        # Check for interruption
        if interrupted:
            await tts.stop()
            break
"""

import asyncio
import time
from typing import Optional, AsyncGenerator, List, Callable, Awaitable
from dataclasses import dataclass
from abc import ABC, abstractmethod

from config.settings import TTSSettings, get_settings
from models.enums import TTSChunk
from utils.logger import get_logger
from utils.exceptions import TTSConnectionError, TTSSynthesisError, TTSInterruptedError, ConfigurationError

logger = get_logger(__name__)


# Callback type for audio chunks
AudioChunkCallback = Callable[[bytes], Awaitable[None]]


class TTSProvider(ABC):
    """Abstract base class for TTS providers."""

    @abstractmethod
    async def synthesize(
        self,
        text: str
    ) -> AsyncGenerator[bytes, None]:
        """Synthesize text to audio, yielding chunks."""
        pass

    @abstractmethod
    async def stop(self) -> None:
        """Stop current synthesis."""
        pass

    @abstractmethod
    def is_synthesizing(self) -> bool:
        """Check if currently synthesizing."""
        pass


class ElevenLabsProvider(TTSProvider):
    """
    ElevenLabs TTS provider.

    Uses ElevenLabs streaming API for high-quality voice synthesis.
    Recommended for natural-sounding speech.
    """

    def __init__(self, settings: TTSSettings):
        """Initialize ElevenLabs provider."""
        self._settings = settings
        self._client = None
        self._is_synthesizing = False
        self._should_stop = False

    async def synthesize(
        self,
        text: str
    ) -> AsyncGenerator[bytes, None]:
        """Synthesize text using ElevenLabs streaming API."""
        try:
            from elevenlabs import ElevenLabs

            self._is_synthesizing = True
            self._should_stop = False

            # Create client
            client = ElevenLabs(api_key=self._settings.elevenlabs_api_key)

            # Generate streaming audio
            audio_stream = client.text_to_speech.convert(
                voice_id=self._settings.elevenlabs_voice_id,
                text=text,
                model_id=self._settings.elevenlabs_model_id,
                voice_settings={
                    "stability": self._settings.elevenlabs_stability,
                    "similarity_boost": self._settings.elevenlabs_similarity_boost
                },
                output_format="pcm_16000"  # 16kHz 16-bit PCM
            )

            # Yield chunks as they arrive
            for chunk in audio_stream:
                if self._should_stop:
                    logger.debug("ElevenLabs synthesis stopped by request")
                    break

                if chunk:
                    yield chunk

        except ImportError:
            raise TTSSynthesisError(
                "ElevenLabs SDK not installed. Install with: pip install elevenlabs",
                provider="elevenlabs"
            )
        except Exception as e:
            if not self._should_stop:
                logger.error("ElevenLabs synthesis error", error=str(e))
                raise TTSSynthesisError(
                    f"Synthesis failed: {str(e)}",
                    provider="elevenlabs"
                )
        finally:
            self._is_synthesizing = False

    async def stop(self) -> None:
        """Stop current synthesis."""
        self._should_stop = True
        logger.debug("ElevenLabs stop requested")

    def is_synthesizing(self) -> bool:
        """Check if currently synthesizing."""
        return self._is_synthesizing


class MockTTSProvider(TTSProvider):
    """
    Mock TTS provider for testing.

    Generates silence or beep tones for testing the pipeline
    without requiring actual TTS services.
    """

    def __init__(self, settings: TTSSettings):
        """Initialize mock provider."""
        self._is_synthesizing = False
        self._should_stop = False

    async def synthesize(
        self,
        text: str
    ) -> AsyncGenerator[bytes, None]:
        """Generate mock audio (silence with timing)."""
        import numpy as np

        self._is_synthesizing = True
        self._should_stop = False

        # Generate ~100ms chunks of audio
        sample_rate = 16000
        chunk_duration_ms = 100
        samples_per_chunk = int(sample_rate * chunk_duration_ms / 1000)

        # Estimate speech duration (roughly 150ms per character)
        total_duration_ms = len(text) * 150
        num_chunks = max(1, int(total_duration_ms / chunk_duration_ms))

        logger.debug(
            "Mock TTS generating",
            text_length=len(text),
            duration_ms=total_duration_ms,
            chunks=num_chunks
        )

        for i in range(num_chunks):
            if self._should_stop:
                logger.debug("Mock TTS stopped by request")
                break

            # Generate low-volume noise (sounds more natural than silence)
            audio = np.random.randint(
                -100, 100,
                samples_per_chunk,
                dtype=np.int16
            )

            yield audio.tobytes()

            # Simulate processing time
            await asyncio.sleep(chunk_duration_ms / 1000 * 0.5)

        self._is_synthesizing = False

    async def stop(self) -> None:
        """Stop synthesis."""
        self._should_stop = True

    def is_synthesizing(self) -> bool:
        """Check if synthesizing."""
        return self._is_synthesizing


class TTSStreamer:
    """
    Main TTS streaming interface for the AI Teacher.

    Manages streaming text-to-speech synthesis with:
    - Provider abstraction (ElevenLabs, Azure, etc.)
    - Interruption support
    - Audio chunk buffering
    - Statistics tracking
    """

    def __init__(self, settings: Optional[TTSSettings] = None):
        """
        Initialize the TTS streamer.

        Args:
            settings: TTS configuration (uses defaults if None)
        """
        self._settings = settings or get_settings().tts
        self._provider: Optional[TTSProvider] = None

        # State
        self._current_text: Optional[str] = None
        self._is_playing = False
        self._was_interrupted = False

        # Audio tracking
        self._chunks_generated = 0
        self._bytes_generated = 0
        self._current_chunk_index = 0

        # Callbacks for audio chunks
        self._audio_callbacks: List[AudioChunkCallback] = []

        # Initialize provider
        self._init_provider()

        logger.info(
            "TTSStreamer initialized",
            provider=self._settings.provider
        )

    def _init_provider(self) -> None:
        """
        Initialize the TTS provider based on settings.

        Fails fast if provider is misconfigured - no silent fallback to mock.
        """
        if self._settings.provider == "elevenlabs":
            if not self._settings.elevenlabs_api_key:
                raise ConfigurationError(
                    "TTS_PROVIDER=elevenlabs but TTS_ELEVENLABS_API_KEY is not set",
                    setting_name="TTS_ELEVENLABS_API_KEY"
                )
            self._provider = ElevenLabsProvider(self._settings)
            logger.info(
                "TTS using ElevenLabs provider",
                voice_id=self._settings.elevenlabs_voice_id,
                model=self._settings.elevenlabs_model_id
            )
        elif self._settings.provider == "azure":
            if not self._settings.azure_speech_key:
                raise ConfigurationError(
                    "TTS_PROVIDER=azure but TTS_AZURE_SPEECH_KEY is not set",
                    setting_name="TTS_AZURE_SPEECH_KEY"
                )
            # Azure provider not implemented yet
            raise ConfigurationError(
                "Azure TTS provider not yet implemented",
                setting_name="TTS_PROVIDER"
            )
        elif self._settings.provider == "cartesia":
            if not self._settings.cartesia_api_key:
                raise ConfigurationError(
                    "TTS_PROVIDER=cartesia but TTS_CARTESIA_API_KEY is not set",
                    setting_name="TTS_CARTESIA_API_KEY"
                )
            # Cartesia provider not implemented yet
            raise ConfigurationError(
                "Cartesia TTS provider not yet implemented",
                setting_name="TTS_PROVIDER"
            )
        else:
            raise ConfigurationError(
                f"Unsupported TTS provider: '{self._settings.provider}'. "
                f"Supported: elevenlabs, azure, cartesia",
                setting_name="TTS_PROVIDER"
            )

    def on_audio_chunk(self, callback: AudioChunkCallback) -> None:
        """
        Register callback for audio chunks.

        The callback will be called for each generated audio chunk.
        Useful for streaming to LiveKit.

        Args:
            callback: Async function that receives audio bytes
        """
        self._audio_callbacks.append(callback)

    async def synthesize(
        self,
        text: str
    ) -> AsyncGenerator[TTSChunk, None]:
        """
        Synthesize text to speech, yielding audio chunks.

        This is an async generator that yields audio chunks as they
        are generated. It can be interrupted at any time.

        Args:
            text: The text to synthesize

        Yields:
            TTSChunk: Audio chunks with metadata

        Example:
            async for chunk in tts.synthesize("Hello!"):
                await publish_audio(chunk.audio_data)
                if interrupted:
                    await tts.stop()
                    break
        """
        if not text or not text.strip():
            logger.warning("Empty text provided to TTS")
            return

        self._current_text = text
        self._is_playing = True
        self._was_interrupted = False
        self._current_chunk_index = 0

        start_time = time.time()

        logger.info(
            "Starting TTS synthesis",
            text_length=len(text),
            text_preview=text[:50] + "..." if len(text) > 50 else text
        )

        try:
            async for audio_bytes in self._provider.synthesize(text):
                if self._was_interrupted:
                    break

                self._chunks_generated += 1
                self._bytes_generated += len(audio_bytes)

                # Calculate chunk duration (16kHz, 16-bit = 32000 bytes/sec)
                duration_ms = (len(audio_bytes) / 32000) * 1000

                chunk = TTSChunk(
                    audio_data=audio_bytes,
                    chunk_index=self._current_chunk_index,
                    is_last=False,  # Will be set on final chunk
                    text_segment=text,  # Full text for now
                    duration_ms=duration_ms
                )

                self._current_chunk_index += 1

                # Notify callbacks
                for callback in self._audio_callbacks:
                    try:
                        await callback(audio_bytes)
                    except Exception as e:
                        logger.error("Error in TTS audio callback", error=str(e))

                yield chunk

            # Mark final chunk if we completed normally
            if not self._was_interrupted:
                elapsed_ms = (time.time() - start_time) * 1000
                logger.info(
                    "TTS synthesis completed",
                    chunks=self._current_chunk_index,
                    bytes=self._bytes_generated,
                    elapsed_ms=elapsed_ms
                )

        except TTSSynthesisError:
            raise
        except Exception as e:
            if not self._was_interrupted:
                logger.error("TTS synthesis error", error=str(e))
                raise TTSSynthesisError(
                    f"Synthesis failed: {str(e)}",
                    provider=self._settings.provider
                )
        finally:
            self._is_playing = False
            self._current_text = None

    async def synthesize_and_collect(self, text: str) -> bytes:
        """
        Synthesize text and collect all audio into a single buffer.

        Useful when you need the complete audio before streaming.

        Args:
            text: The text to synthesize

        Returns:
            Complete audio as bytes
        """
        audio_buffer = bytearray()

        async for chunk in self.synthesize(text):
            audio_buffer.extend(chunk.audio_data)

        return bytes(audio_buffer)

    async def stop(self) -> float:
        """
        Stop current synthesis immediately.

        This is called when the student interrupts. Must be fast (<100ms).

        Returns:
            Duration of audio that was played before stopping (in ms)
        """
        if not self._is_playing:
            return 0.0

        self._was_interrupted = True

        if self._provider:
            await self._provider.stop()

        # Calculate how much audio was played
        # Assuming ~100ms per chunk on average
        played_duration_ms = self._current_chunk_index * 100

        logger.info(
            "TTS stopped by interruption",
            chunks_played=self._current_chunk_index,
            estimated_duration_ms=played_duration_ms
        )

        self._is_playing = False
        self._current_text = None

        return played_duration_ms

    @property
    def is_playing(self) -> bool:
        """Check if TTS is currently playing/synthesizing."""
        return self._is_playing

    @property
    def was_interrupted(self) -> bool:
        """Check if last synthesis was interrupted."""
        return self._was_interrupted

    @property
    def current_text(self) -> Optional[str]:
        """Get the text currently being synthesized."""
        return self._current_text

    def get_remaining_text(self) -> str:
        """
        Get the text that wasn't spoken due to interruption.

        Useful for logging and potential continuation.

        Returns:
            Remaining text or empty string
        """
        if not self._current_text:
            return ""

        # Estimate how much was spoken based on chunks
        # This is approximate - real implementation would track word boundaries
        chars_per_chunk = len(self._current_text) / max(1, self._chunks_generated)
        chars_spoken = int(self._current_chunk_index * chars_per_chunk)

        return self._current_text[chars_spoken:]

    def reset_stats(self) -> None:
        """Reset synthesis statistics."""
        self._chunks_generated = 0
        self._bytes_generated = 0

    def get_stats(self) -> dict:
        """Get TTS statistics."""
        return {
            "provider": self._settings.provider,
            "is_playing": self._is_playing,
            "was_interrupted": self._was_interrupted,
            "chunks_generated": self._chunks_generated,
            "bytes_generated": self._bytes_generated,
            "current_chunk_index": self._current_chunk_index
        }
