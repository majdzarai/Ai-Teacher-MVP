"""
Session Memory for AI Teacher Phase 2.

Tracks the current teaching session state including:
- Conversation history
- Student model
- Lesson state
"""

import time
import uuid
from typing import Optional, List
from models.teaching import (
    SessionState,
    StudentModel,
    LessonState,
    LessonPlan,
    ConversationTurn,
    ComprehensionResult,
    ComprehensionLevel,
    TeachingDecision,
    TeachingStyle
)
from utils.logger import get_logger

logger = get_logger(__name__)


class SessionMemory:
    """
    Manages teaching session state.

    Tracks:
    - Conversation history
    - Student learning model
    - Lesson progress
    - Last interactions
    """

    def __init__(self):
        """Initialize session memory."""
        self._session: Optional[SessionState] = None
        self._total_sessions = 0

    def start_session(
        self,
        lesson: Optional[LessonPlan] = None,
        session_id: Optional[str] = None
    ) -> SessionState:
        """
        Start a new teaching session.

        Args:
            lesson: Optional lesson plan to teach
            session_id: Optional session ID (auto-generated if not provided)

        Returns:
            The new session state
        """
        self._total_sessions += 1

        lesson_state = LessonState()
        if lesson:
            lesson_state.lesson = lesson
            lesson_state.current_step_index = 0
            lesson_state.started_at = time.time()

        self._session = SessionState(
            session_id=session_id or str(uuid.uuid4())[:8],
            started_at=time.time(),
            lesson_state=lesson_state,
            student_model=StudentModel(),
            conversation_turns=[],
            is_active=True
        )

        logger.info(
            "Session started",
            session_id=self._session.session_id,
            lesson=lesson.name if lesson else "None"
        )

        return self._session

    def get_current(self) -> SessionState:
        """
        Get current session state.

        Creates a new session if none exists.
        """
        if self._session is None:
            self.start_session()
        return self._session

    def update(
        self,
        student_said: str,
        teacher_said: str,
        comprehension: Optional[ComprehensionResult] = None,
        decision: Optional[TeachingDecision] = None
    ) -> None:
        """
        Update session with latest exchange.

        Args:
            student_said: What the student said
            teacher_said: What the teacher responded
            comprehension: Analysis of student comprehension
            decision: Teaching decision made
        """
        if not self._session:
            self.start_session()

        # Add conversation turns
        self._session.add_turn("student", student_said)
        self._session.add_turn("teacher", teacher_said)

        # Update last inputs
        self._session.last_student_input = student_said
        self._session.last_teacher_response = teacher_said
        self._session.last_decision = decision
        self._session.last_comprehension = comprehension

        # Update student model
        if comprehension:
            self._session.student_model.update_comprehension(comprehension.level)
            self._session.student_model.total_exchanges += 1

            # Track struggled concepts
            if comprehension.level in [ComprehensionLevel.NONE, ComprehensionLevel.CONFUSED]:
                if comprehension.misconceptions:
                    for m in comprehension.misconceptions:
                        if m not in self._session.student_model.struggled_concepts:
                            self._session.student_model.struggled_concepts.append(m)

            # Track mastered concepts
            if comprehension.level == ComprehensionLevel.MASTERY:
                if comprehension.correct_elements:
                    for c in comprehension.correct_elements:
                        if c not in self._session.student_model.mastered_concepts:
                            self._session.student_model.mastered_concepts.append(c)

        # Update lesson state attempt count
        if decision:
            if decision.action.value in ["re_explain", "simplify", "give_example"]:
                self._session.lesson_state.attempt_count += 1
            elif decision.action.value == "advance":
                # Reset attempt count for new step
                self._session.lesson_state.attempt_count = 0

        logger.debug(
            "Session updated",
            exchanges=self._session.student_model.total_exchanges
        )

    def mark_step_complete(self) -> None:
        """Mark current lesson step as complete."""
        if not self._session:
            return

        state = self._session.lesson_state
        if state.current_step_index not in state.steps_completed:
            state.steps_completed.append(state.current_step_index)
        state.attempt_count = 0

    def advance_step(self) -> bool:
        """
        Advance to next lesson step.

        Returns:
            True if advanced, False if lesson complete
        """
        if not self._session:
            return False

        state = self._session.lesson_state
        self.mark_step_complete()

        if state.lesson and state.current_step_index < len(state.lesson.steps) - 1:
            state.current_step_index += 1
            state.attempt_count = 0
            logger.info(
                "Advanced to step",
                step=state.current_step_index + 1
            )
            return True

        return False

    def mark_interruption(self, interrupted_text: str = "") -> None:
        """Mark that student interrupted."""
        if self._session:
            self._session.student_model.interruption_count += 1

    def get_conversation_context(self, turns: int = 5) -> str:
        """Get recent conversation as string."""
        if not self._session:
            return ""
        return self._session.get_conversation_context(turns)

    def get_topic(self) -> str:
        """Get current topic being taught."""
        if not self._session or not self._session.lesson_state.lesson:
            return ""

        lesson = self._session.lesson_state.lesson
        step = self._session.lesson_state.current_step

        if step:
            return f"{lesson.name}: {step.title}"
        return lesson.name

    def get_expected_concepts(self) -> List[str]:
        """Get expected concepts for current step."""
        if not self._session:
            return []

        step = self._session.lesson_state.current_step
        if step:
            return step.concepts
        return []

    def update_preferred_style(self, style: TeachingStyle) -> None:
        """Update student's preferred teaching style."""
        if self._session:
            # Keep last 5 successful styles
            styles = self._session.student_model.preferred_styles
            styles.append(style)
            if len(styles) > 5:
                styles.pop(0)

    def end_session(self) -> dict:
        """
        End the current session.

        Returns:
            Session summary statistics
        """
        if not self._session:
            return {}

        self._session.is_active = False
        duration = time.time() - self._session.started_at

        summary = {
            "session_id": self._session.session_id,
            "duration_s": duration,
            "total_exchanges": self._session.student_model.total_exchanges,
            "interruptions": self._session.student_model.interruption_count,
            "steps_completed": len(self._session.lesson_state.steps_completed),
            "final_comprehension": (
                self._session.student_model.comprehension_history[-1].value
                if self._session.student_model.comprehension_history
                else "unknown"
            )
        }

        logger.info("Session ended", **summary)
        return summary

    def get_stats(self) -> dict:
        """Get memory statistics."""
        session_info = None
        if self._session:
            session_info = {
                "session_id": self._session.session_id,
                "is_active": self._session.is_active,
                "exchanges": self._session.student_model.total_exchanges,
                "current_step": self._session.lesson_state.current_step_index,
                "turns": len(self._session.conversation_turns)
            }

        return {
            "total_sessions": self._total_sessions,
            "current_session": session_info
        }
