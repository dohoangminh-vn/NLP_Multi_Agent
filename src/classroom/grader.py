"""Bộ chấm bài tự động hiệu năng cao chịu tải ≥ 60 sinh viên nộp bài đồng thời.

Các lớp tối ưu chịu tải:
1. Kiểm tra cú pháp (`ast.parse`) & phạm vi bài học (`AST SyllabusGuard`) ngay trên RAM (< 0.1 ms):
   code lỗi cú pháp trả kết quả tức thì mà không khởi tạo tiến trình Python con nào.
2. Gộp toàn bộ test case của 1 lượt nộp vào **1 tiến trình Python cô lập duy nhất** (`_BATCH_RUNNER`):
   giảm 3–5× số lần spawn process so với chạy lẻ từng test. Nếu batch bị quá thời gian (`Timeout`),
   tự động fallback chạy lẻ từng test để chỉ rõ đúng test nào bị vòng lặp vô hạn.
3. Hàng đợi bất đồng bộ giới hạn số worker (`asyncio.Semaphore` + `ThreadPoolExecutor`):
   - Không bao giờ làm nghẽn vòng lặp sự kiện FastAPI (đọc đề, xem điểm, gửi thắc mắc vẫn < 10 ms).
   - Chặn bấm đúp theo từng sinh viên (`_inflight_students`) để 1 người không chiếm hết hàng đợi.
"""

from __future__ import annotations

import ast
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from src.tools.ast_guard import SyllabusGuard, worksheet_label
from src.tools.code_sandbox import (
    BLOCKED_MODULES,
    DEFAULT_TIMEOUT_S,
    MAX_OUTPUT_BYTES,
    MEMORY_LIMIT_BYTES,
    _child_env,
    outputs_match,
    run_code,
    security_error_message,
    security_violations,
)

BATCH_RESULT_MARK = "__BATCH_RESULTS__"


class StudentBusyError(Exception):
    """Sinh viên đang có 1 lượt chạy/nộp khác chưa chấm xong."""


class GradingQueueFullError(Exception):
    """Hàng đợi chấm bài đang quá tải tạm thời."""


