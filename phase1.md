# Phase 1: Audio Foundation

## Overview

**Phase:** 1 of 5  
**Name:** Audio Foundation  
**Priority:** CRITICAL - Nothing else works without this  
**Focus:** Backend real-time audio only

---

## What This Phase Achieves

Phase 1 answers the fundamental question:

> Can an AI teacher join a live classroom, hear students, speak back, and stop immediately when interrupted?

This is the **backbone** of the entire system. If Phase 1 fails, the project fails.

---

## Why Audio First?

| Wrong Approach | Right Approach |
|----------------|----------------|
| Build avatar first | Build audio first |
| Build UI first | Build audio first |
| Build curriculum first | Build audio first |

**Reason:** A beautiful avatar that can't be interrupted feels robotic. A simple voice that responds naturally feels human.

---

## Phase 1 Scope

### ✅ INCLUDED (Build These)

| Component | Description |
|-----------|-------------|
| LiveKit Connection | AI joins room as participant |
| Audio Subscription | AI receives student audio stream |
| VAD | Detect when student speaks |
| STT Streaming | Convert student speech → text |
| Response Generation | Simple AI replies (placeholder) |
| TTS Streaming | Convert AI text → audio |
| Audio Publishing | AI voice plays in room |
| Interruption Handling | AI stops when student speaks |

### ❌ EXCLUDED (Do NOT Build Yet)

- Avatar / video
- Lip sync
- Curriculum / textbook integration
- Long-term memory
- Teacher personality system
- Frontend UI (beyond basic testing)
- Database persistence
- User authentication

---

## Architecture Principle

### Event-Driven, Not Request-Based

```
❌ WRONG: REST API → AI speaks
✅ RIGHT: Audio event → AI speaks
```

The system reacts to **audio signals**, not HTTP requests.

| What Controls AI | Answer |
|------------------|--------|
| When AI speaks | Audio events |
| When AI listens | Audio events |
| When AI stops | Audio events |
| NOT REST calls | ❌ |

---

## Module Structure (Phase 1)

```
backend/
├── realtime/
│   ├── livekit_bot.py          # Main bot lifecycle
│   ├── room_manager.py         # Room connection handling
│   ├── audio_listener.py       # Receives student audio
│   ├── vad_handler.py          # Voice activity detection
│   └── interruption_controller.py  # Stops AI on interruption
│
├── speech/
│   ├── stt_streamer.py         # Speech-to-text streaming
│   ├── tts_streamer.py         # Text-to-speech streaming
│   └── audio_processor.py      # Audio format handling
│
└── brain/
    └── response_generator.py   # Simple response logic (placeholder)
```

### Module Responsibilities

| Module | Single Responsibility |
|--------|----------------------|
| `livekit_bot.py` | Bot lifecycle: join, leave, manage state |
| `room_manager.py` | Connect to rooms, handle reconnection |
| `audio_listener.py` | Subscribe to and receive audio tracks |
| `vad_handler.py` | Detect speech start/end events |
| `interruption_controller.py` | Stop AI speech on interruption |
| `stt_streamer.py` | Stream audio → text conversion |
| `tts_streamer.py` | Stream text → audio conversion |
| `audio_processor.py` | Handle audio formats and buffers |
| `response_generator.py` | Generate simple AI replies |

---

## Data Flow Diagrams

### Flow 1: Student → AI (Listening Pipeline)

```
┌─────────────────┐
│ Student speaks  │
│ into microphone │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ LiveKit captures│
│ audio track     │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ audio_listener  │
│ receives stream │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ vad_handler     │
│ detects speech  │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ stt_streamer    │
│ converts to text│
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Text transcript │
│ ready for AI    │
└─────────────────┘
```

### Flow 2: AI → Student (Speaking Pipeline)

```
┌─────────────────┐
│ AI generates    │
│ text response   │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ tts_streamer    │
│ converts to     │
│ audio chunks    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ livekit_bot     │
│ publishes audio │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ LiveKit streams │
│ to student      │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Student hears   │
│ AI voice        │
└─────────────────┘
```

### Flow 3: Interruption (Critical Path)

