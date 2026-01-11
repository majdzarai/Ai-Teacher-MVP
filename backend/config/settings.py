"""
Configuration Settings for AI Teacher Phase 1 - Audio Foundation.

This module manages all environment variables and configuration settings
required for the real-time audio pipeline including:
- LiveKit server connection
- Speech-to-Text (STT) providers
- Text-to-Speech (TTS) providers
- Voice Activity Detection (VAD) parameters
- Audio processing settings

All settings are loaded from environment variables with sensible defaults.
"""

from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Literal, Optional
from functools import lru_cache

# Import Phase 2 settings (no circular dependency - teacher_config doesn't import from settings)
from .teacher_config import LLMSettings, RAGSettings, TeacherBehaviorSettings


class LiveKitSettings(BaseSettings):
    """
    LiveKit WebRTC server configuration.

    LiveKit handles real-time audio/video streaming between
    the AI teacher bot and students in the virtual classroom.
    """

    url: str = Field(
        default="ws://localhost:7880",
        description="LiveKit server WebSocket URL"
    )
    api_key: str = Field(
        default="devkey",
        description="LiveKit API key for authentication"
    )
    api_secret: str = Field(
        default="secret",
        description="LiveKit API secret for token generation"
    )

    class Config:
        env_prefix = "LIVEKIT_"
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


class STTSettings(BaseSettings):
    """
    Speech-to-Text (STT) configuration.

    Supports multiple providers:
    - deepgram: Low latency, streaming support (recommended)
    - whisper: Free, local processing
    - groq: FREE cloud Whisper API (fast & accurate)
    """

    provider: Literal["deepgram", "whisper", "groq"] = Field(
        default="deepgram",
        description="STT provider to use"
    )

    # Deepgram settings
    deepgram_api_key: str = Field(
        default="",
        description="Deepgram API key"
    )
    deepgram_model: str = Field(
        default="nova-2",
        description="Deepgram model for transcription"
    )

    # Whisper settings (local)
    whisper_model: str = Field(
        default="base",
        description="Whisper model size: tiny, base, small, medium, large"
    )

    # Groq Whisper settings (FREE cloud API)
    groq_api_key: str = Field(
        default="",
        description="Groq API key (get free at https://console.groq.com)"
    )
    groq_whisper_model: str = Field(
        default="whisper-large-v3-turbo",
        description="Groq Whisper model: whisper-large-v3, whisper-large-v3-turbo, distil-whisper-large-v3"
    )

    # Common settings
    language: str = Field(
        default="en",
        description="Language code for transcription"
    )

    class Config:
        env_prefix = "STT_"
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


class TTSSettings(BaseSettings):
    """
    Text-to-Speech (TTS) configuration.

    Supports multiple providers:
    - elevenlabs: Highest quality, streaming (recommended)
    - azure: Enterprise grade, fast
    - cartesia: Low latency
    """

    provider: Literal["elevenlabs", "azure", "cartesia"] = Field(
        default="elevenlabs",
        description="TTS provider to use"
    )

    # ElevenLabs settings
    elevenlabs_api_key: str = Field(
        default="",
        description="ElevenLabs API key"
    )
    elevenlabs_voice_id: str = Field(
        default="21m00Tcm4TlvDq8ikWAM",  # Rachel voice
        description="ElevenLabs voice ID"
    )
    elevenlabs_model_id: str = Field(
        default="eleven_turbo_v2",
        description="ElevenLabs model for fast streaming"
    )
    elevenlabs_stability: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Voice stability (0-1)"
    )
    elevenlabs_similarity_boost: float = Field(
        default=0.75,
        ge=0.0,
        le=1.0,
        description="Voice similarity boost (0-1)"
    )

    # Azure settings
    azure_speech_key: str = Field(
        default="",
        description="Azure Speech Services key"
    )
    azure_speech_region: str = Field(
        default="eastus",
        description="Azure region"
    )
    azure_voice_name: str = Field(
        default="en-US-JennyNeural",
        description="Azure voice name"
    )

    # Cartesia settings
    cartesia_api_key: str = Field(
        default="",
        description="Cartesia API key"
    )
    cartesia_voice_id: str = Field(
        default="",
        description="Cartesia voice ID"
    )

    class Config:
        env_prefix = "TTS_"
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


class VADSettings(BaseSettings):
    """
    Voice Activity Detection (VAD) configuration.

    VAD determines when a student is speaking, which is critical for:
    - Triggering Speech-to-Text
    - Detecting interruptions
    - Knowing when to stop listening

    Silero VAD is recommended for accuracy.

    IMPORTANT: Higher thresholds and longer durations reduce false positives
    from background noise but may increase detection latency.
    """

    # Detection thresholds
    threshold: float = Field(
        default=0.6,  # Increased from 0.5 to reduce false positives
        ge=0.0,
        le=1.0,
        description="Speech probability threshold (0-1). Higher = less sensitive."
    )

    # Timing parameters (in milliseconds)
    min_speech_duration_ms: int = Field(
        default=600,  # Increased from 250ms to avoid noise triggers
        ge=50,
        description="Minimum speech duration to trigger detection. Longer = fewer false positives."
    )
    min_silence_duration_ms: int = Field(
        default=500,
        ge=100,
        description="Minimum silence duration to end speech"
    )

    # Padding for smoother transitions
    speech_pad_ms: int = Field(
        default=100,
        ge=0,
        description="Padding added before/after speech segments"
    )

    # Model settings
    use_silero: bool = Field(
        default=True,
        description="Use Silero VAD (True) or energy-based (False)"
    )

    class Config:
        env_prefix = "VAD_"
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