_BATCH_RUNNER = r'''
import builtins, io, json, sys, time

BLOCKED = set(%(blocked)r)
MAX_OUT = %(max_out)d
CPU_LIMIT = %(cpu_limit)d
MEM_LIMIT = %(mem_limit)d
RESULT_MARK = %(result_mark)r

try:
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (CPU_LIMIT, CPU_LIMIT + 1))
    resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))
    if sys.platform.startswith("linux"):  # macOS không áp dụng RLIMIT_AS đáng tin cậy
        resource.setrlimit(resource.RLIMIT_AS, (MEM_LIMIT, MEM_LIMIT))
except Exception:
    pass

_real_stdout = sys.__stdout__
_real_stderr = sys.__stderr__
_real_import = builtins.__import__
_real_exec = builtins.exec
_real_open = builtins.open

with _real_open(sys.argv[1], encoding="utf-8") as _f:
    _source = _f.read()
with _real_open(sys.argv[2], encoding="utf-8") as _f:
    _inputs = json.load(_f)

try:
    _compiled = compile(_source, "solution.py", "exec")
except SyntaxError as _exc:
    _real_stderr.write(RESULT_MARK + json.dumps({
        "syntax_error": {"type": "SyntaxError", "msg": str(_exc.msg), "line": _exc.lineno}
    }, ensure_ascii=False) + "\n")
    sys.exit(0)


class OutputLimitExceeded(Exception):
    pass


class _BufStdout:
    def __init__(self):
        self.parts = []
        self.count = 0

    def write(self, s):
        s = str(s)
        self.count += len(s.encode("utf-8", "replace"))
        if self.count > MAX_OUT:
            raise OutputLimitExceeded("stdout vượt %%d byte" %% MAX_OUT)
        self.parts.append(s)
        return len(s)

    def flush(self):
        pass

    def getvalue(self):
        return "".join(self.parts)


def _from_solution():
    f = sys._getframe(2)
    return f is not None and f.f_code.co_filename == "solution.py"


def _guarded_import(name, globals=None, locals=None, fromlist=(), level=0):
    root = (name or "").split(".")[0]
    if root in BLOCKED and _from_solution():
        raise ImportError("Sandbox: import '%%s' bị chặn" %% root)
    return _real_import(name, globals, locals, fromlist, level)


def _blocked(fname, real):
    def inner(*args, **kwargs):
        if real is None or _from_solution():
            raise PermissionError("Sandbox: %%s() bị chặn" %% fname)
        return real(*args, **kwargs)
    return inner


builtins.__import__ = _guarded_import
for _name in ("open", "eval", "exec", "compile", "breakpoint", "help", "exit", "quit", "globals", "vars"):
    setattr(builtins, _name, _blocked(_name, getattr(builtins, _name, None)))

_results = []
_prompts = []

for _stdin_text in _inputs:
    _stream = io.StringIO(_stdin_text if (_stdin_text == "" or _stdin_text.endswith("\n")) else (_stdin_text + "\n"))
    _out = _BufStdout()
    sys.stdout = _out

    def _input(prompt="", _s=_stream):
        if prompt != "":
            _prompts.append(str(prompt))
        line = _s.readline()
        if line == "":
            raise EOFError("Chương trình đọc input() nhiều hơn dữ liệu test cung cấp")
        return line.rstrip("\r\n")

    builtins.input = _input
    _g = {"__name__": "__main__", "__builtins__": builtins}
    _t0 = time.perf_counter()
    _err_type = None
    _err_msg = ""
    _err_line = None
    try:
        _real_exec(_compiled, _g)
    except SystemExit:
        pass
    except BaseException as _exc:
        _tb = _exc.__traceback__
        while _tb is not None:
            if _tb.tb_frame.f_code.co_filename == "solution.py":
                _err_line = _tb.tb_lineno
            _tb = _tb.tb_next
        _err_type = type(_exc).__name__
        _err_msg = str(_exc)
    _results.append({
        "stdout": _out.getvalue(),
        "duration_s": round(time.perf_counter() - _t0, 4),
        "error_type": _err_type,
        "error_msg": _err_msg,
        "error_line": _err_line,
    })

sys.stdout = _real_stdout
_real_stderr.write(RESULT_MARK + json.dumps({"cases": _results, "prompts": _prompts[:3]}, ensure_ascii=False) + "\n")
'''


def _run_batch_sandbox(
    code: str,
    stdin_list: Sequence[str],
    per_case_timeout: float = DEFAULT_TIMEOUT_S,
) -> Optional[Dict[str, Any]]:
    """Chạy gộp tất cả `stdin_list` trong 1 subprocess. Trả `None` nếu tiến trình bị timeout/kill để fallback."""
    if not stdin_list:
        return {"cases": [], "prompts": []}
    violations = security_violations(code)
    if violations:  # cổng an ninh bắt buộc: không spawn tiến trình nào, mọi test → RUNTIME_ERROR
        msg = security_error_message(violations)
        return {
            "cases": [
                {"stdout": "", "error_type": "SecurityViolation", "error_msg": msg, "error_line": None, "duration_s": 0.0}
                for _ in stdin_list
            ],
            "prompts": [],
        }
    total_timeout = min(10.0, max(per_case_timeout + 0.8, per_case_timeout * len(stdin_list) * 0.75 + 0.6))
    with tempfile.TemporaryDirectory(prefix="tin10_batch_") as tmp:
        tmp_path = Path(tmp)
        runner = tmp_path / "batch_runner.py"
        solution = tmp_path / "solution.py"
        inputs_file = tmp_path / "inputs.json"

        runner.write_text(
            _BATCH_RUNNER
            % {
                "blocked": BLOCKED_MODULES,
                "max_out": MAX_OUTPUT_BYTES,
                "cpu_limit": max(2, int(total_timeout) + 1),
                "mem_limit": MEMORY_LIMIT_BYTES,
                "result_mark": BATCH_RESULT_MARK,
            },
            encoding="utf-8",
        )
        solution.write_text(code or "", encoding="utf-8")
        inputs_file.write_text(json.dumps(list(stdin_list), ensure_ascii=False), encoding="utf-8")

        cmd = [sys.executable, "-S", "-s", "-B", "-X", "utf8", str(runner), str(solution), str(inputs_file)]
        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                timeout=total_timeout,
                cwd=tmp,
                env=_child_env(),
            )
        except subprocess.TimeoutExpired:
            return None

    stderr_text = proc.stderr.decode("utf-8", "replace")
    for line in reversed(stderr_text.splitlines()):
        if line.startswith(BATCH_RESULT_MARK):
            try:
                return json.loads(line[len(BATCH_RESULT_MARK) :])
            except Exception:
                return None
    return None


