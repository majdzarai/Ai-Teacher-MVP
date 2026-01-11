# Phase 2: Teacher Brain Integration

**Phase:** 2 of 5
**Name:** Teacher Brain
**Priority:** CRITICAL - Transforms voice chatbot into AI Teacher
**Dependency:** Phase 1 (Audio Foundation) must be 100% complete

---

## 1. Objective

Phase 2 replaces the placeholder `ResponseGenerator` with a full **Teacher Brain** that delivers real pedagogy over the existing voice pipeline.

### What Changes

| Component | Phase 1 | Phase 2 |
|-----------|---------|---------|
| Response Logic | Pattern matching | LLM-powered pedagogy |
| Knowledge Source | Hardcoded responses | Curriculum RAG |
| Student Model | None | Comprehension tracking |
| Teaching Strategy | None | Adaptive pedagogy |
| Memory | Per-response only | Session + lesson history |

### What Does NOT Change

| Component | Status |
|-----------|--------|
| `livekit_bot.py` | Unchanged |
| `audio_listener.py` | Unchanged |
| `vad_handler.py` | Unchanged |
| `stt_streamer.py` | Unchanged |
| `tts_streamer.py` | Unchanged |
| `interruption_controller.py` | Unchanged |
| State machine (IDLE/LISTENING/SPEAKING/INTERRUPTED) | Unchanged |

---

## 2. Integration Architecture

### 2.1 Single Integration Point

Phase 2 plugs in at exactly ONE location:

```
STT Final Transcript
        |
        v
+-------------------+
|  TeacherBrain     |  <-- NEW (Phase 2)
|  .generate()      |
+-------------------+
        |
        v
Response Text --> TTS
```

### 2.2 Interface Contract

The `TeacherBrain` must implement the same interface as `ResponseGenerator`:

```python
# backend/brain/teacher_brain.py

class TeacherBrain:
    """
    Replaces ResponseGenerator for Phase 2.
    Same interface, pedagogical intelligence inside.
    """

    async def generate(
        self,
        transcript: TranscriptResult,
        context: Optional[dict] = None
    ) -> GeneratedResponse:
        """
        Generate pedagogically-informed response.

        Args:
            transcript: Student speech from STT
            context: Optional session context

        Returns:
            GeneratedResponse with teaching content
        """
        pass
```

### 2.3 Swap Mechanism

In `livekit_bot.py`, one line changes:

```python
# Phase 1:
self._response_generator = ResponseGenerator()

# Phase 2:
self._response_generator = TeacherBrain(curriculum_path, settings)
```

This is the ONLY modification to Phase 1 code.

---

## 3. Teacher Brain Architecture

### 3.1 Module Structure

```
backend/
├── brain/
│   ├── __init__.py
│   ├── response_generator.py      # Phase 1 (keep for fallback)
│   ├── teacher_brain.py           # NEW: Main orchestrator
│   ├── llm_controller.py          # NEW: LLM interface
│   ├── system_prompts.py          # NEW: Prompt templates
│   └── state_machine.py           # NEW: Teaching state
│
├── pedagogy/                       # NEW MODULE
│   ├── __init__.py
│   ├── comprehension_analyzer.py  # Diagnose understanding
│   ├── teaching_strategy.py       # Select teaching approach
│   ├── lesson_planner.py          # Manage lesson flow
│   └── decision_engine.py         # Decide next action
│
├── curriculum/                     # NEW MODULE
│   ├── __init__.py
│   ├── parser.py                  # Extract from textbook
│   ├── textbook_loader.py         # Load PDF/documents
│   ├── lesson_tracker.py          # Track progress
│   └── rag_engine.py              # Retrieval for teaching
│
├── memory/                         # NEW MODULE
│   ├── __init__.py
│   ├── session_memory.py          # Current session state
│   ├── conversation_buffer.py     # Recent exchanges
│   ├── student_model.py           # Track student understanding
│   └── lesson_history.py          # What was taught
```

### 3.2 Component Flow

