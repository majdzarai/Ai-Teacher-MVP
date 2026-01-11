"""
Curriculum module for AI Teacher Phase 2.

Contains components for:
- Lesson tracking
- RAG-based curriculum retrieval
"""

from .lesson_tracker import LessonTracker
from .rag_engine import RAGEngine

__all__ = [
    "LessonTracker",
    "RAGEngine"
]
