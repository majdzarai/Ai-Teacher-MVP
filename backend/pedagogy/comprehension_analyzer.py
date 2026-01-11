"""
Comprehension Analyzer for AI Teacher Phase 2.

Analyzes student responses to determine understanding level.
Uses LLM for deep analysis, with fast heuristics for common cases.
"""

import re
from typing import Optional, List
from models.teaching import (
    ComprehensionResult,
    ComprehensionLevel,
    EmotionState
)
from brain.llm_controller import LLMController
from brain.system_prompts import get_comprehension_prompt
from utils.logger import get_logger

logger = get_logger(__name__)


# Quick patterns for fast detection (no LLM needed)
QUESTION_PATTERNS = [
    r'\?$',
    r'^(what|who|where|when|why|how|can|could|would|is|are|do|does|did)\b',
    r'^(tell me|explain|help)\b',
]

CONFUSION_PATTERNS = [
    r'\b(confused|don\'t understand|what do you mean|huh|what)\b',
    r'\b(lost|unclear|makes no sense)\b',
    r'^(i don\'t know|idk|no idea)\b',
]

FRUSTRATION_PATTERNS = [
    r'\b(frustrated|annoyed|this is hard|give up|can\'t do)\b',
    r'\b(stupid|hate|boring)\b',
]

CONFIDENCE_PATTERNS = [
    r'\b(i think|i believe|so basically|let me try)\b',
    r'\b(the answer is|it\'s|that\'s)\b',
]

OFF_TOPIC_PATTERNS = [
    r'\b(weather|lunch|break|bathroom|game|movie|music)\b',
    r'\b(can we talk about|let\'s talk about)\b',
]


