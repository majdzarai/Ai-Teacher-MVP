"""
Response Generator for AI Teacher Phase 1.

Generates simple AI responses for Phase 1 testing.
This is intentionally simplified - full LLM integration comes in Phase 2.

Phase 1 Response Rules (from phase1.md):
- Any question: Simple acknowledgment + brief answer
- Greeting: Return greeting
- Unclear speech: Ask to repeat

The goal is to test the audio pipeline, not the AI intelligence.
Complex responses would make debugging harder.

Usage:
    generator = ResponseGenerator()
    response = await generator.generate(transcript)
    print(response.text)
"""

import re
import random
from typing import Optional, List
from dataclasses import dataclass
from enum import Enum

from models.enums import TranscriptResult
from utils.logger import get_logger

logger = get_logger(__name__)


class InputType(str, Enum):
    """Classification of student input types."""

    GREETING = "greeting"
    """Hello, hi, good morning, etc."""

    QUESTION = "question"
    """Any question (ends with ? or starts with question word)."""

    STATEMENT = "statement"
    """General statement or comment."""

    FAREWELL = "farewell"
    """Goodbye, bye, see you, etc."""

    ACKNOWLEDGMENT = "acknowledgment"
    """Ok, yes, I understand, etc."""

    UNCLEAR = "unclear"
    """Too short or unintelligible."""

    INTERRUPTION = "interruption"
    """Wait, stop, hold on, etc."""


@dataclass
class GeneratedResponse:
    """
    A generated response from the AI Teacher.

    Contains the response text and metadata about
    how the response was generated.
    """

    text: str
    """The response text to speak."""

    input_type: InputType
    """The detected type of input."""

    input_text: str
    """The original input text."""

    confidence: float
    """Confidence in the response (0-1)."""

    should_continue_lesson: bool = True
    """Whether the AI should continue teaching after this response."""


