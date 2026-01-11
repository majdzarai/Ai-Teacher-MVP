"""
LiveKit Bot - Main AI Teacher Bot for Phase 1.

This is the central orchestrator that connects all Phase 1 components:
- Room connection (LiveKit)
- Audio reception and processing
- Voice Activity Detection (VAD)
- Speech-to-Text (STT)
- Response generation
- Text-to-Speech (TTS)
- Interruption handling

The bot implements a state machine with states:
- IDLE: Just joined room, waiting
- LISTENING: Receiving student speech
- SPEAKING: Outputting AI audio
- INTERRUPTED: Transitioning from speaking to listening

Usage:
    bot = LiveKitBot("classroom-123")
    await bot.start()
    # Bot runs autonomously...
    await bot.stop()
"""

import asyncio
import time
from typing import Optional, Callable, Awaitable
from dataclasses import dataclass

from livekit import rtc

from config.settings import get_settings
from models.enums import (
    BotState,
    VADEvent,
    AudioChunk,
    TranscriptResult,
    InterruptionEvent,
    is_valid_transition
)
from realtime.room_manager import RoomManager, RoomInfo, ParticipantInfo
from realtime.audio_listener import AudioListener
from realtime.vad_handler import VADHandler
from realtime.interruption_controller import InterruptionController
from speech.audio_processor import AudioProcessor
from speech.stt_streamer import STTStreamer
from speech.tts_streamer import TTSStreamer
from brain.response_generator import ResponseGenerator, GeneratedResponse
from brain.teacher_brain import TeacherBrain
from avatar.avatar_controller import AvatarController
from utils.logger import get_logger, LatencyTracker, log_latency_report
from utils.exceptions import BotNotReadyError, InvalidStateTransitionError

logger = get_logger(__name__)


@dataclass
class BotSession:
    """
    Tracks the current bot session state.

    Contains all state that's relevant to the current
    teaching session in the room.
    """

    room_id: str
    """The room the bot is connected to."""

    started_at: float
    """When the session started."""

    state: BotState
    """Current bot state."""

    total_exchanges: int = 0
    """Number of back-and-forth exchanges."""

    total_student_speech_ms: float = 0.0
    """Total duration of student speech."""

    total_ai_speech_ms: float = 0.0
    """Total duration of AI speech."""

    interruptions: int = 0
    """Number of times AI was interrupted."""

    last_student_text: str = ""
    """Last thing the student said."""

    last_ai_text: str = ""
    """Last thing the AI said."""

    last_response_time: float = 0.0
    """Timestamp of last AI response (for cooldown)."""

    filtered_transcript_count: int = 0
    """Number of transcripts filtered out."""