class ComprehensionAnalyzer:
    """
    Analyzes student comprehension from their responses.

    Uses a two-tier approach:
    1. Fast heuristics for common patterns
    2. LLM analysis for complex cases
    """

    def __init__(self, llm: Optional[LLMController] = None):
        """Initialize analyzer."""
        self._llm = llm
        self._total_analyses = 0

    def set_llm(self, llm: LLMController):
        """Set LLM controller (for lazy initialization)."""
        self._llm = llm

    async def analyze(
        self,
        student_response: str,
        teacher_said: str = "",
        topic: str = "",
        expected_concepts: Optional[List[str]] = None
    ) -> ComprehensionResult:
        """
        Analyze student response for comprehension level.

        Args:
            student_response: What the student said
            teacher_said: What the teacher said before
            topic: Current topic being taught
            expected_concepts: Concepts student should mention

        Returns:
            ComprehensionResult with level, emotion, etc.
        """
        self._total_analyses += 1
        response_lower = student_response.lower().strip()

        # Quick check for very short responses
        if len(response_lower) < 3:
            return ComprehensionResult(
                level=ComprehensionLevel.NONE,
                confidence=0.3,
                emotion=EmotionState.CONFUSED,
                needs_clarification=True
            )

        # Fast pattern detection
        is_question = self._detect_question(response_lower)
        is_confused = self._detect_confusion(response_lower)
        is_frustrated = self._detect_frustration(response_lower)
        is_confident = self._detect_confidence(response_lower)
        is_off_topic = self._detect_off_topic(response_lower)

        # Detect emotion
        emotion = EmotionState.NEUTRAL
        if is_frustrated:
            emotion = EmotionState.FRUSTRATED
        elif is_confused:
            emotion = EmotionState.CONFUSED
        elif is_confident:
            emotion = EmotionState.CONFIDENT
        elif is_question:
            emotion = EmotionState.CURIOUS

        # Quick return for obvious cases
        if is_confused and not is_question:
            return ComprehensionResult(
                level=ComprehensionLevel.CONFUSED,
                confidence=0.7,
                emotion=emotion,
                is_question=is_question,
                is_off_topic=is_off_topic,
                needs_clarification=True
            )

        if is_off_topic:
            return ComprehensionResult(
                level=ComprehensionLevel.PARTIAL,  # Assume partial, needs redirect
                confidence=0.5,
                emotion=emotion,
                is_question=is_question,
                is_off_topic=True
            )

        # Use LLM for deeper analysis if available
        if self._llm and teacher_said and topic:
            try:
                return await self._llm_analyze(
                    student_response,
                    teacher_said,
                    topic,
                    expected_concepts or [],
                    emotion,
                    is_question
                )
            except Exception as e:
                logger.warning("LLM analysis failed, using heuristics", error=str(e))

        # Heuristic-based level estimation
        level = self._estimate_level_heuristic(
            student_response,
            expected_concepts or []
        )

        return ComprehensionResult(
            level=level,
            confidence=0.5,
            emotion=emotion,
            is_question=is_question,
            is_off_topic=is_off_topic,
            needs_clarification=is_question or is_confused
        )

    async def _llm_analyze(
        self,
        student_response: str,
        teacher_said: str,
        topic: str,
        expected_concepts: List[str],
        emotion: EmotionState,
        is_question: bool
    ) -> ComprehensionResult:
        """Use LLM for detailed comprehension analysis."""
        system, user = get_comprehension_prompt(
            student_response,
            teacher_said,
            topic,
            expected_concepts
        )

        result = await self._llm.generate_json(user, system)

        if not result:
            # Fallback to heuristic
            level = self._estimate_level_heuristic(student_response, expected_concepts)
            return ComprehensionResult(
                level=level,
                confidence=0.5,
                emotion=emotion,
                is_question=is_question
            )

        # Parse LLM result
        level_str = result.get("level", "partial").lower()
        level_map = {
            "none": ComprehensionLevel.NONE,
            "confused": ComprehensionLevel.CONFUSED,
            "partial": ComprehensionLevel.PARTIAL,
            "good": ComprehensionLevel.GOOD,
            "mastery": ComprehensionLevel.MASTERY
        }
        level = level_map.get(level_str, ComprehensionLevel.PARTIAL)

        emotion_str = result.get("emotion", "neutral").lower()
        emotion_map = {
            "neutral": EmotionState.NEUTRAL,
            "confused": EmotionState.CONFUSED,
            "frustrated": EmotionState.FRUSTRATED,
            "curious": EmotionState.CURIOUS,
            "bored": EmotionState.BORED,
            "excited": EmotionState.EXCITED,
            "confident": EmotionState.CONFIDENT
        }
        detected_emotion = emotion_map.get(emotion_str, emotion)

        return ComprehensionResult(
            level=level,
            confidence=result.get("confidence", 0.5),
            misconceptions=result.get("misconceptions", []),
            correct_elements=result.get("correct_elements", []),
            emotion=detected_emotion,
            is_question=result.get("is_question", is_question),
            is_off_topic=result.get("is_off_topic", False),
            needs_clarification=result.get("needs_clarification", False)
        )

    def _detect_question(self, text: str) -> bool:
        """Check if response is a question."""
        for pattern in QUESTION_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    def _detect_confusion(self, text: str) -> bool:
        """Check for confusion signals."""
        for pattern in CONFUSION_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    def _detect_frustration(self, text: str) -> bool:
        """Check for frustration signals."""
        for pattern in FRUSTRATION_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    def _detect_confidence(self, text: str) -> bool:
        """Check for confidence signals."""
        for pattern in CONFIDENCE_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    def _detect_off_topic(self, text: str) -> bool:
        """Check for off-topic content."""
        for pattern in OFF_TOPIC_PATTERNS:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    def _estimate_level_heuristic(
        self,
        response: str,
        expected_concepts: List[str]
    ) -> ComprehensionLevel:
        """Estimate comprehension level using simple heuristics."""
        response_lower = response.lower()

        # Check concept mentions
        if expected_concepts:
            mentioned = sum(
                1 for c in expected_concepts
                if c.lower() in response_lower
            )
            ratio = mentioned / len(expected_concepts)

            if ratio >= 0.8:
                return ComprehensionLevel.MASTERY
            elif ratio >= 0.5:
                return ComprehensionLevel.GOOD
            elif ratio >= 0.2:
                return ComprehensionLevel.PARTIAL

        # Length-based heuristic (longer = more engaged)
        word_count = len(response.split())
        if word_count >= 20:
            return ComprehensionLevel.GOOD
        elif word_count >= 10:
            return ComprehensionLevel.PARTIAL
        elif word_count >= 5:
            return ComprehensionLevel.CONFUSED

        return ComprehensionLevel.NONE

    def get_stats(self) -> dict:
        """Get analyzer statistics."""
        return {
            "total_analyses": self._total_analyses
        }