```
┌─────────────────────────────────────────────┐
│           AI IS CURRENTLY SPEAKING          │
└─────────────────────┬───────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────┐
│     Student starts speaking (VAD detects)   │
└─────────────────────┬───────────────────────┘
                      │
                      ▼ (< 100ms)
┌─────────────────────────────────────────────┐
│        interruption_controller fires        │
└─────────────────────┬───────────────────────┘
                      │
         ┌────────────┼────────────┐
         ▼            ▼            ▼
┌─────────────┐ ┌──────────┐ ┌─────────────┐
│ Stop TTS    │ │ Flush    │ │ Change state│
│ generation  │ │ audio    │ │ to LISTENING│
└─────────────┘ │ buffer   │ └─────────────┘
                └──────────┘
                      │
                      ▼
┌─────────────────────────────────────────────┐
│         AI is now silent and listening      │
└─────────────────────────────────────────────┘
```

---

## AI States (Phase 1)

### State Machine

```
┌──────────────────────────────────────────┐
│                                          │
│    ┌─────────┐      ┌──────────┐        │
│    │         │      │          │        │
│    │ IDLE    │─────►│ LISTENING│◄───┐   │
│    │         │      │          │    │   │
│    └─────────┘      └────┬─────┘    │   │
│                          │          │   │
│                          ▼          │   │
│                    ┌──────────┐     │   │
│                    │          │     │   │
│                    │ SPEAKING │─────┘   │
│                    │          │         │
│                    └────┬─────┘         │
│                         │               │
│                         ▼               │
│                  ┌─────────────┐        │
│                  │             │        │
│                  │ INTERRUPTED │────────┘
│                  │             │
│                  └─────────────┘
│                                          │
└──────────────────────────────────────────┘
```

### State Definitions

| State | Description | Entry Condition | Exit Condition |
|-------|-------------|-----------------|----------------|
| `IDLE` | Bot just joined, not active | Bot joins room | Student speaks |
| `LISTENING` | Actively receiving student speech | Student starts speaking | Student stops speaking |
| `SPEAKING` | AI is outputting audio | TTS starts | TTS ends OR interrupted |
| `INTERRUPTED` | AI was cut off by student | VAD detects speech during AI output | Transition to LISTENING |

### State Transition Rules

```
IDLE → LISTENING           : First student speech detected
LISTENING → SPEAKING       : AI response ready, TTS starts
SPEAKING → LISTENING       : AI finishes speaking naturally
SPEAKING → INTERRUPTED     : Student speaks during AI output
INTERRUPTED → LISTENING    : Immediate transition (no delay)
```

---

## Voice Activity Detection (VAD)

### Purpose

VAD answers: "Is someone speaking right now?"

### VAD Requirements

| Requirement | Target |
|-------------|--------|
| Detection latency | < 100ms |
| False positive rate | < 5% |
| Works with | Various microphones |
| Handles | Background noise |

### VAD Events

```python
# Events the VAD handler must emit
VAD_EVENTS = {
    "speech_started": "Student began speaking",
    "speech_ongoing": "Student is still speaking", 
    "speech_ended": "Student stopped speaking"
}
```

### VAD Integration Points

| Event | System Reaction |
|-------|-----------------|
| `speech_started` | Start STT, check for interruption |
| `speech_ongoing` | Continue STT streaming |
| `speech_ended` | Finalize transcript, trigger AI response |

### Recommended VAD Options

| Option | Pros | Cons |
|--------|------|------|
| Silero VAD | Accurate, lightweight | Requires PyTorch |
| WebRTC VAD | Built into LiveKit | Less accurate |
| Custom energy-based | Simple | Noise sensitive |

**Recommendation:** Start with Silero VAD for accuracy.

---

## Speech-to-Text (STT)

### Requirements

| Requirement | Specification |
|-------------|---------------|
| Mode | Streaming (not batch) |
| Latency | Partial results < 300ms |
| Languages | Start with English |
| Accuracy | > 90% for clear speech |

### STT Behavior

```
Student speaks: "What is a derivative?"

Timeline:
[0.0s] Student starts speaking
[0.3s] Partial: "What"
[0.5s] Partial: "What is"
[0.8s] Partial: "What is a"
[1.0s] Partial: "What is a derivative"
[1.2s] Student stops (silence detected)
[1.3s] Final: "What is a derivative?"
```

### STT Rules

- ✅ Stream partials for responsiveness
- ✅ Use final transcript for AI response
- ❌ Never send silence to STT (waste of resources)
- ❌ Never wait for punctuation to finalize

### Recommended STT Options

| Option | Pros | Cons |
|--------|------|------|
| Deepgram | Fast, accurate, streaming | Paid API |
| AssemblyAI | Good accuracy | Paid API |
| Whisper (local) | Free, accurate | Higher latency |
| Azure Speech | Enterprise grade | Complex setup |

