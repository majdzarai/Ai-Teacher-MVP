"""
AI Teacher Backend - Phase 1: Audio Foundation

A real-time AI teacher that can join virtual classrooms,
hear students, respond with natural speech, and be
interrupted just like a real human teacher.

Phase 1 Components:
- LiveKit room connection and audio streaming
- Voice Activity Detection (VAD)
- Speech-to-Text (STT) with streaming
- Text-to-Speech (TTS) with streaming
- Interruption handling (<100ms response)
- Simple response generation

Usage:
    from realtime import LiveKitBot

    bot = LiveKitBot("classroom-123")
    await bot.start()
"""

__version__ = "1.0.0-phase1"
__author__ = "AI Teacher Team"