```
┌─────────────────────────────────────────────────────────────────┐
│                        TEACHER BRAIN                             │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  Student Speech (from STT)                                       │
│         │                                                        │
│         v                                                        │
│  ┌─────────────────┐                                            │
│  │ SessionMemory   │ ─── Load current context                   │
│  └────────┬────────┘                                            │
│           │                                                      │
│           v                                                      │
│  ┌─────────────────┐     ┌─────────────────┐                   │
│  │ Comprehension   │────>│ StudentModel    │                   │
│  │ Analyzer        │     │ (update)        │                   │
│  └────────┬────────┘     └─────────────────┘                   │
│           │                                                      │
│           v                                                      │
│  ┌─────────────────┐                                            │
│  │ DecisionEngine  │ ─── What should teacher do next?           │
│  └────────┬────────┘                                            │
│           │                                                      │
│           v                                                      │
│  ┌─────────────────┐     ┌─────────────────┐                   │
│  │ TeachingStrategy│────>│ RAGEngine       │                   │
│  │ (select style)  │     │ (get content)   │                   │
│  └────────┬────────┘     └─────────────────┘                   │
│           │                                                      │
│           v                                                      │
│  ┌─────────────────┐                                            │
│  │ LLMController   │ ─── Generate response                      │
│  └────────┬────────┘                                            │
│           │                                                      │
│           v                                                      │
│  Response Text (to TTS)                                          │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## 4. Core Components Specification

### 4.1 TeacherBrain (Orchestrator)

**File:** `backend/brain/teacher_brain.py`

**Purpose:** Central coordinator that manages the teaching loop.

```python
@dataclass
class TeachingContext:
    """Current teaching state passed between components."""

    lesson: LessonPlan                 # Current lesson being taught
    current_step: int                   # Current step in lesson
    student_input: str                  # What student just said
    comprehension: ComprehensionLevel   # Student's understanding
    emotion: Optional[EmotionState]     # Detected emotion
    decision: TeachingDecision          # What to do next
    teaching_style: TeachingStyle       # How to respond
    curriculum_context: str             # RAG-retrieved content

class TeacherBrain:
    def __init__(
        self,
        curriculum_path: Optional[str] = None,
        settings: Optional[TeacherSettings] = None
    ):
        self._session_memory = SessionMemory()
        self._comprehension = ComprehensionAnalyzer()
        self._decision_engine = DecisionEngine()
        self._teaching_strategy = TeachingStrategy()
        self._rag = RAGEngine(curriculum_path)
        self._llm = LLMController()
        self._lesson_tracker = LessonTracker()

    async def generate(
        self,
        transcript: TranscriptResult,
        context: Optional[dict] = None
    ) -> GeneratedResponse:
        # 1. Load session context
        session = self._session_memory.get_current()

        # 2. Analyze comprehension
        comprehension = await self._comprehension.analyze(
            transcript.text,
            session.lesson_context
        )

        # 3. Decide next action
        decision = await self._decision_engine.decide(
            student_input=transcript.text,
            comprehension=comprehension,
            lesson_state=session.lesson_state
        )

        # 4. Select teaching style
        style = self._teaching_strategy.select(
            decision=decision,
            student_profile=session.student_model
        )

        # 5. Get curriculum content if needed
        curriculum_context = ""
        if decision.needs_curriculum:
            curriculum_context = await self._rag.retrieve(
                query=decision.content_query,
                lesson=session.current_lesson
            )

        # 6. Generate response via LLM
        response_text = await self._llm.generate_teaching_response(
            student_input=transcript.text,
            decision=decision,
            style=style,
            curriculum_context=curriculum_context,
            session=session
        )

        # 7. Update memory
        self._session_memory.update(
            student_said=transcript.text,
            teacher_said=response_text,
            comprehension=comprehension,
            decision=decision
        )

        return GeneratedResponse(
            text=response_text,
            input_type=self._map_decision_to_input_type(decision),
            input_text=transcript.text,
            confidence=transcript.confidence,
            should_continue_lesson=decision.action != TeachingAction.END_LESSON
        )
