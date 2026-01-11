"""
Structured Logging Utilities for AI Teacher.

Provides consistent, structured logging across all modules with:
- JSON-formatted output for production
- Human-readable output for development
- Context tracking (room_id, session_id, etc.)
- Performance timing utilities
- Log level filtering based on environment

Usage:
    from utils.logger import get_logger, log_timing

    logger = get_logger(__name__)
    logger.info("Bot joined room", room_id="abc123")

    with log_timing(logger, "stt_transcription"):
        # ... operation to time ...
"""

import logging
import sys
import time
from datetime import datetime
from typing import Any, Optional
from contextlib import contextmanager
from functools import lru_cache
import json


class StructuredFormatter(logging.Formatter):
    """
    Custom formatter that outputs structured JSON logs.

    Each log entry includes:
    - timestamp: ISO format timestamp
    - level: Log level name
    - logger: Logger name (usually module name)
    - message: The log message
    - context: Any additional key-value pairs passed to the log call
    """

    def format(self, record: logging.LogRecord) -> str:
        """Format log record as JSON."""
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add any extra fields passed to the log call
        if hasattr(record, "context") and record.context:
            log_data["context"] = record.context

        # Add exception info if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data)


class DevelopmentFormatter(logging.Formatter):
    """
    Human-readable formatter for development environment.

    Format: [TIMESTAMP] LEVEL | LOGGER | MESSAGE | {context}

    Uses colors for different log levels (if terminal supports it).
    """

    # ANSI color codes
    COLORS = {
        "DEBUG": "\033[36m",     # Cyan
        "INFO": "\033[32m",      # Green
        "WARNING": "\033[33m",   # Yellow
        "ERROR": "\033[31m",     # Red
        "CRITICAL": "\033[35m",  # Magenta
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        """Format log record for human readability."""
        timestamp = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        level = record.levelname.ljust(8)
        logger_name = record.name.split(".")[-1][:15].ljust(15)

        # Build the base message
        color = self.COLORS.get(record.levelname, "")
        reset = self.RESET

        message = f"[{timestamp}] {color}{level}{reset} | {logger_name} | {record.getMessage()}"

        # Add context if present
        if hasattr(record, "context") and record.context:
            context_str = " | " + " ".join(f"{k}={v}" for k, v in record.context.items())
            message += f"\033[90m{context_str}\033[0m"

        # Add exception if present
        if record.exc_info:
            message += "\n" + self.formatException(record.exc_info)

        return message


class ContextLogger(logging.LoggerAdapter):
    """
    Logger adapter that supports passing context as keyword arguments.

    Allows logging with structured context:
        logger.info("Event occurred", room_id="abc", user_id="xyz")

    The context will be included in the log output based on the formatter.
    """

    def process(self, msg: str, kwargs: dict) -> tuple[str, dict]:
        """Process log message and extract context from kwargs."""
        # Extract context from kwargs (any keys that aren't standard logging params)
        standard_keys = {"exc_info", "stack_info", "stacklevel", "extra"}
        context = {k: v for k, v in kwargs.items() if k not in standard_keys}

        # Remove context keys from kwargs
        for key in context:
            kwargs.pop(key)

        # Add context to extra dict
        if "extra" not in kwargs:
            kwargs["extra"] = {}
        kwargs["extra"]["context"] = context

        return msg, kwargs


def setup_logging(
    level: str = "INFO",
    use_json: bool = False,
    log_file: Optional[str] = None
) -> None:
    """
    Configure the root logger for the application.

    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR)
        use_json: If True, use JSON format; otherwise use human-readable format
        log_file: Optional file path to write logs to

    Call this once at application startup.
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper()))

    # Remove existing handlers
    root_logger.handlers.clear()

    # Choose formatter based on environment
    if use_json:
        formatter = StructuredFormatter()
    else:
        formatter = DevelopmentFormatter()

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # File handler (optional)
    if log_file:
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(StructuredFormatter())  # Always JSON for files
        root_logger.addHandler(file_handler)

    # Reduce noise from third-party libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    logging.getLogger("websockets").setLevel(logging.WARNING)


@lru_cache(maxsize=100)
def get_logger(name: str) -> ContextLogger:
    """
    Get a context-aware logger for a module.

    Args:
        name: The module name (usually __name__)

    Returns:
        ContextLogger: A logger that supports context kwargs

    Example:
        logger = get_logger(__name__)
        logger.info("Processing audio", chunk_id=123, duration_ms=20)
    """
    base_logger = logging.getLogger(name)
    return ContextLogger(base_logger, {})


@contextmanager
def log_timing(logger: ContextLogger, operation: str, **context: Any):
    """
    Context manager for logging operation timing.

    Args:
        logger: The logger to use
        operation: Name of the operation being timed
        **context: Additional context to include in logs

    Example:
        with log_timing(logger, "stt_transcription", audio_duration=1.5):
            transcript = await stt.transcribe(audio)
        # Logs: "stt_transcription completed in 234ms"

    Yields:
        dict: A dictionary that can be updated with additional context
    """
    timing_context: dict[str, Any] = {}
    start_time = time.perf_counter()

    logger.debug(f"{operation} started", **context)

    try:
        yield timing_context
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        timing_context["elapsed_ms"] = round(elapsed_ms, 2)
        logger.info(
            f"{operation} completed in {elapsed_ms:.0f}ms",
            **context,
            **timing_context
        )
    except Exception as e:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        logger.error(
            f"{operation} failed after {elapsed_ms:.0f}ms: {str(e)}",
            **context,
            exc_info=True
        )
        raise


class LatencyTracker:
    """
    Track and report latency metrics for the audio pipeline.

    Helps monitor if we're meeting the <1.5s total latency target.

    Usage:
        tracker = LatencyTracker()
        tracker.mark("vad_detected")
        tracker.mark("stt_completed")
        tracker.mark("llm_responded")
        tracker.mark("tts_started")
        report = tracker.get_report()
    """

    def __init__(self):
        """Initialize the latency tracker."""
        self.marks: dict[str, float] = {}
        self.start_time: Optional[float] = None

    def start(self) -> None:
        """Start tracking latency."""
        self.start_time = time.perf_counter()
        self.marks.clear()

    def mark(self, event: str) -> float:
        """
        Mark an event and return time since start.

        Args:
            event: Name of the event

        Returns:
            Time in milliseconds since start
        """
        if self.start_time is None:
            self.start()
        elapsed = (time.perf_counter() - self.start_time) * 1000
        self.marks[event] = elapsed
        return elapsed

    def get_report(self) -> dict[str, Any]:
        """
        Get a report of all latency marks.

        Returns:
            Dictionary with all marks and total latency
        """
        if not self.marks:
            return {"total_ms": 0, "marks": {}}

        sorted_marks = sorted(self.marks.items(), key=lambda x: x[1])
        intervals = {}

        prev_time = 0
        for event, timestamp in sorted_marks:
            intervals[event] = {
                "since_start_ms": round(timestamp, 2),
                "interval_ms": round(timestamp - prev_time, 2)
            }
            prev_time = timestamp

        return {
            "total_ms": round(sorted_marks[-1][1], 2) if sorted_marks else 0,
            "marks": intervals,
            "meets_target": sorted_marks[-1][1] < 1500 if sorted_marks else True
        }


def log_latency_report(logger: ContextLogger, tracker: LatencyTracker, **context: Any) -> None:
    """
    Log a formatted latency report.

    Args:
        logger: Logger to use
        tracker: LatencyTracker with marks
        **context: Additional context
    """
    report = tracker.get_report()

    if report["meets_target"]:
        logger.info(
            f"Latency report: {report['total_ms']:.0f}ms (target met)",
            **context,
            latency_report=report
        )
    else:
        logger.warning(
            f"Latency report: {report['total_ms']:.0f}ms (EXCEEDS 1500ms target)",
            **context,
            latency_report=report
        )
