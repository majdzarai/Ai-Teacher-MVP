"""
Lesson Tracker for AI Teacher Phase 2.

Manages lesson plans and tracks progress through lessons.
"""

import json
from typing import Optional, List
from pathlib import Path
from models.teaching import (
    LessonPlan,
    LessonStep,
    LessonStepType
)
from utils.logger import get_logger

logger = get_logger(__name__)


# Default lesson for when no curriculum is loaded
DEFAULT_LESSON = LessonPlan(
    id="default",
    name="Introduction to Learning",
    subject="General",
    grade_level=7,
    steps=[
        LessonStep(
            id=1,
            type=LessonStepType.INTRO,
            title="Welcome",
            content_summary="Welcome the student and understand their learning goals",
            concepts=["learning", "goals"]
        ),
        LessonStep(
            id=2,
            type=LessonStepType.CONCEPT,
            title="Topic Discussion",
            content_summary="Discuss what the student wants to learn",
            concepts=["interest", "topic"]
        ),
        LessonStep(
            id=3,
            type=LessonStepType.RECAP,
            title="Summary",
            content_summary="Summarize and plan next steps",
            concepts=["summary", "next steps"]
        )
    ],
    learning_objectives=["Understand student goals", "Plan learning path"]
)


class LessonTracker:
    """
    Tracks and manages lesson plans.

    Features:
    - Load lessons from JSON files
    - Create lessons dynamically
    - Track progress through lessons
    """

    def __init__(self, curriculum_path: Optional[str] = None):
        """
        Initialize lesson tracker.

        Args:
            curriculum_path: Path to curriculum JSON files
        """
        self._curriculum_path = Path(curriculum_path) if curriculum_path else None
        self._lessons: dict[str, LessonPlan] = {}
        self._total_lessons_loaded = 0

        # Load lessons if path provided
        if self._curriculum_path and self._curriculum_path.exists():
            self._load_lessons()

        logger.info(
            "LessonTracker initialized",
            curriculum_path=str(self._curriculum_path),
            lessons_loaded=len(self._lessons)
        )

    def _load_lessons(self) -> None:
        """Load all lessons from curriculum path."""
        if not self._curriculum_path:
            return

        for file_path in self._curriculum_path.glob("*.json"):
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)

                # Handle single lesson or list
                lessons_data = data if isinstance(data, list) else [data]

                for lesson_data in lessons_data:
                    lesson = self._parse_lesson(lesson_data)
                    if lesson:
                        self._lessons[lesson.id] = lesson
                        self._total_lessons_loaded += 1

            except Exception as e:
                logger.warning(
                    "Failed to load lesson file",
                    file=str(file_path),
                    error=str(e)
                )

    def _parse_lesson(self, data: dict) -> Optional[LessonPlan]:
        """Parse lesson data into LessonPlan."""
        try:
            steps = []
            for i, step_data in enumerate(data.get("steps", [])):
                step_type = LessonStepType(
                    step_data.get("type", "concept").lower()
                )
                steps.append(LessonStep(
                    id=step_data.get("id", i + 1),
                    type=step_type,
                    title=step_data.get("title", f"Step {i + 1}"),
                    content_summary=step_data.get("content_summary", ""),
                    concepts=step_data.get("concepts", []),
                    required_for_advance=step_data.get("required", True)
                ))

            return LessonPlan(
                id=data.get("id", "unknown"),
                name=data.get("name", "Untitled Lesson"),
                subject=data.get("subject", "General"),
                grade_level=data.get("grade_level", 7),
                steps=steps,
                learning_objectives=data.get("learning_objectives", [])
            )

        except Exception as e:
            logger.warning("Failed to parse lesson", error=str(e))
            return None

    def get_lesson(self, lesson_id: str) -> Optional[LessonPlan]:
        """Get lesson by ID."""
        return self._lessons.get(lesson_id)

    def get_default_lesson(self) -> LessonPlan:
        """Get the default lesson plan."""
        return DEFAULT_LESSON

    def list_lessons(self) -> List[LessonPlan]:
        """List all available lessons."""
        return list(self._lessons.values())

    def create_lesson(
        self,
        name: str,
        subject: str,
        steps: List[dict],
        grade_level: int = 7,
        objectives: Optional[List[str]] = None
    ) -> LessonPlan:
        """
        Create a new lesson plan dynamically.

        Args:
            name: Lesson name
            subject: Subject area
            steps: List of step dicts with title, content_summary, concepts
            grade_level: Target grade level
            objectives: Learning objectives

        Returns:
            The created LessonPlan
        """
        lesson_id = f"{subject.lower().replace(' ', '_')}_{name.lower().replace(' ', '_')}"

        parsed_steps = []
        for i, step_data in enumerate(steps):
            step_type = LessonStepType.CONCEPT
            if i == 0:
                step_type = LessonStepType.INTRO
            elif i == len(steps) - 1:
                step_type = LessonStepType.RECAP

            parsed_steps.append(LessonStep(
                id=i + 1,
                type=step_data.get("type", step_type),
                title=step_data.get("title", f"Step {i + 1}"),
                content_summary=step_data.get("content_summary", ""),
                concepts=step_data.get("concepts", []),
                required_for_advance=step_data.get("required", True)
            ))

        lesson = LessonPlan(
            id=lesson_id,
            name=name,
            subject=subject,
            grade_level=grade_level,
            steps=parsed_steps,
            learning_objectives=objectives or []
        )

        self._lessons[lesson_id] = lesson

        logger.info(
            "Lesson created",
            lesson_id=lesson_id,
            steps=len(parsed_steps)
        )

        return lesson

    def create_dynamic_lesson_from_topic(self, topic: str) -> LessonPlan:
        """
        Create a simple lesson plan from a topic name.

        Args:
            topic: Topic to create lesson for

        Returns:
            A basic lesson plan for the topic
        """
        return self.create_lesson(
            name=topic,
            subject="General",
            steps=[
                {
                    "title": f"Introduction to {topic}",
                    "content_summary": f"Introduce what {topic} is and why it matters",
                    "concepts": [topic.lower()],
                    "type": LessonStepType.INTRO
                },
                {
                    "title": f"Core Concepts of {topic}",
                    "content_summary": f"Explain the main concepts of {topic}",
                    "concepts": [topic.lower(), "concepts"],
                    "type": LessonStepType.CONCEPT
                },
                {
                    "title": f"Examples of {topic}",
                    "content_summary": f"Show examples of {topic} in practice",
                    "concepts": [topic.lower(), "examples"],
                    "type": LessonStepType.EXAMPLE
                },
                {
                    "title": f"Practice with {topic}",
                    "content_summary": f"Practice questions about {topic}",
                    "concepts": [topic.lower()],
                    "type": LessonStepType.EXERCISE
                },
                {
                    "title": "Summary",
                    "content_summary": f"Summarize what we learned about {topic}",
                    "concepts": ["summary"],
                    "type": LessonStepType.RECAP
                }
            ],
            objectives=[f"Understand {topic}", f"Apply knowledge of {topic}"]
        )

    def get_stats(self) -> dict:
        """Get tracker statistics."""
        return {
            "lessons_loaded": self._total_lessons_loaded,
            "lessons_available": len(self._lessons),
            "curriculum_path": str(self._curriculum_path)
        }
