"""Quản lý chất lượng đề bài lập trình & Bộ sinh số lượng bài tập tuỳ chỉnh theo mức độ.

Giải quyết 2 bài toán cốt lõi của phân hệ bài tập sinh viên:
1. Chống lộ đáp án & chống nộp bài khi chưa làm:
   - `sanitize_starter_code`: Tự động thu gọn `starter_code` về khung sườn nếu LLM vô tình đặt lời giải
     hoàn chỉnh vào `starter_code` (trùng AST với `solution_code` hoặc tự vượt qua 100% `test_cases`).
   - `is_incomplete_or_untouched`: Phát hiện bài nộp để trống, còn chỗ khuyết `___`, chỉ có khung rỗng,
     hoặc giữ nguyên 100% `starter_code` ban đầu (kể cả khi chỉ thêm chú thích `# ...` / khoảng trắng).
   - `detect_hardcoded_output`: Phát hiện học sinh in cứng kết quả mẫu (không gọi `input()` đối với bài có dữ liệu vào,
     hoặc không dùng phép tính / biến đối với bài tĩnh Bài 16–17).
   - `split_public_and_hidden_tests`: Ẩn hoàn toàn kết quả mong đợi đối với bài không có `input()`,
     và luôn đảm bảo có ít nhất 1–2 test chấm ẩn ngay cả khi LLM quên gắn `is_edge_case=True`.
2. Cho phép giảng viên tuỳ chỉnh số lượng bài tập ở từng mức độ (VD: 2 Cơ bản, 3 Đạt chuẩn, 1 Nâng cao):
   - `prepare_worksheets_by_counts`: Kết hợp giữ đề sẵn có + sinh mới qua LLM (nếu trực tuyến) + kho bài tập
     tham số hoá đa biến thể cho toàn bộ Bài 16–29 (đạt 100% AST SyllabusGuard & Code Sandbox).
"""

from __future__ import annotations

import ast
import io
import json
import re
import tokenize
from functools import lru_cache
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from src.schemas import TestCase, WorksheetItem
from src.tools.ast_guard import ROOT, SyllabusGuard, SyllabusRules, canonical_tier, scope_summary, strip_accents, worksheet_label
from src.tools.code_sandbox import outputs_match, run_code, verify_worksheet
from src.utils.llm import extract_json

TIER_META: Dict[str, Tuple[str, str]] = {
    "co ban": ("Cơ bản", "Nhớ/Hiểu"),
    "dat chuan": ("Đạt chuẩn", "Vận dụng"),
    "nang cao": ("Nâng cao", "Phân tích/Sáng tạo"),
}

_PLACEHOLDER_RE = re.compile(r"(?<![A-Za-z0-9])_{3,}(?![A-Za-z0-9])")


# ============================================================================
# 1. Chuẩn hoá mã nguồn, kiểm tra bài chưa làm & chống in cứng đáp án
# ============================================================================


def canonical_code_signature(code: str) -> str:
    """Rút gọn mã nguồn về chữ ký token chuẩn (bỏ toàn bộ comment `#`, dòng trống và khoảng trắng thừa)."""
    src = (code or "").replace("\r\n", "\n").strip()
    if not src:
        return ""
    tokens_out: List[str] = []
    try:
        gen = tokenize.generate_tokens(io.StringIO(src).readline)
        for tok_type, tok_str, _, _, _ in gen:
            if tok_type in (
                tokenize.COMMENT,
                tokenize.NL,
                tokenize.ENCODING,
                tokenize.ENDMARKER,
            ):
                continue
            if tok_type == tokenize.NEWLINE:
                if tokens_out and tokens_out[-1] != "\n":
                    tokens_out.append("\n")
                continue
            if tok_type == tokenize.INDENT:
                tokens_out.append(">>")
                continue
            if tok_type == tokenize.DEDENT:
                tokens_out.append("<<")
                continue
            if tok_type == tokenize.STRING and len( tok_str ) >= 6 and tok_str[:3] in ('"""', "'''"):
                # Chuẩn hoá nháy đơn / nháy kép
                pass
            if tok_type == tokenize.STRING:
                try:
                    val = ast.literal_eval(tok_str)
                    tokens_out.append(f"S:{val!r}")
                    continue
                except Exception:
                    pass
            tokens_out.append(f"{tok_type}:{tok_str}")
        return "|".join(tokens_out).strip("|")
    except (tokenize.TokenError, IndentationError, SyntaxError):
        # Fallback khi code đang dở cú pháp: xoá phần `# ...` ở từng dòng và gộp khoảng trắng
        cleaned_lines: List[str] = []
        for raw_ln in src.splitlines():
            ln = raw_ln.split("#", 1)[0].strip()
            if ln:
                cleaned_lines.append(" ".join(ln.split()))
        return "\n".join(cleaned_lines)


def has_unfilled_placeholder(code: str) -> bool:
    """Kiểm tra mã nguồn còn chứa chỗ khuyết `___` hoặc `print(...)` mẫu chưa hoàn thiện."""
    src = code or ""
    try:
        for tok_type, tok_str, _, _, _ in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok_type == tokenize.NAME and len(tok_str) >= 3 and set(tok_str) == {"_"}:
                return True
    except (tokenize.TokenError, IndentationError, SyntaxError):
        for raw_ln in src.splitlines():
            code_part = raw_ln.split("#", 1)[0]
            if _PLACEHOLDER_RE.search(code_part):
                return True
    return False


def _is_noop_stmt(stmt: ast.stmt) -> bool:
    if isinstance(stmt, ast.Pass):
        return True
    if isinstance(stmt, ast.Expr):
        val = stmt.value
        if isinstance(val, ast.Constant):
            return True
        if (
            isinstance(val, ast.Call)
            and isinstance(val.func, ast.Name)
            and val.func.id == "print"
            and len(val.args) == 1
            and isinstance(val.args[0], ast.Constant)
            and val.args[0].value is Ellipsis
        ):
            return True
    if isinstance(stmt, ast.FunctionDef):
        return all(_is_noop_stmt(s) for s in stmt.body)
    return False


def is_incomplete_or_untouched(code: str, starter_code: str = "") -> Tuple[bool, str]:
    """Trả về `(True, lý_do)` nếu sinh viên nộp bài trống, còn `___`, hoặc chưa sửa `starter_code`."""
    sig = canonical_code_signature(code)
    if not sig:
        return True, "Mã nguồn đang để trống hoặc chỉ có dòng chú thích. Hãy viết chương trình Python trước khi nộp bài."

    if has_unfilled_placeholder(code):
        return True, "Mã nguồn vẫn còn chỗ trống `___` chưa được điền. Hãy hoàn thiện đầy đủ các chỗ trống trước khi nộp bài."

    starter_sig = canonical_code_signature(starter_code)
    if starter_sig and sig == starter_sig:
        return True, "Bạn chưa chỉnh sửa mã nguồn so với code khung ban đầu. Hãy tự viết hoặc sửa chương trình theo yêu cầu đề bài."

    try:
        tree = ast.parse(code or "")
    except SyntaxError:
        return False, ""

    if not tree.body or all(_is_noop_stmt(s) for s in tree.body):
        return True, "Mã nguồn chưa có câu lệnh xử lý bài toán (chỉ có khung rỗng). Hãy viết lời giải trước khi nộp bài."

    return False, ""