```

### 4.2 ComprehensionAnalyzer

**File:** `backend/pedagogy/comprehension_analyzer.py`

**Purpose:** Evaluate student understanding from their response.

```python
class ComprehensionLevel(str, Enum):
    NONE = "none"                 # Student has no understanding
    CONFUSED = "confused"         # Student misunderstands
    PARTIAL = "partial"           # Student partially understands
    GOOD = "good"                 # Student understands well
    MASTERY = "mastery"           # Student has mastered concept

@dataclass
class ComprehensionResult:
    level: ComprehensionLevel
    confidence: float                    # 0.0 - 1.0
    misconceptions: List[str]            # Detected wrong ideas
    correct_elements: List[str]          # What student got right
    emotion_signals: Optional[str]       # Frustration, confusion, etc.
    needs_clarification: bool            # Student asked question

class ComprehensionAnalyzer:
    def __init__(self, llm: LLMController):
        self._llm = llm

    async def analyze(
        self,
        student_response: str,
        lesson_context: LessonContext
    ) -> ComprehensionResult:
        """
        Analyze student response for understanding level.

        Uses LLM to:
        1. Compare response against expected concepts
        2. Detect misconceptions
        3. Identify emotional cues
        4. Determine if student is asking vs answering
        """
        pass
```

### 4.3 DecisionEngine

**File:** `backend/pedagogy/decision_engine.py`

**Purpose:** Decide what the teacher should do next.

```python
class TeachingAction(str, Enum):
    EXPLAIN = "explain"                     # Teach new concept
    RE_EXPLAIN = "re_explain"               # Try different explanation
    SIMPLIFY = "simplify"                   # Break down further
    ASK_CHECK = "ask_check"                 # Ask comprehension question
    GIVE_EXAMPLE = "give_example"           # Provide example
    GIVE_EXERCISE = "give_exercise"         # Give practice problem
    EVALUATE_ANSWER = "evaluate_answer"     # Check student's answer
    ADVANCE = "advance"                     # Move to next step
    RECAP = "recap"                         # Summarize before moving on
    MOTIVATE = "motivate"                   # Encourage struggling student
    REDIRECT = "redirect"                   # Bring back to topic
    ANSWER_QUESTION = "answer_question"     # Answer student's question
    END_LESSON = "end_lesson"               # Conclude the lesson

@dataclass
class TeachingDecision:
    action: TeachingAction
    target_step: int                        # Which lesson step
    content_query: Optional[str]            # Query for RAG if needed
    needs_curriculum: bool                  # Whether to fetch content
    reasoning: str                          # Why this decision

class DecisionEngine:
    def __init__(self, llm: LLMController):
        self._llm = llm

    async def decide(
        self,
        student_input: str,
        comprehension: ComprehensionResult,
        lesson_state: LessonState
    ) -> TeachingDecision:
        """
        Decide next teaching action based on:
        - What student said/asked
        - Their comprehension level
        - Where we are in the lesson
        - Teaching history (what we already tried)
        """
        pass
```

**Decision Matrix:**

| Comprehension | Student Action | Decision |
|--------------|----------------|----------|
| NONE | Silent | MOTIVATE, then RE_EXPLAIN |
| NONE | Wrong answer | SIMPLIFY concept |
| CONFUSED | Asked question | ANSWER_QUESTION |
| CONFUSED | Wrong answer | RE_EXPLAIN with analogy |
| PARTIAL | Correct answer | ASK_CHECK deeper |
| PARTIAL | Wrong answer | GIVE_EXAMPLE |
| GOOD | Correct answer | ADVANCE or GIVE_EXERCISE |
| MASTERY | Correct answer | ADVANCE to next step |
| Any | Off-topic | REDIRECT to lesson |

### 4.4 TeachingStrategy

**File:** `backend/pedagogy/teaching_strategy.py`

**Purpose:** Select how to deliver content.

```python
class TeachingStyle(str, Enum):
    DIRECT = "direct"                 # Clear, straightforward explanation
    SOCRATIC = "socratic"             # Guide through questions
    ANALOGY = "analogy"               # Use relatable comparisons
    SCAFFOLDED = "scaffolded"         # Build up step by step
    DISCOVERY = "discovery"           # Let student figure out
    STORYTELLING = "storytelling"     # Wrap in narrative

