"""
Teacher Brain for AI Teacher Phase 2.

Main orchestrator that replaces ResponseGenerator.
Provides pedagogically-informed responses using:
- LLM for generation (OpenRouter GPT-4o-mini)
- RAG for curriculum content
- Comprehension analysis
- Teaching decision making
- Session memory
"""

import asyncio
import random
from typing import Optional
from dataclasses import dataclass

from models.enums import TranscriptResult
from models.teaching import (
    ComprehensionResult,
    ComprehensionLevel,
    TeachingDecision,
    TeachingAction,
    StyleSelection,
    LessonPlan,
    SessionState
)
from brain.response_generator import GeneratedResponse, InputType
from brain.llm_controller import LLMController
from brain.system_prompts import (
    get_teaching_prompt,
    QUICK_RESPONSE_PROMPTS,
    ACKNOWLEDGMENT_TEMPLATES
)
from pedagogy.comprehension_analyzer import ComprehensionAnalyzer
from pedagogy.decision_engine import DecisionEngine
from pedagogy.teaching_strategy import TeachingStrategy
from curriculum.rag_engine import RAGEngine
from curriculum.lesson_tracker import LessonTracker
from memory.session_memory import SessionMemory
from config.teacher_config import TeacherSettings, get_teacher_settings
from utils.logger import get_logger

logger = get_logger(__name__)