def _grade_cases_sync(
    code: str,
    target_bai: int,
    tier: str,
    test_cases: Sequence[Dict[str, Any]],
    *,
    ast_mode: str = "warn",
    hide_edge_cases: bool = True,
    per_case_timeout: float = DEFAULT_TIMEOUT_S,
    starter_code: str = "",
    solution_code: str = "",
    enforce_student_effort: bool = False,
) -> Dict[str, Any]:
    from src.classroom.exercise_pool import (
        canonical_code_signature,
        detect_hardcoded_output,
        effective_hidden_flags,
        has_unfilled_placeholder,
        is_incomplete_or_untouched,
    )

    t_start = time.perf_counter()
    label = worksheet_label(tier)
    eff_hidden = effective_hidden_flags(test_cases, hide_edge_cases)

    def _build_rejected_result(verdict_code: str, message: str, status_code: str = "INCOMPLETE") -> Dict[str, Any]:
        duration_ms = int((time.perf_counter() - t_start) * 1000)
        cases_rejected = [
            {
                "index": i,
                "passed": False,
                "status": status_code,
                "is_edge_case": bool(tc.get("is_edge_case", False)) or eff_hidden[i],
                "hidden": eff_hidden[i] and hide_edge_cases,
                "stdin": tc.get("stdin_data", ""),
                "expected": tc.get("expected_stdout", ""),
                "actual": "",
                "error_type": None,
                "error_msg": message,
                "error_line": None,
                "duration_s": 0.0,
            }
            for i, tc in enumerate(test_cases)
        ]
        return {
            "auto_score": 0.0,
            "passed_count": 0,
            "total_count": len(test_cases),
            "verdict": verdict_code,
            "ast_pass": False,
            "ast_messages": [message],
            "ast_warnings": [],
            "cases": cases_rejected,
            "duration_ms": duration_ms,
        }

    # Bước 0: Chặn nộp bài trống, còn chỗ khuyết `___`, hoặc giữ nguyên 100% `starter_code`
    if enforce_student_effort:
        sig = canonical_code_signature(code)
        if not sig:
            return _build_rejected_result(
                "INCOMPLETE",
                "Mã nguồn đang để trống hoặc chỉ có dòng chú thích. Hãy viết chương trình Python trước khi nộp bài.",
            )
        if has_unfilled_placeholder(code):
            return _build_rejected_result(
                "INCOMPLETE",
                "Mã nguồn vẫn còn chỗ trống `___` chưa được điền. Hãy hoàn thiện đầy đủ các chỗ trống trước khi nộp bài.",
            )
        starter_sig = canonical_code_signature(starter_code)
        if starter_sig and sig == starter_sig:
            return _build_rejected_result(
                "INCOMPLETE",
                "Bạn chưa chỉnh sửa mã nguồn so với code khung ban đầu. Hãy tự viết hoặc sửa chương trình theo yêu cầu đề bài.",
            )

    # Bước 1: Kiểm tra cú pháp ngay trên RAM (< 0.1ms, 0 subprocess)
    try:
        ast.parse(code or "", filename="solution.py")
    except SyntaxError as exc:
        duration_ms = int((time.perf_counter() - t_start) * 1000)
        msg = f"Lỗi cú pháp tại dòng {exc.lineno or '?'}: {exc.msg}"
        cases_out = [
            {
                "index": i,
                "passed": False,
                "status": "SYNTAX_ERROR",
                "is_edge_case": bool(tc.get("is_edge_case", False)) or eff_hidden[i],
                "hidden": eff_hidden[i] and hide_edge_cases,
                "stdin": tc.get("stdin_data", ""),
                "expected": tc.get("expected_stdout", ""),
                "actual": "",
                "error_type": "SyntaxError",
                "error_msg": str(exc.msg),
                "error_line": exc.lineno,
                "duration_s": 0.0,
            }
            for i, tc in enumerate(test_cases)
        ]
        return {
            "auto_score": 0.0,
            "passed_count": 0,
            "total_count": len(test_cases),
            "verdict": "SYNTAX_ERROR",
            "ast_pass": False,
            "ast_messages": [msg],
            "ast_warnings": [],
            "cases": cases_out,
            "duration_ms": duration_ms,
        }

    if enforce_student_effort:
        inc, inc_reason = is_incomplete_or_untouched(code, starter_code)
        if inc:
            return _build_rejected_result("INCOMPLETE", inc_reason)

    # Bước 2: Kiểm định phạm vi kiến thức 3 tầng (AST Syllabus Guard)
    guard = SyllabusGuard.from_file()
    guard_res = guard.check_code(code, target_bai, label)
    ast_pass = guard_res.passed
    ast_messages = guard_res.messages(include_warnings=False)
    ast_warnings = [v.message for v in guard_res.warnings]

    if not test_cases:
        duration_ms = int((time.perf_counter() - t_start) * 1000)
        return {
            "auto_score": 10.0 if ast_pass or ast_mode != "strict" else 8.0,
            "passed_count": 0,
            "total_count": 0,
            "verdict": "ACCEPTED" if (ast_pass or ast_mode != "strict") else "SCOPE_VIOLATION",
            "ast_pass": ast_pass,
            "ast_messages": ast_messages,
            "ast_warnings": ast_warnings,
            "cases": [],
            "duration_ms": duration_ms,
        }

    # Bước 3: Chạy gộp tất cả test case trong 1 subprocess; nếu timeout thì fallback chạy lẻ từng test
    stdin_list = [str(tc.get("stdin_data", "") or "") for tc in test_cases]
    batch = _run_batch_sandbox(code, stdin_list, per_case_timeout=per_case_timeout)

    cases_out: List[Dict[str, Any]] = []
    if batch is not None and "cases" in batch and len(batch["cases"]) == len(test_cases):
        if batch.get("prompts"):
            ast_warnings.append(
                f"Lưu ý: bạn dùng input({batch['prompts'][0]!r}) có chuỗi nhắc; nên dùng input() rỗng để tránh thừa chữ ra kết quả."
            )
        for i, (tc, res) in enumerate(zip(test_cases, batch["cases"])):
            expected = str(tc.get("expected_stdout", "") or "")
            is_edge = bool(tc.get("is_edge_case", False)) or eff_hidden[i]
            actual = res.get("stdout", "")
            err_type = res.get("error_type")
            if err_type == "SyntaxError":
                status = "SYNTAX_ERROR"
            elif err_type:
                status = "RUNTIME_ERROR"
            elif outputs_match(actual, expected):
                status = "PASS"
            else:
                status = "WRONG_ANSWER"
            cases_out.append(
                {
                    "index": i,
                    "passed": status == "PASS",
                    "status": status,
                    "is_edge_case": is_edge,
                    "hidden": eff_hidden[i] and hide_edge_cases,
                    "stdin": tc.get("stdin_data", ""),
                    "expected": expected,
                    "actual": actual,
                    "error_type": err_type,
                    "error_msg": res.get("error_msg", ""),
                    "error_line": res.get("error_line"),
                    "duration_s": res.get("duration_s", 0.0),
                }
            )
    else:
        # Fallback từng test case để cô lập chính xác test nào bị vòng lặp vô hạn (TIMEOUT)
        for i, tc in enumerate(test_cases):
            stdin_data = str(tc.get("stdin_data", "") or "")
            expected = str(tc.get("expected_stdout", "") or "")
            is_edge = bool(tc.get("is_edge_case", False)) or eff_hidden[i]
            ex = run_code(code, stdin_data, timeout=per_case_timeout)
            if ex.timed_out:
                status = "TIMEOUT"
            elif ex.error_type == "SyntaxError":
                status = "SYNTAX_ERROR"
            elif ex.error_type:
                status = "RUNTIME_ERROR"
            elif outputs_match(ex.stdout, expected):
                status = "PASS"
            else:
                status = "WRONG_ANSWER"
            cases_out.append(
                {
                    "index": i,
                    "passed": status == "PASS",
                    "status": status,
                    "is_edge_case": is_edge,
                    "hidden": eff_hidden[i] and hide_edge_cases,
                    "stdin": stdin_data,
                    "expected": expected,
                    "actual": ex.stdout,
                    "error_type": ex.error_type,
                    "error_msg": ex.error_msg,
                    "error_line": ex.error_line,
                    "duration_s": round(ex.duration_s, 4),
                }
            )

    passed_count = sum(1 for c in cases_out if c["passed"])
    total_count = len(cases_out)

    # Bước 4: Chống in cứng đáp án (hardcode kết quả mà không đọc input / không tính toán)
    if enforce_student_effort and passed_count > 0:
        hardcode_msg = detect_hardcoded_output(code, solution_code, test_cases)
        if hardcode_msg:
            for c in cases_out:
                if c["passed"]:
                    c["passed"] = False
                    c["status"] = "WRONG_ANSWER"
            passed_count = 0
            ast_pass = False
            ast_messages = [hardcode_msg] + list(ast_messages)

    raw_score = (passed_count / total_count) * 10.0 if total_count > 0 else 0.0

    # Tính điểm & kết luận
    statuses = {c["status"] for c in cases_out}
    if passed_count == total_count:
        if not ast_pass and ast_mode == "strict":
            verdict = "SCOPE_VIOLATION"
            auto_score = round(raw_score * 0.8, 2)
        else:
            verdict = "ACCEPTED"
            auto_score = 10.0
    elif passed_count > 0:
        verdict = "PARTIAL"
        auto_score = round(raw_score * (0.8 if (not ast_pass and ast_mode == "strict") else 1.0), 2)
    else:
        auto_score = 0.0
        if "TIMEOUT" in statuses:
            verdict = "TIMEOUT"
        elif "RUNTIME_ERROR" in statuses:
            verdict = "RUNTIME_ERROR"
        else:
            verdict = "WRONG_ANSWER"

    duration_ms = int((time.perf_counter() - t_start) * 1000)
    return {
        "auto_score": auto_score,
        "passed_count": passed_count,
        "total_count": total_count,
        "verdict": verdict,
        "ast_pass": ast_pass,
        "ast_messages": ast_messages,
        "ast_warnings": ast_warnings,
        "cases": cases_out,
        "duration_ms": duration_ms,
    }