class AudioSettings(BaseSettings):
    """
    Audio processing configuration.

    These settings define the audio format used throughout
    the pipeline. Must be consistent across all components.
    """

    # Audio format
    sample_rate: int = Field(
        default=16000,
        description="Audio sample rate in Hz"
    )
    channels: int = Field(
        default=1,
        description="Number of audio channels (1=mono)"
    )
    sample_width: int = Field(
        default=2,
        description="Sample width in bytes (2=16-bit)"
    )

    # Chunk settings
    chunk_duration_ms: int = Field(
        default=20,
        description="Duration of each audio chunk in ms"
    )

    # Buffer settings
    buffer_size: int = Field(
        default=4096,
        description="Audio buffer size in bytes"
    )
    max_buffer_duration_ms: int = Field(
        default=10000,
        description="Maximum audio buffer duration"
    )

    @property
    def chunk_size(self) -> int:
        """Calculate chunk size in samples based on duration."""
        return int(self.sample_rate * self.chunk_duration_ms / 1000)

    @property
    def bytes_per_second(self) -> int:
        """Calculate bytes per second of audio."""
        return self.sample_rate * self.channels * self.sample_width

    class Config:
        env_prefix = "AUDIO_"
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


class DIDSettings(BaseSettings):
    """
    D-ID Avatar configuration.

    D-ID provides realistic AI avatars with lip-sync and gestures.
    Get your API key at: https://www.d-id.com/

    Streaming API endpoint: https://api.d-id.com/talks/stream
    """

    enabled: bool = Field(
        default=False,
        description="Enable D-ID avatar (requires valid API key)"
    )

    api_key: str = Field(
        default="",
        description="D-ID API key from https://www.d-id.com/"
    )

    avatar_id: str = Field(
        default="ella-presenting-20230119",
        description="D-ID avatar ID. Available avatars: https://docs.d-id.com/reference#avatars"
    )

    # Available avatars (pick one or use custom):
    # - ella-presenting-20230119 (female presenter)
    # - emma-presenting-20220121 (female presenter)
    # - joel-presenting-20220121 (male presenter)
    # - Teacher-F (female teacher)
    # - Teacher-M (male teacher)

    stream_url: str = Field(
        default="https://api.d-id.com/talks/stream",
        description="D-ID streaming API endpoint"
    )

    # Quality settings
    result_video_quality: int = Field(
        default=720,
        ge=360,
        le=1080,
        description="Video quality: 360, 480, 720, or 1080"
    )

    # Avatar behavior
    driver_url: str = Field(
        default="drv://01-default-short/expressions",
        description="Animation driver for expressions and gestures"
    )

    # Connection settings
    connect_timeout_ms: int = Field(
        default=10000,
        ge=1000,
        description="Connection timeout in milliseconds"
    )

    session_timeout_s: int = Field(
        default=300,
        ge=60,
        description="Session timeout in seconds"
    )

    class Config:
        env_prefix = "DID_"
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


class BotSettings(BaseSettings):
    """
    AI Teacher Bot behavior configuration.

    Controls how the bot behaves in the classroom:
    - Response timing
    - Interruption handling
    - Default identity
    """

    # Bot identity
    default_name: str = Field(
        default="AI Teacher",
        description="Default bot display name"
    )

    # Timing
    response_delay_ms: int = Field(
        default=100,
        ge=0,
        description="Delay before starting response"
    )
    max_response_duration_s: int = Field(
        default=20,
        ge=5,
        description="Maximum speech duration before pause"
    )

    # Interruption
    interruption_threshold_ms: int = Field(
        default=100,
        ge=50,
        description="Max time to stop after interruption detected"
    )

    # Reconnection
    max_reconnect_attempts: int = Field(
        default=3,
        ge=1,
        description="Maximum reconnection attempts"
    )
    reconnect_delay_ms: int = Field(
        default=1000,
        ge=100,
        description="Delay between reconnection attempts"
    )

    class Config:
        env_prefix = "BOT_"
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


class Settings(BaseSettings):
    """
    Master configuration class that aggregates all settings.

    Usage:
        settings = get_settings()
        print(settings.livekit.url)
        print(settings.stt.provider)
    """

    # Environment
    environment: Literal["development", "staging", "production"] = Field(
        default="development",
        description="Current environment"
    )
    debug: bool = Field(
        default=True,
        description="Enable debug mode"
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        description="Logging level"
    )

    # Sub-configurations
    livekit: LiveKitSettings = Field(default_factory=LiveKitSettings)
    stt: STTSettings = Field(default_factory=STTSettings)
    tts: TTSSettings = Field(default_factory=TTSSettings)
    vad: VADSettings = Field(default_factory=VADSettings)
    audio: AudioSettings = Field(default_factory=AudioSettings)
    bot: BotSettings = Field(default_factory=BotSettings)
    did: DIDSettings = Field(default_factory=DIDSettings)

    # Phase 2: Teacher Brain configurations
    llm: Optional[LLMSettings] = Field(default_factory=LLMSettings)
    rag: Optional[RAGSettings] = Field(default_factory=RAGSettings)
    teacher_behavior: Optional[TeacherBehaviorSettings] = Field(
        default_factory=TeacherBehaviorSettings
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_nested_delimiter = "__"
        extra = "ignore"  # Allow Phase 2 env vars without error


@lru_cache()
def get_settings() -> Settings:
    """
    Get cached settings instance.

    Uses LRU cache to ensure settings are only loaded once.
    Call this function to access configuration throughout the app.

    Returns:
        Settings: The application settings instance

    Example:
        settings = get_settings()
        if settings.debug:
            print("Running in debug mode")
    """
    return Settings()
