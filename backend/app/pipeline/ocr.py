"""Bubble OCR through Gemini, with bounded concurrency and retries (FR-001-05, FR-001-06, NFR-001-04)."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Protocol

import httpx2
import numpy as np
from tenacity import (
    RetryCallState,
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential_jitter,
    wait_none,
)

from app.pipeline.image_io import encode_jpeg
from app.pipeline.types import OcrResult

logger = logging.getLogger(__name__)

OCR_PROMPT = (
    "Extract text EXACTLY as seen in the image. Preserve spacing, punctuation and case. Do not translate or modify."
)
MAX_BACKOFF_SECONDS = 30.0
REDACTED = "***"


class TransientOcrError(Exception):
    """An OCR failure worth retrying: rate limiting (429), server errors (5xx), timeouts, dropped connections."""


class PermanentOcrError(Exception):
    """An OCR failure that retrying will not fix (bad request, auth, permission)."""


class OcrClient(Protocol):
    """Reads the text in one encoded bubble image."""

    def ocr(self, jpeg_bytes: bytes) -> str:
        """Return the bubble's text. Raise `TransientOcrError` or `PermanentOcrError` on failure."""
        ...


class GeminiOcrClient:
    """`OcrClient` backed by the google-genai SDK. The model ID comes from configuration (Constitution IV.3)."""

    def __init__(self, api_key: str, model: str, client: Any | None = None) -> None:
        if not api_key:
            raise ValueError("a Gemini API key is required")
        self._api_key = api_key
        self.model = model
        if client is None:
            from google import genai

            client = genai.Client(api_key=api_key)
        self._client = client

    def __repr__(self) -> str:
        return f"GeminiOcrClient(model={self.model!r})"

    def ocr(self, jpeg_bytes: bytes) -> str:
        """Send one bubble crop to Gemini with the legacy extraction prompt and return the cleaned text."""
        from google.genai import errors, types

        contents = [OCR_PROMPT, types.Part.from_bytes(data=jpeg_bytes, mime_type="image/jpeg")]
        try:
            response = self._client.models.generate_content(model=self.model, contents=contents)
        except errors.APIError as exc:
            message = self._scrub(f"Gemini API error {exc.code}: {exc}")
            if exc.code == 429 or (exc.code is not None and exc.code >= 500):
                raise TransientOcrError(message) from None
            raise PermanentOcrError(message) from None
        except (TimeoutError, httpx2.TransportError) as exc:
            raise TransientOcrError(self._scrub(f"Gemini request failed: {type(exc).__name__}: {exc}")) from None
        return refine_ocr_text(response.text or "")

    def _scrub(self, message: str) -> str:
        # SDK errors can echo request details; never let the key reach logs or results.
        return message.replace(self._api_key, REDACTED)


def refine_ocr_text(text: str) -> str:
    """Replace control characters and runs of whitespace with single spaces, then trim (legacy behavior)."""
    for pattern in (r"[\x00-\x1F\x7F-\x9F]", r"\s{2,}", r"^\s+|\s+$"):
        text = re.sub(pattern, " ", text)
    return text.strip()


def ocr_bubbles(
    crops: Sequence[np.ndarray],
    client: OcrClient,
    *,
    concurrency: int,
    max_retries: int,
    backoff_base: float = 1.0,
) -> list[OcrResult]:
    """OCR each bubble crop, at most `concurrency` at a time, and return results in input order.

    Transient failures are retried up to `max_retries` times with exponential backoff and jitter. A bubble that
    still fails gets an `OcrResult` with `error` set; it never aborts the other bubbles.
    """
    if concurrency < 1:
        raise ValueError("concurrency must be at least 1")
    if max_retries < 0:
        raise ValueError("max_retries must not be negative")
    if not crops:
        return []

    wait = (
        wait_exponential_jitter(initial=backoff_base, max=MAX_BACKOFF_SECONDS, jitter=backoff_base)
        if backoff_base > 0
        else wait_none()
    )

    def ocr_one(index: int, crop: np.ndarray) -> OcrResult:
        def log_retry(state: RetryCallState) -> None:
            exc = state.outcome.exception() if state.outcome else None
            logger.warning(
                "OCR retry %d/%d for bubble %d after: %s", state.attempt_number, max_retries, index, exc
            )

        retrying = Retrying(
            stop=stop_after_attempt(max_retries + 1),
            wait=wait,
            retry=retry_if_exception_type(TransientOcrError),
            before_sleep=log_retry,
            reraise=True,
        )
        try:
            return OcrResult(text=retrying(client.ocr, encode_jpeg(crop)))
        except (TransientOcrError, PermanentOcrError) as exc:
            logger.warning("OCR failed for bubble %d: %s", index, exc)
            return OcrResult(text="", error=str(exc))
        except Exception as exc:  # a bug or unexpected SDK behavior must not abort the page
            logger.error("Unexpected OCR error for bubble %d: %s", index, type(exc).__name__)
            return OcrResult(text="", error=f"unexpected error: {type(exc).__name__}")

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        return list(pool.map(ocr_one, range(len(crops)), crops))