def _run_custom_stdin_sync(code: str, custom_stdin: str, target_bai: int, tier: str) -> Dict[str, Any]:
    t_start = time.perf_counter()
    try:
        ast.parse(code or "", filename="solution.py")
    except SyntaxError as exc:
        return {
            "mode": "custom_stdin",
            "status": "SYNTAX_ERROR",
            "stdin": custom_stdin,
            "stdout": "",
            "error_type": "SyntaxError",
            "error_msg": str(exc.msg),
            "error_line": exc.lineno,
            "ast_pass": False,
            "ast_messages": [f"Lỗi cú pháp tại dòng {exc.lineno or '?'}: {exc.msg}"],
            "ast_warnings": [],
            "duration_ms": int((time.perf_counter() - t_start) * 1000),
        }

    guard = SyllabusGuard.from_file()
    g = guard.check_code(code, target_bai, worksheet_label(tier))
    ex = run_code(code, custom_stdin or "", timeout=DEFAULT_TIMEOUT_S)
    if ex.timed_out:
        status = "TIMEOUT"
    elif ex.error_type:
        status = "RUNTIME_ERROR"
    else:
        status = "OK"

    return {
        "mode": "custom_stdin",
        "status": status,
        "stdin": custom_stdin,
        "stdout": ex.stdout,
        "error_type": ex.error_type,
        "error_msg": ex.error_msg,
        "error_line": ex.error_line,
        "ast_pass": g.passed,
        "ast_messages": g.messages(include_warnings=False),
        "ast_warnings": [v.message for v in g.warnings],
        "duration_ms": int((time.perf_counter() - t_start) * 1000),
    }


