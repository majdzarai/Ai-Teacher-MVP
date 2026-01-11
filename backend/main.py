"""
AI Teacher Backend - Phase 1: Audio Foundation

Main entry point for the AI Teacher backend server.
Provides a FastAPI server with endpoints to:
- Start/stop AI teacher bots in LiveKit rooms
- Monitor bot status and health
- Get real-time statistics

Phase 1 Focus:
- Real-time audio pipeline (no avatar, no curriculum)
- LiveKit room connection
- VAD, STT, TTS integration
- Interruption handling

Usage:
    # Start the server
    python main.py

    # Or with uvicorn for development
    uvicorn main:app --reload --port 8000

API Endpoints:
    POST /api/classrooms/{room_name}/start  - Start bot in room
    POST /api/classrooms/{room_name}/stop   - Stop bot in room
    GET  /api/classrooms/{room_name}/status - Get bot status
    GET  /api/health                        - Health check
"""

import asyncio
import signal
from typing import Dict, Optional
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from config.settings import get_settings
from realtime.livekit_bot import LiveKitBot
from utils.logger import setup_logging, get_logger

# Initialize logging
settings = get_settings()
setup_logging(
    level=settings.log_level,
    use_json=(settings.environment == "production")
)

logger = get_logger(__name__)


def log_startup_configuration():
    """Log configuration at startup for verification."""
    logger.info("=" * 60)
    logger.info("AI Teacher Backend - Configuration")
    logger.info("=" * 60)
    logger.info(f"Environment: {settings.environment}")
    logger.info(f"Debug: {settings.debug}")
    logger.info("-" * 60)
    logger.info("PROVIDERS:")
    logger.info(f"  STT Provider: {settings.stt.provider}")
    if settings.stt.provider == "whisper":
        logger.info(f"  STT Whisper Model: {settings.stt.whisper_model}")
    elif settings.stt.provider == "deepgram":
        logger.info(f"  STT Deepgram Model: {settings.stt.deepgram_model}")
        api_key_set = bool(settings.stt.deepgram_api_key)
        logger.info(f"  STT Deepgram API Key: {'SET' if api_key_set else 'NOT SET'}")
    elif settings.stt.provider == "groq":
        api_key_set = bool(settings.stt.groq_api_key)
        logger.info(f"  STT Groq API Key: {'SET' if api_key_set else 'NOT SET'}")
        logger.info(f"  STT Groq Model: {settings.stt.groq_whisper_model}")
    logger.info(f"  TTS Provider: {settings.tts.provider}")
    if settings.tts.provider == "elevenlabs":
        api_key_set = bool(settings.tts.elevenlabs_api_key)
        logger.info(f"  TTS ElevenLabs API Key: {'SET' if api_key_set else 'NOT SET'}")
        logger.info(f"  TTS ElevenLabs Voice: {settings.tts.elevenlabs_voice_id}")
    logger.info("-" * 60)
    logger.info("LIVEKIT:")
    logger.info(f"  URL: {settings.livekit.url}")
    api_key_set = bool(settings.livekit.api_key and settings.livekit.api_key != "devkey")
    logger.info(f"  API Key: {'SET' if api_key_set else 'NOT SET (using default)'}")
    logger.info("-" * 60)
    logger.info("AVATAR (D-ID):")
    logger.info(f"  Avatar Enabled: {settings.did.enabled}")
    if settings.did.enabled:
        api_key_set = bool(settings.did.api_key)
        logger.info(f"  D-ID API Key: {'SET' if api_key_set else 'NOT SET'}")
        logger.info(f"  Avatar ID: {settings.did.avatar_id}")
        logger.info(f"  Video Quality: {settings.did.result_video_quality}p")
    else:
        logger.info("  Avatar is DISABLED - using placeholder")
    logger.info("=" * 60)


# Log configuration at module load
log_startup_configuration()

# Active bots registry
active_bots: Dict[str, LiveKitBot] = {}


# =============================================================================
# Request/Response Models
# =============================================================================

class StartBotRequest(BaseModel):
    """Request to start a bot in a classroom."""

    bot_name: str = "AI Teacher"
    """Display name for the bot in the room."""

    bot_identity: str = "ai-teacher"
    """Unique identity for the bot."""


