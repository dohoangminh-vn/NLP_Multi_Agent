"""Lớp LLM trung lập nhà cung cấp + đếm token (dùng cho Critic, Baselines, Judge).

* `LLMClient` – giao thức tối thiểu: `complete(system, user) -> LLMResponse`.
* `LangChainLLM` – bọc bất kỳ chat model LangChain nào (Gemini, Groq, Ollama, OpenAI, Anthropic...).
* `llm_from_env()` – tạo model từ biến môi trường `LLM_PROVIDER`, `LLM_MODEL` (temperature=0).
* `UsageTracker` – đếm token/latency để log `Token Cost` lên MLflow.
* `ScriptedLLM` – LLM giả lập trả lời theo kịch bản (unit test, chạy offline).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Callable, List, Optional, Protocol, Sequence, Union


@dataclass
class LLMResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_s: float = 0.0
    model: str = ""


class LLMClient(Protocol):
    model_name: str

    def complete(self, system: str, user: str) -> LLMResponse: ...


# ----------------------------------------------------------------------------


_RETRY_AFTER_RE = re.compile(r"try again in\s+(?:(\d+)m)?(\d+(?:\.\d+)?)s", re.I)
_LIMIT_REQ_RE = re.compile(r"Limit\s+(\d+),\s*Requested\s+(\d+)", re.I)


def _transient_rate_limit_wait(exc: Exception, attempt: int, max_wait_s: float = 75.0) -> Optional[float]:
    """Trả về số giây nên chờ nếu là lỗi rate-limit 429 tạm thời (TPM/RPM), ngược lại trả None."""
    msg = str(exc)
    low = msg.lower()
    is_429 = (
        getattr(exc, "status_code", None) == 429
        or type(exc).__name__ == "RateLimitError"
        or "rate_limit" in low
        or "resource_exhausted" in low
        or "error code: 429" in low
    )
    if not is_429 or "request too large" in low:
        return None
    m = _RETRY_AFTER_RE.search(msg)
    if m:
        wait = int(m.group(1) or 0) * 60 + float(m.group(2)) + 1.0
        return wait if wait <= max_wait_s else None
    return min(max_wait_s, 5.0 * (2**attempt))


def _clamped_max_tokens(exc: Exception, current_max_tokens: Optional[int], min_tokens: int = 1024) -> Optional[int]:
    """Nếu provider từ chối 413 do `prompt + max_tokens > TPM limit`, tính lại `max_tokens` đủ vừa khung."""
    if not current_max_tokens or current_max_tokens <= min_tokens:
        return None
    msg = str(exc)
    if getattr(exc, "status_code", None) != 413 and "request too large" not in msg.lower():
        return None
    m = _LIMIT_REQ_RE.search(msg)
    if not m:
        return None
    limit, requested = int(m.group(1)), int(m.group(2))
    overflow = requested - limit
    if overflow <= 0:
        return None
    reduced = current_max_tokens - overflow - 64
    return reduced if reduced >= min_tokens else None


class LangChainLLM:
    """Bọc `BaseChatModel` của LangChain. Token lấy từ `usage_metadata` nếu provider trả về."""

    def __init__(self, chat_model, model_name: str = "", max_rate_limit_retries: int = 3):
        self.chat_model = chat_model
        self.model_name = model_name or getattr(chat_model, "model_name", "") or getattr(chat_model, "model", "") or "unknown"
        self.max_rate_limit_retries = max(0, int(max_rate_limit_retries))

    def complete(self, system: str, user: str) -> LLMResponse:
        from langchain_core.messages import HumanMessage, SystemMessage

        messages = [SystemMessage(content=system), HumanMessage(content=user)]
        model = self.chat_model
        current_max = getattr(self.chat_model, "max_tokens", None)
        clamped_once = False
        start = time.perf_counter()
        attempt = 0
        while True:
            try:
                msg = model.invoke(messages)
                break
            except Exception as exc:
                if not clamped_once and hasattr(self.chat_model, "bind"):
                    reduced = _clamped_max_tokens(exc, current_max)
                    if reduced is not None:
                        model = self.chat_model.bind(max_tokens=reduced)
                        clamped_once = True
                        continue
                wait = _transient_rate_limit_wait(exc, attempt) if attempt < self.max_rate_limit_retries else None
                if wait is None:
                    raise
                time.sleep(wait)
                attempt += 1
        latency = time.perf_counter() - start
        usage = getattr(msg, "usage_metadata", None) or {}
        content = msg.content
        if isinstance(content, list):  # một số provider trả về list block
            content = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
        return LLMResponse(
            text=str(content),
            input_tokens=int(usage.get("input_tokens", 0) or 0),
            output_tokens=int(usage.get("output_tokens", 0) or 0),
            latency_s=latency,
            model=self.model_name,
        )

    def stream(self, system: str, user: str):
        """Stream từng đoạn văn bản trực tiếp từ LangChain chat model (fallback sang complete nếu không hỗ trợ)."""
        from langchain_core.messages import HumanMessage, SystemMessage

        if not hasattr(self.chat_model, "stream"):
            yield self.complete(system, user).text
            return

        messages = [SystemMessage(content=system), HumanMessage(content=user)]
        model = self.chat_model
        current_max = getattr(self.chat_model, "max_tokens", None)
        clamped_once = False
        attempt = 0
        while True:
            yielded_any = False
            try:
                for chunk in model.stream(messages):
                    content = getattr(chunk, "content", "")
                    if isinstance(content, list):
                        text = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
                    else:
                        text = str(content or "")
                    if text:
                        yielded_any = True
                        yield text
                return
            except Exception as exc:
                if yielded_any:
                    raise
                if not clamped_once and hasattr(self.chat_model, "bind"):
                    reduced = _clamped_max_tokens(exc, current_max)
                    if reduced is not None:
                        model = self.chat_model.bind(max_tokens=reduced)
                        clamped_once = True
                        continue
                wait = _transient_rate_limit_wait(exc, attempt) if attempt < self.max_rate_limit_retries else None
                if wait is None:
                    raise
                time.sleep(wait)
                attempt += 1


_FIXED_SAMPLING_GEMINI_PREFIXES = ("gemini-4-", "gemini-3.5-", "gemini-3.6-", "gemini-3.7-", "gemini-3.8-")


def llm_from_env(temperature: float = 0.0, *, provider_env: str = "LLM_PROVIDER", model_env: str = "LLM_MODEL") -> LangChainLLM:
    """VD: LLM_PROVIDER=google_genai LLM_MODEL=gemini-3.5-flash-lite  |  LLM_PROVIDER=groq LLM_MODEL=openai/gpt-oss-120b."""
    from langchain.chat_models import init_chat_model

    provider = os.environ.get(provider_env) or os.environ.get("LLM_PROVIDER")
    model = os.environ.get(model_env)
    if not model:
        raise RuntimeError(f"Chưa đặt biến môi trường {model_env} (và {provider_env}).")
    kwargs: dict = {"model_provider": provider}
    if not (provider == "google_genai" and model.startswith(_FIXED_SAMPLING_GEMINI_PREFIXES)):
        kwargs["temperature"] = temperature
    max_tokens = (os.environ.get("LLM_MAX_TOKENS") or "").strip()
    if max_tokens:
        kwargs["max_tokens"] = int(max_tokens)
    reasoning_effort = (os.environ.get("LLM_REASONING_EFFORT") or "").strip()
    if reasoning_effort:
        kwargs["reasoning_effort"] = reasoning_effort
    retries = int((os.environ.get("LLM_RATE_LIMIT_RETRIES") or "3").strip() or "3")
    chat = init_chat_model(model, **kwargs)
    return LangChainLLM(
        chat,
        model_name=f"{provider}:{model}" if provider else model,
        max_rate_limit_retries=retries,
    )


def load_local_env(env_path: Optional[Union[str, os.PathLike]] = None, *, allow_in_pytest: bool = False) -> bool:
    """Tự nạp file `.env` cục bộ (override=False) khi chạy app/CLI; tự bỏ qua trong pytest."""
    import sys
    from pathlib import Path

    if os.environ.get("APP_SKIP_DOTENV", "").strip().lower() in ("1", "true", "yes"):
        return False
    if not allow_in_pytest and ("pytest" in sys.modules or os.environ.get("PYTEST_CURRENT_TEST")):
        return False
    target = Path(env_path) if env_path is not None else Path(__file__).resolve().parents[2] / ".env"
    if not target.exists():
        return False
    try:
        from dotenv import load_dotenv

        return bool(load_dotenv(dotenv_path=target, override=False))
    except ImportError:
        return False


def judge_llm_from_env(temperature: float = 0.0) -> LangChainLLM:
    """Tạo LLM chấm độc lập từ JUDGE_LLM_PROVIDER / JUDGE_LLM_MODEL (fallback về LLM_PROVIDER / LLM_MODEL)."""
    if os.environ.get("JUDGE_LLM_MODEL"):
        return llm_from_env(temperature=temperature, provider_env="JUDGE_LLM_PROVIDER", model_env="JUDGE_LLM_MODEL")
    return llm_from_env(temperature=temperature)


# ----------------------------------------------------------------------------


@dataclass
class UsageRecord:
    component: str
    input_tokens: int
    output_tokens: int
    latency_s: float


class UsageTracker:
    """Bọc 1 LLMClient, ghi lại mọi lượt gọi. `tracker.for_component('critic')` trả client gắn nhãn."""

    def __init__(self, inner: LLMClient):
        self.inner = inner
        self.model_name = getattr(inner, "model_name", "unknown")
        self.records: List[UsageRecord] = []
        self._lock = threading.Lock()

    def complete(self, system: str, user: str, component: str = "llm") -> LLMResponse:
        resp = self.inner.complete(system, user)
        with self._lock:
            self.records.append(UsageRecord(component, resp.input_tokens, resp.output_tokens, resp.latency_s))
        return resp

    def for_component(self, component: str) -> "_TaggedClient":
        return _TaggedClient(self, component)

    def reset(self) -> None:
        with self._lock:
            self.records.clear()

    @property
    def input_tokens(self) -> int:
        return sum(r.input_tokens for r in self.records)

    @property
    def output_tokens(self) -> int:
        return sum(r.output_tokens for r in self.records)

    @property
    def calls(self) -> int:
        return len(self.records)

    def cost_usd(self, price_in_per_mtok: float = 0.0, price_out_per_mtok: float = 0.0) -> float:
        return (self.input_tokens * price_in_per_mtok + self.output_tokens * price_out_per_mtok) / 1_000_000


class _TaggedClient:
    def __init__(self, tracker: UsageTracker, component: str):
        self.tracker = tracker
        self.component = component
        self.model_name = tracker.model_name

    def complete(self, system: str, user: str) -> LLMResponse:
        return self.tracker.complete(system, user, component=self.component)


# ----------------------------------------------------------------------------


Reply = Union[str, Callable[[str, str], str]]


class ScriptedLLM:
    """LLM giả: trả lần lượt các câu trả lời (str hoặc hàm (system, user) -> str)."""

    def __init__(self, replies: Sequence[Reply] | Reply, model_name: str = "scripted", tokens_per_call=(100, 50)):
        self.replies = list(replies) if isinstance(replies, (list, tuple)) else [replies]
        self.model_name = model_name
        self.calls: List[tuple] = []
        self.tokens_per_call = tokens_per_call

    def complete(self, system: str, user: str) -> LLMResponse:
        idx = min(len(self.calls), len(self.replies) - 1)
        self.calls.append((system, user))
        r = self.replies[idx]
        text = r(system, user) if callable(r) else r
        return LLMResponse(text=text, input_tokens=self.tokens_per_call[0], output_tokens=self.tokens_per_call[1], model=self.model_name)


# ----------------------------------------------------------------------------

# Fence chỉ được nhận khi ``` đứng ĐẦU DÒNG (mở và đóng). Trong JSON hợp lệ, xuống dòng bên trong chuỗi
# luôn bị escape thành `\n`, nên khối ```python lồng trong một trường "content" không bao giờ đứng đầu
# dòng thật → không còn bị nhầm là dấu đóng của khối ```json bên ngoài (trước đây trả về object con).
_FENCE = re.compile(r"^[ \t]*```[ \t]*(?:json)?[ \t]*\r?\n(.*?)\r?\n[ \t]*```[ \t]*$", re.S | re.I | re.M)


def extract_json(text: str) -> Optional[dict]:
    """Lấy object JSON đầu tiên trong câu trả lời LLM (chịu được ```json fences``` và chữ thừa)."""
    if not text:
        return None
    # Fence nằm gọn trên 1 dòng (```json {...}```) không khớp `_FENCE`; khi đó lần quét ngoặc trên
    # toàn văn bản (candidate cuối) vẫn tìm đúng object ngoài cùng vì bỏ qua ký tự nằm trong chuỗi.
    candidates = [m.group(1) for m in _FENCE.finditer(text)] + [text]
    for cand in candidates:
        cand = cand.strip()
        try:
            obj = json.loads(cand)
            if isinstance(obj, dict):
                return obj
        except Exception:
            pass
        start = cand.find("{")
        while start != -1:
            depth, in_str, esc = 0, False, False
            for i in range(start, len(cand)):
                ch = cand[i]
                if in_str:
                    if esc:
                        esc = False
                    elif ch == "\\":
                        esc = True
                    elif ch == '"':
                        in_str = False
                    continue
                if ch == '"':
                    in_str = True
                elif ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
                    if depth == 0:
                        try:
                            obj = json.loads(cand[start : i + 1])
                            if isinstance(obj, dict):
                                return obj
                        except Exception:
                            pass
                        break
            start = cand.find("{", start + 1)
    return None