class TeacherBrain:
    """
    AI Teacher Brain - Replaces ResponseGenerator.

    Same interface as ResponseGenerator.generate() for drop-in replacement.

    Flow:
    1. Analyze student comprehension
    2. Decide teaching action
    3. Select teaching style
    4. Retrieve curriculum content (if needed)
    5. Generate response via LLM
    6. Update session memory
    """

    def __init__(
        self,
        curriculum_path: Optional[str] = None,
        settings: Optional[TeacherSettings] = None
    ):
        """
        Initialize Teacher Brain.

        Args:
            curriculum_path: Path to curriculum files
            settings: Teacher settings (uses defaults if not provided)
        """
        self._settings = settings or get_teacher_settings()

        # Initialize components
        self._llm = LLMController(self._settings.llm)
        self._rag = RAGEngine(self._settings.rag)
        self._comprehension = ComprehensionAnalyzer(self._llm)
        self._decision = DecisionEngine(self._llm)
        self._strategy = TeachingStrategy()
        self._lesson_tracker = LessonTracker(curriculum_path)
        self._memory = SessionMemory()

        # Set LLM on components that need it
        self._comprehension.set_llm(self._llm)
        self._decision.set_llm(self._llm)

        # Statistics
        self._total_responses = 0

        logger.info(
            "TeacherBrain initialized",
            llm_model=self._settings.llm.model,
            rag_enabled=self._settings.rag.enabled
        )

    async def generate(
        self,
        transcript: TranscriptResult,
        context: Optional[dict] = None
    ) -> GeneratedResponse:
        """
        Generate pedagogically-informed response.

        This method has the same signature as ResponseGenerator.generate()
        for drop-in replacement in livekit_bot.py.

        Args:
            transcript: Student speech from STT
            context: Optional additional context

        Returns:
            GeneratedResponse with teaching content
        """
        self._total_responses += 1
        student_input = transcript.text.strip()

        # Simple conversation check - skip complex analysis for casual chat
        input_type = self._classify_simple_input(student_input)

        if input_type != "complex":
            # Handle simple conversation directly with LLM
            response_text = await self._simple_conversation_response(student_input, input_type)
            return GeneratedResponse(
                text=response_text,
                input_type=InputType.QUESTION if input_type == "question" else InputType.STATEMENT,
                input_text=student_input,
                confidence=transcript.confidence,
                should_continue_lesson=True
            )

        # Full teaching pipeline for complex/educational inputs
        # Ensure session exists
        session = self._memory.get_current()

        # Get current context
        topic = self._memory.get_topic() or "the topic"
        expected_concepts = self._memory.get_expected_concepts()
        conversation_history = self._memory.get_conversation_context(5)

        # 1. Analyze comprehension
        comprehension = await self._comprehension.analyze(
            student_response=student_input,
            teacher_said=session.last_teacher_response,
            topic=topic,
            expected_concepts=expected_concepts
        )

        # 2. Decide teaching action
        decision = await self._decision.decide(
            student_input=student_input,
            comprehension=comprehension,
            lesson_state=session.lesson_state,
            conversation_history=conversation_history
        )

        # 3. Select teaching style
        style = self._strategy.select(
            decision=decision,
            student_model=session.student_model,
            last_comprehension=comprehension.level
        )

        # 4. Get curriculum content if needed
        curriculum_context = ""
        if decision.needs_curriculum and self._settings.rag.enabled:
            query = decision.content_query or topic
            rag_result = await self._rag.query(query)
            if rag_result.success:
                curriculum_context = rag_result.answer

        # 5. Generate response
        response_text = await self._generate_response(
            student_input=student_input,
            decision=decision,
            style=style,
            topic=topic,
            curriculum_context=curriculum_context,
            conversation_history=conversation_history,
            comprehension=comprehension
        )

        # 6. Update memory
        self._memory.update(
            student_said=student_input,
            teacher_said=response_text,
            comprehension=comprehension,
            decision=decision
        )

        # Handle lesson advancement
        if decision.action == TeachingAction.ADVANCE:
            self._memory.advance_step()

        # Map decision to InputType for compatibility
        input_type = self._map_action_to_input_type(decision.action, comprehension)

        logger.info(
            "Response generated",
            action=decision.action.value,
            comprehension=comprehension.level.value,
            response_length=len(response_text)
        )

        return GeneratedResponse(
            text=response_text,
            input_type=input_type,
            input_text=student_input,
            confidence=transcript.confidence,
            should_continue_lesson=decision.action != TeachingAction.END_LESSON
        )

    def _classify_simple_input(self, text: str) -> str:
        """Classify if input is simple conversation or complex/educational."""
        text_lower = text.lower().strip()

        # Greetings
        if any(word in text_lower for word in ["hello", "hi", "hey", "good morning", "good afternoon", "good evening"]):
            return "greeting"

        # Thank you
        if any(word in text_lower for word in ["thank", "thanks", "thx"]):
            return "thank_you"

        # Goodbye
        if any(word in text_lower for word in ["goodbye", "bye", "see you", "farewell"]):
            return "goodbye"

        # How are you
        if "how are you" in text_lower or "how's it going" in text_lower:
            return "how_are_you"

        # Questions (that might need real answers)
        if "?" in text or any(word in text_lower.split() for word in ["what", "how", "why", "where", "when", "who", "explain"]):
            return "question"

        # Short/unclear
        if len(text_lower) < 5:
            return "unclear"

        # Everything else goes through full teaching pipeline
        return "complex"

    async def _simple_conversation_response(self, student_input: str, input_type: str) -> str:
        """Generate simple conversational response using LLM."""

        # Current topic for context
        topic = self._memory.get_topic() or "general learning"

        if input_type == "greeting":
            prompt = f"You are a friendly AI teacher. The student said: '{student_input}'. Respond naturally and warmly (1-2 sentences). Ask what they'd like to learn today."

        elif input_type == "thank_you":
            prompt = f"You are a friendly AI teacher. The student just said: '{student_input}'. Respond naturally and briefly (1 sentence). You're welcome!"

        elif input_type == "goodbye":
            prompt = f"You are a friendly AI teacher. The student is leaving: '{student_input}'. Say goodbye warmly (1-2 sentences)."

        elif input_type == "how_are_you":
            prompt = f"You are a friendly AI teacher. The student asked: '{student_input}'. Answer briefly (1-2 sentences), then ask what they'd like to learn."

        elif input_type == "question":
            prompt = f"""You are a helpful AI teacher teaching about: {topic}
The student asked: '{student_input}'

Give a clear, brief answer (2-3 sentences max). Keep it simple and conversational."""

        else:  # unclear
            prompt = f"You are a friendly AI teacher. The student said something unclear: '{student_input}'. Ask them to repeat or clarify (1 sentence)."

        # Generate with LLM
        system_msg = "You are a helpful AI teacher. Keep responses brief and conversational. No roleplay labels, just speak naturally."
        response = await self._llm.generate(prompt, system_msg)

        # Clean up any roleplay labels
        if "Teacher:" in response:
            response = response.split("Teacher:")[-1].strip()
        if "Student:" in response:
            response = response.split("Student:")[0].strip()

        return self._truncate_for_voice(response)

    async def _generate_response(
        self,
        student_input: str,
        decision: TeachingDecision,
        style: StyleSelection,
        topic: str,
        curriculum_context: str,
        conversation_history: str,
        comprehension: ComprehensionResult
    ) -> str:
        """Generate the actual response text."""

        # Use quick templates for simple actions (faster, no LLM needed)
        if decision.action in [TeachingAction.GREET]:
            return await self._quick_response(decision, topic, student_input, curriculum_context)

        # Add acknowledgment prefix based on comprehension
        prefix = self._get_acknowledgment(comprehension)

        # Build prompt
        style_instructions = self._strategy.get_style_instructions(style)

        system_prompt, user_prompt = get_teaching_prompt(
            student_input=student_input,
            teaching_action=decision.action.value,
            teaching_style=f"{style.primary_style.value}. {style_instructions}",
            subject=self._memory.get_current().lesson_state.lesson.subject if self._memory.get_current().lesson_state.lesson else "General",
            topic=topic,
            current_step=str(self._memory.get_current().lesson_state.current_step_index + 1),
            comprehension_level=comprehension.level.value,
            curriculum_context=curriculum_context,
            conversation_history=conversation_history
        )

        # Generate with LLM
        response = await self._llm.generate(user_prompt, system_prompt)

        # Add prefix
        if prefix:
            response = prefix + response

        # Ensure response isn't too long for voice
        response = self._truncate_for_voice(response)

        return response

    async def _quick_response(
        self,
        decision: TeachingDecision,
        topic: str,
        student_input: str,
        curriculum_context: str
    ) -> str:
        """Generate quick response without full LLM call."""
        action_key = decision.action.value

        if action_key in QUICK_RESPONSE_PROMPTS:
            template = QUICK_RESPONSE_PROMPTS[action_key]
            prompt = template.format(
                topic=topic,
                student_input=student_input,
                curriculum_context=curriculum_context,
                emotion=self._memory.get_current().last_comprehension.emotion.value if self._memory.get_current().last_comprehension else "neutral",
                concepts=", ".join(self._memory.get_expected_concepts())
            )
            return await self._llm.generate(prompt, max_tokens=150)

        # Fallback
        return f"Let's continue learning about {topic}."

    def _get_acknowledgment(self, comprehension: ComprehensionResult) -> str:
        """Get appropriate acknowledgment prefix."""
        level = comprehension.level

        if level == ComprehensionLevel.MASTERY:
            return random.choice(ACKNOWLEDGMENT_TEMPLATES["correct"])
        elif level == ComprehensionLevel.GOOD:
            return random.choice(ACKNOWLEDGMENT_TEMPLATES["correct"])
        elif level == ComprehensionLevel.PARTIAL:
            return random.choice(ACKNOWLEDGMENT_TEMPLATES["partial"])
        elif level == ComprehensionLevel.CONFUSED:
            return random.choice(ACKNOWLEDGMENT_TEMPLATES["encouragement"])
        elif level == ComprehensionLevel.NONE:
            return random.choice(ACKNOWLEDGMENT_TEMPLATES["encouragement"])

        return ""

    def _truncate_for_voice(self, text: str) -> str:
        """Truncate response to appropriate length for voice."""
        max_words = self._settings.behavior.max_response_words
        max_sentences = self._settings.behavior.max_response_sentences

        # Split into sentences
        sentences = text.replace("!", ".").replace("?", ".").split(".")
        sentences = [s.strip() for s in sentences if s.strip()]

        # Take max sentences
        sentences = sentences[:max_sentences]

        result = ". ".join(sentences)
        if result and not result.endswith((".", "!", "?")):
            result += "."

        # Check word count
        words = result.split()
        if len(words) > max_words:
            result = " ".join(words[:max_words]) + "..."

        return result

    def _map_action_to_input_type(
        self,
        action: TeachingAction,
        comprehension: ComprehensionResult
    ) -> InputType:
        """Map teaching action to InputType for compatibility."""
        if action == TeachingAction.GREET:
            return InputType.GREETING
        elif action in [TeachingAction.ANSWER_QUESTION]:
            return InputType.QUESTION
        elif action == TeachingAction.END_LESSON:
            return InputType.FAREWELL
        elif comprehension.is_question:
            return InputType.QUESTION
        else:
            return InputType.STATEMENT

    def generate_greeting(self) -> str:
        """Generate initial greeting (called by livekit_bot)."""
        greetings = [
            "Hello! I'm your AI teacher. What would you like to learn today?",
            "Hi there! Ready to learn something new? Tell me what interests you.",
            "Welcome! I'm here to help you learn. What topic shall we explore?",
        ]
        return random.choice(greetings)

    def generate_continuation(self) -> str:
        """Generate continuation prompt."""
        prompts = [
            "Would you like me to continue?",
            "Shall we move on to the next topic?",
            "Ready for more?",
        ]
        return random.choice(prompts)

    def set_lesson(self, lesson: LessonPlan) -> None:
        """Set the current lesson plan."""
        self._memory.start_session(lesson)

    def set_topic(self, topic: str) -> None:
        """Set topic dynamically (creates simple lesson)."""
        lesson = self._lesson_tracker.create_dynamic_lesson_from_topic(topic)
        self._memory.start_session(lesson)

    async def close(self) -> None:
        """Clean up resources."""
        await self._llm.close()
        await self._rag.close()

    def get_stats(self) -> dict:
        """Get brain statistics."""
        return {
            "total_responses": self._total_responses,
            "llm": self._llm.get_stats(),
            "rag": self._rag.get_stats(),
            "comprehension": self._comprehension.get_stats(),
            "decision": self._decision.get_stats(),
            "strategy": self._strategy.get_stats(),
            "memory": self._memory.get_stats(),
            "lessons": self._lesson_tracker.get_stats()
        }
