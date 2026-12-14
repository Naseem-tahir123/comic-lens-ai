"""T-001-06: OCR client, retry and per-bubble isolation (FR-001-05, FR-001-06, AC-001-04, AC-001-05, NFR-001-04)."""

from __future__ import annotations

import logging
from types import SimpleNamespace

import pytest
from google.genai import errors as genai_errors

from app.pipeline.ocr import (
    OCR_PROMPT,
    GeminiOcrClient,
    PermanentOcrError,
    TransientOcrError,
    ocr_bubbles,
    refine_ocr_text,
)
from app.pipeline.types import OcrResult
from tests.conftest import FakeOcrClient

API_KEY = "AIza-SECRET-KEY-123"


def api_error(code: int, message: str = "boom") -> genai_errors.APIError:
    payload = {"error": {"code": code, "message": message, "status": "X"}}
    cls = genai_errors.ClientError if code < 500 else genai_errors.ServerError
    return cls(code, payload)


class FakeModels:
    """Stands in for `genai.Client().models`; plays back scripted outcomes for generate_content."""

    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls: list[dict] = []

    def generate_content(self, *, model, contents, **kwargs):
        self.calls.append({"model": model, "contents": contents, **kwargs})
        outcome = self.outcomes.pop(0) if len(self.outcomes) > 1 else self.outcomes[0]
        if isinstance(outcome, Exception):
            raise outcome
        return SimpleNamespace(text=outcome)


def gemini(outcomes, model="gemini-test-model"):
    fake = FakeModels(outcomes)
    client = GeminiOcrClient(api_key=API_KEY, model=model, client=SimpleNamespace(models=fake))
    return client, fake


# ----------------------------------------------------------------------------- refine_ocr_text


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("  Hello\x00 world \n", "Hello world"),
        ("A\t\tB    C", "A B C"),
        ("", ""),
    ],
)
def test_refine_ocr_text(raw, expected):
    assert refine_ocr_text(raw) == expected


# ----------------------------------------------------------------------------- GeminiOcrClient


def test_gemini_client_uses_configured_model_and_legacy_prompt():
    client, fake = gemini(["  Hi  there "], model="gemini-2.5-flash-custom")
    assert client.ocr(b"\xff\xd8jpeg") == "Hi there"
    call = fake.calls[0]
    assert call["model"] == "gemini-2.5-flash-custom"
    assert OCR_PROMPT in [c for c in call["contents"] if isinstance(c, str)]
    assert "EXACTLY" in OCR_PROMPT


@pytest.mark.parametrize("code", [429, 500, 503])
def test_gemini_client_maps_retryable_errors_to_transient(code):
    client, _ = gemini([api_error(code)])
    with pytest.raises(TransientOcrError):
        client.ocr(b"x")


@pytest.mark.parametrize("code", [400, 403])
def test_gemini_client_maps_other_errors_to_permanent(code):
    client, _ = gemini([api_error(code)])
    with pytest.raises(PermanentOcrError):
        client.ocr(b"x")


def test_gemini_client_treats_timeouts_as_transient():
    client, _ = gemini([TimeoutError("slow")])
    with pytest.raises(TransientOcrError):
        client.ocr(b"x")


def test_gemini_client_handles_empty_response():
    client, _ = gemini([None])
    assert client.ocr(b"x") == ""


def test_gemini_client_requires_key():
    with pytest.raises(ValueError):
        GeminiOcrClient(api_key="", model="m")


def test_gemini_client_repr_hides_key():
    client, _ = gemini(["x"])
    assert API_KEY not in repr(client)


# ----------------------------------------------------------------------------- ocr_bubbles


def test_retries_429_then_succeeds(tagged_crops, caplog):  # AC-001-04
    client, fake = gemini([api_error(429), api_error(429), "Recovered"])
    caplog.set_level(logging.WARNING)
    results = ocr_bubbles(tagged_crops[:1], client, concurrency=1, max_retries=4, backoff_base=0)
    assert results == [OcrResult(text="Recovered")]
    assert len(fake.calls) == 3
    assert all(c["model"] == "gemini-test-model" for c in fake.calls)
    assert caplog.text.lower().count("retry") >= 2


def test_three_bubbles_all_recover_from_429(tagged_crops):  # AC-001-04
    def script(tag, attempt):
        return TransientOcrError("429") if attempt <= 2 else f"bubble {tag}"

    client = FakeOcrClient(script=script)
    results = ocr_bubbles(tagged_crops, client, concurrency=3, max_retries=4, backoff_base=0)
    assert [r.text for r in results] == ["bubble 0", "bubble 1", "bubble 2"]
    assert all(r.error is None for r in results)


def test_failing_bubble_is_isolated(tagged_crops):  # AC-001-05
    def script(tag, attempt):
        return TransientOcrError("503") if tag == 1 else f"bubble {tag}"

    client = FakeOcrClient(script=script)
    results = ocr_bubbles(tagged_crops, client, concurrency=2, max_retries=2, backoff_base=0)
    assert results[0] == OcrResult(text="bubble 0")
    assert results[2] == OcrResult(text="bubble 2")
    assert results[1].text == "" and results[1].error
    assert client.calls[1] == 3  # 1 try + 2 retries


def test_permanent_errors_are_not_retried(tagged_crops):
    client = FakeOcrClient(script=lambda tag, attempt: PermanentOcrError("400"))
    results = ocr_bubbles(tagged_crops[:1], client, concurrency=1, max_retries=4, backoff_base=0)
    assert results[0].error
    assert client.calls[0] == 1


def test_unexpected_exception_does_not_abort_page(tagged_crops):
    client = FakeOcrClient(script=lambda tag, attempt: RuntimeError("bug") if tag == 0 else "ok")
    results = ocr_bubbles(tagged_crops, client, concurrency=2, max_retries=1, backoff_base=0)
    assert results[0].error and [r.text for r in results[1:]] == ["ok", "ok"]


def test_results_keep_input_order_with_concurrency():
    from tests.conftest import make_tagged_crop

    crops = [make_tagged_crop(t) for t in (5, 4, 3, 2, 1, 0)]
    results = ocr_bubbles(crops, FakeOcrClient(), concurrency=4, max_retries=0, backoff_base=0)
    assert [r.text for r in results] == [f"text {t}" for t in (5, 4, 3, 2, 1, 0)]


def test_empty_input_returns_empty_list():
    assert ocr_bubbles([], FakeOcrClient(), concurrency=2, max_retries=0) == []


def test_concurrency_must_be_positive(tagged_crops):
    with pytest.raises(ValueError):
        ocr_bubbles(tagged_crops, FakeOcrClient(), concurrency=0, max_retries=0)


def test_api_key_never_logged_or_returned(tagged_crops, caplog):  # NFR-001-04
    leak = api_error(429, message=f"quota exceeded for key {API_KEY}")
    client, _ = gemini([leak])
    caplog.set_level(logging.DEBUG)
    results = ocr_bubbles(tagged_crops[:1], client, concurrency=1, max_retries=1, backoff_base=0)
    assert results[0].error
    assert API_KEY not in results[0].error
    assert API_KEY not in caplog.text