class LiveKitBot:
    """
    Main AI Teacher bot that orchestrates all Phase 1 components.

    This class:
    1. Manages the bot lifecycle (start, stop, restart)
    2. Coordinates all sub-components
    3. Implements the state machine
    4. Handles the full audio pipeline
    """

    def __init__(
        self,
        room_name: str,
        bot_name: str = "AI Teacher",
        bot_identity: str = "ai-teacher"
    ):
        """
        Initialize the LiveKit bot.

        Args:
            room_name: Name of the room to join
            bot_name: Display name for the bot
            bot_identity: Unique identity for the bot
        """
        self._room_name = room_name
        self._bot_name = bot_name
        self._bot_identity = bot_identity
        self._settings = get_settings()

        # Session state
        self._session: Optional[BotSession] = None
        self._is_running = False

        # Initialize all components
        self._init_components()

        logger.info(
            "LiveKitBot created",
            room=room_name,
            name=bot_name
        )

    def _init_components(self) -> None:
        """Initialize all bot components."""
        # Audio processing
        self._audio_processor = AudioProcessor(self._settings.audio)

        # Room management
        self._room_manager = RoomManager(self._settings.livekit)

        # Audio listening
        self._audio_listener = AudioListener(self._audio_processor, self._settings.audio)

        # Voice Activity Detection
        self._vad = VADHandler(self._settings.vad)

        # Speech-to-Text
        self._stt = STTStreamer(self._settings.stt)

        # Response generation (Phase 2: TeacherBrain replaces ResponseGenerator)
        # Uses same interface: generate(transcript) -> GeneratedResponse
        self._response_generator = TeacherBrain()

        # Text-to-Speech
        self._tts = TTSStreamer(self._settings.tts)

        # Avatar (optional D-ID integration)
        self._avatar: Optional[AvatarController] = None

        # Interruption control
        self._interruption_controller = InterruptionController(
            tts_streamer=self._tts,
            audio_processor=self._audio_processor,
            get_state=self._get_state,
            set_state=self._set_state,
            target_latency_ms=self._settings.bot.interruption_threshold_ms
        )

        # Audio source for publishing
        self._audio_source: Optional[rtc.AudioSource] = None
        self._audio_track: Optional[rtc.LocalAudioTrack] = None

        # Latency tracking
        self._latency_tracker = LatencyTracker()

    def _get_state(self) -> BotState:
        """Get current bot state."""
        if self._session:
            return self._session.state
        return BotState.IDLE

    async def _set_state(self, new_state: BotState) -> None:
        """
        Set bot state with validation.

        Args:
            new_state: The target state

        Raises:
            InvalidStateTransitionError: If transition is not allowed
        """
        if not self._session:
            return

        current_state = self._session.state

        if current_state == new_state:
            return  # No change needed

        if not is_valid_transition(current_state, new_state):
            raise InvalidStateTransitionError(
                current_state=current_state.value,
                target_state=new_state.value
            )

        logger.info(
            "State transition",
            from_state=current_state.value,
            to_state=new_state.value
        )

        self._session.state = new_state

    async def start(self) -> RoomInfo:
        """
        Start the bot and join the room.

        Returns:
            RoomInfo with connection details

        Raises:
            RoomConnectionError: If connection fails
        """
        if self._is_running:
            logger.warning("Bot already running")
            return self._room_manager.room_info

        logger.info("Starting LiveKit bot", room=self._room_name)

        try:
            # Initialize VAD
            await self._vad.initialize()

            # Start STT streaming
            await self._stt.start_stream()

            # Wire up callbacks
            self._setup_callbacks()

            # Connect to room
            room_info = await self._room_manager.connect(
                self._room_name,
                self._bot_identity,
                self._bot_name
            )

            # Create audio source for publishing
            self._audio_source = rtc.AudioSource(
                sample_rate=self._settings.audio.sample_rate,
                num_channels=self._settings.audio.channels
            )

            # Publish audio track
            self._audio_track = await self._room_manager.publish_audio_track(
                self._audio_source
            )

            # Start audio listener
            await self._audio_listener.start()

            # Initialize avatar (optional D-ID)
            if self._settings.did.enabled:
                self._avatar = AvatarController(self._settings.did)
                await self._avatar.start()
                logger.info("Avatar initialized", enabled=True, avatar_id=self._settings.did.avatar_id)

            # Initialize session
            self._session = BotSession(
                room_id=room_info.room_id,
                started_at=time.time(),
                state=BotState.IDLE
            )

            self._is_running = True

            logger.info(
                "Bot started successfully",
                room=self._room_name,
                room_sid=room_info.room_id
            )

            # Send initial greeting after short delay
            asyncio.create_task(self._send_initial_greeting())

            return room_info

        except Exception as e:
            logger.error("Failed to start bot", error=str(e))
            await self.stop()
            raise

    def _setup_callbacks(self) -> None:
        """Wire up all component callbacks."""
        # Room events
        self._room_manager.on_audio_frame(self._on_audio_frame)
        self._room_manager.on_participant_connected(self._on_participant_joined)
        self._room_manager.on_participant_disconnected(self._on_participant_left)
        self._room_manager.on_disconnected(self._on_room_disconnected)

        # Audio listener forwards to VAD
        self._audio_listener.on_audio(self._on_audio_chunk)

        # VAD events
        self._vad.on_speech_started(self._on_speech_started)
        self._vad.on_speech_ended(self._on_speech_ended)

        # STT events
        self._stt.on_partial(self._on_partial_transcript)
        self._stt.on_final(self._on_final_transcript)

        # Interruption events
        self._interruption_controller.on_interruption(self._on_interruption)

        # TTS audio chunks
        self._tts.on_audio_chunk(self._on_tts_audio)

    async def _send_initial_greeting(self) -> None:
        """Send initial greeting after joining room."""
        await asyncio.sleep(1.0)  # Wait for room to stabilize

        if not self._is_running or not self._session:
            return

        # Transition IDLE → LISTENING first (required before speaking)
        if self._session.state == BotState.IDLE:
            await self._set_state(BotState.LISTENING)

        greeting = self._response_generator.generate_greeting()
        await self._speak(greeting)

    async def _on_audio_frame(
        self,
        frame: rtc.AudioFrame,
        participant_id: str
    ) -> None:
        """Handle raw audio frame from room."""
        if not self._is_running:
            return

        await self._audio_listener.process_audio_frame(frame, participant_id)

    async def _on_audio_chunk(self, chunk: AudioChunk) -> None:
        """Handle processed audio chunk from listener."""
        if not self._is_running:
            return

        # Feed to VAD
        await self._vad.process_audio(chunk)

        # If we're listening, also feed to STT
        if self._session and self._session.state == BotState.LISTENING:
            await self._stt.send_chunk(chunk)

    async def _on_speech_started(
        self,
        event: VADEvent,
        timestamp: float
    ) -> None:
        """Handle speech start from VAD."""
        if not self._is_running or not self._session:
            return

        logger.debug("Speech started detected")

        # Check if this is an interruption
        if self._session.state == BotState.SPEAKING:
            await self._interruption_controller.on_speech_detected(event, timestamp)
        elif self._session.state == BotState.IDLE:
            # First speech - transition to listening
            await self._set_state(BotState.LISTENING)

        # Start latency tracking for this turn
        self._latency_tracker.start()
        self._latency_tracker.mark("vad_speech_started")

    async def _on_speech_ended(
        self,
        event: VADEvent,
        timestamp: float
    ) -> None:
        """Handle speech end from VAD."""
        if not self._is_running or not self._session:
            return

        if self._session.state != BotState.LISTENING:
            return

        logger.debug("Speech ended detected")
        self._latency_tracker.mark("vad_speech_ended")

    async def _on_partial_transcript(
        self,
        transcript: TranscriptResult
    ) -> None:
        """Handle partial transcript from STT."""
        if not self._is_running:
            return

        logger.debug(
            "Partial transcript",
            text=transcript.text[:30] if transcript.text else ""
        )

    def _should_process_transcript(self, transcript: TranscriptResult) -> tuple[bool, str]:
        """
        Validate if a transcript should be processed.

        Returns:
            (should_process, reason) tuple
        """
        text = transcript.text.strip()

        # Empty or whitespace only
        if not text:
            return False, "empty"

        # Just punctuation marks
        if len(text) <= 2 and all(c in '.,!?;:' for c in text):
            return False, "punctuation_only"

        # Too short (less than 3 characters)
        if len(text) < 3:
            return False, f"too_short_{len(text)}"

        # Low confidence (if available)
        if hasattr(transcript, 'confidence') and transcript.confidence < 0.5:
            return False, f"low_confidence_{transcript.confidence:.2f}"

        # Filter out common STT false positives (noise, coughs, etc)
        noise_words = {'hmm', 'uh', 'um', 'ah', 'oh', 'huh', 'ugh', 'hm', 'mm', 'mm-hmm', 'uh-huh'}
        text_lower = text.lower()
        if text_lower in noise_words:
            return False, f"noise_word_{text_lower}"

        # Check if it's a duplicate of very recent transcript (debounce)
        if self._session.last_student_text:
            # Normalize for comparison
            normalized_prev = self._session.last_student_text.lower().strip('.,!?;:')
            normalized_current = text_lower.strip('.,!?;:')
            if normalized_prev == normalized_current:
                return False, f"duplicate_of_{normalized_prev[:20]}"

        # Response cooldown: prevent rapid-fire responses
        # Don't respond if less than 2 seconds have passed since last response
        current_time = time.time()
        time_since_last_response = current_time - self._session.last_response_time
        min_cooldown = 2.0  # Minimum seconds between responses

        if self._session.last_response_time > 0 and time_since_last_response < min_cooldown:
            self._session.filtered_transcript_count += 1
            return False, f"cooldown_{time_since_last_response:.2f}s < {min_cooldown}s"

        return True, "valid"

    async def _on_final_transcript(
        self,
        transcript: TranscriptResult
    ) -> None:
        """Handle final transcript from STT."""
        if not self._is_running or not self._session:
            return

        if self._session.state != BotState.LISTENING:
            logger.debug("Ignoring transcript - not in LISTENING state")
            return

        self._latency_tracker.mark("stt_final_transcript")

        # Validate transcript before processing
        should_process, reason = self._should_process_transcript(transcript)

        logger.info(
            "Final transcript received",
            text=transcript.text,
            confidence=getattr(transcript, 'confidence', 0.0),
            duration_ms=transcript.duration_ms,
            process_result=reason,
            will_process=should_process
        )

        if not should_process:
            logger.debug(
                "Transcript filtered out",
                reason=reason,
                text=transcript.text
            )
            return

        # Update session
        self._session.last_student_text = transcript.text
        self._session.total_student_speech_ms += transcript.duration_ms
        self._session.total_exchanges += 1

        # Generate and speak response
        await self._generate_and_speak(transcript)

    async def _generate_and_speak(
        self,
        transcript: TranscriptResult
    ) -> None:
        """Generate a response and speak it."""
        if not self._session:
            return

        try:
            # Generate response
            response = await self._response_generator.generate(transcript)
            self._latency_tracker.mark("response_generated")

            logger.info(
                "Response generated",
                input_type=response.input_type.value,
                response_preview=response.text[:50]
            )

            # Speak the response
            await self._speak(response.text)

        except Exception as e:
            logger.error("Error generating response", error=str(e))

    async def _speak(self, text: str) -> None:
        """
        Speak text using TTS and publish to room.

        Args:
            text: The text to speak
        """
        if not self._session or not self._is_running:
            return

        # Transition to speaking
        await self._set_state(BotState.SPEAKING)
        self._interruption_controller.mark_speaking_start()

        # Update session
        self._session.last_ai_text = text
        self._session.last_response_time = time.time()  # Track when response started

        # Start avatar speaking (if enabled)
        if self._avatar and self._avatar.is_enabled:
            asyncio.create_task(self._avatar.speak(text))

        # Collect all audio for debugging
        all_audio = bytearray()

        try:
            self._latency_tracker.mark("tts_started")
            first_chunk = True

            async for chunk in self._tts.synthesize(text):
                if not self._is_running:
                    break

                if self._session.state != BotState.SPEAKING:
                    # We were interrupted
                    break

                if first_chunk:
                    self._latency_tracker.mark("tts_first_chunk")
                    first_chunk = False

                # Collect audio for debug
                all_audio.extend(chunk.audio_data)

                # Publish audio to room
                await self._publish_audio(chunk.audio_data)
                self._session.total_ai_speech_ms += chunk.duration_ms

            # Save debug audio file
            if all_audio and self._settings.debug:
                try:
                    import wave
                    debug_path = "debug_tts_output.wav"
                    with wave.open(debug_path, 'wb') as wav:
                        wav.setnchannels(1)
                        wav.setsampwidth(2)
                        wav.setframerate(16000)
                        wav.writeframes(bytes(all_audio))
                    logger.info(f"Debug audio saved to {debug_path} ({len(all_audio)} bytes)")
                except Exception as e:
                    logger.error(f"Failed to save debug audio: {e}")

            # If we finished naturally, go back to listening
            if self._session.state == BotState.SPEAKING:
                self._latency_tracker.mark("tts_completed")
                await self._set_state(BotState.LISTENING)

                # Log latency report
                log_latency_report(logger, self._latency_tracker, exchange=self._session.total_exchanges)

        except Exception as e:
            logger.error("Error during TTS", error=str(e))
            if self._session.state == BotState.SPEAKING:
                await self._set_state(BotState.LISTENING)

    async def _publish_audio(self, audio_data: bytes) -> None:
        """Publish audio data to the LiveKit room."""
        if not self._audio_source or not self._is_running:
            return

        try:
            import numpy as np

            # Convert bytes to numpy array (16-bit signed PCM)
            audio_array = np.frombuffer(audio_data, dtype=np.int16)

            # Calculate samples per channel
            num_channels = self._settings.audio.channels
            samples_per_channel = len(audio_array) // num_channels

            if samples_per_channel == 0:
                return

            # Create audio frame with proper format
            # LiveKit expects the data as bytes in the frame
            frame = rtc.AudioFrame(
                data=audio_data,
                sample_rate=self._settings.audio.sample_rate,
                num_channels=num_channels,
                samples_per_channel=samples_per_channel
            )

            # Capture frame to source
            await self._audio_source.capture_frame(frame)

            logger.debug(
                "Audio frame published",
                bytes=len(audio_data),
                samples=samples_per_channel,
                duration_ms=(samples_per_channel / self._settings.audio.sample_rate) * 1000
            )

        except TypeError as e:
            # If AudioFrame constructor doesn't accept these params, try alternative
            logger.warning(f"AudioFrame constructor failed, trying alternative: {e}")
            try:
                import numpy as np
                # Alternative: create frame and set data
                samples_per_channel = len(audio_data) // (2 * self._settings.audio.channels)
                frame = rtc.AudioFrame.create(
                    self._settings.audio.sample_rate,
                    self._settings.audio.channels,
                    samples_per_channel
                )
                # Copy audio data into frame
                frame_array = np.frombuffer(frame.data, dtype=np.int16)
                audio_array = np.frombuffer(audio_data, dtype=np.int16)
                np.copyto(frame_array, audio_array[:len(frame_array)])
                await self._audio_source.capture_frame(frame)
            except Exception as e2:
                logger.error("Alternative audio publish also failed", error=str(e2))

        except Exception as e:
            logger.error("Error publishing audio", error=str(e), exc_info=True)

    async def _on_tts_audio(self, audio_data: bytes) -> None:
        """Handle TTS audio chunk (callback from TTS)."""
        # Audio publishing is handled in _speak via the generator
        pass

    async def _on_interruption(self, event: InterruptionEvent) -> None:
        """Handle interruption event."""
        if not self._session:
            return

        self._session.interruptions += 1
        self._latency_tracker.mark("interruption_handled")

        logger.info(
            "Interruption processed",
            ai_spoken_ms=event.ai_spoken_duration_ms,
            remaining_text_length=len(event.ai_remaining_text),
            latency_ms=event.response_latency_ms
        )

    async def _on_participant_joined(self, participant: ParticipantInfo) -> None:
        """Handle participant joining."""
        logger.info(
            "Participant joined",
            name=participant.name,
            identity=participant.identity
        )

    async def _on_participant_left(self, participant: ParticipantInfo) -> None:
        """Handle participant leaving."""
        logger.info(
            "Participant left",
            name=participant.name,
            identity=participant.identity
        )

    async def _on_room_disconnected(self, reason: str) -> None:
        """Handle room disconnection."""
        logger.warning("Room disconnected", reason=reason)

        if self._is_running:
            # Attempt to reconnect
            await self._attempt_reconnect()

    async def _attempt_reconnect(self) -> None:
        """Attempt to reconnect to the room."""
        logger.info("Attempting to reconnect...")
        # Reconnection is handled by RoomManager
        # Just reset our state
        if self._session:
            self._session.state = BotState.IDLE

    async def stop(self) -> None:
        """Stop the bot and clean up resources."""
        if not self._is_running:
            return

        logger.info("Stopping LiveKit bot")
        self._is_running = False

        try:
            # Stop TTS
            await self._tts.stop()

            # Stop avatar (if enabled)
            if self._avatar:
                await self._avatar.stop()

            # Stop audio listener
            await self._audio_listener.stop()

            # Stop STT
            await self._stt.stop_stream()

            # Disconnect from room
            await self._room_manager.disconnect()

            # Log session summary if we had a session
            if self._session:
                session_duration = time.time() - self._session.started_at
                logger.info(
                    "Session ended",
                    duration_s=session_duration,
                    exchanges=self._session.total_exchanges,
                    interruptions=self._session.interruptions,
                    student_speech_ms=self._session.total_student_speech_ms,
                    ai_speech_ms=self._session.total_ai_speech_ms
                )

            self._session = None
            logger.info("Bot stopped")

        except Exception as e:
            logger.error("Error stopping bot", error=str(e))

    @property
    def is_running(self) -> bool:
        """Check if bot is running."""
        return self._is_running

    @property
    def state(self) -> BotState:
        """Get current bot state."""
        return self._get_state()

    @property
    def session(self) -> Optional[BotSession]:
        """Get current session info."""
        return self._session

    def get_stats(self) -> dict:
        """Get comprehensive bot statistics."""
        return {
            "is_running": self._is_running,
            "state": self._get_state().value,
            "room": self._room_name,
            "session": {
                "started_at": self._session.started_at if self._session else None,
                "duration_s": (
                    time.time() - self._session.started_at
                    if self._session else 0
                ),
                "exchanges": self._session.total_exchanges if self._session else 0,
                "interruptions": self._session.interruptions if self._session else 0,
                "filtered_transcripts": self._session.filtered_transcript_count if self._session else 0,
            } if self._session else None,
            "components": {
                "room_manager": self._room_manager.get_stats(),
                "audio_listener": self._audio_listener.get_stats(),
                "vad": self._vad.get_stats(),
                "stt": self._stt.get_stats(),
                "tts": self._tts.get_stats(),
                "interruption": self._interruption_controller.get_stats(),
                "response_generator": self._response_generator.get_stats(),
                "avatar": self._avatar.get_stats() if self._avatar else {"enabled": False}
            }
        }