**Recommendation:** Deepgram for lowest latency.

---

## Text-to-Speech (TTS)

### Requirements

| Requirement | Specification |
|-------------|---------------|
| Mode | Streaming (not batch) |
| First byte latency | < 300ms |
| Voice quality | Natural, not robotic |
| Interruption | Must be stoppable mid-word |

### TTS Behavior

```
AI response: "A derivative measures how fast something changes."

Timeline:
[0.0s] Text received
[0.2s] First audio chunk generated
[0.3s] First audio plays to student
[0.5s] Second chunk plays
...continues streaming...
[2.0s] Full sentence complete
```

### TTS Rules

- ✅ Stream audio chunks as generated
- ✅ Track which chunk is currently playing
- ✅ Support immediate cancellation
- ❌ Never wait for full audio before playing
- ❌ Never finish sentence if interrupted

### TTS Streaming Architecture

```
Text: "Hello, how are you today?"
         │
         ▼
┌─────────────────────────────────┐
│        TTS Engine               │
│  ┌─────┐ ┌─────┐ ┌─────┐       │
│  │Chunk│ │Chunk│ │Chunk│ ...   │
│  │  1  │ │  2  │ │  3  │       │
│  └──┬──┘ └──┬──┘ └──┬──┘       │
└─────┼───────┼───────┼──────────┘
      │       │       │
      ▼       ▼       ▼
   [Play]  [Play]  [Play] → Student hears progressively
```

### Recommended TTS Options

| Option | Pros | Cons |
|--------|------|------|
| ElevenLabs | Best quality, streaming | Expensive |
| Azure TTS | Good quality, fast | Complex |
| Google TTS | Reliable | Less natural |
| Cartesia | Low latency | Newer service |

**Recommendation:** ElevenLabs for quality, Cartesia for speed.

---

## Interruption Handling (CRITICAL)

### This Is The Most Important Feature

An AI that can't be interrupted feels robotic. This must be **perfect**.

### Definition of Interruption

```
Interruption = (AI is SPEAKING) AND (VAD detects student speech)
```

### Interruption Response (Must Be Instant)

When interruption detected:

```
1. [0ms]   VAD fires speech_started
2. [10ms]  interruption_controller receives event
3. [20ms]  TTS.stop() called
4. [30ms]  Audio buffer flushed
5. [40ms]  State changed to INTERRUPTED
6. [50ms]  Transition to LISTENING
7. [100ms] AI is completely silent
```

**Total time: < 100ms**

### Interruption Controller Logic

```
┌─────────────────────────────────────────────────┐
│           INTERRUPTION CONTROLLER               │
├─────────────────────────────────────────────────┤
│                                                 │
│  Input: VAD speech_started event                │
│                                                 │
│  Check: Is current state SPEAKING?              │
│    │                                            │
│    ├─► NO: Ignore (normal speech start)         │
│    │                                            │
│    └─► YES: INTERRUPT!                          │
│          │                                      │
│          ├─► Call tts_streamer.stop()           │
│          ├─► Call audio_processor.flush()       │
│          ├─► Set state = INTERRUPTED            │
│          ├─► Log interruption event             │
│          └─► Emit interruption_complete         │
│                                                 │
└─────────────────────────────────────────────────┘
```

### What NOT To Do

| ❌ Wrong | ✅ Right |
|----------|----------|
| Wait for AI sentence to end | Stop immediately |
| Fade out audio | Cut audio instantly |
| Finish current word | Stop mid-word if needed |
| Ask "did you say something?" | Just listen |

---

## Response Generation (Phase 1 - Simplified)

### Phase 1 Brain Is Intentionally Simple

In Phase 1, the AI brain is a **placeholder**. Full intelligence comes in Phase 2.

### Phase 1 Response Rules

| Input | Response |
|-------|----------|
| Any question | Simple acknowledgment + brief answer |
| Greeting | Return greeting |
| Unclear speech | Ask to repeat |

### Example Phase 1 Responses

```
Student: "Hello"
AI: "Hello! How can I help you today?"

Student: "What is math?"
AI: "Math is the study of numbers and patterns. Would you like to know more?"

Student: "Can you explain derivatives?"
AI: "Derivatives measure how things change. I'll explain more about this topic."
```

### Why Keep It Simple?

- Focus on audio pipeline quality
- Test interruption without complex logic
- Avoid debugging brain + audio simultaneously
- Brain complexity added in Phase 2

---

