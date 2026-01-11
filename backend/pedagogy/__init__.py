"""
Pedagogy module for AI Teacher Phase 2.

Contains components for:
- Comprehension analysis
- Teaching decision making
- Teaching strategy selection
"""

from .comprehension_analyzer import ComprehensionAnalyzer
from .decision_engine import DecisionEngine
from .teaching_strategy import TeachingStrategy

__all__ = [
    "ComprehensionAnalyzer",
    "DecisionEngine",
    "TeachingStrategy"
]