@dataclass
class StyleSelection:
    primary_style: TeachingStyle
    tone: str                          # "encouraging", "patient", "enthusiastic"
    pace: str                          # "slow", "normal", "quick"
    complexity: str                    # "simplified", "standard", "advanced"

class TeachingStrategy:
    def select(
        self,
        decision: TeachingDecision,
        student_profile: StudentModel
    ) -> StyleSelection:
        """
        Select teaching style based on:
        - What action we're taking
        - Student's learning patterns
        - What styles worked before
        """
        pass
```

### 4.5 LessonTracker

**File:** `backend/curriculum/lesson_tracker.py`

**Purpose:** Track progress through lesson.

```python
@dataclass
class LessonStep:
    id: int
    type: str                          # "intro", "concept", "example", "exercise", "evaluation"
    title: str
    content_summary: str
    required_for_advance: bool         # Must master before moving on
    estimated_duration_s: int

@dataclass
class LessonPlan:
    id: str
    name: str
    subject: str
    grade_level: int
    steps: List[LessonStep]
    learning_objectives: List[str]
    prerequisites: List[str]

@dataclass
class LessonState:
    lesson: LessonPlan
    current_step_index: int
    steps_completed: List[int]
    steps_failed: List[int]
    time_spent_s: float
    started_at: float

class LessonTracker:
    def __init__(self):
        self._current_lesson: Optional[LessonState] = None

    def start_lesson(self, lesson: LessonPlan) -> LessonState:
        """Initialize new lesson."""
        pass

    def advance_step(self) -> Optional[LessonStep]:
        """Move to next step. Returns None if lesson complete."""
        pass

    def mark_step_complete(self, step_index: int) -> None:
        """Mark a step as successfully completed."""
        pass

    def mark_step_failed(self, step_index: int) -> None:
        """Mark a step as needing more work."""
        pass

    def get_current_step(self) -> LessonStep:
        """Get the current step."""
        pass

    def is_lesson_complete(self) -> bool:
        """Check if all required steps are done."""
        pass
```

### 4.6 RAGEngine

**File:** `backend/curriculum/rag_engine.py`

**Purpose:** Retrieve relevant curriculum content.

```python
@dataclass
class CurriculumChunk:
    content: str                        # The text content
    source: str                         # File/page reference
    chunk_type: str                     # "definition", "example", "exercise", etc.
    relevance_score: float

class RAGEngine:
    def __init__(self, curriculum_path: Optional[str] = None):
        self._embeddings = None         # Embedding model
        self._vector_store = None       # Vector database
        self._curriculum_loaded = False

    async def load_curriculum(self, path: str) -> None:
        """
        Load and index curriculum from:
        - PDF textbooks
        - Markdown files
        - Structured JSON lessons
        """
        pass

    async def retrieve(
        self,
        query: str,
        lesson: Optional[LessonPlan] = None,
        top_k: int = 3
    ) -> str:
        """
        Retrieve relevant curriculum content.

        Returns concatenated relevant chunks.
        """
        pass
```

### 4.7 SessionMemory

**File:** `backend/memory/session_memory.py`

**Purpose:** Track session state.

```python
@dataclass
class StudentModel:
    """Tracks student's learning state."""

    comprehension_history: List[ComprehensionLevel]  # Recent comprehension
    preferred_styles: List[TeachingStyle]            # What works
    struggled_concepts: List[str]                    # What was hard
    mastered_concepts: List[str]                     # What they know
    average_response_time_s: float                   # Engagement indicator
    interruption_count: int                          # Participation level

@dataclass
class SessionState:
    session_id: str
    started_at: float
    lesson_state: LessonState
    student_model: StudentModel
    conversation_turns: List[ConversationTurn]       # Recent exchanges
    current_teaching_context: Optional[TeachingContext]

