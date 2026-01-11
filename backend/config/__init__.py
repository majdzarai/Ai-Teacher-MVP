"""
Configuration module for AI Teacher.

Provides centralized configuration management through pydantic-settings.
"""

from config.settings import (
    Settings,
    LiveKitSettings,
    STTSettings,
    TTSSettings,
    VADSettings,
    AudioSettings,
    BotSettings,
    get_settings
)

__all__ = [
    "Settings",
    "LiveKitSettings",
    "STTSettings",
    "TTSSettings",
    "VADSettings",
    "AudioSettings",
    "BotSettings",
    "get_settings"
]
