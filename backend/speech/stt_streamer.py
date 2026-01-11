"""
Speech-to-Text (STT) Streaming for AI Teacher Phase 1.

Provides streaming speech-to-text conversion with support for multiple providers:
- Deepgram (recommended for lowest latency)
- AssemblyAI (high accuracy)
- Whisper (local/free)

STT Requirements (from phase1.md):
- Mode: Streaming (not batch)
- Latency: Partial results < 300ms
- Languages: Start with English
- Accuracy: > 90% for clear speech

Usage:
    stt = STTStreamer(settings.stt)
    await stt.start_stream()

    # Feed audio as it arrives
    await stt.send_audio(audio_chunk)

    # Register for transcripts
    stt.on_partial(handle_partial)
    stt.on_final(handle_final)

    await stt.stop_stream()
"""

import asyncio
import time
from typing import Optional, Callable, Awaitable, List
from dataclasses import dataclass
from abc import ABC, abstractmethod

from config.settings import STTSettings, get_settings
from models.enums import TranscriptResult, AudioChunk
from utils.logger import get_logger
from utils.exceptions import STTConnectionError, STTTranscriptionError

logger = get_logger(__name__)


# Callback types
TranscriptCallback = Callable[[TranscriptResult], Awaitable[None]]


class STTProvider(ABC):
    """Abstract base class for STT providers."""

    @abstractmethod
    async def connect(self) -> None:
        """Connect to the STT service."""
        pass

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect from the STT service."""
        pass

    @abstractmethod
    async def send_audio(self, audio_data: bytes) -> None:
        """Send audio data for transcription."""
        pass

    @abstractmethod
    def on_transcript(self, callback: TranscriptCallback) -> None:
        """Register callback for transcription results."""
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """Check if connected to the service."""
        pass


class DeepgramProvider(STTProvider):
    """
    Deepgram STT provider.

    Uses Deepgram's streaming API for real-time transcription.
    Recommended for lowest latency.
    """

    def __init__(self, settings: STTSettings):
        """Initialize Deepgram provider."""
        self._settings = settings
        self._client = None
        self._connection = None
        self._callbacks: List[TranscriptCallback] = []
        self._is_connected = False
        self._stream_start_time: Optional[float] = None

    async def connect(self) -> None:
        """Connect to Deepgram streaming API."""
        try:
            from deepgram import DeepgramClient, LiveTranscriptionEvents, LiveOptions

            # Create Deepgram client
            self._client = DeepgramClient(self._settings.deepgram_api_key)

            # Configure streaming options
            options = LiveOptions(
                model=self._settings.deepgram_model,
                language=self._settings.language,
                encoding="linear16",
                sample_rate=16000,
                channels=1,
                punctuate=True,
                interim_results=True,  # Get partial results
                endpointing=300,  # End of speech detection in ms
                vad_events=True,
            )

            # Create live transcription connection
            self._connection = self._client.listen.live.v("1")

            # Set up event handlers
            @self._connection.on(LiveTranscriptionEvents.Transcript)
            async def on_transcript(_, result, **kwargs):
                await self._handle_transcript(result)

            @self._connection.on(LiveTranscriptionEvents.Error)
            async def on_error(_, error, **kwargs):
                logger.error("Deepgram error", error=str(error))

            # Start the connection
            if await self._connection.start(options):
                self._is_connected = True
                self._stream_start_time = time.time()
                logger.info("Connected to Deepgram")
            else:
                raise STTConnectionError(
                    "Failed to start Deepgram connection",
                    provider="deepgram"
                )

        except ImportError:
            raise STTConnectionError(
                "Deepgram SDK not installed. Install with: pip install deepgram-sdk",
                provider="deepgram"
            )
        except Exception as e:
            self._is_connected = False
            raise STTConnectionError(
                f"Failed to connect to Deepgram: {str(e)}",
                provider="deepgram"
            )

    async def _handle_transcript(self, result) -> None:
        """Handle transcript result from Deepgram."""
        try:
            # Extract transcript from result
            if not result.channel or not result.channel.alternatives:
                return

            alternative = result.channel.alternatives[0]
            transcript = alternative.transcript

            if not transcript:
                return

            # Determine if this is final
            is_final = result.is_final

            # Calculate timing
            current_time = time.time() * 1000
            start_time = (self._stream_start_time or 0) * 1000

            # Create result object
            result_obj = TranscriptResult(
                text=transcript,
                is_final=is_final,
                confidence=alternative.confidence if hasattr(alternative, 'confidence') else 0.9,
                start_time_ms=start_time,
                end_time_ms=current_time,
                language=self._settings.language
            )

            # Notify callbacks
            for callback in self._callbacks:
                try:
                    await callback(result_obj)
                except Exception as e:
                    logger.error("Error in transcript callback", error=str(e))

        except Exception as e:
            logger.error("Error processing Deepgram transcript", error=str(e))

    async def disconnect(self) -> None:
        """Disconnect from Deepgram."""
        if self._connection:
            try:
                await self._connection.finish()
            except Exception as e:
                logger.error("Error disconnecting from Deepgram", error=str(e))

        self._is_connected = False
        self._connection = None
        logger.info("Disconnected from Deepgram")

    async def send_audio(self, audio_data: bytes) -> None:
        """Send audio data to Deepgram."""
        if not self._is_connected or not self._connection:
            return

        try:
            await self._connection.send(audio_data)
        except Exception as e:
            logger.error("Error sending audio to Deepgram", error=str(e))

    def on_transcript(self, callback: TranscriptCallback) -> None:
        """Register callback for transcription results."""
        self._callbacks.append(callback)

    def is_connected(self) -> bool:
        """Check if connected to Deepgram."""
        return self._is_connected


class WhisperProvider(STTProvider):
    """
    Local Whisper STT provider.

    Uses faster-whisper (CTranslate2) for 4x faster transcription.
    Falls back to OpenAI Whisper if faster-whisper not available.
    """

    def __init__(self, settings: STTSettings):
        """Initialize Whisper provider."""
        self._settings = settings
        self._model = None
        self._callbacks: List[TranscriptCallback] = []
        self._is_connected = False
        self._audio_buffer: bytes = b""
        self._buffer_duration_ms = 0
        self._min_buffer_ms = 500  # Reduced from 1000ms for faster response
        self._process_task: Optional[asyncio.Task] = None
        self._running = False
        self._use_faster_whisper = False

    async def connect(self) -> None:
        """Load Whisper model (faster-whisper preferred)."""
        # Try faster-whisper first (4x faster)
        try:
            from faster_whisper import WhisperModel

            logger.info(
                "Loading faster-whisper model",
                model=self._settings.whisper_model
            )

            # Use CPU with int8 for speed
            self._model = WhisperModel(
                self._settings.whisper_model,
                device="cpu",
                compute_type="int8"
            )
            self._use_faster_whisper = True
            self._is_connected = True
            self._running = True

            logger.info("faster-whisper model loaded (4x faster!)")
            return

        except ImportError:
            logger.info("faster-whisper not installed, trying openai-whisper")

        # Fall back to regular Whisper
        try:
            import whisper

            logger.info(
                "Loading Whisper model",
                model=self._settings.whisper_model
            )

            self._model = whisper.load_model(self._settings.whisper_model)
            self._use_faster_whisper = False
            self._is_connected = True
            self._running = True

            logger.info("Whisper model loaded")

        except ImportError:
            raise STTConnectionError(
                "No Whisper installed. Install with: pip install faster-whisper",
                provider="whisper"
            )
        except Exception as e:
            self._is_connected = False
            raise STTConnectionError(
                f"Failed to load Whisper model: {str(e)}",
                provider="whisper"
            )

    async def disconnect(self) -> None:
        """Unload Whisper model."""
        self._running = False
        if self._process_task:
            self._process_task.cancel()
            try:
                await self._process_task
            except asyncio.CancelledError:
                pass

        self._model = None
        self._is_connected = False
        self._audio_buffer = b""
        logger.info("Whisper disconnected")

    async def send_audio(self, audio_data: bytes) -> None:
        """Buffer audio for Whisper processing."""
        if not self._is_connected:
            return

        self._audio_buffer += audio_data

        # Calculate buffer duration (assuming 16kHz, 16-bit mono)
        buffer_samples = len(self._audio_buffer) // 2
        self._buffer_duration_ms = (buffer_samples / 16000) * 1000

        # Process when buffer reaches threshold
        if self._buffer_duration_ms >= self._min_buffer_ms:
            await self._process_buffer()

    async def _process_buffer(self) -> None:
        """Process buffered audio with Whisper."""
        if not self._model or not self._audio_buffer:
            return

        audio_to_process = self._audio_buffer
        self._audio_buffer = b""
        self._buffer_duration_ms = 0

        try:
            import numpy as np

            # Convert bytes to float32 array
            audio_array = np.frombuffer(audio_to_process, dtype=np.int16)
            audio_float = audio_array.astype(np.float32) / 32768.0

            loop = asyncio.get_event_loop()

            if self._use_faster_whisper:
                # faster-whisper: direct numpy input, much faster
                # Note: vad_filter=False because we use Silero VAD separately
                result = await loop.run_in_executor(
                    None,
                    lambda: list(self._model.transcribe(
                        audio_float,
                        language="en",
                        beam_size=1,  # Faster
                        vad_filter=False,  # Disabled - we use Silero VAD
                        without_timestamps=True  # Faster
                    )[0])
                )

                # Combine segments
                text = " ".join([seg.text for seg in result]).strip()

            else:
                # Regular Whisper: needs temp file
                import tempfile
                import wave
                import os

                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                    temp_path = f.name
                    with wave.open(temp_path, 'wb') as wav:
                        wav.setnchannels(1)
                        wav.setsampwidth(2)
                        wav.setframerate(16000)
                        wav.writeframes(audio_to_process)

                result = await loop.run_in_executor(
                    None,
                    lambda: self._model.transcribe(temp_path, language="en")
                )

                os.unlink(temp_path)
                text = result.get("text", "").strip()

            if text:
                transcript = TranscriptResult(
                    text=text,
                    is_final=True,
                    confidence=0.85,
                    start_time_ms=time.time() * 1000 - len(audio_to_process) / 32,
                    end_time_ms=time.time() * 1000,
                    language="en"
                )

                for callback in self._callbacks:
                    try:
                        await callback(transcript)
                    except Exception as e:
                        logger.error("Error in Whisper callback", error=str(e))

        except Exception as e:
            logger.error("Error processing Whisper transcription", error=str(e))

    def on_transcript(self, callback: TranscriptCallback) -> None:
        """Register callback for transcription results."""
        self._callbacks.append(callback)

    def is_connected(self) -> bool:
        """Check if Whisper model is loaded."""
        return self._is_connected


class MockSTTProvider(STTProvider):
    """
    Mock STT provider for testing.

    Returns predefined transcripts for testing the pipeline
    without requiring actual STT services.
    """

    def __init__(self, settings: STTSettings):
        """Initialize mock provider."""
        self._callbacks: List[TranscriptCallback] = []
        self._is_connected = False
        self._audio_received = 0

    async def connect(self) -> None:
        """Simulate connection."""
        self._is_connected = True
        logger.info("Mock STT connected")

    async def disconnect(self) -> None:
        """Simulate disconnection."""
        self._is_connected = False
        logger.info("Mock STT disconnected")

    async def send_audio(self, audio_data: bytes) -> None:
        """Simulate receiving audio and generating transcript."""
        if not self._is_connected:
            return

        self._audio_received += len(audio_data)

        # Generate mock transcript every 2 seconds of audio
        # (16kHz * 2 bytes * 2 seconds = 64000 bytes)
        if self._audio_received >= 32000:
            self._audio_received = 0

            transcript = TranscriptResult(
                text="This is a mock transcript for testing purposes.",
                is_final=True,
                confidence=0.95,
                start_time_ms=time.time() * 1000 - 2000,
                end_time_ms=time.time() * 1000,
                language="en"
            )

            for callback in self._callbacks:
                try:
                    await callback(transcript)
                except Exception as e:
                    logger.error("Error in mock STT callback", error=str(e))

    def on_transcript(self, callback: TranscriptCallback) -> None:
        """Register callback."""
        self._callbacks.append(callback)

    def is_connected(self) -> bool:
        """Check connection status."""
        return self._is_connected


class GroqWhisperProvider(STTProvider):
    """
    Groq Whisper API STT provider.

    Uses Groq's cloud-hosted Whisper API for fast, accurate transcription.
    Groq offers FREE Whisper API with excellent speed using their LPU inference.

    Benefits:
    - Faster than local Whisper (Groq LPUs)
    - Higher accuracy (larger models available)
    - FREE tier with generous limits
    - No local GPU/CPU required
    """

    def __init__(self, settings: STTSettings):
        """Initialize Groq Whisper provider."""
        self._settings = settings
        self._client = None
        self._callbacks: List[TranscriptCallback] = []
        self._is_connected = False
        self._audio_buffer: bytes = b""
        self._buffer_duration_ms = 0
        self._min_buffer_ms = 500  # Process every 500ms of audio
        self._process_task: Optional[asyncio.Task] = None
        self._running = False
        self._last_transcript_time = 0
        self._min_gap_ms = 1000  # Minimum 1 second between transcripts

    async def connect(self) -> None:
        """Initialize Groq client."""
        try:
            import httpx

            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(30.0),
                base_url="https://api.groq.com"
            )

            # Test the API key
            if not self._settings.groq_api_key:
                raise STTConnectionError(
                    "Groq API key not set. Set STT_GROQ_API_KEY in .env",
                    provider="groq"
                )

            self._is_connected = True
            self._running = True

            logger.info(
                "Connected to Groq Whisper API",
                model=self._settings.groq_whisper_model
            )

        except ImportError:
            raise STTConnectionError(
                "httpx not installed. Install with: pip install httpx",
                provider="groq"
            )
        except Exception as e:
            self._is_connected = False
            raise STTConnectionError(
                f"Failed to connect to Groq: {str(e)}",
                provider="groq"
            )

    async def disconnect(self) -> None:
        """Close Groq client."""
        self._running = False
        if self._process_task:
            self._process_task.cancel()
            try:
                await self._process_task
            except asyncio.CancelledError:
                pass

        if self._client:
            await self._client.aclose()
            self._client = None

        self._is_connected = False
        self._audio_buffer = b""
        logger.info("Disconnected from Groq Whisper")

    async def send_audio(self, audio_data: bytes) -> None:
        """Buffer audio for Groq processing."""
        if not self._is_connected:
            return

        self._audio_buffer += audio_data

        # Calculate buffer duration (assuming 16kHz, 16-bit mono)
        buffer_samples = len(self._audio_buffer) // 2
        self._buffer_duration_ms = (buffer_samples / 16000) * 1000

        # Process when buffer reaches threshold
        if self._buffer_duration_ms >= self._min_buffer_ms:
            await self._process_buffer()

    async def _process_buffer(self) -> None:
        """Process buffered audio with Groq Whisper API."""
        if not self._client or not self._audio_buffer:
            return

        # Check minimum time gap between transcripts
        current_time = time.time() * 1000
        if current_time - self._last_transcript_time < self._min_gap_ms:
            return  # Too soon, skip this buffer

        audio_to_process = self._audio_buffer
        self._audio_buffer = b""
        self._buffer_duration_ms = 0

        try:
            # Prepare multipart form data with file
            import io

            # Create a proper WAV file in memory
            import wave
            import struct

            wav_buffer = io.BytesIO()

            with wave.open(wav_buffer, 'wb') as wav:
                wav.setnchannels(1)  # Mono
                wav.setsampwidth(2)  # 16-bit
                wav.setframerate(16000)  # 16kHz
                wav.writeframes(audio_to_process)

            wav_buffer.seek(0)
            audio_file = wav_buffer.read()

            # Prepare multipart form data
            files = {
                'file': ('audio.wav', audio_file, 'audio/wav')
            }

            data = {
                'model': self._settings.groq_whisper_model,
                'language': self._settings.language,
                'response_format': 'verbose_json',
                'temperature': '0.0'
            }

            # Call Groq Whisper API with multipart/form-data
            response = await self._client.post(
                "/openai/v1/audio/transcriptions",
                headers={
                    "Authorization": f"Bearer {self._settings.groq_api_key}"
                },
                files=files,
                data=data,
                timeout=30.0
            )

            if response.status_code != 200:
                logger.error(
                    "Groq API error",
                    status=response.status_code,
                    error=response.text[:200]
                )
                return

            result = response.json()
            text = result.get("text", "").strip()

            if not text:
                return

            # Update last transcript time
            self._last_transcript_time = current_time

            # Create transcript result
            start_time = result.get("segments", [{}])[0].get("start", 0) * 1000
            end_time = result.get("segments", [{}])[0].get("end", 0) * 1000

            transcript = TranscriptResult(
                text=text,
                is_final=True,
                confidence=0.95,  # Groq Whisper is typically very accurate
                start_time_ms=current_time - (len(audio_to_process) / 32),
                end_time_ms=current_time,
                language=self._settings.language
            )

            # Notify callbacks
            for callback in self._callbacks:
                try:
                    await callback(transcript)
                except Exception as e:
                    logger.error("Error in Groq callback", error=str(e))

        except Exception as e:
            logger.error("Error processing Groq transcription", error=str(e))

    def on_transcript(self, callback: TranscriptCallback) -> None:
        """Register callback for transcription results."""
        self._callbacks.append(callback)

    def is_connected(self) -> bool:
        """Check if connected to Groq."""
        return self._is_connected


class STTStreamer:
    """
    Main STT streaming interface for the AI Teacher.

    Provides a unified interface for streaming speech-to-text
    regardless of the underlying provider.
    """

    def __init__(self, settings: Optional[STTSettings] = None):
        """
        Initialize the STT streamer.

        Args:
            settings: STT configuration (uses defaults if None)
        """
        self._settings = settings or get_settings().stt
        self._provider: Optional[STTProvider] = None

        # Callbacks
        self._on_partial: List[TranscriptCallback] = []
        self._on_final: List[TranscriptCallback] = []

        # Statistics
        self._total_audio_sent_bytes = 0
        self._total_transcripts = 0
        self._session_start: Optional[float] = None

        logger.info(
            "STTStreamer initialized",
            provider=self._settings.provider
        )

    async def start_stream(self) -> None:
        """
        Start the STT streaming session.

        Creates provider and establishes connection.
        Fails fast if provider is misconfigured.
        """
        # Create provider based on settings - no fallback to mock
        if self._settings.provider == "deepgram":
            if not self._settings.deepgram_api_key:
                raise STTConnectionError(
                    "STT_PROVIDER=deepgram but STT_DEEPGRAM_API_KEY is not set",
                    provider="deepgram"
                )
            self._provider = DeepgramProvider(self._settings)
            logger.info("STT using Deepgram provider", model=self._settings.deepgram_model)
        elif self._settings.provider == "whisper":
            self._provider = WhisperProvider(self._settings)
            logger.info("STT using Whisper provider", model=self._settings.whisper_model)
        elif self._settings.provider == "groq":
            if not self._settings.groq_api_key:
                raise STTConnectionError(
                    "STT_PROVIDER=groq but STT_GROQ_API_KEY is not set",
                    provider="groq"
                )
            self._provider = GroqWhisperProvider(self._settings)
            logger.info("STT using Groq Whisper provider", model=self._settings.groq_whisper_model)
        else:
            # Fail fast for unsupported providers
            raise STTConnectionError(
                f"Unsupported STT provider: '{self._settings.provider}'. "
                f"Supported: deepgram, whisper, groq",
                provider=self._settings.provider
            )

        # Register internal handler
        self._provider.on_transcript(self._handle_transcript)

        # Connect
        await self._provider.connect()
        self._session_start = time.time()

        logger.info("STT stream started", provider=self._settings.provider)

    async def stop_stream(self) -> None:
        """Stop the STT streaming session."""
        if self._provider:
            await self._provider.disconnect()
            self._provider = None

        self._session_start = None
        logger.info(
            "STT stream stopped",
            total_audio_bytes=self._total_audio_sent_bytes,
            total_transcripts=self._total_transcripts
        )

    async def send_audio(self, audio_data: bytes) -> None:
        """
        Send audio data for transcription.

        Args:
            audio_data: Raw audio bytes (16kHz, 16-bit, mono)
        """
        if not self._provider or not self._provider.is_connected():
            return

        self._total_audio_sent_bytes += len(audio_data)
        await self._provider.send_audio(audio_data)

    async def send_chunk(self, chunk: AudioChunk) -> None:
        """
        Send an AudioChunk for transcription.

        Args:
            chunk: The audio chunk to transcribe
        """
        await self.send_audio(chunk.data)

    async def _handle_transcript(self, result: TranscriptResult) -> None:
        """Handle transcript from provider."""
        self._total_transcripts += 1

        if result.is_final:
            logger.info(
                "Final transcript",
                text=result.text[:50] + "..." if len(result.text) > 50 else result.text,
                confidence=result.confidence
            )
            for callback in self._on_final:
                try:
                    await callback(result)
                except Exception as e:
                    logger.error("Error in final transcript callback", error=str(e))
        else:
            logger.debug("Partial transcript", text=result.text[:30])
            for callback in self._on_partial:
                try:
                    await callback(result)
                except Exception as e:
                    logger.error("Error in partial transcript callback", error=str(e))

    def on_partial(self, callback: TranscriptCallback) -> None:
        """Register callback for partial transcripts."""
        self._on_partial.append(callback)

    def on_final(self, callback: TranscriptCallback) -> None:
        """Register callback for final transcripts."""
        self._on_final.append(callback)

    @property
    def is_streaming(self) -> bool:
        """Check if currently streaming."""
        return self._provider is not None and self._provider.is_connected()

    def get_stats(self) -> dict:
        """Get STT statistics."""
        return {
            "provider": self._settings.provider,
            "is_streaming": self.is_streaming,
            "total_audio_sent_bytes": self._total_audio_sent_bytes,
            "total_transcripts": self._total_transcripts,
            "session_duration_s": (
                time.time() - self._session_start
                if self._session_start else 0
            )
        }