## LiveKit Integration

### AI as Room Participant

The AI teacher is a **first-class participant** in LiveKit:

```
LiveKit Room
├── Student 1 (real person)
├── Student 2 (real person)
└── AI Teacher (bot participant)
```

### LiveKit Bot Capabilities

| Capability | Phase 1 Status |
|------------|----------------|
| Join room | ✅ Required |
| Leave room | ✅ Required |
| Subscribe to audio | ✅ Required |
| Publish audio | ✅ Required |
| Subscribe to video | ❌ Not needed |
| Publish video | ❌ Not needed (Phase 4) |

### Room Connection Flow

```
1. Backend receives "start class" signal
2. Backend creates LiveKit bot instance
3. Bot authenticates with LiveKit server
4. Bot joins specified room
5. Bot subscribes to all audio tracks
6. Bot publishes its own audio track
7. Bot enters IDLE state
8. Bot waits for student speech
```

### Handling Multiple Students

In Phase 1, handle the **loudest/most recent speaker**:

```
Student A speaks → AI listens to A
Student B speaks (A still talking) → AI focuses on B
Student A stops → AI continues with B
```

Advanced multi-student handling is post-MVP.

---

## Latency Budget

### Target: < 1.5 seconds total

| Stage | Max Time | Notes |
|-------|----------|-------|
| VAD detection | 100ms | Must be instant |
| STT streaming | 300ms | Partial results faster |
| AI thinking | 400ms | Phase 1 brain is fast |
| TTS first audio | 300ms | Streaming helps |
| Network/buffer | 200ms | Varies by connection |
| **Total** | **1300ms** | Target < 1500ms |

### Latency Optimization Priority

1. **VAD** - Most critical, affects interruption feel
2. **TTS start** - Affects response feel
3. **STT** - Can use partials to reduce perceived delay
4. **AI thinking** - Fast in Phase 1, optimize in Phase 2

---

## Error Handling

### Audio Errors

| Error | Response |
|-------|----------|
| STT fails | Log error, continue listening |
| TTS fails | Log error, skip response |
| Audio track drops | Attempt reconnection |
| VAD fails | Fall back to energy-based detection |

### Connection Errors

| Error | Response |
|-------|----------|
| Room connection lost | Attempt reconnect (3 tries) |
| LiveKit server unreachable | Log error, notify system |
| Authentication fails | Log error, do not retry |

### Recovery Behavior

```
On any error:
1. Log full error details
2. Maintain current state if possible
3. Do not crash the bot
4. Continue listening for next student input
```

---

## Testing Requirements

### Phase 1 is NOT complete until all tests pass.

### Test 1: Basic Connection

```
Setup: Start LiveKit room
Action: AI bot joins room
Expect: Bot visible as participant
Result: ✅ Pass / ❌ Fail
```

### Test 2: Audio Reception

```
Setup: AI bot in room, student with mic
Action: Student speaks
Expect: Bot receives audio data
Result: ✅ Pass / ❌ Fail
```

### Test 3: Speech Detection

```
Setup: AI bot listening
Action: Student speaks for 3 seconds then stops
Expect: VAD fires speech_started, then speech_ended
Result: ✅ Pass / ❌ Fail
```

### Test 4: Transcription

```
Setup: AI bot listening
Action: Student says "Hello, can you hear me?"
Expect: STT produces matching transcript
Result: ✅ Pass / ❌ Fail
```

### Test 5: AI Response

```
Setup: AI bot listening
Action: Student asks "What is two plus two?"
Expect: AI responds with audio containing "four"
Result: ✅ Pass / ❌ Fail
```

### Test 6: Student Hears AI

```
Setup: AI bot in room with student
Action: AI speaks
Expect: Student hears AI voice clearly
Result: ✅ Pass / ❌ Fail
```

### Test 7: Mid-Sentence Interruption (CRITICAL)

```
Setup: AI is speaking a long response
Action: Student says "Stop" while AI is talking
Expect: AI stops within 200ms
Result: ✅ Pass / ❌ Fail
```

### Test 8: Rapid Interruptions

```
Setup: AI is speaking
Action: Student interrupts 3 times in 10 seconds
Expect: AI stops each time, no audio overlap
Result: ✅ Pass / ❌ Fail
```

### Test 9: Silence Handling

```
Setup: AI and student in room
Action: 30 seconds of silence
Expect: AI remains quiet, no random speech
Result: ✅ Pass / ❌ Fail
```

### Test 10: Long Conversation

