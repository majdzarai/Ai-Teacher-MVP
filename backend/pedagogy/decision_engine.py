"""
Decision Engine for AI Teacher Phase 2.

Decides what teaching action to take based on:
- Student comprehension
- Lesson state
- Teaching history
"""

from typing import Optional, List
from models.teaching import (
    TeachingDecision,
    TeachingAction,
    ComprehensionResult,
    ComprehensionLevel,
    EmotionState,
    LessonState
)
from brain.llm_controller import LLMController
from brain.system_prompts import get_decision_prompt
from utils.logger import get_logger

logger = get_logger(__name__)


class DecisionEngine:
    """
    Decides the next teaching action.

    Uses a rule-based approach for speed, with LLM fallback for edge cases.
    """

    def __init__(self, llm: Optional[LLMController] = None):
        """Initialize decision engine."""
        self._llm = llm
        self._total_decisions = 0

    def set_llm(self, llm: LLMController):
        """Set LLM controller."""
        self._llm = llm

    async def decide(
        self,
        student_input: str,
        comprehension: ComprehensionResult,
        lesson_state: LessonState,
        conversation_history: str = ""
    ) -> TeachingDecision:
        """
        Decide the next teaching action.

        Args:
            student_input: What the student said
            comprehension: Analysis of student comprehension
            lesson_state: Current lesson state
            conversation_history: Recent conversation

        Returns:
            TeachingDecision with action and reasoning
        """
        self._total_decisions += 1

        # Get current context
        topic = ""
        current_step = 0
        total_steps = 1

        if lesson_state.lesson:
            topic = lesson_state.lesson.name
            current_step = lesson_state.current_step_index + 1
            total_steps = len(lesson_state.lesson.steps)

        attempt_count = lesson_state.attempt_count

        # Rule-based decision (fast path)
        decision = self._rule_based_decide(
            student_input,
            comprehension,
            lesson_state,
            attempt_count
        )

        if decision:
            logger.debug(
                "Rule-based decision",
                action=decision.action.value,
                reasoning=decision.reasoning
            )
            return decision

        # LLM decision for complex cases
        if self._llm:
            try:
                decision = await self._llm_decide(
                    student_input,
                    comprehension,
                    topic,
                    current_step,
                    total_steps,
                    attempt_count,
                    conversation_history
                )
                if decision:
                    return decision
            except Exception as e:
                logger.warning("LLM decision failed", error=str(e))

        # Default fallback
        return TeachingDecision(
            action=TeachingAction.EXPLAIN,
            reasoning="Default: continue explaining",
            needs_curriculum=True,
            content_query=topic
        )

    def _rule_based_decide(
        self,
        student_input: str,
        comprehension: ComprehensionResult,
        lesson_state: LessonState,
        attempt_count: int
    ) -> Optional[TeachingDecision]:
        """
        Rule-based decision making (fast).

        Returns None if rules don't apply and LLM should decide.
        """
        level = comprehension.level
        emotion = comprehension.emotion
        is_question = comprehension.is_question
        is_off_topic = comprehension.is_off_topic

        topic = lesson_state.lesson.name if lesson_state.lesson else ""

        # Handle off-topic
        if is_off_topic:
            return TeachingDecision(
                action=TeachingAction.REDIRECT,
                reasoning="Student went off-topic, need to redirect",
                needs_curriculum=False
            )

        # Handle questions
        if is_question:
            return TeachingDecision(
                action=TeachingAction.ANSWER_QUESTION,
                reasoning="Student asked a question",
                needs_curriculum=True,
                content_query=student_input
            )

        # Handle frustrated student
        if emotion == EmotionState.FRUSTRATED:
            return TeachingDecision(
                action=TeachingAction.MOTIVATE,
                reasoning="Student frustrated, need encouragement",
                needs_curriculum=False
            )

        # Handle bored student
        if emotion == EmotionState.BORED:
            if level in [ComprehensionLevel.GOOD, ComprehensionLevel.MASTERY]:
                return TeachingDecision(
                    action=TeachingAction.ADVANCE,
                    reasoning="Student bored but understands, move forward",
                    needs_curriculum=True
                )
            else:
                return TeachingDecision(
                    action=TeachingAction.GIVE_EXERCISE,
                    reasoning="Student bored, give hands-on activity",
                    needs_curriculum=True,
                    content_query=f"exercise for {topic}"
                )

        # Decision based on comprehension level
        if level == ComprehensionLevel.NONE:
            if attempt_count >= 3:
                return TeachingDecision(
                    action=TeachingAction.SIMPLIFY,
                    reasoning="Multiple attempts failed, simplify drastically",
                    needs_curriculum=True,
                    content_query=f"simplest explanation of {topic}"
                )
            return TeachingDecision(
                action=TeachingAction.RE_EXPLAIN,
                reasoning="Student doesn't understand, try different approach",
                needs_curriculum=True,
                content_query=topic
            )

        if level == ComprehensionLevel.CONFUSED:
            if attempt_count >= 2:
                return TeachingDecision(
                    action=TeachingAction.GIVE_EXAMPLE,
                    reasoning="Still confused, provide concrete example",
                    needs_curriculum=True,
                    content_query=f"example of {topic}"
                )
            return TeachingDecision(
                action=TeachingAction.RE_EXPLAIN,
                reasoning="Student confused, clarify",
                needs_curriculum=True,
                content_query=topic
            )

        if level == ComprehensionLevel.PARTIAL:
            return TeachingDecision(
                action=TeachingAction.ASK_CHECK,
                reasoning="Partial understanding, check with question",
                needs_curriculum=False
            )

        if level == ComprehensionLevel.GOOD:
            # Check if we should give exercise or advance
            if attempt_count == 0:
                return TeachingDecision(
                    action=TeachingAction.ASK_CHECK,
                    reasoning="Good understanding, verify with question",
                    needs_curriculum=False
                )
            return TeachingDecision(
                action=TeachingAction.ADVANCE,
                reasoning="Good understanding confirmed, advance",
                needs_curriculum=True
            )

        if level == ComprehensionLevel.MASTERY:
            # Check if lesson is complete
            if lesson_state.is_complete:
                return TeachingDecision(
                    action=TeachingAction.END_LESSON,
                    reasoning="Lesson complete, student has mastered content",
                    needs_curriculum=False
                )
            return TeachingDecision(
                action=TeachingAction.ADVANCE,
                reasoning="Mastery achieved, move to next step",
                needs_curriculum=True
            )

        # No clear rule applies
        return None

    async def _llm_decide(
        self,
        student_input: str,
        comprehension: ComprehensionResult,
        topic: str,
        current_step: int,
        total_steps: int,
        attempt_count: int,
        conversation_history: str
    ) -> Optional[TeachingDecision]:
        """Use LLM for complex decision making."""
        system, user = get_decision_prompt(
            student_input=student_input,
            topic=topic,
            current_step=current_step,
            total_steps=total_steps,
            comprehension_level=comprehension.level.value,
            emotion=comprehension.emotion.value,
            attempt_count=attempt_count,
            is_question=comprehension.is_question,
            is_off_topic=comprehension.is_off_topic,
            conversation_history=conversation_history
        )

        result = await self._llm.generate_json(user, system)

        if not result:
            return None

        action_str = result.get("action", "explain").lower()
        action_map = {
            "explain": TeachingAction.EXPLAIN,
            "re_explain": TeachingAction.RE_EXPLAIN,
            "simplify": TeachingAction.SIMPLIFY,
            "ask_check": TeachingAction.ASK_CHECK,
            "give_example": TeachingAction.GIVE_EXAMPLE,
            "give_exercise": TeachingAction.GIVE_EXERCISE,
            "evaluate_answer": TeachingAction.EVALUATE_ANSWER,
            "advance": TeachingAction.ADVANCE,
            "recap": TeachingAction.RECAP,
            "motivate": TeachingAction.MOTIVATE,
            "redirect": TeachingAction.REDIRECT,
            "answer_question": TeachingAction.ANSWER_QUESTION,
            "greet": TeachingAction.GREET,
            "end_lesson": TeachingAction.END_LESSON
        }

        action = action_map.get(action_str, TeachingAction.EXPLAIN)

        return TeachingDecision(
            action=action,
            reasoning=result.get("reasoning", "LLM decision"),
            needs_curriculum=result.get("needs_curriculum", False),
            content_query=result.get("content_query")
        )

    def get_stats(self) -> dict:
        """Get engine statistics."""
        return {
            "total_decisions": self._total_decisions
        }