def _calls_input(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "input":
            return True
    return False


def _has_computation(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, (ast.BinOp, ast.Compare, ast.For, ast.While, ast.BoolOp)):
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id not in ("print", "str", "int", "float"):
            return True
    return False


def _has_var_to_var_assign(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for sub in ast.walk(node.value):
                if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Load):
                    return True
    return False


def _print_loads_variable(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
            for arg in node.args:
                for sub in ast.walk(arg):
                    if isinstance(sub, ast.Name) and sub.id != "print" and isinstance(sub.ctx, ast.Load):
                        return True
    return False


def detect_hardcoded_output(
    code: str,
    solution_code: str,
    test_cases: Sequence[Dict[str, Any]],
) -> Optional[str]:
    """Phát hiện gian lận in cứng đáp án (hardcode) thay vì lập trình theo thuật toán."""
    if not test_cases:
        return None
    try:
        st_tree = ast.parse(code or "")
    except SyntaxError:
        return None

    sol_tree: Optional[ast.Module] = None
    if (solution_code or "").strip():
        try:
            sol_tree = ast.parse(solution_code)
        except SyntaxError:
            sol_tree = None

    has_stdin = any(str(tc.get("stdin_data", "") or "").strip() for tc in test_cases)
    if has_stdin:
        sol_uses_input = True if sol_tree is None else _calls_input(sol_tree)
        if sol_uses_input and not _calls_input(st_tree):
            return (
                "Chương trình chưa đọc dữ liệu đầu vào bằng lệnh `input()`. "
                "Hệ thống không tính điểm cho bài làm in trực tiếp kết quả cố định."
            )
        return None

    # Bài không có dữ liệu vào (Bài 16–17): đối chiếu cấu trúc tính toán / biến của lời giải chuẩn
    if sol_tree is not None:
        if _has_computation(sol_tree) and not _has_computation(st_tree):
            return (
                "Bài tập yêu cầu viết biểu thức tính toán bằng Python "
                "(không chấp nhận tính nhẩm rồi dùng `print()` in trực tiếp kết quả số cố định)."
            )
        if _has_var_to_var_assign(sol_tree) and _print_loads_variable(sol_tree):
            if not _has_var_to_var_assign(st_tree) or not _print_loads_variable(st_tree):
                return (
                    "Bài tập yêu cầu sử dụng biến và phép gán trao đổi giá trị giữa các biến "
                    "(không chấp nhận gán hoặc in trực tiếp hằng số kết quả)."
                )
    return None


# ============================================================================
# 2. Lọc chống lộ lời giải trong `starter_code` & phân tách test công khai / ẩn
# ============================================================================


def build_skeleton_from_solution(solution_code: str, tier: str = "Đạt chuẩn") -> str:
    """Tạo `starter_code` khung sườn sạch, tuyệt đối KHÔNG chứa sẵn lời giải chạy ra đáp án đúng."""
    ctier = canonical_tier(tier) or "dat chuan"
    sol_lines = [ln.rstrip() for ln in (solution_code or "").replace("\r\n", "\n").splitlines() if ln.strip()]
    if not sol_lines:
        return "# Viết chương trình Python giải quyết bài toán tại đây\n"

    # Nếu là phiếu Cơ bản: tự tạo bài điền khuyết `___` ở vị trí trọng tâm để học sinh tự điền
    if ctier == "co ban":
        blanked = _make_fill_in_blank(sol_lines)
        if "___" in blanked:
            return blanked

    # Giữ lại tối đa phần đọc dữ liệu đầu vào ban đầu hoặc khung khai báo hàm `def ...:`
    kept: List[str] = []
    i = 0
    while i < len(sol_lines):
        ln = sol_lines[i]
        stripped = ln.lstrip()
        if stripped.startswith("#"):
            i += 1
            continue
        if stripped.startswith("def ") and stripped.endswith(":"):
            kept.append(ln)
            kept.append("    # Viết nội dung xử lý của hàm tại đây")
            kept.append("    return None")
            kept.append("")
            # Bỏ qua toàn bộ thân hàm
            i += 1
            while i < len(sol_lines) and (sol_lines[i].startswith(" ") or sol_lines[i].startswith("\t")):
                i += 1
            continue
        if "input(" in stripped and not stripped.startswith(("print(", "if ", "while ")):
            kept.append(ln)
            i += 1
            continue
        # Cho phép giữ vòng lặp đọc mảng đầu đề: `A = []` + `for i in range(n): A.append(int(input()))`
        if stripped.endswith("= []") and i + 2 < len(sol_lines) and "input(" in sol_lines[i + 2]:
            kept.extend([sol_lines[i], sol_lines[i + 1], sol_lines[i + 2]])
            i += 3
            continue
        break

    kept.append("# Viết tiếp chương trình giải quyết bài toán tại đây")
    return "\n".join(kept).strip() + "\n"


def _make_fill_in_blank(sol_lines: List[str]) -> str:
    """Biến đổi 1 vị trí toán tử / từ khoá / đối số trong lời giải thành `___` cho phiếu Cơ bản."""
    out = list(sol_lines)
    # Ưu tiên thay từ khoá return / global, phép so sánh, range(), hoặc toán tử số học ở nửa sau chương trình
    patterns = [
        (re.compile(r"\b(return|global)\b"), "___"),
        (re.compile(r"(==|!=|<=|>=|<|>|\bin\b|\bnot in\b)"), "___"),
        (re.compile(r"(//|%|\*\*)"), "___"),
        (re.compile(r"\.(append|remove|insert|split|find|join|upper|lower|title)\("), ".___("),
        (re.compile(r"\b(int|float|str|len|abs|min|sum)\("), "___("),
        (re.compile(r"([+\-*])\s*([A-Za-z0-9_(])"), r"___ \2"),
    ]
    for pat, repl in patterns:
        for idx in range(len(out) - 1, -1, -1):
            if "input(" in out[idx] and pat.pattern.startswith(r"\b(int"):
                # Cho phép đục lỗ hàm ép kiểu quanh input()
                new_ln, cnt = pat.subn(repl, out[idx], count=1)
                if cnt:
                    out[idx] = new_ln
                    return "\n".join(out) + "\n"
            elif "input(" not in out[idx]:
                new_ln, cnt = pat.subn(repl, out[idx], count=1)
                if cnt:
                    out[idx] = new_ln
                    return "\n".join(out) + "\n"
    # Dự phòng cuối: đục lỗ vế phải của phép gán cuối hoặc đối số trong print()
    for idx in range(len(out) - 1, -1, -1):
        if out[idx].lstrip().startswith("print("):
            out[idx] = "print(___)"
            return "\n".join(out) + "\n"
    return "# Điền mã lệnh phù hợp:\n"


def _starter_passes_all_tests(starter_code: str, test_cases: Sequence[Dict[str, Any]]) -> bool:
    if not test_cases or not (starter_code or "").strip() or has_unfilled_placeholder(starter_code):
        return False
    try:
        tree = ast.parse(starter_code)
    except SyntaxError:
        return False
    if not tree.body or all(_is_noop_stmt(s) for s in tree.body):
        return False

    for tc in test_cases:
        stdin_data = str(tc.get("stdin_data", "") or "")
        expected = str(tc.get("expected_stdout", "") or "")
        res = run_code(starter_code, stdin_data, timeout=1.5)
        if res.timed_out or res.error_type or not outputs_match(res.stdout, expected):
            return False
    return True


def sanitize_starter_code(
    starter_code: str,
    solution_code: str,
    tier: str,
    test_cases: Sequence[Dict[str, Any]] = (),
    *,
    run_sandbox_check: bool = True,
) -> str:
    """Đảm bảo `starter_code` KHÔNG BAO GIỜ chứa sẵn đáp án đúng 100%."""
    raw_starter = (starter_code or "").replace("\r\n", "\n").strip()
    raw_solution = (solution_code or "").replace("\r\n", "\n").strip()

    if not raw_starter:
        return build_skeleton_from_solution(raw_solution, tier)

    if raw_solution and canonical_code_signature(raw_starter) == canonical_code_signature(raw_solution):
        return build_skeleton_from_solution(raw_solution, tier)

    if run_sandbox_check and test_cases and _starter_passes_all_tests(raw_starter, test_cases):
        return build_skeleton_from_solution(raw_solution, tier)

    return raw_starter + "\n" if not raw_starter.endswith("\n") else raw_starter


def sanitize_worksheet_item(ws: WorksheetItem, *, run_sandbox_check: bool = True) -> WorksheetItem:
    tc_dicts = [tc.model_dump() for tc in ws.test_cases]
    clean_starter = sanitize_starter_code(
        ws.starter_code,
        ws.solution_code,
        ws.tier,
        tc_dicts,
        run_sandbox_check=run_sandbox_check,
    )
    if clean_starter == ws.starter_code:
        return ws
    return ws.model_copy(update={"starter_code": clean_starter})


def effective_hidden_flags(test_cases: Sequence[Dict[str, Any]], hide_edge: bool) -> List[bool]:
    """Xác định test case nào cần ẩn chi tiết input/output đối với sinh viên."""
    n = len(test_cases)
    if not hide_edge or n == 0:
        return [False] * n

    # Nếu bài tập không có dữ liệu đầu vào (tất cả stdin trống, VD Bài 16–17):
    # Phải ẩn toàn bộ expected_stdout, nếu không bảng Test mẫu sẽ hiển thị thẳng đáp án duy nhất!
    no_input = all(not str(tc.get("stdin_data", "") or "").strip() for tc in test_cases)
    if no_input:
        return [True] * n

    flags = [bool(tc.get("is_edge_case", False)) for tc in test_cases]
    # Nếu LLM quên đánh dấu is_edge_case=True trên mọi test, tự động ẩn ít nhất nửa sau bộ test
    if n >= 2 and not any(flags):
        cutoff = max(1, n // 2)
        flags = [idx >= cutoff for idx in range(n)]
    return flags


def split_public_and_hidden_tests(
    test_cases: Sequence[Dict[str, Any]],
    hide_edge: bool,
) -> Tuple[List[Dict[str, Any]], int]:
    """Tách danh sách `public_test_cases` hiển thị cho sinh viên và số lượng `hidden_test_cases`."""
    flags = effective_hidden_flags(test_cases, hide_edge)
    public_tcs: List[Dict[str, Any]] = []
    hidden_count = 0
    for idx_tc, (tc, is_hidden) in enumerate(zip(test_cases, flags)):
        if is_hidden:
            hidden_count += 1
        else:
            public_tcs.append(
                {
                    "index": idx_tc,
                    "stdin_data": tc.get("stdin_data", ""),
                    "expected_stdout": tc.get("expected_stdout", ""),
                    "is_edge_case": bool(tc.get("is_edge_case", False)),
                }
            )
    return public_tcs, hidden_count


# ============================================================================
# 3. Kho bài tập tham số hoá đa biến thể cho Bài 16–29 (hỗ trợ tuỳ chỉnh số lượng)
# ============================================================================


def _tc(stdin_data: str, expected_stdout: str, is_edge: bool = False) -> TestCase:
    return TestCase(stdin_data=stdin_data, expected_stdout=expected_stdout, is_edge_case=is_edge)


def _make_ws_from_sol(
    tier_label: str,
    bloom: str,
    prompt_text: str,
    starter_code: str,
    solution_code: str,
    stdins: Sequence[Tuple[str, bool]],
) -> WorksheetItem:
    """Tạo `WorksheetItem` có `expected_stdout` chạy trực tiếp từ `solution_code` (khớp 100%)."""
    tcs: List[TestCase] = []
    for stdin_val, is_edge in stdins:
        ex = run_code(solution_code, stdin_val, timeout=2.0)
        out = (ex.stdout or "").rstrip("\r\n")
        tcs.append(_tc(stdin_val, out, is_edge))
    ws = WorksheetItem(
        tier=tier_label,
        bloom_level=bloom,
        prompt_text=prompt_text.strip(),
        starter_code=starter_code.rstrip() + "\n",
        solution_code=solution_code.rstrip() + "\n",
        test_cases=tcs,
    )
    return sanitize_worksheet_item(ws, run_sandbox_check=False)


def _parameterized_pool(target_bai: int, tier_key: str, variant_idx: int) -> WorksheetItem:
    """Sinh biến thể bài tập thứ `variant_idx` (0, 1, 2, ...) bám sát phạm vi cú pháp Bài `target_bai`."""
    tier_label, bloom = TIER_META[tier_key]
    k = variant_idx  # dùng để đổi bộ tham số khi GV yêu cầu nhiều bài cùng mức

    # ---------------- BÀI 16: print() và biểu thức số học ----------------
    if target_bai == 16:
        if tier_key == "co ban":
            pairs = [(29, 6), (47, 8), (53, 7), (65, 9), (83, 12)]
            a, b = pairs[k % len(pairs)]
            if k % 2 == 0:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    f"Điền phép toán thích hợp vào hai chỗ trống `___` để chương trình in ra thương nguyên và số dư khi chia {a} cho {b}.\n"
                    "Đầu vào: không có.\nĐầu ra: dòng 1 là thương nguyên, dòng 2 là số dư.",
                    f"print({a} ___ {b})\nprint({a} ___ {b})",
                    f"print({a} // {b})\nprint({a} % {b})",
                    [("", False), ("", True)],
                )
            base, exp = [(2, 5), (3, 4), (5, 3), (4, 4)][(k // 2) % 4]
            return _make_ws_from_sol(
                tier_label, bloom,
                f"Điền toán tử luỹ thừa vào chỗ trống `___` để chương trình tính và in giá trị của {base} mũ {exp}.\n"
                "Đầu vào: không có.\nĐầu ra: một số nguyên duy nhất là kết quả luỹ thừa.",
                f"print({base} ___ {exp})",
                f"print({base} ** {exp})",
                [("", False), ("", True)],
            )
        if tier_key == "dat chuan":
            if k % 2 == 0:
                secs_list = [4510, 5005, 7384, 9125, 6248]
                sec = secs_list[(k // 2) % len(secs_list)]
                return _make_ws_from_sol(
                    tier_label, bloom,
                    f"Một bài kiểm tra kéo dài {sec} giây. Chỉ dùng lệnh `print()` và các phép toán `//`, `%`, hãy đổi {sec} giây ra giờ, phút, giây.\n"
                    "Đầu vào: không có.\nĐầu ra: một dòng theo đúng mẫu: `<giờ> giờ <phút> phút <giây> giây`.",
                    "# Gợi ý: 1 giờ = 3600 giây, 1 phút = 60 giây\n",
                    f'print({sec} // 3600, "giờ", {sec} % 3600 // 60, "phút", {sec} % 60, "giây")',
                    [("", False), ("", True)],
                )
            books_list = [(125, 18), (154, 24), (98, 15), (210, 32)]
            total_b, per_box = books_list[(k // 2) % len(books_list)]
            return _make_ws_from_sol(
                tier_label, bloom,
                f"Thư viện cần xếp {total_b} quyển sách vào các thùng, mỗi thùng chứa tối đa {per_box} quyển. "
                "Chỉ dùng `print()`, phép `//` và `%`, hãy in số thùng xếp đầy và số sách còn lẻ ra ngoài.\n"
                "Đầu vào: không có.\nĐầu ra: dòng 1 theo mẫu `Số thùng đầy: <giá trị>`, dòng 2 theo mẫu `Số sách lẻ: <giá trị>`.",
                "# Dùng phép // và % trong lệnh print()\n",
                f'print("Số thùng đầy:", {total_b} // {per_box})\nprint("Số sách lẻ:", {total_b} % {per_box})',
                [("", False), ("", True)],
            )
        # Nâng cao Bài 16
        traps = [(12, 8, 5), (14, 6, 4), (18, 10, 7), (20, 12, 6)]
        d1, d2, h_val = traps[k % len(traps)]
        return _make_ws_from_sol(
            tier_label, bloom,
            f"Công thức tính diện tích hình thang có đáy lớn {d1}, đáy nhỏ {d2}, chiều cao {h_val} là `(đáy lớn + đáy nhỏ) × chiều cao / 2`.\n"
            "Chương trình dưới đây cho kết quả sai vì thiếu ngoặc tròn làm phép nhân và chia thực hiện trước phép cộng. Hãy sửa lại cho đúng.\n"
            "Đầu vào: không có.\nĐầu ra: diện tích hình thang.",
            f"print({d1} + {d2} * {h_val} / 2)",
            f"print(({d1} + {d2}) * {h_val} / 2)",
            [("", False), ("", True)],
        )

    # ---------------- BÀI 17: Biến và lệnh gán ----------------
    if target_bai == 17:
        if tier_key == "co ban":
            vals = [(12, 45), (7, 19), (25, 60), (14, 33)]
            x0, y0 = vals[k % len(vals)]
            return _make_ws_from_sol(
                tier_label, bloom,
                f"Điền lệnh gán đồng thời vào chỗ trống `___` để hoán đổi giá trị hai biến `x` và `y` (ban đầu `x = {x0}`, `y = {y0}`).\n"
                "Đầu vào: không có.\nĐầu ra: một dòng in `x` và `y` sau khi hoán đổi.",
                f"x, y = {x0}, {y0}\nx, y = ___\nprint(x, y)",
                f"x, y = {x0}, {y0}\nx, y = y, x\nprint(x, y)",
                [("", False), ("", True)],
            )
        if tier_key == "dat chuan":
            items = [(35000, 3, 15000, 200000), (18000, 5, 10000, 100000), (42000, 4, 20000, 200000), (28000, 6, 18000, 200000)]
            gia, sl, giam, dua = items[k % len(items)]
            return _make_ws_from_sol(
                tier_label, bloom,
                f"Mua {sl} sản phẩm với đơn giá {gia} đồng/sản phẩm, được giảm giá {giam} đồng trên tổng đơn và khách đưa {dua} đồng. "
                "Hãy dùng các biến `don_gia`, `so_luong`, `giam_gia`, `tien_dua` để tính tổng tiền thanh toán và tiền thừa trả lại.\n"
                "Đầu vào: không có.\nĐầu ra: dòng 1: `Thanh toán: <giá trị>` ; dòng 2: `Tiền thừa: <giá trị>`.",
                f"don_gia = {gia}\nso_luong = {sl}\n# Khai báo tiếp các biến và in kết quả",
                f'don_gia = {gia}\nso_luong = {sl}\ngiam_gia = {giam}\ntien_dua = {dua}\nthanh_toan = don_gia * so_luong - giam_gia\ntien_thua = tien_dua - thanh_toan\nprint("Thanh toán:", thanh_toan)\nprint("Tiền thừa:", tien_thua)',
                [("", False), ("", True)],
            )
        triples = [(10, 20, 30), (5, 15, 25), (4, 8, 12), (7, 14, 21)]
        a0, b0, c0 = triples[k % len(triples)]
        return _make_ws_from_sol(
            tier_label, bloom,
            f"Chương trình dưới đây muốn dịch vòng sang phải 3 biến (`a = {a0}, b = {b0}, c = {c0}`): `b` nhận giá trị cũ của `a`, `c` nhận giá trị cũ của `b`, `a` nhận giá trị cũ của `c`.\n"
            "Do gán đè tuần tự nên giá trị bị mất. Hãy sửa lại bằng cách dùng biến trung gian `tg` (không dùng gán đồng thời).\n"
            "Đầu vào: không có.\nĐầu ra: ba giá trị `a b c` sau khi dịch vòng.",
            f"a = {a0}\nb = {b0}\nc = {c0}\nb = a\nc = b\na = c\nprint(a, b, c)",
            f"a = {a0}\nb = {b0}\nc = {c0}\ntg = c\nc = b\nb = a\na = tg\nprint(a, b, c)",
            [("", False), ("", True)],
        )

    # ---------------- BÀI 18: Các lệnh vào ra đơn giản ----------------
    if target_bai == 18:
        if tier_key == "co ban":
            if k % 2 == 0:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    "Điền hàm chuyển đổi kiểu vào chỗ trống `___` để nhập hai số nguyên `a`, `b` trên 2 dòng và in ra tích `a * b`.\n"
                    "Đầu vào: 2 dòng, mỗi dòng một số nguyên.\nĐầu ra: tích của hai số.",
                    "a = ___(input())\nb = int(input())\nprint(a * b)",
                    "a = int(input())\nb = int(input())\nprint(a * b)",
                    [("6\n7", False), ("-4\n5", True), ("0\n99", True), ("12\n12", True)],
                )
            return _make_ws_from_sol(
                tier_label, bloom,
                "Điền hàm chuyển đổi kiểu số thực vào chỗ trống `___` để nhập độ dài cạnh hình vuông `a` và in ra diện tích `a * a`.\n"
                "Đầu vào: một số thực `a`.\nĐầu ra: diện tích hình vuông.",
                "a = ___(input())\nprint(a * a)",
                "a = float(input())\nprint(a * a)",
                [("2.5", False), ("4", True), ("0", True), ("1.2", True)],
            )
        if tier_key == "dat chuan":
            mode = k % 3
            if mode == 0:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    "Viết chương trình nhập nhiệt độ theo độ C (số thực) và đổi sang độ F theo công thức `F = C * 1.8 + 32`.\n"
                    "Đầu vào: một số thực là độ C.\nĐầu ra: một dòng theo mẫu `Độ F: <giá trị>`.",
                    "c = float(input())\n# Tính và in độ F",
                    'c = float(input())\nf = c * 1.8 + 32\nprint("Độ F:", f)',
                    [("25", False), ("0", True), ("100", True), ("-40", True)],
                )
            if mode == 1:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    "Viết chương trình nhập một số nguyên không âm `s` (tổng số giây), đổi `s` ra số giờ, số phút và số giây.\n"
                    "Đầu vào: một số nguyên `s`.\nĐầu ra: một dòng gồm 3 số nguyên `<giờ> <phút> <giây>` cách nhau một dấu cách.",
                    "s = int(input())\n# Tách giờ, phút, giây bằng // và %",
                    "s = int(input())\ngio = s // 3600\nphut = s % 3600 // 60\ngiay = s % 60\nprint(gio, phut, giay)",
                    [("3725", False), ("0", True), ("3600", True), ("59", True)],
                )
            return _make_ws_from_sol(
                tier_label, bloom,
                "Nhập điểm 3 môn Toán (hệ số 2), Văn (hệ số 2), Anh (hệ số 1) là các số thực trên 3 dòng. Tính và in điểm trung bình hệ số (chia cho 5).\n"
                "Đầu vào: 3 dòng tương ứng điểm Toán, Văn, Anh.\nĐầu ra: điểm trung bình.",
                "toan = float(input())\n# Nhập tiếp điểm Văn, Anh và tính điểm trung bình",
                "toan = float(input())\nvan = float(input())\nanh = float(input())\ndtb = (toan * 2 + van * 2 + anh) / 5\nprint(dtb)",
                [("8\n7.5\n9", False), ("10\n10\n10", True), ("0\n5\n5", True), ("6.5\n7\n8.5", True)],
            )
        # Nâng cao Bài 18
        if k % 2 == 0:
            return _make_ws_from_sol(
                tier_label, bloom,
                "Nhập một số nguyên dương `n` có đúng 3 chữ số (chữ số hàng đơn vị khác 0). Chương trình mẫu định in số đảo ngược của `n` nhưng bị lỗi `TypeError` và sai công thức ghép số.\n"
                "Hãy sửa lại chương trình dùng `int(input())` cùng phép `//` và `%`.\n"
                "Đầu vào: số nguyên dương 3 chữ số.\nĐầu ra: số nguyên đảo ngược.",
                "n = input()\ntram = n // 100\nchuc = n // 10\ndon_vi = n % 10\nprint(don_vi * 100 + chuc * 10 + tram)",
                "n = int(input())\ntram = n // 100\nchuc = n // 10 % 10\ndon_vi = n % 10\nprint(don_vi * 100 + chuc * 10 + tram)",
                [("123", False), ("907", True), ("581", True), ("402", True)],
            )
        return _make_ws_from_sol(
            tier_label, bloom,
            "Nhập số nguyên dương `n` có đúng 4 chữ số. Chương trình mẫu tính tổng chữ số đầu tiên (hàng nghìn) và chữ số cuối cùng (hàng đơn vị) nhưng tính sai hàng nghìn. Hãy sửa lại cho đúng.\n"
            "Đầu vào: số nguyên 4 chữ số.\nĐầu ra: tổng chữ số hàng nghìn và hàng đơn vị.",
            "n = int(input())\ndau = n // 100\ncuoi = n % 10\nprint(dau + cuoi)",
            "n = int(input())\ndau = n // 1000\ncuoi = n % 10\nprint(dau + cuoi)",
            [("2026", False), ("1000", True), ("9999", True), ("4517", True)],
        )

    # ---------------- BÀI 19: Câu lệnh rẽ nhánh if (KHÔNG dùng elif) ----------------
    if target_bai == 19:
        if tier_key == "co ban":
            divisors = [3, 5, 7, 9]
            d = divisors[k % len(divisors)]
            return _make_ws_from_sol(
                tier_label, bloom,
                f"Điền phép so sánh thích hợp vào chỗ trống `___` để kiểm tra số nguyên `n` có chia hết cho {d} hay không.\n"
                f"Đầu vào: một số nguyên `n`.\nĐầu ra: `Chia hết` nếu `n` chia hết cho {d}, ngược lại in `Không chia hết`.",
                f'n = int(input())\nif n % {d} ___ 0:\n    print("Chia hết")\nelse:\n    print("Không chia hết")',
                f'n = int(input())\nif n % {d} == 0:\n    print("Chia hết")\nelse:\n    print("Không chia hết")',
                [(str(d * 4), False), (str(d * 2 + 1), True), ("0", True), (str(-d * 3), True)],
            )
        if tier_key == "dat chuan":
            mode = k % 3
            if mode == 0:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    "Nhập 3 số thực dương `a`, `b`, `c` trên 3 dòng. Kiểm tra xem chúng có lập thành 3 cạnh của một tam giác hợp lệ hay không (`a + b > c`, `a + c > b` và `b + c > a`).\n"
                    "Đầu vào: 3 số thực dương trên 3 dòng.\nĐầu ra: `Hợp lệ` hoặc `Không hợp lệ`.",
                    "a = float(input())\nb = float(input())\nc = float(input())\n# Dùng if-else và toán tử and",
                    'a = float(input())\nb = float(input())\nc = float(input())\nif a + b > c and a + c > b and b + c > a:\n    print("Hợp lệ")\nelse:\n    print("Không hợp lệ")',
                    [("3\n4\n5", False), ("1\n2\n3", True), ("5\n5\n9.9", True), ("2\n10\n3", True)],
                )
            if mode == 1:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    "Nhập 3 số nguyên `a`, `b`, `c` trên 3 dòng. Tìm và in ra giá trị lớn nhất trong 3 số bằng câu lệnh `if` (không dùng hàm `max`).\n"
                    "Đầu vào: 3 số nguyên trên 3 dòng.\nĐầu ra: giá trị lớn nhất.",
                    "a = int(input())\nb = int(input())\nc = int(input())\n# Tìm giá trị lớn nhất bằng lệnh if",
                    "a = int(input())\nb = int(input())\nc = int(input())\nm = a\nif b > m:\n    m = b\nif c > m:\n    m = c\nprint(m)",
                    [("4\n9\n2", False), ("-5\n-2\n-9", True), ("7\n7\n7", True), ("10\n3\n10", True)],
                )
            return _make_ws_from_sol(
                tier_label, bloom,
                "Tính tiền điện sinh hoạt cho `kwh` (số nguyên không âm) theo 2 mức: 50 kWh đầu giá 1800 đ/kWh; phần vượt trên 50 kWh giá 2500 đ/kWh (chỉ dùng `if-else`).\n"
                "Đầu vào: số nguyên `kwh`.\nĐầu ra: tổng số tiền phải trả.",
                "kwh = int(input())\n# Viết câu lệnh if-else tính tiền điện",
                "kwh = int(input())\nif kwh <= 50:\n    tien = kwh * 1800\nelse:\n    tien = 50 * 1800 + (kwh - 50) * 2500\nprint(tien)",
                [("60", False), ("50", True), ("0", True), ("120", True)],
            )
        # Nâng cao Bài 19
        return _make_ws_from_sol(
            tier_label, bloom,
            "Giải phương trình bậc nhất `a * x + b = 0` với `a`, `b` là hai số thực nhập trên 2 dòng (nếu có nghiệm duy nhất thì làm tròn 2 chữ số thập phân bằng `round(x, 2)`).\n"
            "Chương trình mẫu bị lỗi chia cho 0 khi `a == 0`. Hãy sửa lại bằng `if-else` lồng nhau (không dùng `elif`): nếu `a == 0` và `b == 0` in `Vô số nghiệm`, nếu `a == 0` và `b != 0` in `Vô nghiệm`, ngược lại in nghiệm `round(-b / a, 2)`.\n"
            "Đầu vào: dòng 1 là `a`, dòng 2 là `b`.\nĐầu ra: kết quả nghiệm.",
            "a = float(input())\nb = float(input())\nprint(round(-b / a, 2))",
            'a = float(input())\nb = float(input())\nif a == 0:\n    if b == 0:\n        print("Vô số nghiệm")\n    else:\n        print("Vô nghiệm")\nelse:\n    x = -b / a\n    if x == 0:\n        x = 0.0\n    print(round(x, 2))',
            [("2\n-5", False), ("0\n0", True), ("0\n4", True), ("3\n0", True)],
        )

    # ---------------- BÀI 20: Câu lệnh lặp for ----------------
    if target_bai == 20:
        if tier_key == "co ban":
            steps = [2, 3, 4, 5]
            st = steps[k % len(steps)]
            return _make_ws_from_sol(
                tier_label, bloom,
                f"Điền bước nhảy vào chỗ trống `___` trong `range()` để chương trình in các bội dương của {st} không vượt quá `n` (`{st}, {st*2}, ...`), mỗi số trên một dòng.\n"
                "Đầu vào: số nguyên `n` (`n >= 0`).\nĐầu ra: các số thoả mãn.",
                f"n = int(input())\nfor i in range({st}, n + 1, ___):\n    print(i)",
                f"n = int(input())\nfor i in range({st}, n + 1, {st}):\n    print(i)",
                [(str(st * 3 + 1), False), (str(st), True), ("0", True), (str(st - 1), True)],
            )
        if tier_key == "dat chuan":
            mode = k % 3
            if mode == 0:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    "Viết chương trình nhập số nguyên không âm `n` và tính tổng bình phương `S = 1*1 + 2*2 + ... + n*n` (với `n = 0` thì `S = 0`).\n"
                    "Đầu vào: số nguyên `n`.\nĐầu ra: giá trị `S`.",
                    "n = int(input())\n# Dùng vòng lặp for để cộng dồn i * i",
                    "n = int(input())\nS = 0\nfor i in range(1, n + 1):\n    S = S + i * i\nprint(S)",
                    [("4", False), ("0", True), ("1", True), ("10", True)],
                )
            if mode == 1:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    "Nhập số nguyên dương `n`. Hãy đếm số lượng ước nguyên dương của `n` bằng vòng lặp `for`.\n"
                    "Đầu vào: số nguyên dương `n`.\nĐầu ra: số ước dương của `n`.",
                    "n = int(input())\n# Đếm các số i từ 1 đến n mà n chia hết cho i",
                    "n = int(input())\ndem = 0\nfor i in range(1, n + 1):\n    if n % i == 0:\n        dem = dem + 1\nprint(dem)",
                    [("12", False), ("1", True), ("17", True), ("36", True)],
                )
            return _make_ws_from_sol(
                tier_label, bloom,
                "Nhập hai số nguyên `a` và `b` (`a <= b`) trên 2 dòng. Tính tổng các số chẵn nằm trong đoạn `[a, b]`.\n"
                "Đầu vào: dòng 1 là `a`, dòng 2 là `b`.\nĐầu ra: tổng các số chẵn.",
                "a = int(input())\nb = int(input())\n# Duyệt i từ a đến b và cộng các số chẵn",
                "a = int(input())\nb = int(input())\ntong = 0\nfor i in range(a, b + 1):\n    if i % 2 == 0:\n        tong = tong + i\nprint(tong)",
                [("3\n8", False), ("5\n5", True), ("-4\n4", True), ("2\n2", True)],
            )
        # Nâng cao Bài 20
        return _make_ws_from_sol(
            tier_label, bloom,
            "Dãy Fibonacci định nghĩa bởi `F(1) = 1`, `F(2) = 1`, `F(k) = F(k-1) + F(k-2)` với `k >= 3`. Chương trình mẫu tìm `F(n)` bị sai số vòng lặp và sai khi `n = 1`.\n"
            "Hãy phân tích và sửa lại chương trình để in đúng `F(n)` với mọi `n >= 1`.\n"
            "Đầu vào: số nguyên dương `n`.\nĐầu ra: giá trị `F(n)`.",
            "n = int(input())\na = 1\nb = 1\nfor i in range(1, n):\n    c = a + b\n    a = b\n    b = c\nprint(b)",
            "n = int(input())\nif n <= 2:\n    print(1)\nelse:\n    a = 1\n    b = 1\n    for i in range(3, n + 1):\n        c = a + b\n        a = b\n        b = c\n    print(b)",
            [("6", False), ("1", True), ("2", True), ("10", True)],
        )

    # ---------------- BÀI 21: Câu lệnh lặp while ----------------
    if target_bai == 21:
        if tier_key == "co ban":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Điền giá trị thích hợp vào chỗ trống `___` để chương trình tìm luỹ thừa của 2 nhỏ nhất mà lớn hơn `n` (`n >= 1`).\n"
                "Đầu vào: số nguyên dương `n`.\nĐầu ra: luỹ thừa của 2 thoả mãn.",
                "n = int(input())\np = 1\nwhile p <= ___:\n    p = p * 2\nprint(p)",
                "n = int(input())\np = 1\nwhile p <= n:\n    p = p * 2\nprint(p)",
                [("10", False), ("1", True), ("8", True), ("63", True)],
            )
        if tier_key == "dat chuan":
            if k % 2 == 0:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    "Viết chương trình nhập một số nguyên không âm `n` và in ra số lượng chữ số của `n` (chú ý `n = 0` có 1 chữ số) bằng vòng lặp `while` (không chuyển sang xâu).\n"
                    "Đầu vào: số nguyên `n >= 0`.\nĐầu ra: số chữ số của `n`.",
                    "n = int(input())\n# Dùng vòng lặp while chia nguyên cho 10",
                    "n = int(input())\nif n == 0:\n    print(1)\nelse:\n    dem = 0\n    while n > 0:\n        dem = dem + 1\n        n = n // 10\n    print(dem)",
                    [("2026", False), ("0", True), ("7", True), ("100000", True)],
                )
            return _make_ws_from_sol(
                tier_label, bloom,
                "Nhập một số nguyên không âm `n`. Dùng vòng lặp `while` để tạo và in ra số nguyên đảo ngược các chữ số của `n` (ví dụ `120` đảo thành `21`, `0` đảo thành `0`).\n"
                "Đầu vào: số nguyên `n >= 0`.\nĐầu ra: số đảo ngược.",
                "n = int(input())\n# Tách từng chữ số cuối bằng n % 10 và ghép vào kết quả",
                "n = int(input())\ndao = 0\nwhile n > 0:\n    dao = dao * 10 + n % 10\n    n = n // 10\nprint(dao)",
                [("1234", False), ("120", True), ("0", True), ("9", True)],
            )
        return _make_ws_from_sol(
            tier_label, bloom,
            "Tìm chữ số lớn nhất của số nguyên không âm `n`. Chương trình mẫu chạy đúng với hầu hết số dương nhưng trả kết quả sai hoặc bỏ sót khi `n = 0`. Hãy kiểm tra và sửa lại.\n"
            "Đầu vào: số nguyên `n >= 0`.\nĐầu ra: chữ số lớn nhất.",
            "n = int(input())\nln = -1\nwhile n > 0:\n    cs = n % 10\n    if cs > ln:\n        ln = cs\n    n = n // 10\nprint(ln)",
            "n = int(input())\nln = n % 10\nwhile n > 0:\n    cs = n % 10\n    if cs > ln:\n        ln = cs\n    n = n // 10\nprint(ln)",
            [("4927", False), ("0", True), ("100", True), ("8", True)],
        )

    # ---------------- BÀI 22: Kiểu dữ liệu danh sách ----------------
    if target_bai == 22:
        if tier_key == "co ban":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Điền vào hai chỗ trống `___` để nhập danh sách `A` gồm `n` số nguyên và đếm số phần tử chẵn trong `A`.\n"
                "Đầu vào: dòng 1 là `n` (`n >= 0`), `n` dòng tiếp theo là các số nguyên.\nĐầu ra: số lượng phần tử chẵn.",
                "n = int(input())\nA = []\nfor i in range(n):\n    A.___(int(input()))\ndem = 0\nfor i in range(___):\n    if A[i] % 2 == 0:\n        dem = dem + 1\nprint(dem)",
                "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\ndem = 0\nfor i in range(len(A)):\n    if A[i] % 2 == 0:\n        dem = dem + 1\nprint(dem)",
                [("4\n2\n5\n8\n3", False), ("0", True), ("3\n1\n3\n5", True), ("2\n0\n-4", True)],
            )
        if tier_key == "dat chuan":
            if k % 2 == 0:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    "Nhập danh sách `A` gồm `n` số nguyên (`n >= 0`). Hãy tạo danh sách `B` chứa các phần tử của `A` theo thứ tự đảo ngược (không dùng phép cắt danh sách) rồi in `print(B)`.\n"
                    "Đầu vào: dòng 1 là `n`, `n` dòng tiếp theo là các phần tử.\nĐầu ra: danh sách đảo ngược.",
                    "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\n# Duyệt ngược chỉ số để thêm vào B",
                    "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nB = []\nfor i in range(len(A) - 1, -1, -1):\n    B.append(A[i])\nprint(B)",
                    [("4\n1\n2\n3\n4", False), ("0", True), ("1\n9", True), ("3\n-1\n0\n5", True)],
                )
            return _make_ws_from_sol(
                tier_label, bloom,
                "Nhập danh sách `A` gồm `n` số nguyên (`n >= 1`). Tạo danh sách tổng tích luỹ `B` sao cho `B[i] = A[0] + A[1] + ... + A[i]`, rồi in `print(B)`.\n"
                "Đầu vào: dòng 1 là `n`, `n` dòng tiếp theo là các số nguyên.\nĐầu ra: danh sách `B`.",
                "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\n# Tạo danh sách tổng tích luỹ B",
                "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nB = []\ntong = 0\nfor i in range(len(A)):\n    tong = tong + A[i]\n    B.append(tong)\nprint(B)",
                [("4\n2\n5\n-1\n4", False), ("1\n7", True), ("3\n0\n0\n0", True)],
            )
        return _make_ws_from_sol(
            tier_label, bloom,
            "Kiểm tra danh sách `A` gồm `n` số nguyên (`n >= 0`) có tăng dần nghiêm ngặt (`A[0] < A[1] < ...`) hay không (quy ước danh sách có 0 hoặc 1 phần tử là `Tăng dần`).\n"
            "Chương trình mẫu bị lỗi `IndexError` tại phần tử cuối. Hãy sửa lại chỉ số vòng lặp cho đúng.\n"
            "Đầu vào: dòng 1 là `n`, `n` dòng tiếp theo là các số nguyên.\nĐầu ra: `Tăng dần` hoặc `Không tăng dần`.",
            'n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nok = True\nfor i in range(len(A)):\n    if A[i] >= A[i + 1]:\n        ok = False\nif ok:\n    print("Tăng dần")\nelse:\n    print("Không tăng dần")',
            'n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nok = True\nfor i in range(len(A) - 1):\n    if A[i] >= A[i + 1]:\n        ok = False\nif ok:\n    print("Tăng dần")\nelse:\n    print("Không tăng dần")',
            [("4\n1\n3\n5\n9", False), ("3\n2\n2\n5", True), ("0", True), ("1\n10", True)],
        )

    # ---------------- BÀI 23: Một số lệnh làm việc với danh sách ----------------
    if target_bai == 23:
        if tier_key == "co ban":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Điền phương thức thích hợp vào chỗ trống `___` để chèn số nguyên `x` vào vị trí đầu tiên (chỉ số 0) của danh sách `A`.\n"
                "Đầu vào: dòng 1 là `n`, `n` dòng tiếp theo là danh sách `A`, dòng cuối là `x`.\nĐầu ra: danh sách `A` sau khi chèn.",
                "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nx = int(input())\nA.___(0, x)\nprint(A)",
                "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nx = int(input())\nA.insert(0, x)\nprint(A)",
                [("3\n2\n4\n6\n9", False), ("0\n5", True), ("1\n-1\n0", True)],
            )
        if tier_key == "dat chuan":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Nhập danh sách `A` gồm `n` số nguyên và một giá trị `x`. Hãy xoá TẤT CẢ các lần xuất hiện của `x` trong `A` bằng toán tử `in` và phương thức `remove()`, rồi in `print(A)`.\n"
                "Đầu vào: dòng 1 là `n`, `n` dòng tiếp theo là các phần tử của `A`, dòng cuối là `x`.\nĐầu ra: danh sách `A` sau khi xoá hết `x`.",
                "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nx = int(input())\n# Lặp chừng nào x còn trong A thì xoá x",
                "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nx = int(input())\nwhile x in A:\n    A.remove(x)\nprint(A)",
                [("5\n3\n1\n3\n3\n2\n3", False), ("3\n4\n4\n4\n4", True), ("2\n1\n2\n9", True), ("0\n1", True)],
            )
        return _make_ws_from_sol(
            tier_label, bloom,
            "Nhập hai danh sách số nguyên `A` (gồm `n` phần tử) và `B` (gồm `m` phần tử). Hãy tạo danh sách `C` chứa các phần tử chung xuất hiện ở cả `A` và `B` (mỗi giá trị chỉ lấy 1 lần theo thứ tự xuất hiện trong `A`, dùng `in` và `not in`).\n"
            "Chương trình mẫu chưa loại trừ phần tử trùng lặp trong `C`. Hãy sửa lại.\n"
            "Đầu vào: `n`, `n` phần tử của `A`, `m`, `m` phần tử của `B`.\nĐầu ra: `print(C)`.",
            "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nm = int(input())\nB = []\nfor i in range(m):\n    B.append(int(input()))\nC = []\nfor x in A:\n    if x in B:\n        C.append(x)\nprint(C)",
            "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nm = int(input())\nB = []\nfor i in range(m):\n    B.append(int(input()))\nC = []\nfor x in A:\n    if x in B and x not in C:\n        C.append(x)\nprint(C)",
            [("4\n1\n2\n2\n3\n3\n2\n3\n4", False), ("2\n1\n2\n2\n3\n4", True), ("0\n2\n1\n2", True)],
        )

    # ---------------- BÀI 24: Xâu kí tự ----------------
    if target_bai == 24:
        if tier_key == "co ban":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Điền toán tử kiểm tra xâu con vào chỗ trống `___` để đếm xem trong xâu `s` có bao nhiêu kí tự chữ số (`0` đến `9`).\n"
                "Đầu vào: một xâu `s`.\nĐầu ra: số lượng kí tự chữ số.",
                's = input()\ndem = 0\nfor c in s:\n    if c ___ "0123456789":\n        dem = dem + 1\nprint(dem)',
                's = input()\ndem = 0\nfor c in s:\n    if c in "0123456789":\n        dem = dem + 1\nprint(dem)',
                [("Lop 10A1 nam 2026", False), ("Python", True), ("007", True)],
            )
        if tier_key == "dat chuan":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Viết chương trình nhập xâu `s`, tạo và in ra xâu mới sau khi đã loại bỏ toàn bộ kí tự chữ số (`0`–`9`) khỏi `s`.\n"
                "Đầu vào: một xâu `s`.\nĐầu ra: xâu đã bỏ hết chữ số.",
                "s = input()\nkq = \"\"\n# Duyệt từng kí tự c trong s",
                's = input()\nkq = ""\nfor c in s:\n    if c not in "0123456789":\n        kq = kq + c\nprint(kq)',
                [("Tin10_KNTT2026", False), ("12345", True), ("Python", True)],
            )
        return _make_ws_from_sol(
            tier_label, bloom,
            "Nén xâu kí tự liên tiếp giống nhau (RLE): ví dụ `aaabbc` nén thành `a3b2c1`. Chương trình mẫu quên ghi nhóm kí tự cuối cùng vào kết quả và lỗi khi xâu rỗng. Hãy sửa lại cho đúng.\n"
            "Đầu vào: một xâu `s`.\nĐầu ra: xâu đã nén.",
            's = input()\nkq = ""\ndem = 1\nfor i in range(1, len(s)):\n    if s[i] == s[i - 1]:\n        dem = dem + 1\n    else:\n        kq = kq + s[i - 1] + str(dem)\n        dem = 1\nprint(kq)',
            's = input()\nif len(s) == 0:\n    print("")\nelse:\n    kq = ""\n    dem = 1\n    for i in range(1, len(s)):\n        if s[i] == s[i - 1]:\n            dem = dem + 1\n        else:\n            kq = kq + s[i - 1] + str(dem)\n            dem = 1\n    kq = kq + s[len(s) - 1] + str(dem)\n    print(kq)',
            [("aaabbc", False), ("a", True), ("abcd", True), ("zzzz", True)],
        )

    # ---------------- BÀI 25: Một số lệnh làm việc với xâu kí tự ----------------
    if target_bai == 25:
        if tier_key == "co ban":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Điền phương thức nối xâu vào chỗ trống `___` để chuẩn hoá các từ trong câu `s` thành dạng nối bằng dấu gạch ngang `-` (ví dụ `Tin hoc 10` → `Tin-hoc-10`).\n"
                "Đầu vào: một câu `s`.\nĐầu ra: xâu nối bằng dấu `-`.",
                's = input()\nA = s.split()\nprint("-".___(A))',
                's = input()\nA = s.split()\nprint("-".join(A))',
                [("  Tin   hoc  10 ", False), ("Python", True), ("a b c d", True)],
            )
        if tier_key == "dat chuan":
            if k % 2 == 0:
                return _make_ws_from_sol(
                    tier_label, bloom,
                    "Nhập một câu `s` (có ít nhất 1 từ). Dùng `split()` để tìm và in ra từ DÀI NHẤT trong câu (nếu có nhiều từ dài bằng nhau, in từ xuất hiện đầu tiên).\n"
                    "Đầu vào: một dòng văn bản `s`.\nĐầu ra: từ dài nhất.",
                    "s = input()\nA = s.split()\n# Tìm từ có len() lớn nhất trong A",
                    "s = input()\nA = s.split()\ndai_nhat = A[0]\nfor tu in A:\n    if len(tu) > len(dai_nhat):\n        dai_nhat = tu\nprint(dai_nhat)",
                    [("Lap trinh Python rat thu vi", False), ("ab cd ef", True), ("TinHoc", True)],
                )
            return _make_ws_from_sol(
                tier_label, bloom,
                "Nhập một câu `s`. Dùng `split()` và `join()` để đảo ngược THỨ TỰ CÁC TỪ trong câu (bỏ các dấu cách thừa). Ví dụ `Tôi học Python` → `Python học Tôi`.\n"
                "Đầu vào: một dòng văn bản `s`.\nĐầu ra: câu có thứ tự từ đảo ngược.",
                "s = input()\nA = s.split()\n# Đảo thứ tự danh sách A rồi nối lại bằng \" \".join()",
                's = input()\nA = s.split()\nB = []\nfor i in range(len(A) - 1, -1, -1):\n    B.append(A[i])\nprint(" ".join(B))',
                [("  Tôi   học  Python ", False), ("XinChao", True), ("mot hai ba", True)],
            )
        return _make_ws_from_sol(
            tier_label, bloom,
            "Nhập một câu `s` và một từ khoá `kw`. Đếm xem có bao nhiêu từ trong `s` có chứa xâu con `kw` (dùng `split()` và `find()`).\n"
            "Chương trình mẫu kiểm tra sai giá trị trả về của `find()` (trong Python, `find()` trả về `0` khi khớp ngay đầu từ, và `-1` khi không tìm thấy!). Hãy sửa lại.\n"
            "Đầu vào: dòng 1 là câu `s`, dòng 2 là `kw`.\nĐầu ra: số từ chứa `kw`.",
            "s = input()\nkw = input()\ndem = 0\nfor tu in s.split():\n    if tu.find(kw) > 0:\n        dem = dem + 1\nprint(dem)",
            "s = input()\nkw = input()\ndem = 0\nfor tu in s.split():\n    if tu.find(kw) != -1:\n        dem = dem + 1\nprint(dem)",
            [("tin hoc thong tin\ntin", False), ("python pycharm numpy\npy", True), ("abc def\nxy", True)],
        )

    # ---------------- BÀI 26: Hàm trong Python ----------------
    if target_bai == 26:
        if tier_key == "co ban":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Điền hàm dựng sẵn tính giá trị tuyệt đối vào chỗ trống `___` để hàm `khoang_cach(a, b)` trả về `|a - b|`.\n"
                "Đầu vào: 2 dòng là hai số nguyên `a`, `b`.\nĐầu ra: khoảng cách `|a - b|`.",
                "def khoang_cach(a, b):\n    return ___(a - b)\n\nx = int(input())\ny = int(input())\nprint(khoang_cach(x, y))",
                "def khoang_cach(a, b):\n    return abs(a - b)\n\nx = int(input())\ny = int(input())\nprint(khoang_cach(x, y))",
                [("3\n10", False), ("10\n3", True), ("-5\n-5", True)],
            )
        if tier_key == "dat chuan":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Viết hàm `tong_chu_so(n)` trả về tổng các chữ số của số nguyên không âm `n`. Nhập danh sách gồm `k` số nguyên không âm (`k >= 1`), dùng hàm trên để tìm số có tổng chữ số lớn nhất (nếu bằng nhau lấy số xuất hiện trước).\n"
                "Đầu vào: dòng 1 là `k`, `k` dòng tiếp theo là các số nguyên không âm.\nĐầu ra: số có tổng chữ số lớn nhất.",
                "def tong_chu_so(n):\n    # Viết thân hàm tính tổng chữ số\n    return 0\n\nk = int(input())\n# Nhập k số và tìm số có tong_chu_so lớn nhất",
                "def tong_chu_so(n):\n    s = 0\n    while n > 0:\n        s = s + n % 10\n        n = n // 10\n    return s\n\nk = int(input())\nbest = int(input())\nfor i in range(k - 1):\n    x = int(input())\n    if tong_chu_so(x) > tong_chu_so(best):\n        best = x\nprint(best)",
                [("3\n100\n49\n85", False), ("2\n18\n27", True), ("1\n0", True)],
            )
        return _make_ws_from_sol(
            tier_label, bloom,
            "Viết hàm `la_doi_xung(n)` kiểm tra số nguyên không âm `n` có đọc xuôi như đọc ngược hay không, rồi in các số đối xứng trong đoạn `[a, b]` trên một dòng (cách nhau dấu cách, nếu không có in `Không có`).\n"
            "Chương trình mẫu làm thay đổi trực tiếp biến `n` trong lúc tách chữ số nên cuối hàm so sánh `dao == n` luôn sai với `n > 0`! Hãy sửa lỗi này.\n"
            "Đầu vào: dòng 1 là `a`, dòng 2 là `b` (`0 <= a <= b`).\nĐầu ra: các số đối xứng.",
            'def la_doi_xung(n):\n    dao = 0\n    while n > 0:\n        dao = dao * 10 + n % 10\n        n = n // 10\n    return dao == n\n\na = int(input())\nb = int(input())\nkq = []\nfor x in range(a, b + 1):\n    if la_doi_xung(x):\n        kq.append(str(x))\nif len(kq) == 0:\n    print("Không có")\nelse:\n    print(" ".join(kq))',
            'def la_doi_xung(n):\n    goc = n\n    dao = 0\n    while n > 0:\n        dao = dao * 10 + n % 10\n        n = n // 10\n    return dao == goc\n\na = int(input())\nb = int(input())\nkq = []\nfor x in range(a, b + 1):\n    if la_doi_xung(x):\n        kq.append(str(x))\nif len(kq) == 0:\n    print("Không có")\nelse:\n    print(" ".join(kq))',
            [("10\n35", False), ("0\n3", True), ("12\n19", True)],
        )

    # ---------------- BÀI 27: Tham số của hàm ----------------
    if target_bai == 27:
        if tier_key == "co ban":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Điền hàm dựng sẵn và phương thức xâu vào hai chỗ trống `___` để hàm `chuan_ma(s)` đổi xâu sang chữ in hoa và chương trình in giá trị nhỏ nhất của 3 số cùng mã in hoa.\n"
                "Đầu vào: dòng 1 là mã `s`, 3 dòng tiếp là 3 số nguyên.\nĐầu ra: dòng 1 là mã in hoa, dòng 2 là số nhỏ nhất.",
                "def chuan_ma(s):\n    return s.___()\n\ns = input()\na = int(input())\nb = int(input())\nc = int(input())\nprint(chuan_ma(s))\nprint(___(a, b, c))",
                "def chuan_ma(s):\n    return s.upper()\n\ns = input()\na = int(input())\nb = int(input())\nc = int(input())\nprint(chuan_ma(s))\nprint(min(a, b, c))",
                [("sv01\n7\n3\n9", False), ("AbC\n-2\n-5\n0", True), ("tin10\n4\n4\n4", True)],
            )
        if tier_key == "dat chuan":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Viết hàm `dem_nguyen_am(s)` nhận tham số xâu `s`, chuyển về chữ thường bằng `.lower()` rồi đếm số nguyên âm tiếng Anh (`u, e, o, a, i`) trong `s`.\n"
                "Đầu vào: một xâu `s`.\nĐầu ra: số nguyên âm đếm được.",
                "def dem_nguyen_am(s):\n    # Đổi sang chữ thường và đếm kí tự thuộc \"ueoai\"\n    return 0\n\ntext = input()\nprint(dem_nguyen_am(text))",
                'def dem_nguyen_am(s):\n    t = s.lower()\n    dem = 0\n    for c in t:\n        if c in "ueoai":\n            dem = dem + 1\n    return dem\n\ntext = input()\nprint(dem_nguyen_am(text))',
                [("Hello Python", False), ("AEIOU", True), ("xyz 123", True)],
            )
        return _make_ws_from_sol(
            tier_label, bloom,
            "Hàm `kiem_tra_email(ten, mien)` ghép địa chỉ email chuẩn chữ thường `<ten>@<mien>` sau khi xoá dấu cách thừa trong `ten` (nối các từ của `ten` bằng dấu chấm `.`). Chương trình mẫu truyền sai thứ tự đối số và quên `.lower()`. Hãy sửa lại.\n"
            "Đầu vào: dòng 1 là họ tên không dấu, dòng 2 là tên miền.\nĐầu ra: địa chỉ email chuẩn.",
            'def tao_email(ten, mien):\n    tu = ten.split()\n    return ".".join(tu) + "@" + mien\n\nho_ten = input()\ndomain = input()\nprint(tao_email(domain, ho_ten))',
            'def tao_email(ten, mien):\n    tu = ten.lower().split()\n    return ".".join(tu) + "@" + mien.lower()\n\nho_ten = input()\ndomain = input()\nprint(tao_email(ho_ten, domain))',
            [("Nguyen Van An\nUET.EDU.VN", False), ("  Tran   Ha \nvnu.edu.vn", True), ("Admin\nSchool.org", True)],
        )

    # ---------------- BÀI 28: Phạm vi của biến ----------------
    if target_bai == 28:
        if tier_key == "co ban":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Điền từ khoá và phương thức vào hai chỗ trống `___` để hàm `ghi_danh(ten)` tăng biến toàn cục `si_so` thêm 1 và trả về họ tên đã viết hoa chữ cái đầu mỗi từ (`.title()`).\n"
                "Đầu vào: một dòng họ tên.\nĐầu ra: dòng 1 là tên chuẩn hoá, dòng 2 là `si_so`.",
                "si_so = 0\n\ndef ghi_danh(ten):\n    ___ si_so\n    si_so = si_so + 1\n    return \" \".join(ten.split()).___()\n\ns = input()\nprint(ghi_danh(s))\nprint(si_so)",
                'si_so = 0\n\ndef ghi_danh(ten):\n    global si_so\n    si_so = si_so + 1\n    return " ".join(ten.split()).title()\n\ns = input()\nprint(ghi_danh(s))\nprint(si_so)',
                [("  nguyen   minh  an ", False), ("TRAN THU HA", True)],
            )
        if tier_key == "dat chuan":
            return _make_ws_from_sol(
                tier_label, bloom,
                "Quản lý phòng máy với 2 biến toàn cục `dang_ngoi = 0` và `tong_luot = 0`. Viết hàm `vao(k)` (tăng cả `dang_ngoi` và `tong_luot` thêm `k`) và `ra(k)` (giảm `dang_ngoi` đi `k`, nếu `k > dang_ngoi` thì `dang_ngoi = 0`).\n"
                "Đầu vào: dòng 1 là `n`, `n` dòng tiếp theo dạng `V <k>` hoặc `R <k>`.\nĐầu ra: dòng 1: `Đang ngồi: <dang_ngoi>` ; dòng 2: `Tổng lượt vào: <tong_luot>`.",
                "dang_ngoi = 0\ntong_luot = 0\n\ndef vao(k):\n    global dang_ngoi, tong_luot\n    # Viết tiếp\n\ndef ra(k):\n    global dang_ngoi\n    # Viết tiếp",
                'dang_ngoi = 0\ntong_luot = 0\n\ndef vao(k):\n    global dang_ngoi, tong_luot\n    dang_ngoi = dang_ngoi + k\n    tong_luot = tong_luot + k\n\ndef ra(k):\n    global dang_ngoi\n    if k <= dang_ngoi:\n        dang_ngoi = dang_ngoi - k\n    else:\n        dang_ngoi = 0\n\nn = int(input())\nfor i in range(n):\n    p = input().split()\n    sl = int(p[1])\n    if p[0] == "V":\n        vao(sl)\n    else:\n        ra(sl)\nprint("Đang ngồi:", dang_ngoi)\nprint("Tổng lượt vào:", tong_luot)',
                [("3\nV 10\nR 4\nV 5", False), ("2\nV 3\nR 10", True), ("0", True)],
            )
        return _make_ws_from_sol(
            tier_label, bloom,
            "Theo dõi chuỗi câu trả lời đúng liên tiếp dài nhất (`ky_luc`) bằng hàm `ghi_nhan(ket_qua)` với `ket_qua` là `\"D\"` (đúng) hoặc `\"S\"` (sai). Chương trình mẫu thiếu khai báo `global` và quên cập nhật `ky_luc` ở ngay bước tăng `hien_tai`. Hãy sửa lại.\n"
            "Đầu vào: một dòng gồm các kí tự `D` / `S` cách nhau dấu cách.\nĐầu ra: chuỗi `D` liên tiếp dài nhất.",
            'hien_tai = 0\nky_luc = 0\n\ndef ghi_nhan(kq):\n    if kq == "D":\n        hien_tai = hien_tai + 1\n    else:\n        if hien_tai > ky_luc:\n            ky_luc = hien_tai\n        hien_tai = 0\n\nfor x in input().split():\n    ghi_nhan(x)\nprint(ky_luc)',
            'hien_tai = 0\nky_luc = 0\n\ndef ghi_nhan(kq):\n    global hien_tai, ky_luc\n    if kq == "D":\n        hien_tai = hien_tai + 1\n        if hien_tai > ky_luc:\n            ky_luc = hien_tai\n    else:\n        hien_tai = 0\n\nfor x in input().split():\n    ghi_nhan(x)\nprint(ky_luc)',
            [("D D S D D D", False), ("S S S", True), ("D D D D", True)],
        )

    # ---------------- BÀI 29: Nhận biết lỗi chương trình (+ sum) ----------------
    if tier_key == "co ban":
        return _make_ws_from_sol(
            tier_label, bloom,
            "Điền hàm tính tổng danh sách vào chỗ trống `___` để tính điểm trung bình của danh sách `A` (đã kiểm tra `len(A) > 0` để tránh `ZeroDivisionError`).\n"
            "Đầu vào: dòng 1 là `n` (`n >= 0`), `n` dòng tiếp theo là các số nguyên.\nĐầu ra: trung bình cộng `sum(A) / len(A)` hoặc `Danh sách rỗng`.",
            'n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nif len(A) > 0:\n    print(___(A) / len(A))\nelse:\n    print("Danh sách rỗng")',
            'n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nif len(A) > 0:\n    print(sum(A) / len(A))\nelse:\n    print("Danh sách rỗng")',
            [("3\n4\n6\n8", False), ("0", True), ("2\n-5\n5", True)],
        )
    if tier_key == "dat chuan":
        return _make_ws_from_sol(
            tier_label, bloom,
            "Nhập danh sách `A` gồm `n` số nguyên trên `n` dòng và số nguyên `k`. Hãy tính tổng `k` phần tử đầu tiên của `A` bằng `sum()`. Nếu `k < 0` hoặc `k > len(A)`, không được gây lỗi mà phải in `k không hợp lệ`.\n"
            "Đầu vào: dòng 1 là `n`, `n` dòng tiếp theo là `A`, dòng cuối là `k`.\nĐầu ra: tổng `k` phần tử đầu hoặc `k không hợp lệ`.",
            "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nk = int(input())\n# Kiểm tra điều kiện của k trước khi tính tổng",
            'n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\nk = int(input())\nif k < 0 or k > len(A):\n    print("k không hợp lệ")\nelse:\n    B = []\n    for i in range(k):\n        B.append(A[i])\n    print(sum(B))',
            [("4\n2\n5\n7\n1\n3", False), ("3\n1\n2\n3\n5", True), ("3\n1\n2\n3\n0", True), ("2\n4\n5\n-1", True)],
        )
    return _make_ws_from_sol(
        tier_label, bloom,
        "Chương trình tính tổng các chênh lệch dương giữa hai phần tử liền kề (`A[i] - A[i-1]` nếu `A[i] > A[i-1]`), nhưng có 2 lỗi: vòng lặp bắt đầu từ `i = 0` gây sai lôgic với `A[-1]`, và so sánh ngược dấu `<`. Hãy sửa cả 2 lỗi.\n"
        "Đầu vào: dòng 1 là `n` (`n >= 0`), `n` dòng tiếp theo là các số nguyên.\nĐầu ra: tổng mức tăng.",
        "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\ntang = []\nfor i in range(len(A)):\n    if A[i] < A[i - 1]:\n        tang.append(A[i] - A[i - 1])\nprint(sum(tang))",
        "n = int(input())\nA = []\nfor i in range(n):\n    A.append(int(input()))\ntang = []\nfor i in range(1, len(A)):\n    if A[i] > A[i - 1]:\n        tang.append(A[i] - A[i - 1])\nprint(sum(tang))",
        [("5\n3\n7\n4\n9\n9", False), ("3\n9\n5\n1", True), ("0", True), ("1\n5", True)],
    )


