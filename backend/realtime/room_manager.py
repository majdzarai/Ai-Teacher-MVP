"""
LiveKit Room Manager for AI Teacher Phase 1.

Manages the connection lifecycle for the AI Teacher bot in LiveKit rooms:
- Room connection and authentication
- Automatic reconnection on disconnection
- Token generation for room access
- Room event handling and delegation

The room manager is the foundation of the real-time pipeline.
All audio flows through the LiveKit room.

Usage:
    room_manager = RoomManager(settings.livekit)
    await room_manager.connect("classroom-123", "AI Teacher")
    room_manager.on_participant_connected(handle_participant)
    room_manager.on_audio_track_subscribed(handle_audio)
    ...
    await room_manager.disconnect()
"""

import asyncio
from typing import Optional, Callable, Awaitable, Any, Dict, List
from dataclasses import dataclass, field
from enum import Enum

from livekit import api, rtc

from config.settings import LiveKitSettings, get_settings
from utils.logger import get_logger
from utils.exceptions import (
    RoomConnectionError,
    RoomDisconnectedError,
    TrackSubscriptionError,
    TrackPublishError
)

logger = get_logger(__name__)


class ConnectionState(str, Enum):
    """Current state of the room connection."""

    DISCONNECTED = "disconnected"
    """Not connected to any room."""

    CONNECTING = "connecting"
    """Currently attempting to connect."""

    CONNECTED = "connected"
    """Successfully connected to room."""

    RECONNECTING = "reconnecting"
    """Lost connection, attempting to reconnect."""

    FAILED = "failed"
    """Connection failed, not retrying."""


@dataclass
class RoomInfo:
    """Information about the current room connection."""

    room_id: str
    """The room identifier."""

    room_name: str
    """The room name (may differ from ID)."""

    participant_identity: str
    """Our identity in the room."""

    participant_sid: str
    """Our session ID in the room."""

    connected_at: float
    """Timestamp when we connected."""

    participant_count: int = 0
    """Number of participants in the room."""


@dataclass
class ParticipantInfo:
    """Information about a room participant."""

    identity: str
    """Participant's identity (username/ID)."""

    sid: str
    """Participant's session ID."""

    name: str
    """Participant's display name."""

    is_speaking: bool = False
    """Whether participant is currently speaking."""

    audio_tracks: List[str] = field(default_factory=list)
    """List of audio track SIDs."""


# Type aliases for callbacks
ParticipantCallback = Callable[[ParticipantInfo], Awaitable[None]]
TrackCallback = Callable[[rtc.Track, rtc.RemoteParticipant], Awaitable[None]]
DisconnectCallback = Callable[[str], Awaitable[None]]
AudioFrameCallback = Callable[[rtc.AudioFrame, str], Awaitable[None]]


