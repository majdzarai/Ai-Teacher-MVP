"""
AI Brain modules for AI Teacher.

Provides response generation and AI logic.
Phase 1: Simple pattern-based responses
Phase 2+: Full LLM integration
"""

from brain.response_generator import (
    ResponseGenerator,
    GeneratedResponse,
    InputType
)

__all__ = [
    "ResponseGenerator",
    "GeneratedResponse",
    "InputType"
]