class SessionMemory:
    def __init__(self):
        self._current_session: Optional[SessionState] = None

    def start_session(self, lesson: LessonPlan) -> SessionState:
        """Start a new teaching session."""
        pass

    def get_current(self) -> SessionState:
        """Get current session state."""
        pass

    def update(
        self,
        student_said: str,
        teacher_said: str,
        comprehension: ComprehensionResult,
        decision: TeachingDecision
    ) -> None:
        """Update session with latest exchange."""
        pass

    def get_conversation_context(self, turns: int = 5) -> str:
        """Get recent conversation as string for LLM context."""
        pass
```

---

## 5. LLM Integration

### 5.1 LLMController

**File:** `backend/brain/llm_controller.py`

**Purpose:** Interface with LLM for all reasoning tasks.

```python
class LLMController:
    def __init__(self, settings: LLMSettings):
        self._provider = settings.provider      # "openai", "anthropic", "local"
        self._model = settings.model
        self._client = self._init_client()

    async def generate_teaching_response(
        self,
        student_input: str,
        decision: TeachingDecision,
        style: StyleSelection,
        curriculum_context: str,
        session: SessionState
    ) -> str:
        """Generate teaching response using LLM."""

        prompt = self._build_teaching_prompt(
            student_input=student_input,
            decision=decision,
            style=style,
            curriculum_context=curriculum_context,
            conversation_history=session.get_conversation_context()
        )

        response = await self._call_llm(prompt)
        return response

    async def analyze_comprehension(
        self,
        student_response: str,
        expected_concepts: List[str],
        lesson_context: str
    ) -> ComprehensionResult:
        """Analyze student comprehension using LLM."""
        pass

    async def decide_action(
        self,
        student_input: str,
        comprehension: ComprehensionResult,
        lesson_state: LessonState,
        teaching_history: List[TeachingDecision]
    ) -> TeachingDecision:
        """Decide next teaching action using LLM."""
        pass
```

### 5.2 System Prompts

**File:** `backend/brain/system_prompts.py`

```python
TEACHER_SYSTEM_PROMPT = """
You are an expert teacher conducting a one-on-one lesson with a student.

CURRENT LESSON: {lesson_name}
CURRENT STEP: {step_name}
LEARNING OBJECTIVE: {objective}

TEACHING RULES:
1. Never skip ahead if student doesn't understand
2. Use simple language appropriate for grade {grade_level}
3. Give ONE concept at a time
4. Ask check questions before moving on
5. Be patient and encouraging
6. Keep responses under 3 sentences for dialogue flow
7. If student is confused, try a different approach

CURRICULUM CONTEXT:
{curriculum_context}

CONVERSATION SO FAR:
{conversation_history}
"""

COMPREHENSION_ANALYSIS_PROMPT = """
Analyze the student's response for understanding.

CURRENT TOPIC: {topic}
EXPECTED CONCEPTS: {expected_concepts}
STUDENT SAID: "{student_response}"

Evaluate:
1. comprehension_level: none | confused | partial | good | mastery
2. misconceptions: List any wrong ideas
3. correct_elements: List what they got right
4. emotion_signals: frustration | confusion | curiosity | confidence | none
5. needs_clarification: true if student asked a question

Return JSON only.
"""

