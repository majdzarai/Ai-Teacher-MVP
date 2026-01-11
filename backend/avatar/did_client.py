"""
D-ID Streaming Client for AI Teacher Avatar.

Connects to D-ID's streaming API to generate realistic talking head videos
with lip-sync and gestures in real-time.

D-ID API docs: https://docs.d-id.com/
"""

import asyncio
import json
import time
import uuid
from typing import Optional, AsyncIterator, Callable
from dataclasses import dataclass

import websockets
from websockets.exceptions import ConnectionClosed, ConnectionClosedError

from config.settings import DIDSettings
from utils.logger import get_logger

logger = get_logger(__name__)


@dataclass
class DIDStreamConfig:
    """Configuration for D-ID stream."""
    avatar_id: str
    """D-ID avatar ID to use"""

    quality: int = 720
    """Video quality: 360, 480, 720, 1080"""

    driver_url: str = "drv://01-default-short/expressions"
    """Animation driver for expressions"""

    stream_url: str = "https://api.d-id.com/talks/stream"
    """D-ID streaming endpoint"""


@dataclass
class VideoFrame:
    """A single video frame from D-ID."""
    data: bytes
    """Frame data (JPEG or H.264)"""

    frame_index: int
    """Frame number"""

    timestamp: float
    """Frame timestamp"""

    is_end_of_sequence: bool = False
    """True if this is the last frame of the current utterance"""


@dataclass
class AudioChunk:
    """Audio chunk for sending to D-ID."""
    data: bytes
    """Audio data (PCM or MP3)"""

    sample_rate: int = 16000
    """Sample rate in Hz"""

    channels: int = 1
    """Number of audio channels"""


class DIDStreamError(Exception):
    """Base exception for D-ID streaming errors."""
    pass


class DIDConnectionError(DIDStreamError):
    """Connection failed to D-ID service."""
    pass