class ClassroomGrader:
    """Hàng đợi chấm bài bất đồng bộ giới hạn worker + chống spam theo từng sinh viên."""

    def __init__(self, max_workers: Optional[int] = None, max_queue_size: int = 200):
        env_workers = int(os.environ.get("GRADER_WORKERS", "0") or "0")
        default_workers = min(8, max(4, os.cpu_count() or 4))
        self.max_workers = env_workers if env_workers > 0 else (max_workers or default_workers)
        self.max_queue_size = max_queue_size
        self._executor = ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="tin10-grader")
        self._sem_by_loop: Dict[int, asyncio.Semaphore] = {}
        self._lock = threading.Lock()
        self._inflight_students: Set[Tuple[str, str]] = set()
        self._waiting_count = 0

    def _get_semaphore(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        lid = id(loop)
        with self._lock:
            sem = self._sem_by_loop.get(lid)
            if sem is None:
                sem = asyncio.Semaphore(self.max_workers)
                self._sem_by_loop[lid] = sem
            return sem

    def queue_metrics(self) -> Dict[str, int]:
        with self._lock:
            return {
                "max_workers": self.max_workers,
                "active_or_queued": self._waiting_count,
                "inflight_students": len(self._inflight_students),
            }

    async def _execute_guarded(self, assignment_code: str, student_code: str, fn, *args, **kwargs):
        student_key = (assignment_code.strip().upper(), " ".join(student_code.strip().split()).upper())
        with self._lock:
            if student_key in self._inflight_students:
                raise StudentBusyError("Bài của bạn đang được hệ thống chấm, vui lòng đợi kết quả trước khi bấm tiếp.")
            if self._waiting_count >= self.max_queue_size:
                raise GradingQueueFullError("Hàng đợi chấm bài đang đầy tạm thời, vui lòng thử lại sau vài giây.")
            self._inflight_students.add(student_key)
            self._waiting_count += 1

        sem = self._get_semaphore()
        try:
            async with sem:
                loop = asyncio.get_running_loop()
                return await loop.run_in_executor(self._executor, lambda: fn(*args, **kwargs))
        finally:
            with self._lock:
                self._inflight_students.discard(student_key)
                self._waiting_count = max(0, self._waiting_count - 1)

    async def run_trial(
        self,
        *,
        assignment_code: str,
        student_code: str,
        code: str,
        target_bai: int,
        tier: str,
        public_test_cases: Sequence[Dict[str, Any]],
        custom_stdin: Optional[str] = None,
        starter_code: str = "",
        solution_code: str = "",
    ) -> Dict[str, Any]:
        if custom_stdin is not None or not public_test_cases:
            from src.classroom.exercise_pool import is_incomplete_or_untouched

            if custom_stdin is None:
                inc, inc_reason = is_incomplete_or_untouched(code, starter_code)
                if inc:
                    return {
                        "mode": "public_tests",
                        "verdict": "INCOMPLETE",
                        "passed_count": 0,
                        "total_count": 0,
                        "ast_pass": False,
                        "ast_messages": [inc_reason],
                        "ast_warnings": [],
                        "cases": [],
                        "duration_ms": 0,
                    }
            return await self._execute_guarded(
                assignment_code,
                student_code,
                _run_custom_stdin_sync,
                code,
                custom_stdin or "",
                target_bai,
                tier,
            )
        res = await self._execute_guarded(
            assignment_code,
            student_code,
            _grade_cases_sync,
            code,
            target_bai,
            tier,
            public_test_cases,
            ast_mode="warn",
            hide_edge_cases=False,
            starter_code=starter_code,
            solution_code=solution_code,
            enforce_student_effort=True,
        )
        res["mode"] = "public_tests"
        return res

    async def grade_submission(
        self,
        *,
        assignment_code: str,
        student_code: str,
        code: str,
        target_bai: int,
        tier: str,
        all_test_cases: Sequence[Dict[str, Any]],
        ast_mode: str = "warn",
        hide_edge_cases: bool = True,
        starter_code: str = "",
        solution_code: str = "",
    ) -> Dict[str, Any]:
        return await self._execute_guarded(
            assignment_code,
            student_code,
            _grade_cases_sync,
            code,
            target_bai,
            tier,
            all_test_cases,
            ast_mode=ast_mode,
            hide_edge_cases=hide_edge_cases,
            starter_code=starter_code,
            solution_code=solution_code,
            enforce_student_effort=True,
        )