class ResponseGenerator:
    """
    Generates simple responses for Phase 1 testing.

    Uses pattern matching to classify input and
    select appropriate responses. No LLM required.
    """

    def __init__(self):
        """Initialize the response generator."""
        self._total_responses = 0

        # Pattern definitions for input classification
        self._greeting_patterns = [
            r'\b(hello|hi|hey|good\s*(morning|afternoon|evening)|greetings)\b',
        ]

        self._farewell_patterns = [
            r'\b(goodbye|bye|see\s*you|farewell|good\s*night)\b',
        ]

        self._question_patterns = [
            r'\?$',  # Ends with question mark
            r'^(what|who|where|when|why|how|can|could|would|is|are|do|does)\b',
        ]

        self._acknowledgment_patterns = [
            r'^(ok|okay|yes|yeah|sure|got\s*it|understood|i\s*see|alright)\b',
        ]

        self._interruption_patterns = [
            r'\b(wait|stop|hold\s*on|pause|excuse\s*me|sorry)\b',
        ]

        # Response templates for each input type
        self._greeting_responses = [
            "Hello! Welcome to class. How can I help you today?",
            "Hi there! I'm ready to help you learn. What would you like to know?",
            "Good to see you! What topic would you like to explore?",
            "Hello! Let's learn something new together. What's on your mind?",
        ]

        self._farewell_responses = [
            "Goodbye! It was great learning with you today.",
            "See you next time! Keep up the great work.",
            "Take care! Remember to review what we discussed.",
            "Bye for now! Feel free to come back anytime.",
        ]

        self._acknowledgment_responses = [
            "Great! Let me know if you have any questions.",
            "Perfect. Shall I continue with the lesson?",
            "Excellent! Ready for the next topic?",
            "Good. What would you like to learn about next?",
        ]

        self._interruption_responses = [
            "Of course, I'm listening. What would you like to say?",
            "Yes, go ahead. I'm here to help.",
            "Sure, what's on your mind?",
            "I'm listening. Please continue.",
        ]

        self._unclear_responses = [
            "I didn't quite catch that. Could you please repeat?",
            "Sorry, I couldn't understand. Could you say that again?",
            "Could you please speak a bit louder or clearer?",
            "I missed that. Would you mind repeating?",
        ]

        # General question responses (simple acknowledgments)
        self._question_responses = [
            "That's a great question! Let me explain.",
            "Good question! Here's what I can tell you.",
            "I'm glad you asked! Let me help you understand.",
            "Interesting question! Let's explore this together.",
        ]

        # Simple educational responses for common topics
        self._educational_responses = {
            "math": "Mathematics is fascinating! It's all about patterns and logic. What specific topic interests you?",
            "derivative": "A derivative measures how fast something changes. It's like measuring speed - how fast your position changes over time.",
            "integral": "An integral is like the opposite of a derivative. It helps us find areas and accumulate quantities over time.",
            "equation": "An equation is a statement that two things are equal. We solve equations to find unknown values.",
            "science": "Science is about understanding the world through observation and experimentation. What area of science interests you?",
            "history": "History helps us understand how we got here and learn from the past. What period are you curious about?",
            "english": "English is a powerful tool for communication. Whether it's reading, writing, or speaking, practice makes perfect!",
        }

        logger.info("ResponseGenerator initialized")

    async def generate(
        self,
        transcript: TranscriptResult,
        context: Optional[dict] = None
    ) -> GeneratedResponse:
        """
        Generate a response for a student's input.

        Args:
            transcript: The transcribed student speech
            context: Optional context about the session

        Returns:
            GeneratedResponse with the AI's reply
        """
        text = transcript.text.strip().lower()
        original_text = transcript.text.strip()

        # Classify the input
        input_type = self._classify_input(text)

        # Generate appropriate response
        response_text = self._generate_response(text, input_type)

        self._total_responses += 1

        logger.info(
            "Generated response",
            input_type=input_type.value,
            input_preview=text[:30],
            response_preview=response_text[:50]
        )

        return GeneratedResponse(
            text=response_text,
            input_type=input_type,
            input_text=original_text,
            confidence=transcript.confidence,
            should_continue_lesson=(
                input_type not in [InputType.FAREWELL, InputType.INTERRUPTION]
            )
        )

    def _classify_input(self, text: str) -> InputType:
        """
        Classify the input text into a category.

        Args:
            text: Lowercase, stripped input text

        Returns:
            The detected InputType
        """
        # Check for very short or empty input
        if len(text) < 3:
            return InputType.UNCLEAR

        # Check patterns in order of specificity
        if self._matches_patterns(text, self._interruption_patterns):
            return InputType.INTERRUPTION

        if self._matches_patterns(text, self._greeting_patterns):
            return InputType.GREETING

        if self._matches_patterns(text, self._farewell_patterns):
            return InputType.FAREWELL

        if self._matches_patterns(text, self._acknowledgment_patterns):
            return InputType.ACKNOWLEDGMENT

        if self._matches_patterns(text, self._question_patterns):
            return InputType.QUESTION

        return InputType.STATEMENT

    def _matches_patterns(self, text: str, patterns: List[str]) -> bool:
        """Check if text matches any of the given patterns."""
        for pattern in patterns:
            if re.search(pattern, text, re.IGNORECASE):
                return True
        return False

    def _generate_response(self, text: str, input_type: InputType) -> str:
        """
        Generate a response based on input type.

        Args:
            text: The input text
            input_type: The classified input type

        Returns:
            Response text
        """
        if input_type == InputType.GREETING:
            return random.choice(self._greeting_responses)

        if input_type == InputType.FAREWELL:
            return random.choice(self._farewell_responses)

        if input_type == InputType.ACKNOWLEDGMENT:
            return random.choice(self._acknowledgment_responses)

        if input_type == InputType.INTERRUPTION:
            return random.choice(self._interruption_responses)

        if input_type == InputType.UNCLEAR:
            return random.choice(self._unclear_responses)

        if input_type == InputType.QUESTION:
            # Try to find a relevant educational response
            for keyword, response in self._educational_responses.items():
                if keyword in text:
                    return response

            # Default question response
            return random.choice(self._question_responses) + " " + self._get_generic_explanation(text)

        # Statement - acknowledge and offer to help
        return self._get_statement_response(text)

    def _get_generic_explanation(self, text: str) -> str:
        """Generate a generic explanation for unknown topics."""
        # Look for any educational keywords
        for keyword, response in self._educational_responses.items():
            if keyword in text:
                return response

        # Very generic response
        generic_responses = [
            "This is a great topic to explore. Could you be more specific about what you'd like to learn?",
            "I'd be happy to explain this further. What aspect interests you the most?",
            "Let's break this down together. What do you already know about this topic?",
            "That's an interesting subject. Would you like me to start with the basics?",
        ]
        return random.choice(generic_responses)

    def _get_statement_response(self, text: str) -> str:
        """Generate a response for a statement."""
        responses = [
            "I see what you mean. Would you like me to explain more about this?",
            "That's a good point. Is there something specific you'd like to know?",
            "Interesting thought! Do you have any questions about this topic?",
            "I understand. Let me know if you'd like to explore this further.",
        ]
        return random.choice(responses)

    def generate_greeting(self) -> str:
        """
        Generate an initial greeting for when the class starts.

        Returns:
            Greeting text
        """
        greetings = [
            "Hello! Welcome to today's lesson. I'm your AI teacher, and I'm here to help you learn. Feel free to ask me anything!",
            "Good to see you! I'm your AI teacher. Today we'll explore some interesting topics together. What would you like to learn about?",
            "Welcome to class! I'm excited to help you learn today. Don't hesitate to ask questions - that's how we learn best!",
        ]
        return random.choice(greetings)

    def generate_continuation(self) -> str:
        """
        Generate a prompt to continue the lesson.

        Returns:
            Continuation prompt text
        """
        prompts = [
            "Shall I continue with the next topic?",
            "Would you like to move on to the next concept?",
            "Ready to learn something new?",
            "Is there anything else you'd like to know?",
        ]
        return random.choice(prompts)

    def get_stats(self) -> dict:
        """Get generator statistics."""
        return {
            "total_responses": self._total_responses
        }