```
Setup: AI and student in room
Action: 10 back-and-forth exchanges
Expect: No degradation, no memory leaks, stable audio
Result: ✅ Pass / ❌ Fail
```

---

## Success Criteria

### Phase 1 is COMPLETE when:

| Criteria | Status |
|----------|--------|
| AI joins room automatically | ⬜ |
| Students hear AI voice clearly | ⬜ |
| AI hears and transcribes students | ⬜ |
| VAD detects speech accurately | ⬜ |
| AI responds to questions | ⬜ |
| Interruption stops AI in < 200ms | ⬜ |
| No audio overlap ever | ⬜ |
| 10+ minute stable session | ⬜ |
| All 10 tests pass | ⬜ |

### Phase 1 is NOT complete if:

- ❌ Any test fails
- ❌ Interruption takes > 200ms
- ❌ Audio ever overlaps
- ❌ Bot crashes during conversation
- ❌ Latency exceeds 2 seconds

---

## Configuration (Phase 1)

### Environment Variables

```
# LiveKit
LIVEKIT_URL=wss://your-livekit-server.com
LIVEKIT_API_KEY=your-api-key
LIVEKIT_API_SECRET=your-api-secret

# Speech-to-Text
STT_PROVIDER=deepgram
DEEPGRAM_API_KEY=your-deepgram-key

# Text-to-Speech
TTS_PROVIDER=elevenlabs
ELEVENLABS_API_KEY=your-elevenlabs-key
ELEVENLABS_VOICE_ID=your-voice-id

# VAD
VAD_THRESHOLD=0.5
VAD_MIN_SPEECH_MS=250
VAD_MIN_SILENCE_MS=500
```

### Audio Settings

```
# Audio format
SAMPLE_RATE=16000
CHANNELS=1
CHUNK_SIZE_MS=20

# Buffer settings
AUDIO_BUFFER_SIZE=4096
MAX_BUFFER_DURATION_MS=500
```

---

## Development Steps

### Recommended Build Order

```
Step 1: LiveKit connection
        └── Bot joins room, stays connected

Step 2: Audio subscription
        └── Bot receives student audio

Step 3: VAD integration
        └── Bot detects speech events

Step 4: STT integration
        └── Bot transcribes speech

Step 5: Simple response
        └── Bot generates text reply

Step 6: TTS integration
        └── Bot converts reply to audio

Step 7: Audio publishing
        └── Student hears bot voice

Step 8: Interruption handling
        └── Bot stops when interrupted

Step 9: Testing & debugging
        └── All tests pass

Step 10: Stability testing
         └── 30-minute sessions without issues
```

### Do NOT Skip Steps

Each step depends on the previous. Do not jump ahead.

---

## What Comes Next

### After Phase 1 is 100% complete:

| Phase | Focus |
|-------|-------|
| Phase 2 | Teacher brain + session memory |
| Phase 3 | Curriculum & textbook grounding |
| Phase 4 | Avatar & lip sync |
| Phase 5 | Frontend polish |

### Do NOT proceed to Phase 2 until:

- All Phase 1 tests pass
- Interruption is instant
- Audio is stable for 30+ minutes
- No crashes or memory leaks

---

## Instructions for AI Coding Assistants

When implementing Phase 1:

1. **Read this entire document first**
2. **Follow the build order exactly**
3. **Test each step before moving on**
4. **Interruption handling is the priority**
5. **Do not add avatar/video code**
6. **Do not add curriculum logic**
7. **Do not add frontend beyond basic testing**
8. **Do not optimize prematurely**
9. **Log everything for debugging**
10. **Ask questions if something is unclear**

This document is the **single source of truth** for Phase 1.

---

## Quick Reference

### Key Files

```
realtime/livekit_bot.py      → Main bot logic
realtime/vad_handler.py      → Speech detection
realtime/interruption_controller.py → Stop AI speech
speech/stt_streamer.py       → Voice to text
speech/tts_streamer.py       → Text to voice
brain/response_generator.py  → Simple AI replies
```

### Key Events

```
speech_started    → Student began talking
speech_ended      → Student stopped talking
ai_speaking       → AI is outputting audio
ai_interrupted    → AI was cut off
```

### Key States

```
IDLE        → Waiting for first speech
LISTENING   → Receiving student speech
SPEAKING    → Outputting AI audio
INTERRUPTED → AI was cut off, transitioning to listen
```

---

*Phase 1 Document Version: 1.0*  
*Last Updated: January 2026*