def _prompt_fingerprint(text: str) -> str:
    return " ".join(strip_accents(text or "").lower().split())[:180]


def _validate_candidate(ws: WorksheetItem, target_bai: int, guard: SyllabusGuard) -> Optional[WorksheetItem]:
    if not (ws.prompt_text or "").strip() or not (ws.solution_code or "").strip() or not ws.test_cases:
        return None
    g_res = guard.check_code(ws.solution_code, target_bai, worksheet_label(ws.tier))
    if not g_res.passed:
        return None
    sb_res = verify_worksheet(ws)
    if not sb_res.passed:
        return None
    return sanitize_worksheet_item(ws, run_sandbox_check=True)


def _generate_via_llm(
    *,
    llm,
    target_bai: int,
    lesson_title: str,
    deficits: Dict[str, int],
    custom_request: str,
    existing_prompts: Sequence[str],
    context_text: str,
    guard: SyllabusGuard,
) -> List[WorksheetItem]:
    req_parts = [f"{cnt} bài mức {TIER_META[k][0]} ({TIER_META[k][1]})" for k, cnt in deficits.items() if cnt > 0]
    if not req_parts:
        return []
    avoid_block = ""
    if existing_prompts:
        sample_existing = "\n".join(f"- {p.splitlines()[0][:120]}" for p in existing_prompts[:8])
        avoid_block = f"\nKHÔNG ĐƯỢC TRÙNG Ý TƯỞNG VỚI CÁC ĐỀ ĐÃ CÓ:\n{sample_existing}\n"

    extra_req = f"\nYêu cầu chủ đề bổ sung của giảng viên: {custom_request.strip()}" if custom_request.strip() else ""
    system_prompt = (
        "Bạn là chuyên gia biên soạn đề lập trình Python Tin học 10 (SGK Kết nối tri thức). "
        "Chỉ trả về đúng 1 JSON object hợp lệ, không giải thích ngoài JSON."
    )
    user_prompt = (
        f"Hãy biên soạn chính xác {', '.join(req_parts)} cho Bài {target_bai} – {lesson_title}.{extra_req}\n\n"
        "QUY TẮC BẮT BUỘC:\n"
        f"1. `solution_code` CHỈ dùng cú pháp đã học đến Bài {target_bai}; dùng `input()` rỗng KHÔNG có chuỗi nhắc.\n"
        "2. `starter_code` TUYỆT ĐỐI KHÔNG chứa lời giải chạy đúng: mức Cơ bản phải có chỗ khuyết `___`; "
        "mức Đạt chuẩn chỉ để dòng đọc input hoặc `# Viết chương trình...`; mức Nâng cao để đoạn code có lỗi lôgic/biên để học sinh sửa.\n"
        "3. `prompt_text` nêu rõ quy cách Đầu vào / Đầu ra nhưng KHÔNG tiết lộ sẵn đáp án số cuối cùng nếu bài không có `input()`.\n"
        "4. Mỗi bài có ít nhất 4 `test_cases`, trong đó chỉ 1 test mẫu đặt `is_edge_case: false` và tối thiểu 2–3 test chấm ẩn đặt `is_edge_case: true`.\n"
        f"{avoid_block}\n"
        f"{scope_summary(target_bai)}\n\n"
        f"TÀI LIỆU THAM KHẢO:\n{context_text or '(không có)'}\n\n"
        'Trả về JSON dạng: {"worksheets": [{"tier": "Cơ bản | Đạt chuẩn | Nâng cao", "bloom_level": "Nhớ/Hiểu | Vận dụng | Phân tích/Sáng tạo", '
        '"prompt_text": "...", "starter_code": "...", "solution_code": "...", '
        '"test_cases": [{"stdin_data": "...", "expected_stdout": "...", "is_edge_case": false}]}]}'
    )
    try:
        raw = llm.complete(system_prompt, user_prompt).text
        data = extract_json(raw) or {}
        out: List[WorksheetItem] = []
        for item in (data.get("worksheets") or [])[:25]:
            try:
                ws = WorksheetItem.model_validate(item)
            except Exception:
                continue
            valid = _validate_candidate(ws, target_bai, guard)
            if valid is not None:
                out.append(valid)
        return out
    except Exception:
        return []


