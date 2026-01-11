"""
Teaching Strategy for AI Teacher Phase 2.

Selects how to deliver content based on:
- Teaching action
- Student profile
- Previous effectiveness
"""

from typing import Optional
from models.teaching import (
    StyleSelection,
    TeachingStyle,
    TeachingDecision,
    TeachingAction,
    StudentModel,
    ComprehensionLevel
)
from utils.logger import get_logger

logger = get_logger(__name__)


# Mapping from action to recommended style
ACTION_STYLE_MAP = {
    TeachingAction.EXPLAIN: TeachingStyle.DIRECT,
    TeachingAction.RE_EXPLAIN: TeachingStyle.ANALOGY,
    TeachingAction.SIMPLIFY: TeachingStyle.SCAFFOLDED,
    TeachingAction.ASK_CHECK: TeachingStyle.SOCRATIC,
    TeachingAction.GIVE_EXAMPLE: TeachingStyle.DIRECT,
    TeachingAction.GIVE_EXERCISE: TeachingStyle.DIRECT,
    TeachingAction.EVALUATE_ANSWER: TeachingStyle.CONVERSATIONAL,
    TeachingAction.ADVANCE: TeachingStyle.DIRECT,
    TeachingAction.RECAP: TeachingStyle.DIRECT,
    TeachingAction.MOTIVATE: TeachingStyle.CONVERSATIONAL,
    TeachingAction.REDIRECT: TeachingStyle.CONVERSATIONAL,
    TeachingAction.ANSWER_QUESTION: TeachingStyle.DIRECT,
    TeachingAction.GREET: TeachingStyle.CONVERSATIONAL,
    TeachingAction.END_LESSON: TeachingStyle.CONVERSATIONAL,
}

# Tone based on recent comprehension
COMPREHENSION_TONE = {
    ComprehensionLevel.NONE: "patient",
    ComprehensionLevel.CONFUSED: "encouraging",
    ComprehensionLevel.PARTIAL: "supportive",
    ComprehensionLevel.GOOD: "enthusiastic",
    ComprehensionLevel.MASTERY: "celebratory",
}

# Pace based on recent comprehension average
def get_pace(avg_comprehension: float) -> str:
    """Get pace based on comprehension average (0-4 scale)."""
    if avg_comprehension < 1.5:
        return "slow"
    elif avg_comprehension < 2.5:
        return "normal"
    else:
        return "quick"


# Complexity based on recent comprehension
def get_complexity(avg_comprehension: float) -> str:
    """Get complexity based on comprehension average."""
    if avg_comprehension < 1.5:
        return "simplified"
    elif avg_comprehension < 3.0:
        return "standard"
    else:
        return "advanced"


class TeachingStrategy:
    """
    Selects teaching style and delivery parameters.

    Adapts based on:
    - What action we're taking
    - Student's learning patterns
    - Recent comprehension levels
    """

    def __init__(self):
        """Initialize strategy selector."""
        self._total_selections = 0

    def select(
        self,
        decision: TeachingDecision,
        student_model: Optional[StudentModel] = None,
        last_comprehension: Optional[ComprehensionLevel] = None
    ) -> StyleSelection:
        """
        Select teaching style for the given decision.

        Args:
            decision: The teaching decision
            student_model: Student's learning profile
            last_comprehension: Most recent comprehension level

        Returns:
            StyleSelection with style, tone, pace, complexity
        """
        self._total_selections += 1

        # Get base style from action
        primary_style = ACTION_STYLE_MAP.get(
            decision.action,
            TeachingStyle.DIRECT
        )

        # Adapt style based on student history
        if student_model and student_model.preferred_styles:
            # If student has preferred styles, consider them
            preferred = student_model.preferred_styles[-1]
            # Only switch if action allows flexibility
            if decision.action in [
                TeachingAction.RE_EXPLAIN,
                TeachingAction.EXPLAIN
            ]:
                primary_style = preferred

        # Get tone from last comprehension
        tone = "encouraging"  # Default
        if last_comprehension:
            tone = COMPREHENSION_TONE.get(last_comprehension, "encouraging")

        # Get pace and complexity from student model
        pace = "normal"
        complexity = "standard"

        if student_model:
            avg = student_model.recent_comprehension_avg
            pace = get_pace(avg)
            complexity = get_complexity(avg)

            # Adjust for specific actions
            if decision.action == TeachingAction.SIMPLIFY:
                complexity = "simplified"
                pace = "slow"
            elif decision.action == TeachingAction.MOTIVATE:
                tone = "warm"
                pace = "slow"

        logger.debug(
            "Style selected",
            action=decision.action.value,
            style=primary_style.value,
            tone=tone,
            pace=pace
        )

        return StyleSelection(
            primary_style=primary_style,
            tone=tone,
            pace=pace,
            complexity=complexity
        )

    def get_style_instructions(self, style: StyleSelection) -> str:
        """
        Get prompt instructions for the selected style.

        Returns string to include in LLM prompt.
        """
        instructions = []

        # Style instructions
        style_guide = {
            TeachingStyle.DIRECT: "Explain clearly and directly. State facts plainly.",
            TeachingStyle.SOCRATIC: "Guide through questions. Ask the student to think.",
            TeachingStyle.ANALOGY: "Use relatable comparisons and analogies.",
            TeachingStyle.SCAFFOLDED: "Break into tiny steps. Build up gradually.",
            TeachingStyle.CONVERSATIONAL: "Be natural and friendly. Like talking to a friend.",
        }
        instructions.append(style_guide.get(
            style.primary_style,
            "Explain clearly."
        ))

        # Tone instructions
        tone_guide = {
            "patient": "Be very patient. Don't rush.",
            "encouraging": "Be encouraging. Praise effort.",
            "supportive": "Be supportive. Acknowledge progress.",
            "enthusiastic": "Show enthusiasm for their understanding!",
            "celebratory": "Celebrate their mastery!",
            "warm": "Be warm and caring.",
        }
        instructions.append(tone_guide.get(
            style.tone,
            "Be encouraging."
        ))

        # Pace instructions
        if style.pace == "slow":
            instructions.append("Go slowly. Pause between ideas.")
        elif style.pace == "quick":
            instructions.append("You can move faster. Student is keeping up.")

        # Complexity instructions
        if style.complexity == "simplified":
            instructions.append("Use very simple words. Short sentences.")
        elif style.complexity == "advanced":
            instructions.append("Can use more technical terms.")

        return " ".join(instructions)

    def get_stats(self) -> dict:
        """Get strategy statistics."""
        return {
            "total_selections": self._total_selections
        }
