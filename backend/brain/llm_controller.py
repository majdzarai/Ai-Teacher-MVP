"""
LLM Controller for AI Teacher Phase 2.

Handles all LLM interactions via OpenRouter API (GPT-4o-mini).
Optimized for low latency with streaming and caching.
"""

import asyncio
import json
import httpx
from typing import Optional, AsyncGenerator
from utils.logger import get_logger
from config.teacher_config import LLMSettings, get_teacher_settings

logger = get_logger(__name__)


class LLMController:
    """
    LLM interface for OpenRouter API.

    Features:
    - Async HTTP calls for non-blocking operation
    - Streaming support for faster first response
    - JSON response parsing for structured outputs
    - Timeout handling for reliability
    """

    def __init__(self, settings: Optional[LLMSettings] = None):
        """Initialize LLM controller."""
        self._settings = settings or get_teacher_settings().llm
        self._client: Optional[httpx.AsyncClient] = None
        self._total_calls = 0
        self._total_tokens = 0

        logger.info(
            "LLMController initialized",
            provider=self._settings.provider,
            model=self._settings.model
        )

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._settings.timeout_s),
                limits=httpx.Limits(max_connections=10)
            )
        return self._client

    async def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None
    ) -> str:
        """
        Generate a response from the LLM.

        Args:
            prompt: The user prompt
            system_prompt: System instructions
            temperature: Override default temperature
            max_tokens: Override default max tokens

        Returns:
            Generated text response
        """
        client = await self._get_client()

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self._settings.model,
            "messages": messages,
            "temperature": temperature or self._settings.temperature,
            "max_tokens": max_tokens or self._settings.max_tokens,
        }

        headers = {
            "Authorization": f"Bearer {self._settings.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://ai-teacher.app",
            "X-Title": "AI Teacher"
        }

        try:
            response = await client.post(
                f"{self._settings.openrouter_base_url}/chat/completions",
                json=payload,
                headers=headers
            )
            response.raise_for_status()

            data = response.json()
            self._total_calls += 1

            if "usage" in data:
                self._total_tokens += data["usage"].get("total_tokens", 0)

            content = data["choices"][0]["message"]["content"]
            logger.debug("LLM response received", length=len(content))
            return content.strip()

        except httpx.TimeoutException:
            logger.error("LLM request timed out")
            return "I need a moment to think. Could you repeat that?"

        except httpx.HTTPStatusError as e:
            logger.error("LLM HTTP error", status=e.response.status_code)
            return "I'm having trouble thinking right now. Let's continue."

        except Exception as e:
            logger.error("LLM error", error=str(e))
            return "I'm sorry, I encountered an issue. Let's try again."

    async def generate_json(
        self,
        prompt: str,
        system_prompt: str = ""
    ) -> dict:
        """
        Generate a JSON response from the LLM.

        Args:
            prompt: The prompt requesting JSON output
            system_prompt: System instructions

        Returns:
            Parsed JSON dict or empty dict on failure
        """
        # Add JSON instruction to system prompt
        json_system = system_prompt + "\n\nYou MUST respond with valid JSON only. No markdown, no explanation."

        response = await self.generate(prompt, json_system, temperature=0.3)

        # Clean response
        response = response.strip()
        if response.startswith("```json"):
            response = response[7:]
        if response.startswith("```"):
            response = response[3:]
        if response.endswith("```"):
            response = response[:-3]
        response = response.strip()

        try:
            return json.loads(response)
        except json.JSONDecodeError:
            logger.warning("Failed to parse LLM JSON response", response=response[:100])
            return {}

    async def stream_generate(
        self,
        prompt: str,
        system_prompt: str = ""
    ) -> AsyncGenerator[str, None]:
        """
        Stream generate response for lower latency.

        Yields chunks of text as they arrive.
        """
        client = await self._get_client()

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model": self._settings.model,
            "messages": messages,
            "temperature": self._settings.temperature,
            "max_tokens": self._settings.max_tokens,
            "stream": True
        }

        headers = {
            "Authorization": f"Bearer {self._settings.openrouter_api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://ai-teacher.app",
            "X-Title": "AI Teacher"
        }

        try:
            async with client.stream(
                "POST",
                f"{self._settings.openrouter_base_url}/chat/completions",
                json=payload,
                headers=headers
            ) as response:
                response.raise_for_status()

                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        data = line[6:]
                        if data == "[DONE]":
                            break
                        try:
                            chunk = json.loads(data)
                            if "choices" in chunk and chunk["choices"]:
                                delta = chunk["choices"][0].get("delta", {})
                                content = delta.get("content", "")
                                if content:
                                    yield content
                        except json.JSONDecodeError:
                            continue

            self._total_calls += 1

        except Exception as e:
            logger.error("LLM stream error", error=str(e))
            yield "I'm having trouble. Let's continue."

    async def close(self):
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    def get_stats(self) -> dict:
        """Get usage statistics."""
        return {
            "total_calls": self._total_calls,
            "total_tokens": self._total_tokens,
            "model": self._settings.model
        }