BANK_PATH = ROOT / "src" / "prompts" / "worksheet_bank.json"


@lru_cache(maxsize=1)
def _raw_bank() -> Dict[str, Any]:
    if not BANK_PATH.exists():
        return {}
    return json.loads(BANK_PATH.read_text(encoding="utf-8")).get("lessons", {})


def load_bank_worksheets(bai: int) -> List[WorksheetItem]:
    return [WorksheetItem.model_validate(w) for w in (_raw_bank().get(str(bai), {}).get("worksheets") or [])]


def prepare_worksheets_by_counts(
    *,
    target_bai: int,
    basic_count: int = 1,
    standard_count: int = 1,
    advanced_count: int = 1,
    seed_worksheets: Optional[Sequence[Any]] = None,
    custom_request: str = "",
    llm=None,
    retriever_fn: Optional[Callable[[str, int], str]] = None,
    reuse_seeds: bool = True,
) -> Dict[str, Any]:
    """Tạo bộ phiếu bài tập theo đúng số lượng từng mức độ giảng viên chỉ định."""
    rules = SyllabusRules.load()
    bai = rules.clamp_bai(target_bai)
    lesson = rules.lesson(bai) or {}
    lesson_title = lesson.get("title", "")

    b_cnt = max(0, min(10, int(basic_count)))
    s_cnt = max(0, min(10, int(standard_count)))
    a_cnt = max(0, min(10, int(advanced_count)))
    if b_cnt + s_cnt + a_cnt == 0:
        raise ValueError("Tổng số lượng bài tập cần lớn hơn hoặc bằng 1.")

    wanted: Dict[str, int] = {"co ban": b_cnt, "dat chuan": s_cnt, "nang cao": a_cnt}
    buckets: Dict[str, List[WorksheetItem]] = {"co ban": [], "dat chuan": [], "nang cao": []}
    seen_fps: set[str] = set()
    guard = SyllabusGuard.from_file(strict=False)

    def _try_accept(ws_obj: Any, forced_tier_key: Optional[str] = None) -> bool:
        try:
            ws = ws_obj if isinstance(ws_obj, WorksheetItem) else WorksheetItem.model_validate(ws_obj)
        except Exception:
            return False
        tkey = forced_tier_key or canonical_tier(ws.tier)
        if tkey not in buckets or len(buckets[tkey]) >= wanted[tkey]:
            return False
        fp = _prompt_fingerprint(ws.prompt_text)
        if fp in seen_fps:
            return False
        valid = _validate_candidate(ws, bai, guard)
        if valid is None:
            return False
        seen_fps.add(fp)
        buckets[tkey].append(valid)
        return True

    # Bước 1: Giữ lại các bài sẵn có (từ giáo án hoặc bản nháp của GV) nếu đúng phạm vi bài học
    if reuse_seeds and seed_worksheets and not custom_request.strip():
        for raw_ws in seed_worksheets:
            _try_accept(raw_ws)

    # Bước 2: Nếu thiếu bài và có LLM trực tuyến -> sinh bổ sung theo yêu cầu
    used_llm = False
    deficits = {k: max(0, wanted[k] - len(buckets[k])) for k in wanted}
    if sum(deficits.values()) > 0 and llm is not None:
        ctx_text = ""
        if retriever_fn is not None:
            try:
                ctx_text = retriever_fn(f"bài tập lập trình Bài {bai} {lesson_title} {custom_request}", bai)
            except Exception:
                ctx_text = ""
        existing_prompts = [w.prompt_text for lst in buckets.values() for w in lst]
        llm_items = _generate_via_llm(
            llm=llm,
            target_bai=bai,
            lesson_title=lesson_title,
            deficits=deficits,
            custom_request=custom_request,
            existing_prompts=existing_prompts,
            context_text=ctx_text,
            guard=guard,
        )
        for item in llm_items:
            if _try_accept(item):
                used_llm = True

    # Bước 3: Bù từ ngân hàng chuẩn SGK `worksheet_bank.json`
    deficits = {k: max(0, wanted[k] - len(buckets[k])) for k in wanted}
    if sum(deficits.values()) > 0:
        for bw in load_bank_worksheets(bai):
            _try_accept(bw)

    # Bước 4: Bù chính xác đủ 100% số lượng từ kho bài tập tham số hoá đa biến thể
    for tkey in ("co ban", "dat chuan", "nang cao"):
        variant_idx = 0
        max_attempts = 30
        while len(buckets[tkey]) < wanted[tkey] and variant_idx < max_attempts:
            cand = _parameterized_pool(bai, tkey, variant_idx)
            variant_idx += 1
            fp = _prompt_fingerprint(cand.prompt_text)
            if fp in seen_fps:
                # Nếu trùng fingerprint khi số lượng rất lớn, gắn hậu tố biến thể rõ ràng
                cand = cand.model_copy(
                    update={"prompt_text": f"[Biến thể #{variant_idx}] " + cand.prompt_text}
                )
                fp = _prompt_fingerprint(cand.prompt_text)
            seen_fps.add(fp)
            buckets[tkey].append(cand)

    # Bước 5: Đánh số nhãn `tier` gọn gàng (VD: Cơ bản 1, Cơ bản 2, Đạt chuẩn 1...)
    final_list: List[WorksheetItem] = []
    for tkey in ("co ban", "dat chuan", "nang cao"):
        base_label, bloom_label = TIER_META[tkey]
        items = buckets[tkey][: wanted[tkey]]
        multi = len(items) > 1
        for idx, ws in enumerate(items, start=1):
            numbered_tier = f"{base_label} {idx}" if multi else base_label
            final_list.append(
                ws.model_copy(
                    update={
                        "tier": numbered_tier,
                        "bloom_level": ws.bloom_level or bloom_label,
                    }
                )
            )

    return {
        "target_bai": bai,
        "topic_name": lesson_title,
        "mode": "llm_hybrid" if used_llm else "verified_pool",
        "counts": {
            "basic": len(buckets["co ban"]),
            "standard": len(buckets["dat chuan"]),
            "advanced": len(buckets["nang cao"]),
            "total": len(final_list),
        },
        "worksheets": [w.model_dump() for w in final_list],
    }