DECISION_PROMPT = """
Decide the next teaching action.

LESSON STATE:
- Step: {current_step} of {total_steps}
- Concept: {current_concept}
- Student comprehension: {comprehension_level}
- Previous attempts: {attempt_count}
- Student emotion: {emotion}

STUDENT JUST SAID: "{student_input}"

Choose action:
- EXPLAIN: New concept
- RE_EXPLAIN: Same concept, different way
- SIMPLIFY: Break down further
- ASK_CHECK: Verify understanding
- GIVE_EXAMPLE: Illustrate with example
- GIVE_EXERCISE: Practice problem
- EVALUATE_ANSWER: Check their answer
- ADVANCE: Move to next step
- RECAP: Summarize
- MOTIVATE: Encourage
- REDIRECT: Back to topic
- ANSWER_QUESTION: Address their question
- END_LESSON: Conclude

Return: action, reasoning
"""
```

---

## 6. Scenario Handling

### 6.1 Core Scenarios

| # | Scenario | Detection | Response Strategy |
|---|----------|-----------|-------------------|
| 1 | Student doesn't understand | `comprehension = NONE` | Simplify, use analogy, scaffold |
| 2 | Student partially understands | `comprehension = PARTIAL` | Fill gaps, give example |
| 3 | Student has misconception | `misconceptions != []` | Correct gently, explain why |
| 4 | Student masters concept | `comprehension = MASTERY` | Advance to next step |
| 5 | Student asks question | `needs_clarification = true` | Answer, then resume |
| 6 | Student goes off-topic | Topic detection | Acknowledge, redirect |
| 7 | Student is silent | Timeout after speech end | Prompt gently |
| 8 | Student is frustrated | `emotion = frustration` | Slow down, motivate |
| 9 | Student is bored | `emotion = boredom` | Speed up, challenge |
| 10 | Student interrupts | Phase 1 handles | Resume with context |

### 6.2 Interruption Handling

Phase 1 handles audio interruption. Phase 2 adds context awareness:

```python
class TeacherBrain:
    async def handle_post_interruption(self, interrupted_text: str) -> str:
        """
        Called when student interrupts.

        Args:
            interrupted_text: What teacher was saying before interruption

        Returns:
            Contextual response acknowledging interruption
        """
        self._session_memory.mark_interruption(interrupted_text)

        # When student speaks after interrupting, acknowledge naturally
        return self._llm.generate_with_context(
            "Student interrupted. Previous context: {interrupted_text}. "
            "Acknowledge their input and continue appropriately."
        )
```

### 6.3 Silence Handling

```python
class TeacherBrain:
    async def handle_silence(self, silence_duration_s: float) -> Optional[str]:
        """
        Generate prompt when student is silent too long.

        Returns None if no action needed, prompt string if should speak.
        """
        if silence_duration_s < 5.0:
            return None  # Wait more

        if silence_duration_s < 10.0:
            return "Take your time. Would you like me to explain again?"

        if silence_duration_s < 20.0:
            return "Are you still there? Let me know if you have questions."

        return "I'll pause here. Say something when you're ready to continue."
```

---

## 7. Data Models (Pydantic)

**File:** `backend/models/teaching.py`

```python
from pydantic import BaseModel
from typing import List, Optional
from enum import Enum

class ComprehensionLevel(str, Enum):
    NONE = "none"
    CONFUSED = "confused"
    PARTIAL = "partial"
    GOOD = "good"
    MASTERY = "mastery"

class TeachingAction(str, Enum):
    EXPLAIN = "explain"
    RE_EXPLAIN = "re_explain"
    SIMPLIFY = "simplify"
    ASK_CHECK = "ask_check"
    GIVE_EXAMPLE = "give_example"
    GIVE_EXERCISE = "give_exercise"
    EVALUATE_ANSWER = "evaluate_answer"
    ADVANCE = "advance"
    RECAP = "recap"
    MOTIVATE = "motivate"
    REDIRECT = "redirect"
    ANSWER_QUESTION = "answer_question"
    END_LESSON = "end_lesson"

class TeachingStyle(str, Enum):
    DIRECT = "direct"
    SOCRATIC = "socratic"
    ANALOGY = "analogy"
    SCAFFOLDED = "scaffolded"
    DISCOVERY = "discovery"

class EmotionState(str, Enum):
    NEUTRAL = "neutral"
    CONFUSED = "confused"
    FRUSTRATED = "frustrated"
    CURIOUS = "curious"
    BORED = "bored"
    EXCITED = "excited"

class LessonStep(BaseModel):
    id: int
    type: str
    title: str
    content_summary: str
    concepts: List[str]
    required_for_advance: bool = True

class LessonPlan(BaseModel):
    id: str
    name: str
    subject: str
    grade_level: int
    steps: List[LessonStep]
    learning_objectives: List[str]

class ComprehensionResult(BaseModel):
    level: ComprehensionLevel
    confidence: float
    misconceptions: List[str] = []
    correct_elements: List[str] = []
    emotion: Optional[EmotionState] = None
    needs_clarification: bool = False