class DIDStreamClient:
    """
    D-ID Streaming API client for real-time avatar generation.

    This connects to D-ID's WebSocket API to generate talking head videos
    that lip-sync to audio input.

    Usage:
        client = DIDStreamClient(settings.did)
        await client.connect()

        # Start a new talk with text
        await client.start_talk("Hello, how are you?")

        # Or stream audio chunks
        async for chunk in audio_stream:
            await client.send_audio(chunk)

        # Receive video frames
        async for frame in client.receive_frames():
            await process_frame(frame)

        await client.disconnect()
    """

    def __init__(self, settings: DIDSettings):
        """
        Initialize D-ID streaming client.

        Args:
            settings: D-ID configuration settings
        """
        self._settings = settings
        self._websocket: Optional[websockets.WebSocketClientProtocol] = None
        self._connected = False
        self._session_id: Optional[str] = None
        self._offer_id: Optional[str] = None

        # Stream state
        self._is_streaming = False
        self._current_talk_id: Optional[str] = None
        self._frame_count = 0
        self._last_frame_time = 0.0

        # Callbacks
        self._on_frame_callbacks: list[Callable[[VideoFrame], None]] = []
        self._on_connected_callbacks: list[Callable[[], None]] = []
        self._on_disconnected_callbacks: list[Callable[[], None]] = []

        # Stats
        self._total_frames = 0
        self._total_talks = 0
        self._connection_time: Optional[float] = None

        logger.info(
            "DIDStreamClient created",
            enabled=settings.enabled,
            avatar_id=settings.avatar_id,
            quality=settings.result_video_quality
        )

    @property
    def is_connected(self) -> bool:
        """Check if connected to D-ID."""
        return self._connected

    @property
    def is_streaming(self) -> bool:
        """Check if currently streaming a talk."""
        return self._is_streaming

    @property
    def session_id(self) -> Optional[str]:
        """Get current session ID."""
        return self._session_id

    def on_frame(self, callback: Callable[[VideoFrame], None]) -> None:
        """Register callback for video frames."""
        self._on_frame_callbacks.append(callback)

    def on_connected(self, callback: Callable[[], None]) -> None:
        """Register callback for connection established."""
        self._on_connected_callbacks.append(callback)

    def on_disconnected(self, callback: Callable[[], None]) -> None:
        """Register callback for disconnection."""
        self._on_disconnected_callbacks.append(callback)

    async def connect(self) -> None:
        """
        Connect to D-ID streaming API.

        Raises:
            DIDConnectionError: If connection fails
        """
        if self._connected:
            logger.warning("Already connected to D-ID")
            return

        if not self._settings.api_key:
            raise DIDConnectionError("D-ID API key not configured")

        try:
            url = self._settings.stream_url
            headers = {
                "Authorization": f"Basic {self._settings.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json"
            }

            logger.info("Connecting to D-ID", url=url)

            # Connect with timeout
            self._websocket = await asyncio.wait_for(
                websockets.connect(
                    url,
                    extra_headers=headers,
                    ping_interval=20,
                    ping_timeout=20,
                    close_timeout=10
                ),
                timeout=self._settings.connect_timeout_ms / 1000
            )

            self._connected = True
            self._connection_time = time.time()
            self._session_id = str(uuid.uuid4())

            logger.info(
                "Connected to D-ID successfully",
                session_id=self._session_id
            )

            # Call connected callbacks
            for callback in self._on_connected_callbacks:
                if asyncio.iscoroutinefunction(callback):
                    await callback()
                else:
                    callback()

            # Start listening for messages
            asyncio.create_task(self._listen())

        except asyncio.TimeoutError:
            raise DIDConnectionError(f"Connection timeout after {self._settings.connect_timeout_ms}ms")
        except Exception as e:
            raise DIDConnectionError(f"Failed to connect to D-ID: {str(e)}")

    async def disconnect(self) -> None:
        """Disconnect from D-ID streaming API."""
        if not self._connected:
            return

        logger.info("Disconnecting from D-ID")

        self._connected = False

        if self._websocket:
            try:
                await self._websocket.close()
            except Exception as e:
                logger.warning("Error closing websocket", error=str(e))

        self._websocket = None
        self._session_id = None
        self._offer_id = None
        self._is_streaming = False

        # Call disconnected callbacks
        for callback in self._on_disconnected_callbacks:
            if asyncio.iscoroutinefunction(callback):
                await callback()
            else:
                callback()

        logger.info("Disconnected from D-ID")

    async def start_talk(
        self,
        text: str,
        audio_url: Optional[str] = None
    ) -> str:
        """
        Start a new talk with text or audio.

        Args:
            text: Text to speak (or transcript if audio_url provided)
            audio_url: Optional URL to pre-generated audio

        Returns:
            Talk ID for this session

        Raises:
            DIDStreamError: If not connected or streaming fails
        """
        if not self._connected or not self._websocket:
            raise DIDStreamError("Not connected to D-ID")

        self._current_talk_id = str(uuid.uuid4())
        self._total_talks += 1

        # Prepare the start_talk message
        message = {
            "type": "start_talk",
            "session_id": self._session_id,
            "talk_id": self._current_talk_id,
            "script": {
                "type": "text",
                "input": text if not audio_url else "",
                "audio_url": audio_url or "",
                "provider": {
                    "type": "microsoft",
                    "voice_id": "jenny"
                }
            },
            "config": {
                "result_format": "mp4",
                "fluent": True,
                "stitch": True
            },
            "avatar_config": {
                "avatar_id": self._settings.avatar_id,
                "quality": self._settings.result_video_quality,
                "driver_url": self._settings.driver_url
            }
        }

        try:
            await self._websocket.send(json.dumps(message))
            self._is_streaming = True
            self._frame_count = 0

            logger.info(
                "Started D-ID talk",
                talk_id=self._current_talk_id,
                text_length=len(text),
                text_preview=text[:50]
            )

            return self._current_talk_id

        except Exception as e:
            raise DIDStreamError(f"Failed to start talk: {str(e)}")

    async def send_audio(self, audio: AudioChunk) -> None:
        """
        Send audio chunk to D-ID for streaming.

        Args:
            audio: Audio chunk to send

        Raises:
            DIDStreamError: If not connected or send fails
        """
        if not self._connected or not self._websocket:
            raise DIDStreamError("Not connected to D-ID")

        # Prepare audio message
        message = {
            "type": "audio",
            "session_id": self._session_id,
            "talk_id": self._current_talk_id,
            "audio": {
                "data": audio.data.hex(),  # Send as hex
                "sample_rate": audio.sample_rate,
                "channels": audio.channels
            }
        }

        try:
            await self._websocket.send(json.dumps(message))
        except Exception as e:
            raise DIDStreamError(f"Failed to send audio: {str(e)}")

    async def stop_talk(self) -> None:
        """Stop the current talk session."""
        if not self._is_streaming:
            return

        message = {
            "type": "stop_talk",
            "session_id": self._session_id,
            "talk_id": self._current_talk_id
        }

        try:
            await self._websocket.send(json.dumps(message))
            self._is_streaming = False

            logger.info(
                "Stopped D-ID talk",
                talk_id=self._current_talk_id,
                frames_received=self._frame_count
            )

        except Exception as e:
            logger.warning("Failed to stop talk", error=str(e))

        self._current_talk_id = None

    async def receive_frames(self) -> AsyncIterator[VideoFrame]:
        """
        Receive video frames from D-ID.

        Yields:
            VideoFrame objects

        Raises:
            DIDStreamError: If not connected
        """
        if not self._connected:
            raise DIDStreamError("Not connected to D-ID")

        # Frames are received via the _listen task and queued
        # This is a placeholder for the actual implementation
        # In real implementation, you'd use a queue
        yield VideoFrame(data=b"", frame_index=0, timestamp=time.time())

    async def _listen(self) -> None:
        """Listen for messages from D-ID WebSocket."""
        if not self._websocket:
            return

        try:
            async for message in self._websocket:
                await self._handle_message(message)

        except ConnectionClosed:
            logger.warning("D-ID WebSocket connection closed")
            self._connected = False

            for callback in self._on_disconnected_callbacks:
                if asyncio.iscoroutinefunction(callback):
                    await callback()
                else:
                    callback()

        except Exception as e:
            logger.error("Error in D-ID listener", error=str(e))

    async def _handle_message(self, message: str) -> None:
        """Handle incoming message from D-ID."""
        try:
            data = json.loads(message)
            msg_type = data.get("type", "")

            if msg_type == "frame":
                await self._handle_frame(data)
            elif msg_type == "connected":
                logger.info("D-ID connection acknowledged")
            elif msg_type == "error":
                logger.error("D-ID error", error=data.get("message", "Unknown error"))
            elif msg_type == "stream_started":
                logger.info("D-ID stream started", talk_id=data.get("talk_id"))
            elif msg_type == "stream_ended":
                logger.info("D-ID stream ended", talk_id=data.get("talk_id"))
                self._is_streaming = False
            else:
                logger.debug("Unhandled D-ID message", type=msg_type)

        except json.JSONDecodeError:
            logger.warning("Invalid JSON from D-ID", message=message[:100])
        except Exception as e:
            logger.error("Error handling D-ID message", error=str(e))

    async def _handle_frame(self, data: dict) -> None:
        """Handle video frame from D-ID."""
        try:
            # Extract frame data (base64 or binary)
            frame_data = data.get("frame", "")
            if isinstance(frame_data, str):
                import base64
                frame_bytes = base64.b64decode(frame_data)
            else:
                frame_bytes = frame_data

            self._frame_count += 1
            self._total_frames += 1

            frame = VideoFrame(
                data=frame_bytes,
                frame_index=self._frame_count,
                timestamp=time.time()
            )

            # Call frame callbacks
            for callback in self._on_frame_callbacks:
                if asyncio.iscoroutinefunction(callback):
                    await callback(frame)
                else:
                    callback(frame)

        except Exception as e:
            logger.error("Error handling frame", error=str(e))

    def get_stats(self) -> dict:
        """Get client statistics."""
        return {
            "connected": self._connected,
            "streaming": self._is_streaming,
            "session_id": self._session_id,
            "current_talk_id": self._current_talk_id,
            "total_talks": self._total_talks,
            "total_frames": self._total_frames,
            "connection_duration_s": (
                time.time() - self._connection_time
                if self._connection_time else 0
            )
        }
