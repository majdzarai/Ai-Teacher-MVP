"""
Speech processing modules for AI Teacher.

Provides audio processing, STT, and TTS functionality.
"""

from speech.audio_processor import (
    AudioProcessor,
    AudioFormat,
    AudioBuffer,
    AudioConverter,
    AudioResampler
)
from speech.stt_streamer import STTStreamer
from speech.tts_streamer import TTSStreamer

__all__ = [
    "AudioProcessor",
    "AudioFormat",
    "AudioBuffer",
    "AudioConverter",
    "AudioResampler",
    "STTStreamer",
    "TTSStreamer"
]
