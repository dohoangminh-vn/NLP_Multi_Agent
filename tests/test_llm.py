"""Unit tests cho cấu hình LLM từ biến môi trường và cơ chế retry 429 tạm thời."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from src.utils.llm import LangChainLLM, _transient_rate_limit_wait, judge_llm_from_env, llm_from_env, load_local_env


class _FakeRateLimitError(Exception):
    status_code = 429


class _FakeNotFoundError(Exception):
    status_code = 404


def test_transient_rate_limit_wait_parses_retry_after():
    err = _FakeRateLimitError("Rate limit reached. Please try again in 12.5s.")
    assert _transient_rate_limit_wait(err, 0) == pytest.approx(13.5)


def test_transient_rate_limit_wait_rejects_oversized_and_long_waits():
    too_large = _FakeRateLimitError("Request too large for model ... Limit 1000, Requested 2048")
    assert _transient_rate_limit_wait(too_large, 0) is None

    daily = _FakeRateLimitError("Rate limit reached. Please try again in 43m12s.")
    assert _transient_rate_limit_wait(daily, 0) is None

    not_found = _FakeNotFoundError("model_not_found")
    assert _transient_rate_limit_wait(not_found, 0) is None


def test_langchain_llm_retries_transient_429_then_succeeds():
    calls = {"n": 0}

    class _Chat:
        model_name = "openai/gpt-oss-120b"

        def invoke(self, messages):
            calls["n"] += 1
            if calls["n"] == 1:
                raise _FakeRateLimitError("Rate limit reached. Please try again in 4.2s.")
            return SimpleNamespace(content='{"ok": true}', usage_metadata={"input_tokens": 10, "output_tokens": 5})

    sleeps = []
    with patch("src.utils.llm.time.sleep", side_effect=sleeps.append):
        resp = LangChainLLM(_Chat(), max_rate_limit_retries=2).complete("sys", "usr")

    assert resp.text == '{"ok": true}'
    assert calls["n"] == 2
    assert sleeps == [pytest.approx(5.2)]


def test_langchain_llm_does_not_retry_404():
    class _Chat:
        model_name = "bad-model"

        def invoke(self, messages):
            raise _FakeNotFoundError("model_not_found")

    with patch("src.utils.llm.time.sleep") as mock_sleep:
        with pytest.raises(_FakeNotFoundError):
            LangChainLLM(_Chat(), max_rate_limit_retries=3).complete("sys", "usr")
    mock_sleep.assert_not_called()


def test_llm_from_env_forwards_optional_max_tokens_and_reasoning_effort(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("LLM_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("LLM_MAX_TOKENS", "5000")
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")
    monkeypatch.setenv("LLM_RATE_LIMIT_RETRIES", "2")

    captured = {}

    def _fake_init(model, **kwargs):
        captured["model"] = model
        captured["kwargs"] = kwargs
        return SimpleNamespace(model_name=model)

    with patch("langchain.chat_models.init_chat_model", side_effect=_fake_init):
        client = llm_from_env(temperature=0.0)

    assert captured["model"] == "openai/gpt-oss-120b"
    assert captured["kwargs"] == {
        "model_provider": "groq",
        "temperature": 0.0,
        "max_tokens": 5000,
        "reasoning_effort": "low",
    }
    assert client.model_name == "groq:openai/gpt-oss-120b"
    assert client.max_rate_limit_retries == 2


class _FakeTooLargeError(Exception):
    status_code = 413


def test_langchain_llm_clamps_max_tokens_on_413_and_retries():
    bound_calls = []

    class _Bound:
        def __init__(self, max_tokens):
            self.max_tokens = max_tokens

        def invoke(self, messages):
            bound_calls.append(self.max_tokens)
            return SimpleNamespace(content='{"fixed": true}', usage_metadata={"input_tokens": 4285, "output_tokens": 2500})

    class _Chat:
        model_name = "openai/gpt-oss-120b"
        max_tokens = 5000

        def invoke(self, messages):
            raise _FakeTooLargeError("Request too large for model ... Limit 8000, Requested 9285")

        def bind(self, **kwargs):
            return _Bound(kwargs["max_tokens"])

    resp = LangChainLLM(_Chat()).complete("sys", "usr")
    assert resp.text == '{"fixed": true}'
    assert bound_calls == [5000 - 1285 - 64]


def test_llm_from_env_omits_temperature_for_gemini_4_fixed_sampling(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "google_genai")
    monkeypatch.setenv("LLM_MODEL", "gemini-4-hydrogen")
    monkeypatch.delenv("LLM_MAX_TOKENS", raising=False)
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")

    captured = {}

    def _fake_init(model, **kwargs):
        captured["model"] = model
        captured["kwargs"] = kwargs
        return SimpleNamespace(model_name=model)

    with patch("langchain.chat_models.init_chat_model", side_effect=_fake_init):
        client = llm_from_env(temperature=0.0)

    assert captured["model"] == "gemini-4-hydrogen"
    assert "temperature" not in captured["kwargs"]
    assert captured["kwargs"] == {"model_provider": "google_genai", "reasoning_effort": "low"}
    assert client.model_name == "google_genai:gemini-4-hydrogen"


def test_judge_llm_from_env_uses_judge_overrides(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "google_genai")
    monkeypatch.setenv("LLM_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("JUDGE_LLM_PROVIDER", "google_genai")
    monkeypatch.setenv("JUDGE_LLM_MODEL", "gemini-3.1-flash-lite")
    monkeypatch.delenv("LLM_MAX_TOKENS", raising=False)
    monkeypatch.setenv("LLM_REASONING_EFFORT", "low")

    captured = {}

    def _fake_init(model, **kwargs):
        captured["model"] = model
        captured["kwargs"] = kwargs
        return SimpleNamespace(model_name=model)

    with patch("langchain.chat_models.init_chat_model", side_effect=_fake_init):
        client = judge_llm_from_env()

    assert captured["model"] == "gemini-3.1-flash-lite"
    assert client.model_name == "google_genai:gemini-3.1-flash-lite"


def test_load_local_env_skips_in_pytest_and_never_overrides(tmp_path, monkeypatch):
    env_file = tmp_path / ".env"
    env_file.write_text("TEST_DOTENV_A=from_file\nTEST_DOTENV_B=from_file\n", encoding="utf-8")
    monkeypatch.delenv("TEST_DOTENV_A", raising=False)
    monkeypatch.setenv("TEST_DOTENV_B", "already_set")

    # Mặc định tự bỏ qua khi chạy trong pytest để không làm ảnh hưởng test offline
    assert load_local_env(env_file) is False
    assert "TEST_DOTENV_A" not in __import__("os").environ

    # Khi cho phép tường minh, nạp giá trị mới nhưng không ghi đè biến đã có
    assert load_local_env(env_file, allow_in_pytest=True) is True
    assert __import__("os").environ["TEST_DOTENV_A"] == "from_file"
    assert __import__("os").environ["TEST_DOTENV_B"] == "already_set"
    monkeypatch.delenv("TEST_DOTENV_A", raising=False)


# ---------------------------------------------------------------------------
# extract_json: khối ```python lồng trong chuỗi JSON không được làm vỡ fence ```json bên ngoài


def test_extract_json_keeps_outer_object_when_strings_contain_code_fences():
    import json as _json

    from src.utils.llm import extract_json

    plan = {
        "activities": [
            {
                "content": "Phản ví dụ:\n```python\nfor i in range(3):\n    print(i)\n```\nHãy sửa lỗi.",
                "citations": [{"doc_name": "SGK", "bai_so": 20, "page_number": 101}],
            }
        ],
        "worksheets": [],
    }
    body = _json.dumps(plan, ensure_ascii=False, indent=2)
    for text in (
        f"```json\n{body}\n```",
        f"Đây là giáo án:\n```json\n{body}\n```\nChúc thầy cô dạy tốt!",
        f"```json {_json.dumps(plan, ensure_ascii=False)} ```",
        body,
    ):
        assert extract_json(text) == plan


def test_extract_json_basic_variants():
    from src.utils.llm import extract_json

    assert extract_json('```\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Kết quả: {"a": {"b": 2}} xong.') == {"a": {"b": 2}}
    assert extract_json("không có json") is None
    assert extract_json("") is None
