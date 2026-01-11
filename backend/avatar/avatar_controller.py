"""
Avatar Controller - Manages AI Teacher avatar streaming.

This controller sits between the TTS system and D-ID streaming,
coordinating when to show the avatar speaking.
"""

import asyncio
import time
from typing import Optional

from avatar.did_client import DIDStreamClient, DIDStreamError, AudioChunk, VideoFrame
from config.settings import DIDSettings, get_settings
from utils.logger import get_logger

logger = get_logger(__name__)


class AvatarController:
    """Controller for AI Teacher avatar."""

    def __init__(self, settings: DIDSettings):
        """Initialize avatar controller."""
        self._settings = settings
        self._client = DIDStreamClient(settings)

        # State
        self._is_running = False
        self._is_speaking = False
        self._current_talk_id: Optional[str] = None

        # Stats
        self._total_utterances = 0
        self._total_frames_published = 0

        # Set up frame callback
        self._client.on_frame(self._on_video_frame)

        logger.info(
            "AvatarController initialized",
            enabled=settings.enabled,
            avatar_id=settings.avatar_id
        )

    @property
    def is_enabled(self) -> bool:
        """Check if avatar is enabled."""
        return self._settings.enabled

    @property
    def is_speaking(self) -> bool:
        """Check if avatar is currently speaking."""
        return self._is_speaking

    async def start(self, room: Optional[object] = None) -> None:
        """Start avatar controller."""
        if not self._settings.enabled:
            logger.info("Avatar disabled in settings, skipping")
            return

        if self._is_running:
            logger.warning("Avatar controller already running")
            return

        try:
            # Connect to D-ID
            if self._settings.api_key:
                await self._client.connect()

            self._is_running = True
            logger.info("Avatar controller started", avatar_id=self._settings.avatar_id)

        except DIDStreamError as e:
            logger.error(f"Failed to start D-ID client: {e}")
            self._is_running = False

    async def stop(self) -> None:
        """Stop avatar controller."""
        if not self._is_running:
            return

        logger.info("Stopping avatar controller")
        self._is_running = False

        if self._is_speaking:
            await self.stop_speaking()

        await self._client.disconnect()

        logger.info(
            "Avatar controller stopped",
            total_utterances=self._total_utterances,
            total_frames=self._total_frames_published
        )

    async def speak(self, text: str, audio_url: Optional[str] = None) -> None:
        """Start avatar speaking with text."""
        if not self._is_running or not self._client.is_connected:
            logger.debug("Avatar not available, skipping speak")
            return

        if self._is_speaking:
            await self.stop_speaking()

        try:
            self._current_talk_id = await self._client.start_talk(text, audio_url)
            self._is_speaking = True
            self._total_utterances += 1

            logger.info("Avatar started speaking", talk_id=self._current_talk_id)

        except DIDStreamError as e:
            logger.error(f"Failed to start avatar speech: {e}")
            self._is_speaking = False

    async def stop_speaking(self) -> None:
        """Stop avatar speaking."""
        if not self._is_speaking:
            return

        try:
            await self._client.stop_talk()
            self._is_speaking = False
            logger.info("Avatar stopped speaking", talk_id=self._current_talk_id)
        except DIDStreamError as e:
            logger.error(f"Failed to stop avatar speech: {e}")
            self._is_speaking = False

    async def _on_video_frame(self, frame: VideoFrame) -> None:
        """Handle incoming video frame from D-ID."""
        if not self._is_running:
            return
        self._total_frames_published += 1

    def get_stats(self) -> dict:
        """Get controller statistics."""
        return {
            "enabled": self._settings.enabled,
            "running": self._is_running,
            "speaking": self._is_speaking,
            "total_utterances": self._total_utterances,
            "total_frames_published": self._total_frames_published,
            "current_talk_id": self._current_talk_id
        }