class TeachingDecision(BaseModel):
    action: TeachingAction
    target_step: int
    content_query: Optional[str] = None
    needs_curriculum: bool = False
    reasoning: str

class ConversationTurn(BaseModel):
    role: str  # "student" or "teacher"
    content: str
    timestamp: float
    comprehension: Optional[ComprehensionResult] = None
    decision: Optional[TeachingDecision] = None
```

---

## 8. Configuration

### 8.1 Environment Variables

```bash
# LLM Configuration
LLM_PROVIDER=openai              # openai | anthropic | azure | local
LLM_MODEL=gpt-4o-mini            # Model to use
LLM_API_KEY=your-api-key
LLM_TEMPERATURE=0.7
LLM_MAX_TOKENS=500               # Keep responses concise for voice

# RAG Configuration
RAG_ENABLED=true
RAG_EMBEDDING_MODEL=text-embedding-3-small
RAG_CHUNK_SIZE=500
RAG_CHUNK_OVERLAP=50
RAG_TOP_K=3

# Teacher Behavior
TEACHER_MAX_RETRIES=3            # Max re-explain attempts
TEACHER_SILENCE_TIMEOUT_S=10    # When to prompt silent student
TEACHER_MAX_RESPONSE_LENGTH=100 # Words per response (for voice)

# Curriculum
CURRICULUM_PATH=./curriculum     # Path to curriculum files
```

### 8.2 Settings Class

**File:** `backend/config/teacher_settings.py`

```python
from pydantic_settings import BaseSettings

class LLMSettings(BaseSettings):
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    api_key: str
    temperature: float = 0.7
    max_tokens: int = 500

class RAGSettings(BaseSettings):
    enabled: bool = True
    embedding_model: str = "text-embedding-3-small"
    chunk_size: int = 500
    chunk_overlap: int = 50
    top_k: int = 3

class TeacherSettings(BaseSettings):
    max_retries: int = 3
    silence_timeout_s: float = 10.0
    max_response_words: int = 100
    curriculum_path: str = "./curriculum"

    llm: LLMSettings
    rag: RAGSettings
```

---

## 9. Implementation Steps

### Step 1: Core Infrastructure

1. Create `backend/pedagogy/` module
2. Create `backend/models/teaching.py` with Pydantic models
3. Create `backend/config/teacher_settings.py`
4. Add environment variables

### Step 2: LLM Integration

1. Implement `LLMController` with provider abstraction
2. Create `system_prompts.py` with all prompt templates
3. Test LLM calls independently

### Step 3: Comprehension Analysis

1. Implement `ComprehensionAnalyzer`
2. Test with sample student responses
3. Tune prompts for accuracy

### Step 4: Decision Engine

1. Implement `DecisionEngine`
2. Create decision matrix logic
3. Test decision flow with mock inputs

### Step 5: Teaching Strategy

1. Implement `TeachingStrategy`
2. Create style selection logic
3. Test style-to-prompt mapping

### Step 6: Memory System

1. Implement `SessionMemory`
2. Implement `ConversationBuffer`
3. Implement `StudentModel`
4. Test state persistence across turns

### Step 7: Curriculum System

1. Implement `LessonTracker`
2. Implement basic `LessonPlan` loading
3. Defer full RAG to Step 9

### Step 8: TeacherBrain Assembly

1. Implement `TeacherBrain` class
2. Wire all components together
3. Test full generate() flow

### Step 9: RAG Integration

1. Implement `RAGEngine` with basic embedding
2. Create curriculum loader for JSON/Markdown
3. Defer PDF parsing to Phase 3

### Step 10: Integration Testing

1. Swap `ResponseGenerator` with `TeacherBrain` in `livekit_bot.py`
2. Test full audio pipeline
3. Verify interruption still works
4. Test all scenarios

---

## 10. Testing Requirements

### 10.1 Unit Tests

| Test | What It Verifies |
|------|-----------------|
| `test_comprehension_analyzer.py` | Correct comprehension levels |
| `test_decision_engine.py` | Correct action selection |
| `test_teaching_strategy.py` | Correct style selection |
| `test_session_memory.py` | State persistence |
| `test_lesson_tracker.py` | Lesson progression |

### 10.2 Integration Tests

| Test | What It Verifies |
|------|-----------------|
| `test_teacher_brain_generate.py` | Full generate() pipeline |
| `test_teacher_brain_scenarios.py` | All 10 core scenarios |
| `test_livekit_integration.py` | Works with audio pipeline |
| `test_interruption_with_brain.py` | Interruption still < 100ms |

### 10.3 Manual Tests

```
Test 1: Simple lesson flow
- Start lesson
- Student answers correctly
- Teacher advances
- Repeat until lesson complete

