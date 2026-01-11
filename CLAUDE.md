# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AI Teacher Avatar - A real-time AI-powered virtual classroom where an AI teacher avatar teaches students through voice interaction. The teacher has a realistic face with lip-sync, listens to students, can be interrupted, and follows curriculum.

**Current Phase:** Phase 2 (Teacher Brain) - LLM-powered pedagogy with curriculum RAG integration.

## Development Commands

### Backend (Python/FastAPI)

```bash
# Navigate to backend
cd backend

# Install dependencies (use virtual environment)
python -m venv venv
venv\Scripts\activate  # Windows
pip install -r requirements.txt

# Run the server
python main.py
# Or with hot reload
uvicorn main:app --reload --port 8000

# Run tests
pytest
pytest tests/unit/              # Unit tests only
pytest tests/integration/       # Integration tests only
pytest -v tests/unit/test_brain.py  # Single test file
pytest --cov                    # With coverage

# Linting and formatting
ruff check .
black .
mypy .
```

### Frontend (Next.js)

```bash
# Navigate to frontend
cd frontend

# Install dependencies
npm install

# Development server
npm run dev

# Build
npm run build

# Lint
npm run lint
```

### Environment Setup

Copy `.env.example` to `.env` in the root directory and configure:
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET` - LiveKit server
- `STT_PROVIDER` (deepgram/whisper) and corresponding API keys
- `TTS_PROVIDER` (elevenlabs/azure) and corresponding API keys
- `VAD_*` settings for voice activity detection tuning

## Architecture

### Backend Component Flow

```
Student Mic → LiveKit → AudioListener → VADHandler → STTStreamer
                                              ↓
                              InterruptionController ← (if SPEAKING)
                                              ↓
                                    TeacherBrain (Phase 2)
                                         │
               ┌─────────────────────────┼─────────────────────────┐
               ↓                         ↓                         ↓
        ComprehensionAnalyzer    DecisionEngine    TeachingStrategy
               │                         │                         │
               └─────────────────────────┼─────────────────────────┘
                                         ↓
                              ┌──────────┴──────────┐
                              ↓                     ↓
                         LLMController         RAGEngine
                      (OpenRouter GPT-4o)   (Curriculum)
                                              ↓
                                       TTSStreamer → LiveKit → Student Speakers
```

### Key Backend Modules

#### Phase 1 (Audio Pipeline)
| Module | Path | Purpose |
|--------|------|---------|
| `LiveKitBot` | `backend/realtime/livekit_bot.py` | Central orchestrator connecting all components |
| `Settings` | `backend/config/settings.py` | Pydantic settings loaded from environment |
| `BotState` | `backend/models/enums.py` | State machine (IDLE→LISTENING→SPEAKING→INTERRUPTED) |
| `VADHandler` | `backend/realtime/vad_handler.py` | Silero VAD for speech detection |
| `STTStreamer` | `backend/speech/stt_streamer.py` | Streaming speech-to-text |
| `TTSStreamer` | `backend/speech/tts_streamer.py` | Streaming text-to-speech |
| `InterruptionController` | `backend/realtime/interruption_controller.py` | Handles student interruptions (<100ms target) |

#### Phase 2 (Teacher Brain)
| Module | Path | Purpose |
|--------|------|---------|
| `TeacherBrain` | `backend/brain/teacher_brain.py` | Main orchestrator - replaces ResponseGenerator |
| `LLMController` | `backend/brain/llm_controller.py` | OpenRouter GPT-4o-mini integration |
| `ComprehensionAnalyzer` | `backend/pedagogy/comprehension_analyzer.py` | Analyzes student understanding |
| `DecisionEngine` | `backend/pedagogy/decision_engine.py` | Decides next teaching action |
| `TeachingStrategy` | `backend/pedagogy/teaching_strategy.py` | Selects teaching style/tone |
| `RAGEngine` | `backend/curriculum/rag_engine.py` | Retrieves curriculum content |
| `LessonTracker` | `backend/curriculum/lesson_tracker.py` | Tracks lesson progress |
| `SessionMemory` | `backend/memory/session_memory.py` | Manages session state |

### State Machine

Valid transitions defined in `backend/models/enums.py`:
- IDLE → LISTENING (first student speech)
- LISTENING → SPEAKING (response ready)
- SPEAKING → LISTENING (finished speaking)
- SPEAKING → INTERRUPTED (student interrupts)
- INTERRUPTED → LISTENING (immediate)

### Frontend Structure

- `app/classroom/[roomId]/page.tsx` - Main classroom view with LiveKit
- `app/teachers/` - Teacher creation and management
- `components/classroom/` - VideoPlayer, AudioControls, TeacherAvatar
- `hooks/useLiveKit.ts`, `useClassroom.ts` - LiveKit and classroom state

## API Endpoints

```
POST /api/classrooms/{room_name}/start  - Start bot in room
POST /api/classrooms/{room_name}/stop   - Stop bot
GET  /api/classrooms/{room_name}/status - Get bot status
GET  /api/classrooms/{room_name}/stats  - Get detailed stats
GET  /api/classrooms                    - List active classrooms
GET  /api/health                        - Health check
```

## Critical Implementation Notes

1. **Interruption Handling** - Must stop TTS within 100ms when student speaks. This is critical for natural conversation feel.

2. **Streaming Everywhere** - STT, TTS, and LLM responses must all stream. Never wait for complete results.

3. **State Machine Enforcement** - All state transitions must go through `is_valid_transition()`. Invalid transitions raise `InvalidStateTransitionError`.

4. **Phase Order** - Follow development phases: Audio Foundation → Teacher Brain → Curriculum → Avatar → Frontend.

5. **Latency Targets**:
   - VAD detection: <100ms
   - STT: <300ms
   - Response generation: <400ms
   - TTS first chunk: <300ms
   - Total round-trip: <1.5s

## External Services

- **LiveKit**: WebRTC platform for real-time audio/video
- **Deepgram/Whisper**: Speech-to-text
- **ElevenLabs/Azure**: Text-to-speech
- **OpenRouter**: LLM API gateway (GPT-4o-mini for teacher brain)
- **RAG Service**: Curriculum retrieval at `https://documentsearch-production-c973.up.railway.app`
- **D-ID**: Avatar generation (Phase 4)