class RoomManager:
    """
    Manages LiveKit room connections for the AI Teacher bot.

    Handles:
    - Token generation and authentication
    - Room connection with retry logic
    - Track subscription management
    - Event delegation to callbacks
    - Graceful disconnection
    """

    def __init__(self, settings: Optional[LiveKitSettings] = None):
        """
        Initialize the room manager.

        Args:
            settings: LiveKit configuration (uses defaults if None)
        """
        self._settings = settings or get_settings().livekit
        self._room: Optional[rtc.Room] = None
        self._state = ConnectionState.DISCONNECTED
        self._room_info: Optional[RoomInfo] = None
        self._participants: Dict[str, ParticipantInfo] = {}

        # Callbacks
        self._on_participant_connected: List[ParticipantCallback] = []
        self._on_participant_disconnected: List[ParticipantCallback] = []
        self._on_audio_track_subscribed: List[TrackCallback] = []
        self._on_audio_track_unsubscribed: List[TrackCallback] = []
        self._on_disconnected: List[DisconnectCallback] = []
        self._on_audio_frame: List[AudioFrameCallback] = []

        # Audio stream for receiving audio frames
        self._audio_stream: Optional[rtc.AudioStream] = None

        # Reconnection settings
        self._max_reconnect_attempts = get_settings().bot.max_reconnect_attempts
        self._reconnect_delay_ms = get_settings().bot.reconnect_delay_ms
        self._reconnect_attempts = 0

        logger.info(
            "RoomManager initialized",
            livekit_url=self._settings.url
        )

    @property
    def state(self) -> ConnectionState:
        """Get the current connection state."""
        return self._state

    @property
    def is_connected(self) -> bool:
        """Check if currently connected to a room."""
        return self._state == ConnectionState.CONNECTED

    @property
    def room_info(self) -> Optional[RoomInfo]:
        """Get information about the current room."""
        return self._room_info

    @property
    def room(self) -> Optional[rtc.Room]:
        """Get the underlying LiveKit room object."""
        return self._room

    def _generate_token(
        self,
        room_name: str,
        participant_identity: str,
        participant_name: str
    ) -> str:
        """
        Generate a LiveKit access token for the bot.

        Args:
            room_name: Name of the room to join
            participant_identity: Bot's unique identity
            participant_name: Bot's display name

        Returns:
            JWT access token string
        """
        token = api.AccessToken(
            self._settings.api_key,
            self._settings.api_secret
        )

        # Grant permissions for the bot
        token.with_identity(participant_identity)
        token.with_name(participant_name)
        token.with_grants(
            api.VideoGrants(
                room_join=True,
                room=room_name,
                can_publish=True,           # Bot can publish audio
                can_subscribe=True,         # Bot can receive audio
                can_publish_data=True,      # Bot can send data messages
            )
        )

        return token.to_jwt()

    async def connect(
        self,
        room_name: str,
        participant_identity: str = "ai-teacher",
        participant_name: str = "AI Teacher"
    ) -> RoomInfo:
        """
        Connect to a LiveKit room.

        Args:
            room_name: Name of the room to join
            participant_identity: Bot's unique identity
            participant_name: Bot's display name

        Returns:
            RoomInfo with connection details

        Raises:
            RoomConnectionError: If connection fails
        """
        if self._state == ConnectionState.CONNECTED:
            logger.warning(
                "Already connected to a room",
                current_room=self._room_info.room_name if self._room_info else None
            )
            return self._room_info

        self._state = ConnectionState.CONNECTING
        logger.info(
            "Connecting to room",
            room_name=room_name,
            identity=participant_identity
        )

        try:
            # Generate access token
            token = self._generate_token(
                room_name,
                participant_identity,
                participant_name
            )

            # Create room instance
            self._room = rtc.Room()

            # Set up event handlers before connecting
            self._setup_room_events()

            # Connect to the room
            await self._room.connect(
                self._settings.url,
                token,
                options=rtc.RoomOptions(
                    auto_subscribe=True,  # Automatically subscribe to all tracks
                )
            )

            # Store room info
            import time
            import inspect

            # Handle room.sid - may be a coroutine in some SDK versions
            room_sid = self._room.sid
            if inspect.iscoroutine(room_sid):
                room_sid = await room_sid

            participant_sid = self._room.local_participant.sid
            if inspect.iscoroutine(participant_sid):
                participant_sid = await participant_sid

            self._room_info = RoomInfo(
                room_id=room_sid or room_name,
                room_name=self._room.name or room_name,
                participant_identity=participant_identity,
                participant_sid=participant_sid or "unknown",
                connected_at=time.time(),
                participant_count=len(self._room.remote_participants) + 1
            )

            self._state = ConnectionState.CONNECTED
            self._reconnect_attempts = 0

            logger.info(
                "Connected to room successfully",
                room_name=room_name,
                room_sid=room_sid,
                participant_count=self._room_info.participant_count
            )

            # Process existing participants
            for participant in self._room.remote_participants.values():
                await self._handle_participant_connected(participant)

            return self._room_info

        except Exception as e:
            self._state = ConnectionState.FAILED
            logger.error(
                "Failed to connect to room",
                room_name=room_name,
                error=str(e)
            )
            raise RoomConnectionError(
                message=f"Failed to connect: {str(e)}",
                room_id=room_name
            )

    def _setup_room_events(self) -> None:
        """Set up event handlers for the room."""
        if not self._room:
            return

        @self._room.on("participant_connected")
        def on_participant_connected(participant: rtc.RemoteParticipant):
            asyncio.create_task(self._handle_participant_connected(participant))

        @self._room.on("participant_disconnected")
        def on_participant_disconnected(participant: rtc.RemoteParticipant):
            asyncio.create_task(self._handle_participant_disconnected(participant))

        @self._room.on("track_subscribed")
        def on_track_subscribed(
            track: rtc.Track,
            publication: rtc.RemoteTrackPublication,
            participant: rtc.RemoteParticipant
        ):
            asyncio.create_task(
                self._handle_track_subscribed(track, publication, participant)
            )

        @self._room.on("track_unsubscribed")
        def on_track_unsubscribed(
            track: rtc.Track,
            publication: rtc.RemoteTrackPublication,
            participant: rtc.RemoteParticipant
        ):
            asyncio.create_task(
                self._handle_track_unsubscribed(track, publication, participant)
            )

        @self._room.on("disconnected")
        def on_disconnected(reason: str = "unknown"):
            asyncio.create_task(self._handle_disconnected(reason))

        @self._room.on("reconnecting")
        def on_reconnecting():
            self._state = ConnectionState.RECONNECTING
            logger.warning("Room connection lost, reconnecting...")

        @self._room.on("reconnected")
        def on_reconnected():
            self._state = ConnectionState.CONNECTED
            logger.info("Room reconnected successfully")

    async def _handle_participant_connected(
        self,
        participant: rtc.RemoteParticipant
    ) -> None:
        """Handle a new participant joining the room."""
        info = ParticipantInfo(
            identity=participant.identity,
            sid=participant.sid,
            name=participant.name or participant.identity,
            audio_tracks=[
                pub.sid for pub in participant.track_publications.values()
                if pub.kind == rtc.TrackKind.KIND_AUDIO
            ]
        )

        self._participants[participant.sid] = info

        logger.info(
            "Participant connected",
            identity=info.identity,
            name=info.name,
            sid=info.sid
        )

        # Notify callbacks
        for callback in self._on_participant_connected:
            try:
                await callback(info)
            except Exception as e:
                logger.error(
                    "Error in participant connected callback",
                    error=str(e)
                )

    async def _handle_participant_disconnected(
        self,
        participant: rtc.RemoteParticipant
    ) -> None:
        """Handle a participant leaving the room."""
        info = self._participants.pop(participant.sid, None)

        if info:
            logger.info(
                "Participant disconnected",
                identity=info.identity,
                name=info.name
            )

            for callback in self._on_participant_disconnected:
                try:
                    await callback(info)
                except Exception as e:
                    logger.error(
                        "Error in participant disconnected callback",
                        error=str(e)
                    )

    async def _handle_track_subscribed(
        self,
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant
    ) -> None:
        """Handle subscribing to a track."""
        if track.kind != rtc.TrackKind.KIND_AUDIO:
            return  # Only handle audio in Phase 1

        logger.info(
            "Subscribed to audio track",
            participant=participant.identity,
            track_sid=track.sid
        )

        # Create audio stream for receiving frames
        if isinstance(track, rtc.RemoteAudioTrack):
            self._audio_stream = rtc.AudioStream(track)

            # Start receiving audio frames
            asyncio.create_task(
                self._receive_audio_frames(
                    self._audio_stream,
                    participant.identity
                )
            )

        # Notify callbacks
        for callback in self._on_audio_track_subscribed:
            try:
                await callback(track, participant)
            except Exception as e:
                logger.error(
                    "Error in track subscribed callback",
                    error=str(e)
                )

    async def _handle_track_unsubscribed(
        self,
        track: rtc.Track,
        publication: rtc.RemoteTrackPublication,
        participant: rtc.RemoteParticipant
    ) -> None:
        """Handle unsubscribing from a track."""
        if track.kind != rtc.TrackKind.KIND_AUDIO:
            return

        logger.info(
            "Unsubscribed from audio track",
            participant=participant.identity,
            track_sid=track.sid
        )

        for callback in self._on_audio_track_unsubscribed:
            try:
                await callback(track, participant)
            except Exception as e:
                logger.error(
                    "Error in track unsubscribed callback",
                    error=str(e)
                )

    async def _receive_audio_frames(
        self,
        stream: rtc.AudioStream,
        participant_identity: str
    ) -> None:
        """Receive audio frames from a stream and forward to callbacks."""
        try:
            async for frame_event in stream:
                frame = frame_event.frame
                for callback in self._on_audio_frame:
                    try:
                        await callback(frame, participant_identity)
                    except Exception as e:
                        logger.error(
                            "Error processing audio frame",
                            error=str(e)
                        )
        except Exception as e:
            logger.error(
                "Audio stream ended",
                participant=participant_identity,
                error=str(e)
            )

    async def _handle_disconnected(self, reason: str) -> None:
        """Handle room disconnection."""
        prev_state = self._state
        self._state = ConnectionState.DISCONNECTED

        logger.warning(
            "Disconnected from room",
            reason=reason,
            previous_state=prev_state.value
        )

        # Notify callbacks
        for callback in self._on_disconnected:
            try:
                await callback(reason)
            except Exception as e:
                logger.error(
                    "Error in disconnected callback",
                    error=str(e)
                )

        # Attempt reconnection if it wasn't a graceful disconnect
        if prev_state == ConnectionState.CONNECTED and reason != "client_initiated":
            await self._attempt_reconnect()

    async def _attempt_reconnect(self) -> None:
        """Attempt to reconnect to the room."""
        if not self._room_info:
            return

        self._reconnect_attempts += 1

        if self._reconnect_attempts > self._max_reconnect_attempts:
            self._state = ConnectionState.FAILED
            logger.error(
                "Max reconnection attempts reached",
                attempts=self._reconnect_attempts
            )
            return

        self._state = ConnectionState.RECONNECTING
        logger.info(
            "Attempting reconnection",
            attempt=self._reconnect_attempts,
            max_attempts=self._max_reconnect_attempts
        )

        await asyncio.sleep(self._reconnect_delay_ms / 1000)

        try:
            await self.connect(
                self._room_info.room_name,
                self._room_info.participant_identity
            )
        except RoomConnectionError:
            # Will retry on next attempt
            pass

    async def disconnect(self) -> None:
        """Gracefully disconnect from the room."""
        if not self._room or self._state == ConnectionState.DISCONNECTED:
            return

        logger.info("Disconnecting from room")

        try:
            await self._room.disconnect()
        except Exception as e:
            logger.error("Error during disconnect", error=str(e))

        self._room = None
        self._room_info = None
        self._participants.clear()
        self._state = ConnectionState.DISCONNECTED

        logger.info("Disconnected from room")

    async def publish_audio_track(
        self,
        source: rtc.AudioSource
    ) -> rtc.LocalAudioTrack:
        """
        Publish an audio track to the room.

        Args:
            source: The audio source to publish

        Returns:
            The published local audio track

        Raises:
            TrackPublishError: If publishing fails
        """
        if not self._room or not self.is_connected:
            raise TrackPublishError(
                message="Not connected to a room",
                track_type="audio"
            )

        try:
            track = rtc.LocalAudioTrack.create_audio_track(
                "ai-teacher-audio",
                source
            )

            options = rtc.TrackPublishOptions(
                source=rtc.TrackSource.SOURCE_MICROPHONE
            )

            publication = await self._room.local_participant.publish_track(
                track,
                options
            )

            logger.info(
                "Published audio track",
                track_sid=publication.sid
            )

            return track

        except Exception as e:
            logger.error("Failed to publish audio track", error=str(e))
            raise TrackPublishError(
                message=f"Failed to publish audio: {str(e)}",
                track_type="audio"
            )

    # Callback registration methods
    def on_participant_connected(self, callback: ParticipantCallback) -> None:
        """Register callback for participant connected events."""
        self._on_participant_connected.append(callback)

    def on_participant_disconnected(self, callback: ParticipantCallback) -> None:
        """Register callback for participant disconnected events."""
        self._on_participant_disconnected.append(callback)

    def on_audio_track_subscribed(self, callback: TrackCallback) -> None:
        """Register callback for audio track subscribed events."""
        self._on_audio_track_subscribed.append(callback)

    def on_audio_track_unsubscribed(self, callback: TrackCallback) -> None:
        """Register callback for audio track unsubscribed events."""
        self._on_audio_track_unsubscribed.append(callback)

    def on_disconnected(self, callback: DisconnectCallback) -> None:
        """Register callback for disconnection events."""
        self._on_disconnected.append(callback)

    def on_audio_frame(self, callback: AudioFrameCallback) -> None:
        """Register callback for receiving audio frames."""
        self._on_audio_frame.append(callback)

    def get_participants(self) -> List[ParticipantInfo]:
        """Get list of current participants."""
        return list(self._participants.values())

    def get_stats(self) -> dict:
        """Get room manager statistics."""
        return {
            "state": self._state.value,
            "room_info": {
                "room_id": self._room_info.room_id if self._room_info else None,
                "room_name": self._room_info.room_name if self._room_info else None,
                "participant_count": self._room_info.participant_count if self._room_info else 0
            },
            "participants": len(self._participants),
            "reconnect_attempts": self._reconnect_attempts
        }
