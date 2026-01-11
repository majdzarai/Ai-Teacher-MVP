"""
Teacher Brain Configuration for AI Teacher Phase 2.

Settings for LLM (OpenRouter), RAG service, and teacher behavior.
"""

from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Literal, Optional
from functools import lru_cache


class LLMSettings(BaseSettings):
    """
    LLM configuration for OpenRouter API.

    Uses GPT-4o-mini via OpenRouter for fast, cost-effective responses.
    """

    provider: Literal["openrouter", "openai", "anthropic"] = Field(
        default="openrouter",
        description="LLM provider"
    )

    # OpenRouter settings
    openrouter_api_key: str = Field(
        default="",
        description="OpenRouter API key"
    )
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        description="OpenRouter API base URL"
    )
    model: str = Field(
        default="openai/gpt-4o-mini",
        description="Model to use (OpenRouter format)"
    )

    # Generation parameters
    temperature: float = Field(
        default=0.7,
        ge=0.0,
        le=2.0,
        description="Response randomness (0-2)"
    )
    max_tokens: int = Field(
        default=300,
        ge=50,
        le=2000,
        description="Max tokens per response (keep low for speed)"
    )

    # Timeout
    timeout_s: float = Field(
        default=10.0,
        description="API timeout in seconds"
    )

    class Config:
        env_prefix = "LLM_"
        env_file = ".env"
        extra = "ignore"


class RAGSettings(BaseSettings):
    """
    RAG service configuration.

    Connects to hosted RAG service for curriculum retrieval.
    """

    enabled: bool = Field(
        default=True,
        description="Enable RAG for curriculum content"
    )
    service_url: str = Field(
        default="https://documentsearch-production-c973.up.railway.app",
        description="RAG service URL"
    )
    timeout_s: float = Field(
        default=5.0,
        description="RAG query timeout"
    )

    class Config:
        env_prefix = "RAG_"
        env_file = ".env"
        extra = "ignore"


class TeacherBehaviorSettings(BaseSettings):
    """
    Teacher behavior configuration.

    Controls how the AI teacher interacts with students.
    """

    # Response length
    max_response_words: int = Field(
        default=80,
        description="Max words per spoken response (keep short for voice)"
    )
    max_response_sentences: int = Field(
        default=3,
        description="Max sentences per response"
    )

    # Teaching behavior
    max_retries_per_step: int = Field(
        default=3,
        description="Max re-explain attempts before simplifying"
    )
    silence_prompt_delay_s: float = Field(
        default=8.0,
        description="Wait before prompting silent student"
    )

    # Curriculum
    default_subject: str = Field(
        default="General",
        description="Default subject if none specified"
    )
    default_grade_level: int = Field(
        default=7,
        description="Default grade level"
    )

    class Config:
        env_prefix = "TEACHER_"
        env_file = ".env"
        extra = "ignore"


class TeacherSettings(BaseSettings):
    """
    Master teacher configuration aggregating all Phase 2 settings.

    Usage:
        settings = get_teacher_settings()
        print(settings.llm.model)
    """

    # Sub-configurations
    llm: LLMSettings = Field(default_factory=LLMSettings)
    rag: RAGSettings = Field(default_factory=RAGSettings)
    behavior: TeacherBehaviorSettings = Field(default_factory=TeacherBehaviorSettings)

    class Config:
        env_file = ".env"
        env_nested_delimiter = "__"
        extra = "ignore"  # Ignore Phase 1 env vars that we don't need


@lru_cache()
def get_teacher_settings() -> TeacherSettings:
    """Get cached teacher settings instance."""
    return TeacherSettings()