class BotStatusResponse(BaseModel):
    """Response containing bot status."""

    room_name: str
    """Name of the room."""

    is_running: bool
    """Whether the bot is currently running."""

    state: Optional[str] = None
    """Current bot state (idle, listening, speaking, interrupted)."""

    session_duration_s: Optional[float] = None
    """How long the current session has been running."""

    exchanges: int = 0
    """Number of back-and-forth exchanges."""

    interruptions: int = 0
    """Number of times bot was interrupted."""


class HealthResponse(BaseModel):
    """Health check response."""

    status: str
    """Health status (healthy/unhealthy)."""

    environment: str
    """Current environment."""

    active_bots: int
    """Number of active bots."""

    version: str = "1.0.0-phase1"
    """API version."""


class ErrorResponse(BaseModel):
    """Error response model."""

    error: str
    """Error code."""

    message: str
    """Error message."""

    detail: Optional[str] = None
    """Additional error details."""


# =============================================================================
# Application Lifecycle
# =============================================================================

@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan handler.

    Sets up resources on startup and cleans up on shutdown.
    """
    logger.info(
        "Starting AI Teacher Backend (Phase 1)",
        environment=settings.environment,
        debug=settings.debug
    )

    # Setup signal handlers for graceful shutdown
    loop = asyncio.get_event_loop()

    def shutdown_handler():
        logger.info("Shutdown signal received")
        asyncio.create_task(shutdown_all_bots())

    # Note: Signal handlers work differently on Windows
    try:
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, shutdown_handler)
    except NotImplementedError:
        # Windows doesn't support add_signal_handler
        pass

    yield

    # Cleanup on shutdown
    logger.info("Shutting down AI Teacher Backend")
    await shutdown_all_bots()
    logger.info("Shutdown complete")


async def shutdown_all_bots():
    """Stop all active bots."""
    for room_name, bot in list(active_bots.items()):
        logger.info(f"Stopping bot in room: {room_name}")
        try:
            await bot.stop()
        except Exception as e:
            logger.error(f"Error stopping bot in {room_name}: {e}")
    active_bots.clear()


# =============================================================================
# FastAPI Application
# =============================================================================

app = FastAPI(
    title="AI Teacher Backend",
    description="Phase 1: Audio Foundation - Real-time AI teacher with voice interaction",
    version="1.0.0-phase1",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Configure appropriately for production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =============================================================================
# API Endpoints
# =============================================================================

@app.get("/api/health", response_model=HealthResponse)
async def health_check():
    """
    Health check endpoint.

    Returns the current health status of the service.
    """
    return HealthResponse(
        status="healthy",
        environment=settings.environment,
        active_bots=len(active_bots)
    )


@app.post(
    "/api/classrooms/{room_name}/start",
    response_model=BotStatusResponse,
    responses={
        409: {"model": ErrorResponse, "description": "Bot already running"},
        500: {"model": ErrorResponse, "description": "Failed to start bot"}
    }
)
async def start_bot(room_name: str, request: StartBotRequest = None):
    """
    Start an AI teacher bot in a classroom.

    The bot will join the specified LiveKit room and begin
    listening for student speech. It will respond to questions
    and can be interrupted at any time.

    Args:
        room_name: Name of the LiveKit room to join
        request: Optional configuration for the bot

    Returns:
        BotStatusResponse with initial status
    """
    request = request or StartBotRequest()

    # Check if bot already exists
    if room_name in active_bots:
        existing_bot = active_bots[room_name]
        if existing_bot.is_running:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Bot already running in room: {room_name}"
            )
        # Remove stale bot
        del active_bots[room_name]

    logger.info(
        "Starting bot",
        room=room_name,
        bot_name=request.bot_name
    )

    try:
        # Create and start bot
        bot = LiveKitBot(
            room_name=room_name,
            bot_name=request.bot_name,
            bot_identity=request.bot_identity
        )

        room_info = await bot.start()
        active_bots[room_name] = bot

        logger.info(
            "Bot started successfully",
            room=room_name,
            room_sid=room_info.room_id
        )

        return BotStatusResponse(
            room_name=room_name,
            is_running=True,
            state=bot.state.value,
            session_duration_s=0,
            exchanges=0,
            interruptions=0
        )

    except Exception as e:
        logger.error(
            "Failed to start bot",
            room=room_name,
            error=str(e)
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to start bot: {str(e)}"
        )


@app.post(
    "/api/classrooms/{room_name}/stop",
    response_model=BotStatusResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Bot not found"}
    }
)
async def stop_bot(room_name: str):
    """
    Stop an AI teacher bot in a classroom.

    Gracefully stops the bot and disconnects from the room.

    Args:
        room_name: Name of the room

    Returns:
        BotStatusResponse with final status
    """
    if room_name not in active_bots:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No bot found in room: {room_name}"
        )

    bot = active_bots[room_name]

    # Get stats before stopping
    session = bot.session
    exchanges = session.total_exchanges if session else 0
    interruptions = session.interruptions if session else 0

    logger.info("Stopping bot", room=room_name)

    try:
        await bot.stop()
        del active_bots[room_name]

        return BotStatusResponse(
            room_name=room_name,
            is_running=False,
            state=None,
            session_duration_s=None,
            exchanges=exchanges,
            interruptions=interruptions
        )

    except Exception as e:
        logger.error(
            "Error stopping bot",
            room=room_name,
            error=str(e)
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error stopping bot: {str(e)}"
        )


@app.get(
    "/api/classrooms/{room_name}/status",
    response_model=BotStatusResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Bot not found"}
    }
)
async def get_bot_status(room_name: str):
    """
    Get the status of a bot in a classroom.

    Returns current state, session info, and statistics.

    Args:
        room_name: Name of the room

    Returns:
        BotStatusResponse with current status
    """
    if room_name not in active_bots:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No bot found in room: {room_name}"
        )

    bot = active_bots[room_name]
    session = bot.session

    import time
    session_duration = (
        time.time() - session.started_at
        if session else 0
    )

    return BotStatusResponse(
        room_name=room_name,
        is_running=bot.is_running,
        state=bot.state.value,
        session_duration_s=session_duration,
        exchanges=session.total_exchanges if session else 0,
        interruptions=session.interruptions if session else 0
    )


@app.get("/api/classrooms/{room_name}/stats")
async def get_bot_stats(room_name: str):
    """
    Get detailed statistics for a bot.

    Returns comprehensive stats from all components.

    Args:
        room_name: Name of the room

    Returns:
        Detailed statistics dictionary
    """
    if room_name not in active_bots:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No bot found in room: {room_name}"
        )

    bot = active_bots[room_name]
    return bot.get_stats()


@app.get("/api/classrooms")
async def list_active_classrooms():
    """
    List all active classrooms with bots.

    Returns:
        List of room names with active bots
    """
    return {
        "classrooms": list(active_bots.keys()),
        "count": len(active_bots)
    }


@app.post("/api/classrooms/{room_name}/set-topic")
async def set_bot_topic(room_name: str, request: dict):
    """
    Set the teaching topic for a bot.

    Use this to tell the teacher WHAT subject to teach.
    The bot will create a lesson plan around this topic.

    Args:
        room_name: Name of the room
        request: {"topic": "subject name"} e.g., {"topic": "Mathematics"}

    Returns:
        Success message with lesson info
    """
    from pydantic import BaseModel

    class TopicRequest(BaseModel):
        topic: str

    if room_name not in active_bots:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No bot found in room: {room_name}"
        )

    try:
        topic_data = TopicRequest(**request)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid request. Use: {\"topic\": \"subject name\"}"
        )

    bot = active_bots[room_name]
    topic = topic_data.topic.strip()

    if not topic:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Topic cannot be empty"
        )

    # Set topic on teacher brain
    if hasattr(bot._response_generator, 'set_topic'):
        bot._response_generator.set_topic(topic)
        logger.info(f"Topic set for bot in {room_name}: {topic}")
        return {
            "success": True,
            "room": room_name,
            "topic": topic,
            "message": f"Teacher will now teach about: {topic}"
        }
    else:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Bot does not support topic setting (using old ResponseGenerator)"
        )


@app.get("/api/token")
def get_token(room: str, identity: str):
    """
    Generate a token for a student to join a LiveKit room.

    Use this token at https://meet.livekit.io to join the room.

    Args:
        room: Room name (same as used in /start)
        identity: Your name (e.g., "student1")

    Returns:
        JWT token to join the room
    """
    from livekit import api

    token = api.AccessToken(
        settings.livekit.api_key,
        settings.livekit.api_secret
    )
    token.with_identity(identity)
    token.with_name(identity)
    token.with_grants(api.VideoGrants(
        room_join=True,
        room=room,
        can_publish=True,
        can_subscribe=True,
    ))

    return {"token": token.to_jwt()}


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    import uvicorn

    logger.info("Starting server...")

    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        log_level="info"
    )