Test 2: Confusion handling
- Student gives wrong answer
- Teacher re-explains
- Student still confused
- Teacher simplifies
- Student understands
- Teacher advances

Test 3: Question handling
- Teacher explaining
- Student asks question
- Teacher answers
- Teacher resumes lesson

Test 4: Interruption context
- Teacher speaking
- Student interrupts
- Teacher stops (< 100ms)
- Student speaks
- Teacher responds with context
```

---

## 11. Latency Requirements

Phase 2 must not break Phase 1 latency targets:

| Stage | Target | Phase 2 Impact |
|-------|--------|----------------|
| VAD detection | < 100ms | None (Phase 1) |
| STT | < 300ms | None (Phase 1) |
| Brain processing | < 400ms | LLM call (new) |
| TTS first chunk | < 300ms | None (Phase 1) |
| **Total** | < 1500ms | Must maintain |

### LLM Latency Mitigation

1. Use streaming LLM responses
2. Start TTS on first sentence, not full response
3. Use faster models (gpt-4o-mini) for reasoning
4. Cache common responses
5. Pre-compute next likely response while speaking

---

## 12. Success Criteria

Phase 2 is complete when:

| Criteria | Metric |
|----------|--------|
| Teacher follows lesson plan | Never skips required steps |
| Teacher adapts to comprehension | Changes strategy on confusion |
| Teacher asks check questions | Before advancing |
| Teacher handles all 10 scenarios | Manual test pass |
| Interruption still works | < 100ms latency |
| No audio overlap | Never |
| Session memory works | Context preserved across turns |
| Response latency | < 1500ms total |
| 10-minute stable session | No crashes |

---

## 13. What's NOT in Phase 2

These are explicitly deferred:

| Feature | Phase |
|---------|-------|
| PDF curriculum parsing | Phase 3 |
| Multi-language support | Phase 3 |
| Advanced RAG (hybrid search) | Phase 3 |
| Avatar integration | Phase 4 |
| Long-term memory (cross-session) | Phase 4 |
| Student authentication | Phase 5 |
| Analytics dashboard | Phase 5 |

---

## 14. File Checklist

New files to create:

```
backend/
├── brain/
│   ├── teacher_brain.py           # Main orchestrator
│   ├── llm_controller.py          # LLM interface
│   └── system_prompts.py          # Prompt templates
│
├── pedagogy/
│   ├── __init__.py
│   ├── comprehension_analyzer.py
│   ├── decision_engine.py
│   ├── teaching_strategy.py
│   └── lesson_planner.py
│
├── curriculum/
│   ├── __init__.py
│   ├── lesson_tracker.py
│   └── rag_engine.py
│
├── memory/
│   ├── __init__.py
│   ├── session_memory.py
│   ├── conversation_buffer.py
│   └── student_model.py
│
├── models/
│   └── teaching.py                 # Pydantic models
│
├── config/
│   └── teacher_settings.py
│
└── tests/
    ├── unit/
    │   ├── test_comprehension.py
    │   ├── test_decision.py
    │   └── test_memory.py
    └── integration/
        └── test_teacher_brain.py
```

Modify (one line only):

```
backend/realtime/livekit_bot.py    # Swap ResponseGenerator for TeacherBrain
```

---

*Phase 2 Document Version: 2.0*
*Last Updated: January 2026*
