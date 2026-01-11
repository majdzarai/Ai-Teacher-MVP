"""
RAG Engine for AI Teacher Phase 2.

Connects to hosted RAG service for curriculum content retrieval.
URL: https://documentsearch-production-c973.up.railway.app
"""

import httpx
from typing import Optional, List
from dataclasses import dataclass
from utils.logger import get_logger
from config.teacher_config import RAGSettings, get_teacher_settings

logger = get_logger(__name__)


@dataclass
class RAGResult:
    """Result from RAG query."""
    answer: str
    sources: List[str]
    success: bool = True


class RAGEngine:
    """
    RAG client for hosted curriculum retrieval service.

    Features:
    - Async HTTP calls
    - Timeout handling
    - Graceful fallback on errors
    """

    def __init__(self, settings: Optional[RAGSettings] = None):
        """Initialize RAG engine."""
        self._settings = settings or get_teacher_settings().rag
        self._client: Optional[httpx.AsyncClient] = None
        self._total_queries = 0
        self._cache: dict = {}  # Simple query cache

        logger.info(
            "RAGEngine initialized",
            service_url=self._settings.service_url,
            enabled=self._settings.enabled
        )

    async def _get_client(self) -> httpx.AsyncClient:
        """Get or create HTTP client."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._settings.timeout_s),
                limits=httpx.Limits(max_connections=5)
            )
        return self._client

    async def query(self, question: str) -> RAGResult:
        """
        Query the RAG service for curriculum content.

        Args:
            question: The question or topic to retrieve content for

        Returns:
            RAGResult with answer and sources
        """
        if not self._settings.enabled:
            return RAGResult(answer="", sources=[], success=False)

        # Check cache
        cache_key = question.lower().strip()
        if cache_key in self._cache:
            logger.debug("RAG cache hit", question=question[:50])
            return self._cache[cache_key]

        client = await self._get_client()

        try:
            response = await client.post(
                f"{self._settings.service_url}/query",
                json={"question": question},
                headers={"Content-Type": "application/json"}
            )
            response.raise_for_status()

            data = response.json()
            self._total_queries += 1

            result = RAGResult(
                answer=data.get("answer", ""),
                sources=data.get("sources", []),
                success=True
            )

            # Cache result
            self._cache[cache_key] = result

            logger.debug(
                "RAG query success",
                question=question[:50],
                answer_length=len(result.answer),
                sources=len(result.sources)
            )

            return result

        except httpx.TimeoutException:
            logger.warning("RAG query timed out", question=question[:50])
            return RAGResult(answer="", sources=[], success=False)

        except httpx.HTTPStatusError as e:
            logger.warning("RAG HTTP error", status=e.response.status_code)
            return RAGResult(answer="", sources=[], success=False)

        except Exception as e:
            logger.error("RAG query error", error=str(e))
            return RAGResult(answer="", sources=[], success=False)

    async def retrieve_for_topic(
        self,
        topic: str,
        context: str = ""
    ) -> str:
        """
        Retrieve curriculum content for a specific topic.

        Args:
            topic: The topic to retrieve content for
            context: Additional context for the query

        Returns:
            Retrieved content as string
        """
        query = f"Explain {topic}"
        if context:
            query = f"{query}. Context: {context}"

        result = await self.query(query)

        if result.success and result.answer:
            sources_str = ", ".join(result.sources) if result.sources else ""
            if sources_str:
                return f"{result.answer}\n(Sources: {sources_str})"
            return result.answer

        return ""

    async def ingest_document(self, file_path: str) -> bool:
        """
        Ingest a document into the RAG system.

        Args:
            file_path: Path to the document file

        Returns:
            True if successful
        """
        if not self._settings.enabled:
            return False

        client = await self._get_client()

        try:
            with open(file_path, "rb") as f:
                files = {"file": f}
                response = await client.post(
                    f"{self._settings.service_url}/api/v1/ingest",
                    files=files
                )
                response.raise_for_status()

            data = response.json()
            logger.info(
                "Document ingested",
                document=data.get("document_name", file_path),
                chunks=data.get("chunk_count", 0)
            )
            return data.get("success", False)

        except Exception as e:
            logger.error("Document ingestion failed", error=str(e))
            return False

    def clear_cache(self):
        """Clear the query cache."""
        self._cache.clear()

    async def close(self):
        """Close the HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()

    def get_stats(self) -> dict:
        """Get usage statistics."""
        return {
            "total_queries": self._total_queries,
            "cache_size": len(self._cache),
            "enabled": self._settings.enabled,
            "service_url": self._settings.service_url
        }
