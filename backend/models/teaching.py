"""
Teaching Models for AI Teacher Phase 2.

Pydantic models for the Teacher Brain system including:
- Comprehension levels and results
- Teaching actions and decisions
- Lesson plans and progress tracking
- Session state management
"""

from pydantic import BaseModel, Field
from typing import List, Optional
from enum import Enum
from dataclasses import dataclass, field
import time


class ComprehensionLevel(str, Enum):
    """Student's understanding level."""
    NONE = "none"
    CONFUSED = "confused"
    PARTIAL = "partial"
    GOOD = "good"
    MASTERY = "mastery"


class TeachingAction(str, Enum):
    """What the teacher should do next."""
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
    GREET = "greet"
    END_LESSON = "end_lesson"


class TeachingStyle(str, Enum):
    """How to deliver the content."""
    DIRECT = "direct"
    SOCRATIC = "socratic"
    ANALOGY = "analogy"
    SCAFFOLDED = "scaffolded"
    CONVERSATIONAL = "conversational"


class EmotionState(str, Enum):
    """Detected student emotion."""
    NEUTRAL = "neutral"
    CONFUSED = "confused"
    FRUSTRATED = "frustrated"
    CURIOUS = "curious"
    BORED = "bored"
    EXCITED = "excited"
    CONFIDENT = "confident"


class LessonStepType(str, Enum):
    """Types of lesson steps."""
    INTRO = "intro"
    CONCEPT = "concept"
    EXAMPLE = "example"
    EXERCISE = "exercise"
    EVALUATION = "evaluation"
    RECAP = "recap"


# Pydantic models for API/storage
class LessonStep(BaseModel):
    """A single step in a lesson."""
    id: int
    type: LessonStepType
    title: str
    content_summary: str
    concepts: List[str] = []
    required_for_advance: bool = True


class LessonPlan(BaseModel):
    """A complete lesson plan."""
    id: str
    name: str
    subject: str
    grade_level: int = 7
    steps: List[LessonStep] = []
    learning_objectives: List[str] = []


class ComprehensionResult(BaseModel):
    """Result of comprehension analysis."""
    level: ComprehensionLevel
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)
    misconceptions: List[str] = []
    correct_elements: List[str] = []
    emotion: EmotionState = EmotionState.NEUTRAL
    needs_clarification: bool = False
    is_question: bool = False
    is_off_topic: bool = False


class TeachingDecision(BaseModel):
    """Decision on what to do next."""
    action: TeachingAction
    target_step: int = 0
    content_query: Optional[str] = None
    needs_curriculum: bool = False
    reasoning: str = ""


class StyleSelection(BaseModel):
    """Selected teaching style."""
    primary_style: TeachingStyle = TeachingStyle.DIRECT
    tone: str = "encouraging"
    pace: str = "normal"
    complexity: str = "standard"


class ConversationTurn(BaseModel):
    """A single turn in the conversation."""
    role: str  # "student" or "teacher"
    content: str
    timestamp: float = Field(default_factory=time.time)


# Dataclasses for runtime state (faster than Pydantic for internal use)
@dataclass
class LessonState:
    """Runtime state of current lesson."""
    lesson: Optional[LessonPlan] = None
    current_step_index: int = 0
    steps_completed: List[int] = field(default_factory=list)
    steps_failed: List[int] = field(default_factory=list)
    attempt_count: int = 0  # Attempts on current step
    time_spent_s: float = 0.0
    started_at: float = field(default_factory=time.time)

    @property
    def current_step(self) -> Optional[LessonStep]:
        """Get current step."""
        if self.lesson and 0 <= self.current_step_index < len(self.lesson.steps):
            return self.lesson.steps[self.current_step_index]
        return None

    @property
    def is_complete(self) -> bool:
        """Check if lesson is complete."""
        if not self.lesson:
            return False
        return self.current_step_index >= len(self.lesson.steps)

    @property
    def progress_percent(self) -> float:
        """Get progress percentage."""
        if not self.lesson or not self.lesson.steps:
            return 0.0
        return (len(self.steps_completed) / len(self.lesson.steps)) * 100


@dataclass
class StudentModel:
    """Tracks student's learning patterns."""
    comprehension_history: List[ComprehensionLevel] = field(default_factory=list)
    preferred_styles: List[TeachingStyle] = field(default_factory=list)
    struggled_concepts: List[str] = field(default_factory=list)
    mastered_concepts: List[str] = field(default_factory=list)
    average_response_time_s: float = 3.0
    interruption_count: int = 0
    total_exchanges: int = 0

    def update_comprehension(self, level: ComprehensionLevel):
        """Add comprehension to history (keep last 10)."""
        self.comprehension_history.append(level)
        if len(self.comprehension_history) > 10:
            self.comprehension_history.pop(0)

    @property
    def recent_comprehension_avg(self) -> float:
        """Get average recent comprehension (0-4 scale)."""
        if not self.comprehension_history:
            return 2.0  # Default to partial
        level_values = {
            ComprehensionLevel.NONE: 0,
            ComprehensionLevel.CONFUSED: 1,
            ComprehensionLevel.PARTIAL: 2,
            ComprehensionLevel.GOOD: 3,
            ComprehensionLevel.MASTERY: 4
        }
        values = [level_values[l] for l in self.comprehension_history]
        return sum(values) / len(values)


@dataclass
class SessionState:
    """Complete session state."""
    session_id: str = ""
    started_at: float = field(default_factory=time.time)
    lesson_state: LessonState = field(default_factory=LessonState)
    student_model: StudentModel = field(default_factory=StudentModel)
    conversation_turns: List[ConversationTurn] = field(default_factory=list)
    last_teacher_response: str = ""
    last_student_input: str = ""
    last_decision: Optional[TeachingDecision] = None
    last_comprehension: Optional[ComprehensionResult] = None
    is_active: bool = True

    def add_turn(self, role: str, content: str):
        """Add a conversation turn."""
        self.conversation_turns.append(ConversationTurn(role=role, content=content))
        # Keep last 20 turns for context
        if len(self.conversation_turns) > 20:
            self.conversation_turns.pop(0)

    def get_conversation_context(self, turns: int = 5) -> str:
        """Get recent conversation as string."""
        recent = self.conversation_turns[-turns:] if self.conversation_turns else []
        lines = []
        for turn in recent:
            role = "Student" if turn.role == "student" else "Teacher"
            lines.append(f"{role}: {turn.content}")
        return "\n".join(lines)
