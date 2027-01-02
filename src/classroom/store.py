"""Tầng lưu trữ SQLite (WAL mode + In-Memory Cache) chịu tải ≥ 60 sinh viên đồng thời.

Thiết kế tối ưu đồng thời:
* `PRAGMA journal_mode=WAL` + `synchronous=NORMAL` + `busy_timeout=10000` cho phép nhiều luồng đọc
  song song mà không bị chặn bởi luồng ghi.
* Mọi thao tác ghi đi qua `_write_lock` ngắn hạn (< 1ms/giao dịch), triệt tiêu lỗi `database is locked`.
* Đề bài dành cho sinh viên (`get_public_assignment`) được cache trên RAM (tuyệt đối đã loại bỏ
  `solution_code`) → 60–200 sinh viên tải đề cùng lúc phản hồi tức thì mà không đụng đĩa.
"""

from __future__ import annotations

import csv
import io
import json
import os
import re
import secrets
import sqlite3
import string
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.classroom.auth import (
    SESSION_TTL_SECONDS,
    decrypt_initial_password,
    default_teacher_credentials,
    encrypt_initial_password,
    generate_session_token,
    generate_student_password,
    hash_password,
    verify_password,
)
from src.classroom.schemas import AssignmentSettings
from src.schemas import WorksheetItem
from src.tools.ast_guard import ROOT, SyllabusRules

DEFAULT_CLASSROOM_DB = ROOT / "data" / "classroom.sqlite"
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # bỏ I, O, 0, 1 tránh nhầm lẫn khi đọc trên bảng


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class GoogleEmailConflictError(ValueError):
    """Email Google trùng với một tài khoản giảng viên có sẵn nhưng chưa liên kết Google."""


class GoogleSignupNotAllowedError(ValueError):
    """Tài khoản Google chưa có trong hệ thống và chưa được phép tạo mới (thiếu/sai mã mời)."""


def _norm_student_code(code: str) -> str:
    return " ".join((code or "").strip().split()).upper()


class ClassroomStore:
    def __init__(self, db_path: Optional[Path | str] = None):
        env_path = os.environ.get("CLASSROOM_DB", "").strip()
        resolved = Path(db_path) if db_path else (Path(env_path) if env_path else DEFAULT_CLASSROOM_DB)
        self.db_path = resolved
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.RLock()
        self._public_cache: Dict[str, Dict[str, Any]] = {}
        self._raw_cache: Dict[str, Dict[str, Any]] = {}
        self._session_cache: Dict[str, Tuple[float, Dict[str, Any]]] = {}
        self._cache_lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=12.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA busy_timeout=10000;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        with self._write_lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS assignments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    class_name TEXT NOT NULL DEFAULT '',
                    target_bai INTEGER NOT NULL,
                    topic_name TEXT NOT NULL DEFAULT '',
                    teacher_note TEXT NOT NULL DEFAULT '',
                    source_thread_id TEXT,
                    worksheets_json TEXT NOT NULL,
                    settings_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open',
                    due_at TEXT,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_assignments_code ON assignments(code);
                CREATE INDEX IF NOT EXISTS idx_assignments_created ON assignments(created_at DESC);

                CREATE TABLE IF NOT EXISTS student_progress (
                    assignment_id INTEGER NOT NULL,
                    student_code_norm TEXT NOT NULL,
                    student_code TEXT NOT NULL,
                    student_name TEXT NOT NULL,
                    worksheet_index INTEGER NOT NULL,
                    run_count INTEGER NOT NULL DEFAULT 0,
                    submit_count INTEGER NOT NULL DEFAULT 0,
                    best_score REAL,
                    latest_score REAL,
                    last_code TEXT NOT NULL DEFAULT '',
                    last_active_at TEXT NOT NULL,
                    PRIMARY KEY (assignment_id, student_code_norm, worksheet_index),
                    FOREIGN KEY (assignment_id) REFERENCES assignments(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_progress_assignment ON student_progress(assignment_id);

                CREATE TABLE IF NOT EXISTS submissions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    assignment_id INTEGER NOT NULL,
                    student_code_norm TEXT NOT NULL,
                    student_code TEXT NOT NULL,
                    student_name TEXT NOT NULL,
                    worksheet_index INTEGER NOT NULL,
                    tier TEXT NOT NULL DEFAULT '',
                    code TEXT NOT NULL,
                    auto_score REAL NOT NULL,
                    passed_count INTEGER NOT NULL,
                    total_count INTEGER NOT NULL,
                    verdict TEXT NOT NULL,
                    ast_pass INTEGER NOT NULL,
                    ast_messages_json TEXT NOT NULL DEFAULT '[]',
                    ast_warnings_json TEXT NOT NULL DEFAULT '[]',
                    cases_json TEXT NOT NULL DEFAULT '[]',
                    duration_ms INTEGER NOT NULL DEFAULT 0,
                    run_count_at_submit INTEGER NOT NULL DEFAULT 0,
                    teacher_comment TEXT NOT NULL DEFAULT '',
                    teacher_score REAL,
                    reviewed_at TEXT,
                    submitted_at TEXT NOT NULL,
                    FOREIGN KEY (assignment_id) REFERENCES assignments(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_sub_assignment_time ON submissions(assignment_id, submitted_at DESC);
                CREATE INDEX IF NOT EXISTS idx_sub_student ON submissions(assignment_id, student_code_norm, worksheet_index);

                CREATE TABLE IF NOT EXISTS student_questions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    assignment_id INTEGER NOT NULL,
                    student_code_norm TEXT NOT NULL,
                    student_code TEXT NOT NULL,
                    student_name TEXT NOT NULL,
                    worksheet_index INTEGER NOT NULL DEFAULT 0,
                    tier TEXT NOT NULL DEFAULT '',
                    question_text TEXT NOT NULL,
                    code_snapshot TEXT NOT NULL DEFAULT '',
                    teacher_reply TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'open',
                    created_at TEXT NOT NULL,
                    replied_at TEXT,
                    FOREIGN KEY (assignment_id) REFERENCES assignments(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_q_assignment ON student_questions(assignment_id, status, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_q_student ON student_questions(assignment_id, student_code_norm);

                CREATE TABLE IF NOT EXISTS chat_threads (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    target_bai INTEGER NOT NULL DEFAULT 20,
                    scope_all INTEGER NOT NULL DEFAULT 0,
                    lesson_thread_id TEXT,
                    assignment_id INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_chat_threads_updated ON chat_threads(updated_at DESC);

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    thread_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    intent TEXT NOT NULL DEFAULT 'qa',
                    payload_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (thread_id) REFERENCES chat_threads(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_chat_messages_thread ON chat_messages(thread_id, id ASC);

                CREATE TABLE IF NOT EXISTS teachers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username_norm TEXT NOT NULL UNIQUE,
                    username TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS classes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    teacher_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    academic_year TEXT NOT NULL DEFAULT '',
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    UNIQUE(teacher_id, name),
                    FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_classes_teacher ON classes(teacher_id);

                CREATE TABLE IF NOT EXISTS students (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    class_id INTEGER NOT NULL,
                    teacher_id INTEGER NOT NULL,
                    student_code_norm TEXT NOT NULL UNIQUE,
                    student_code TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    must_change_password INTEGER NOT NULL DEFAULT 1,
                    initial_password TEXT NOT NULL DEFAULT '',
                    is_active INTEGER NOT NULL DEFAULT 1,
                    last_login_at TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE,
                    FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_students_class ON students(class_id);
                CREATE INDEX IF NOT EXISTS idx_students_teacher ON students(teacher_id);

                CREATE TABLE IF NOT EXISTS class_enrollments (
                    student_id INTEGER NOT NULL,
                    class_id INTEGER NOT NULL,
                    enrolled_at TEXT NOT NULL,
                    PRIMARY KEY (student_id, class_id),
                    FOREIGN KEY (student_id) REFERENCES students(id) ON DELETE CASCADE,
                    FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_enrollments_class ON class_enrollments(class_id);

                CREATE TABLE IF NOT EXISTS auth_sessions (
                    token TEXT PRIMARY KEY,
                    role TEXT NOT NULL,
                    user_id INTEGER NOT NULL,
                    expires_at REAL NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_sessions_user ON auth_sessions(role, user_id);

                CREATE TABLE IF NOT EXISTS teacher_lessons (
                    thread_id TEXT PRIMARY KEY,
                    teacher_id INTEGER NOT NULL,
                    target_bai INTEGER NOT NULL,
                    topic_name TEXT NOT NULL DEFAULT '',
                    scope_mode TEXT NOT NULL DEFAULT '45m_theory',
                    target_minutes INTEGER NOT NULL DEFAULT 45,
                    request_json TEXT NOT NULL,
                    plan_json TEXT NOT NULL,
                    critic_json TEXT NOT NULL DEFAULT '{}',
                    verification_json TEXT NOT NULL DEFAULT '[]',
                    iterations INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_tlessons_teacher ON teacher_lessons(teacher_id, updated_at DESC);

                CREATE TABLE IF NOT EXISTS teacher_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    teacher_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    event_date TEXT NOT NULL,
                    start_time TEXT NOT NULL DEFAULT '',
                    end_time TEXT NOT NULL DEFAULT '',
                    event_type TEXT NOT NULL DEFAULT 'teaching',
                    class_id INTEGER,
                    class_name TEXT NOT NULL DEFAULT '',
                    target_bai INTEGER,
                    location TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    is_highlighted INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (teacher_id) REFERENCES teachers(id) ON DELETE CASCADE,
                    FOREIGN KEY (class_id) REFERENCES classes(id) ON DELETE SET NULL
                );
                CREATE INDEX IF NOT EXISTS idx_tevents_teacher_date ON teacher_events(teacher_id, event_date ASC, start_time ASC);

                CREATE TABLE IF NOT EXISTS class_profiles (
                    id TEXT PRIMARY KEY,
                    owner_teacher_id INTEGER,
                    name TEXT NOT NULL,
                    grade TEXT NOT NULL DEFAULT '10',
                    basic_ratio REAL NOT NULL DEFAULT 0.30,
                    standard_ratio REAL NOT NULL DEFAULT 0.50,
                    advanced_ratio REAL NOT NULL DEFAULT 0.20,
                    lab_constraints TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    is_default INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_cprofiles_teacher ON class_profiles(owner_teacher_id, is_default DESC, name ASC);
                """
            )
            # Nâng cấp nhẹ các bảng có sẵn (nếu DB được tạo từ phiên bản trước)
            for table, col_def in (
                ("assignments", "owner_teacher_id INTEGER"),
                ("assignments", "class_id INTEGER"),
                ("chat_threads", "owner_teacher_id INTEGER"),
                ("chat_threads", "material_ids_json TEXT NOT NULL DEFAULT '[]'"),
                ("chat_threads", "source_mode TEXT NOT NULL DEFAULT 'hybrid'"),
                ("teachers", "email TEXT NOT NULL DEFAULT ''"),
                ("teachers", "email_norm TEXT NOT NULL DEFAULT ''"),
                ("teachers", "phone TEXT NOT NULL DEFAULT ''"),
                ("teachers", "phone_norm TEXT NOT NULL DEFAULT ''"),
                ("teachers", "department TEXT NOT NULL DEFAULT ''"),
                ("teachers", "organization TEXT NOT NULL DEFAULT ''"),
                ("teachers", "google_sub TEXT NOT NULL DEFAULT ''"),
                ("teachers", "avatar_url TEXT NOT NULL DEFAULT ''"),
                ("teachers", "updated_at TEXT NOT NULL DEFAULT ''"),
                ("students", "initial_password TEXT NOT NULL DEFAULT ''"),
                ("students", "is_active INTEGER NOT NULL DEFAULT 1"),
                ("students", "last_login_at TEXT NOT NULL DEFAULT ''"),
                ("classes", "force_pwd_change INTEGER NOT NULL DEFAULT 0"),
                ("classes", "single_session INTEGER NOT NULL DEFAULT 0"),
                ("submissions", "student_id INTEGER"),
                ("student_progress", "student_id INTEGER"),
                ("student_questions", "student_id INTEGER"),
            ):
                cols = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}
                col_name = col_def.split()[0]
                if col_name not in cols:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_def}")

            # Đồng bộ bảng ghi danh nhiều lớp cho mọi sinh viên đã tồn tại từ phiên bản trước
            conn.execute(
                """
                INSERT OR IGNORE INTO class_enrollments (student_id, class_id, enrolled_at)
                SELECT id, class_id, created_at FROM students
                """
            )
            # Tự động mã hoá mọi `initial_password` plaintext còn sót trong SQLite cũ
            plain_rows = conn.execute(
                "SELECT id, initial_password FROM students WHERE initial_password != '' AND initial_password NOT LIKE 'enc:v1:%'"
            ).fetchall()
            for pr in plain_rows:
                conn.execute(
                    "UPDATE students SET initial_password = ? WHERE id = ?",
                    (encrypt_initial_password(pr["initial_password"]), int(pr["id"])),
                )
            # Gắn `student_id` cho các bản ghi lịch sử cũ nếu chưa có
            conn.execute(
                """
                UPDATE submissions
                SET student_id = (SELECT s.id FROM students s WHERE s.student_code_norm = submissions.student_code_norm)
                WHERE student_id IS NULL
                """
            )
            conn.execute(
                """
                UPDATE student_progress
                SET student_id = (SELECT s.id FROM students s WHERE s.student_code_norm = student_progress.student_code_norm)
                WHERE student_id IS NULL
                """
            )
            conn.execute(
                """
                UPDATE student_questions
                SET student_id = (SELECT s.id FROM students s WHERE s.student_code_norm = student_questions.student_code_norm)
                WHERE student_id IS NULL
                """
            )

            # Tự khởi tạo tài khoản Giảng viên mặc định nếu chưa có tài khoản nào
            t_count = conn.execute("SELECT COUNT(*) AS c FROM teachers").fetchone()["c"]
            if int(t_count) == 0:
                u, p, fn = default_teacher_credentials()
                now = _utc_iso()
                cur = conn.execute(
                    "INSERT INTO teachers (username_norm, username, full_name, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
                    (u.lower(), u, fn, hash_password(p), now),
                )
                default_tid = int(cur.lastrowid)
                # Gán dữ liệu cũ (nếu có) cho giảng viên mặc định
                conn.execute("UPDATE assignments SET owner_teacher_id = ? WHERE owner_teacher_id IS NULL", (default_tid,))
                conn.execute("UPDATE chat_threads SET owner_teacher_id = ? WHERE owner_teacher_id IS NULL", (default_tid,))

    def _invalidate_cache(self, code: Optional[str] = None) -> None:
        with self._cache_lock:
            if code:
                norm = code.strip().upper()
                self._public_cache.pop(norm, None)
                self._raw_cache.pop(norm, None)
            else:
                self._public_cache.clear()
                self._raw_cache.clear()

    def _generate_unique_code(self, conn: sqlite3.Connection, target_bai: int) -> str:
        for _ in range(30):
            suffix = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
            candidate = f"B{target_bai}-{suffix}"
            row = conn.execute("SELECT 1 FROM assignments WHERE code = ?", (candidate,)).fetchone()
            if row is None:
                return candidate
        fallback = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))
        return f"B{target_bai}-{fallback}"

    # ------------------------------------------------------------------
    # Quản lý Đợt bài tập (Teacher)
    # ------------------------------------------------------------------

    def create_assignment(
        self,
        *,
        target_bai: int,
        worksheets: List[WorksheetItem],
        title: str = "",
        class_name: str = "",
        class_id: Optional[int] = None,
        owner_teacher_id: Optional[int] = None,
        topic_name: str = "",
        teacher_note: str = "",
        source_thread_id: Optional[str] = None,
        due_at: Optional[str] = None,
        settings: Optional[AssignmentSettings] = None,
    ) -> Dict[str, Any]:
        if not worksheets:
            raise ValueError("Cần ít nhất 1 phiếu bài tập để giao cho học sinh.")
        lesson = SyllabusRules.load().lesson(target_bai) or {}
        resolved_topic = (topic_name or lesson.get("title") or "").strip()
        resolved_title = (title or f"Bài tập Bài {target_bai}" + (f" – {resolved_topic}" if resolved_topic else "")).strip()
        cfg = settings or AssignmentSettings()
        from src.classroom.exercise_pool import sanitize_worksheet_item

        ws_dump = []
        for w in worksheets:
            ws_obj = w if isinstance(w, WorksheetItem) else WorksheetItem.model_validate(w)
            ws_clean = sanitize_worksheet_item(ws_obj, run_sandbox_check=True)
            ws_dump.append(ws_clean.model_dump())
        now = _utc_iso()

        resolved_class_name = class_name.strip()
        if class_id is not None:
            cls_obj = self.get_class_by_id(class_id, teacher_id=owner_teacher_id)
            if not cls_obj:
                raise ValueError("Không tìm thấy lớp học được chọn thuộc quyền quản lý của bạn.")
            if not resolved_class_name:
                resolved_class_name = cls_obj["name"]

        with self._write_lock, self._connect() as conn:
            code = self._generate_unique_code(conn, target_bai)
            cur = conn.execute(
                """
                INSERT INTO assignments (
                    code, title, class_name, class_id, owner_teacher_id, target_bai, topic_name, teacher_note,
                    source_thread_id, worksheets_json, settings_json, status, due_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
                """,
                (
                    code,
                    resolved_title,
                    resolved_class_name,
                    class_id,
                    owner_teacher_id,
                    int(target_bai),
                    resolved_topic,
                    teacher_note.strip(),
                    source_thread_id,
                    json.dumps(ws_dump, ensure_ascii=False),
                    cfg.model_dump_json(),
                    due_at,
                    now,
                ),
            )
            assignment_id = int(cur.lastrowid)
        self._invalidate_cache(code)
        return self.get_assignment_by_id(assignment_id)

    def _row_to_assignment(self, row: sqlite3.Row, include_solutions: bool = True) -> Dict[str, Any]:
        worksheets = json.loads(row["worksheets_json"] or "[]")
        settings = json.loads(row["settings_json"] or "{}")
        hide_edge = bool(settings.get("hide_edge_cases", True))

        if not include_solutions:
            from src.classroom.exercise_pool import sanitize_starter_code, split_public_and_hidden_tests

            sanitized_ws = []
            for i, ws in enumerate(worksheets):
                all_tcs = ws.get("test_cases") or []
                public_tcs, hidden_count = split_public_and_hidden_tests(all_tcs, hide_edge)
                clean_starter = sanitize_starter_code(
                    ws.get("starter_code", ""),
                    ws.get("solution_code", ""),
                    ws.get("tier", f"Phiếu #{i + 1}"),
                    all_tcs,
                    run_sandbox_check=False,
                )
                sanitized_ws.append(
                    {
                        "index": i,
                        "tier": ws.get("tier", f"Phiếu #{i + 1}"),
                        "bloom_level": ws.get("bloom_level", ""),
                        "prompt_text": ws.get("prompt_text", ""),
                        "starter_code": clean_starter,
                        "public_test_cases": public_tcs,
                        "total_test_cases": len(all_tcs),
                        "hidden_test_cases": hidden_count,
                    }
                )
            worksheets = sanitized_ws

        return {
            "id": row["id"],
            "code": row["code"],
            "title": row["title"],
            "class_name": row["class_name"],
            "class_id": row["class_id"],
            "owner_teacher_id": row["owner_teacher_id"],
            "target_bai": row["target_bai"],
            "topic_name": row["topic_name"],
            "teacher_note": row["teacher_note"],
            "source_thread_id": row["source_thread_id"],
            "worksheets": worksheets,
            "settings": settings,
            "status": row["status"],
            "due_at": row["due_at"],
            "created_at": row["created_at"],
        }

    def list_assignments(self, owner_teacher_id: Optional[int] = None) -> List[Dict[str, Any]]:
        where = "WHERE a.owner_teacher_id = ?" if owner_teacher_id is not None else ""
        params = (int(owner_teacher_id),) if owner_teacher_id is not None else ()
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    a.*,
                    (SELECT COUNT(DISTINCT st.id) FROM students st LEFT JOIN class_enrollments ce ON ce.student_id = st.id WHERE st.class_id = a.class_id OR ce.class_id = a.class_id) AS roster_size,
                    (SELECT COUNT(DISTINCT student_code_norm) FROM student_progress sp WHERE sp.assignment_id = a.id) AS n_active_students,
                    (SELECT COUNT(DISTINCT student_code_norm) FROM submissions s WHERE s.assignment_id = a.id) AS n_submitted_students,
                    (SELECT COUNT(*) FROM submissions s WHERE s.assignment_id = a.id) AS n_submissions,
                    (SELECT ROUND(AVG(COALESCE(s.teacher_score, s.auto_score)), 2) FROM submissions s WHERE s.assignment_id = a.id) AS avg_score,
                    (SELECT COUNT(*) FROM student_questions q WHERE q.assignment_id = a.id AND q.status = 'open') AS n_open_questions,
                    (SELECT COUNT(*) FROM student_questions q WHERE q.assignment_id = a.id) AS n_total_questions
                FROM assignments a
                {where}
                ORDER BY a.id DESC
                """,
                params,
            ).fetchall()

        out = []
        for r in rows:
            ws = json.loads(r["worksheets_json"] or "[]")
            out.append(
                {
                    "id": r["id"],
                    "code": r["code"],
                    "title": r["title"],
                    "class_name": r["class_name"],
                    "class_id": r["class_id"],
                    "owner_teacher_id": r["owner_teacher_id"],
                    "roster_size": r["roster_size"] or 0,
                    "target_bai": r["target_bai"],
                    "topic_name": r["topic_name"],
                    "status": r["status"],
                    "due_at": r["due_at"],
                    "created_at": r["created_at"],
                    "n_worksheets": len(ws),
                    "tiers": [w.get("tier", "") for w in ws],
                    "n_active_students": r["n_active_students"] or 0,
                    "n_submitted_students": r["n_submitted_students"] or 0,
                    "n_submissions": r["n_submissions"] or 0,
                    "avg_score": r["avg_score"],
                    "n_open_questions": r["n_open_questions"] or 0,
                    "n_total_questions": r["n_total_questions"] or 0,
                }
            )
        return out

    def get_assignment_by_id(
        self,
        assignment_id: int,
        owner_teacher_id: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            if owner_teacher_id is not None:
                row = conn.execute(
                    "SELECT * FROM assignments WHERE id = ? AND owner_teacher_id = ?",
                    (int(assignment_id), int(owner_teacher_id)),
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM assignments WHERE id = ?", (int(assignment_id),)).fetchone()
        return self._row_to_assignment(row, include_solutions=True) if row else None

    def get_assignment_raw_by_code(self, code: str) -> Optional[Dict[str, Any]]:
        norm = (code or "").strip().upper()
        if not norm:
            return None
        with self._cache_lock:
            cached = self._raw_cache.get(norm)
            if cached is not None:
                return cached
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM assignments WHERE code = ?", (norm,)).fetchone()
        if not row:
            return None
        parsed = self._row_to_assignment(row, include_solutions=True)
        with self._cache_lock:
            self._raw_cache[norm] = parsed
        return parsed

    def get_public_assignment(self, code: str) -> Optional[Dict[str, Any]]:
        """Trả về thông tin bài tập cho sinh viên (tuyệt đối KHÔNG chứa `solution_code`, có cache trên RAM)."""
        norm = (code or "").strip().upper()
        if not norm:
            return None
        with self._cache_lock:
            cached = self._public_cache.get(norm)
            if cached is not None:
                return cached
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM assignments WHERE code = ?", (norm,)).fetchone()
        if not row:
            return None
        public_data = self._row_to_assignment(row, include_solutions=False)
        with self._cache_lock:
            self._public_cache[norm] = public_data
        return public_data

    def update_assignment(self, assignment_id: int, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        current = self.get_assignment_by_id(assignment_id)
        if not current:
            return None
        fields: List[str] = []
        values: List[Any] = []
        for col in ("status", "title", "class_name", "due_at", "teacher_note"):
            if col in updates and updates[col] is not None:
                fields.append(f"{col} = ?")
                values.append(updates[col])
        if "settings" in updates and updates["settings"] is not None:
            s = updates["settings"]
            fields.append("settings_json = ?")
            values.append(s.model_dump_json() if hasattr(s, "model_dump_json") else json.dumps(s, ensure_ascii=False))
        if fields:
            values.append(int(assignment_id))
            with self._write_lock, self._connect() as conn:
                conn.execute(f"UPDATE assignments SET {', '.join(fields)} WHERE id = ?", values)
            self._invalidate_cache(current["code"])
        return self.get_assignment_by_id(assignment_id)

    def delete_assignment(
        self,
        assignment_id: int,
        *,
        owner_teacher_id: Optional[int] = None,
    ) -> bool:
        """Xoá hoàn toàn một đợt bài tập (tự động xoá bài nộp, tiến độ & thắc mắc liên quan)."""
        current = self.get_assignment_by_id(assignment_id, owner_teacher_id=owner_teacher_id)
        if not current:
            return False
        with self._write_lock, self._connect() as conn:
            conn.execute("UPDATE chat_threads SET assignment_id = NULL WHERE assignment_id = ?", (int(assignment_id),))
            cur = conn.execute("DELETE FROM assignments WHERE id = ?", (int(assignment_id),))
        self._invalidate_cache(current["code"])
        return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Ghi nhận Chạy thử (Run) & Nộp bài (Submit)
    # ------------------------------------------------------------------

    def record_run(
        self,
        assignment_id: int,
        student_name: str,
        student_code: str,
        worksheet_index: int,
        code: str,
        student_id: Optional[int] = None,
    ) -> int:
        norm = _norm_student_code(student_code)
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO student_progress (
                    assignment_id, student_code_norm, student_code, student_name,
                    worksheet_index, run_count, submit_count, last_code, last_active_at, student_id
                ) VALUES (?, ?, ?, ?, ?, 1, 0, ?, ?, ?)
                ON CONFLICT(assignment_id, student_code_norm, worksheet_index) DO UPDATE SET
                    student_name = excluded.student_name,
                    student_code = excluded.student_code,
                    student_id = COALESCE(excluded.student_id, student_progress.student_id),
                    run_count = student_progress.run_count + 1,
                    last_code = excluded.last_code,
                    last_active_at = excluded.last_active_at
                """,
                (assignment_id, norm, student_code.strip(), student_name.strip(), worksheet_index, code, now, student_id),
            )
            row = conn.execute(
                "SELECT run_count FROM student_progress WHERE assignment_id = ? AND student_code_norm = ? AND worksheet_index = ?",
                (assignment_id, norm, worksheet_index),
            ).fetchone()
            return int(row["run_count"]) if row else 1

    def count_student_submissions(self, assignment_id: int, student_code: str, worksheet_index: int) -> int:
        norm = _norm_student_code(student_code)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM submissions WHERE assignment_id = ? AND student_code_norm = ? AND worksheet_index = ?",
                (assignment_id, norm, worksheet_index),
            ).fetchone()
        return int(row["cnt"]) if row else 0

    def record_submission(
        self,
        *,
        assignment_id: int,
        student_name: str,
        student_code: str,
        worksheet_index: int,
        tier: str,
        code: str,
        auto_score: float,
        passed_count: int,
        total_count: int,
        verdict: str,
        ast_pass: bool,
        ast_messages: List[str],
        ast_warnings: List[str],
        cases: List[Dict[str, Any]],
        duration_ms: int,
        student_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        norm = _norm_student_code(student_code)
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            prog = conn.execute(
                "SELECT run_count, best_score FROM student_progress WHERE assignment_id = ? AND student_code_norm = ? AND worksheet_index = ?",
                (assignment_id, norm, worksheet_index),
            ).fetchone()
            run_cnt = int(prog["run_count"]) if prog else 0
            prev_best = prog["best_score"] if prog else None
            new_best = max(float(prev_best), float(auto_score)) if prev_best is not None else float(auto_score)

            cur = conn.execute(
                """
                INSERT INTO submissions (
                    assignment_id, student_code_norm, student_code, student_name,
                    worksheet_index, tier, code, auto_score, passed_count, total_count,
                    verdict, ast_pass, ast_messages_json, ast_warnings_json, cases_json,
                    duration_ms, run_count_at_submit, submitted_at, student_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    assignment_id,
                    norm,
                    student_code.strip(),
                    student_name.strip(),
                    worksheet_index,
                    tier,
                    code,
                    round(float(auto_score), 2),
                    int(passed_count),
                    int(total_count),
                    verdict,
                    1 if ast_pass else 0,
                    json.dumps(ast_messages, ensure_ascii=False),
                    json.dumps(ast_warnings, ensure_ascii=False),
                    json.dumps(cases, ensure_ascii=False),
                    int(duration_ms),
                    run_cnt,
                    now,
                    student_id,
                ),
            )
            sub_id = int(cur.lastrowid)

            conn.execute(
                """
                INSERT INTO student_progress (
                    assignment_id, student_code_norm, student_code, student_name,
                    worksheet_index, run_count, submit_count, best_score, latest_score, last_code, last_active_at, student_id
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?, ?, ?)
                ON CONFLICT(assignment_id, student_code_norm, worksheet_index) DO UPDATE SET
                    student_name = excluded.student_name,
                    student_code = excluded.student_code,
                    student_id = COALESCE(excluded.student_id, student_progress.student_id),
                    submit_count = student_progress.submit_count + 1,
                    best_score = excluded.best_score,
                    latest_score = excluded.latest_score,
                    last_code = excluded.last_code,
                    last_active_at = excluded.last_active_at
                """,
                (
                    assignment_id,
                    norm,
                    student_code.strip(),
                    student_name.strip(),
                    worksheet_index,
                    run_cnt,
                    round(new_best, 2),
                    round(float(auto_score), 2),
                    code,
                    now,
                    student_id,
                ),
            )
        return self.get_submission_by_id(sub_id)

    def _row_to_submission(self, row: sqlite3.Row, mask_hidden_cases: bool = False) -> Dict[str, Any]:
        cases = json.loads(row["cases_json"] or "[]")
        if mask_hidden_cases:
            masked = []
            for c in cases:
                if c.get("hidden"):
                    masked.append(
                        {
                            "index": c.get("index"),
                            "passed": c.get("passed"),
                            "status": c.get("status"),
                            "is_edge_case": True,
                            "hidden": True,
                            "duration_s": c.get("duration_s", 0.0),
                        }
                    )
                else:
                    masked.append(c)
            cases = masked

        final_score = row["teacher_score"] if row["teacher_score"] is not None else row["auto_score"]
        return {
            "id": row["id"],
            "assignment_id": row["assignment_id"],
            "student_code": row["student_code"],
            "student_name": row["student_name"],
            "worksheet_index": row["worksheet_index"],
            "tier": row["tier"],
            "code": row["code"],
            "auto_score": row["auto_score"],
            "teacher_score": row["teacher_score"],
            "final_score": final_score,
            "passed_count": row["passed_count"],
            "total_count": row["total_count"],
            "verdict": row["verdict"],
            "ast_pass": bool(row["ast_pass"]),
            "ast_messages": json.loads(row["ast_messages_json"] or "[]"),
            "ast_warnings": json.loads(row["ast_warnings_json"] or "[]"),
            "cases": cases,
            "duration_ms": row["duration_ms"],
            "run_count_at_submit": row["run_count_at_submit"],
            "teacher_comment": row["teacher_comment"],
            "reviewed_at": row["reviewed_at"],
            "submitted_at": row["submitted_at"],
        }

    def get_submission_by_id(self, submission_id: int, mask_hidden_cases: bool = False) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM submissions WHERE id = ?", (int(submission_id),)).fetchone()
        return self._row_to_submission(row, mask_hidden_cases=mask_hidden_cases) if row else None

    def list_submissions_for_teacher(self, assignment_id: int) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM submissions WHERE assignment_id = ? ORDER BY id DESC",
                (int(assignment_id),),
            ).fetchall()
        return [self._row_to_submission(r, mask_hidden_cases=False) for r in rows]

    def get_student_history(self, assignment_id: int, student_code: str, hide_edge_cases: bool = True) -> Dict[str, Any]:
        norm = _norm_student_code(student_code)
        with self._connect() as conn:
            sub_rows = conn.execute(
                "SELECT * FROM submissions WHERE assignment_id = ? AND student_code_norm = ? ORDER BY id DESC",
                (int(assignment_id), norm),
            ).fetchall()
            prog_rows = conn.execute(
                "SELECT * FROM student_progress WHERE assignment_id = ? AND student_code_norm = ? ORDER BY worksheet_index ASC",
                (int(assignment_id), norm),
            ).fetchall()

        progress = {
            int(p["worksheet_index"]): {
                "worksheet_index": int(p["worksheet_index"]),
                "run_count": int(p["run_count"]),
                "submit_count": int(p["submit_count"]),
                "best_score": p["best_score"],
                "latest_score": p["latest_score"],
                "last_code": p["last_code"],
                "last_active_at": p["last_active_at"],
            }
            for p in prog_rows
        }
        return {
            "student_code": student_code,
            "progress": progress,
            "submissions": [self._row_to_submission(r, mask_hidden_cases=hide_edge_cases) for r in sub_rows],
        }

    def review_submission(
        self,
        submission_id: int,
        teacher_comment: str,
        teacher_score: Optional[float] = None,
    ) -> Optional[Dict[str, Any]]:
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            cur = conn.execute(
                "UPDATE submissions SET teacher_comment = ?, teacher_score = ?, reviewed_at = ? WHERE id = ?",
                (teacher_comment.strip(), round(float(teacher_score), 2) if teacher_score is not None else None, now, int(submission_id)),
            )
            if cur.rowcount == 0:
                return None
        return self.get_submission_by_id(submission_id, mask_hidden_cases=False)

    # ------------------------------------------------------------------
    # Bảng tổng hợp lớp học & Xuất CSV cho Giảng viên
    # ------------------------------------------------------------------

    def get_teacher_dashboard(
        self,
        assignment_id: int,
        owner_teacher_id: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        assignment = self.get_assignment_by_id(assignment_id, owner_teacher_id=owner_teacher_id)
        if not assignment:
            return None
        submissions = self.list_submissions_for_teacher(assignment_id)
        questions = self.list_questions(assignment_id)

        with self._connect() as conn:
            prog_rows = conn.execute(
                "SELECT * FROM student_progress WHERE assignment_id = ? ORDER BY student_name ASC",
                (int(assignment_id),),
            ).fetchall()
            roster_rows = (
                conn.execute(
                    """
                    SELECT DISTINCT s.student_code_norm, s.student_code, s.full_name
                    FROM students s
                    LEFT JOIN class_enrollments ce ON ce.student_id = s.id
                    WHERE s.class_id = ? OR ce.class_id = ?
                    ORDER BY s.student_code ASC
                    """,
                    (int(assignment["class_id"]), int(assignment["class_id"])),
                ).fetchall()
                if assignment.get("class_id") is not None
                else []
            )

        worksheets = assignment["worksheets"]
        n_ws = len(worksheets)

        # Tổng hợp bảng điểm theo từng sinh viên (ưu tiên nạp đủ 100% danh sách lớp nếu có gắn class_id)
        students_map: Dict[str, Dict[str, Any]] = {}
        for r in roster_rows:
            norm = r["student_code_norm"]
            students_map[norm] = {
                "student_code": r["student_code"],
                "student_name": r["full_name"],
                "in_roster": True,
                "total_runs": 0,
                "total_submits": 0,
                "last_active_at": "",
                "worksheets": {},
            }

        for p in prog_rows:
            norm = p["student_code_norm"]
            entry = students_map.setdefault(
                norm,
                {
                    "student_code": p["student_code"],
                    "student_name": p["student_name"],
                    "in_roster": False,
                    "total_runs": 0,
                    "total_submits": 0,
                    "last_active_at": p["last_active_at"],
                    "worksheets": {},
                },
            )
            if not entry.get("in_roster"):
                entry["student_name"] = p["student_name"]
            entry["total_runs"] += int(p["run_count"])
            entry["total_submits"] += int(p["submit_count"])
            if p["last_active_at"] and p["last_active_at"] > (entry["last_active_at"] or ""):
                entry["last_active_at"] = p["last_active_at"]
            entry["worksheets"][int(p["worksheet_index"])] = {
                "run_count": int(p["run_count"]),
                "submit_count": int(p["submit_count"]),
                "best_score": p["best_score"],
                "latest_score": p["latest_score"],
            }

        # Cập nhật điểm có tính cả điểm điều chỉnh của giảng viên (`final_score`)
        for sub in submissions:
            norm = _norm_student_code(sub["student_code"])
            entry = students_map.get(norm)
            if not entry:
                continue
            ws_stat = entry["worksheets"].setdefault(
                sub["worksheet_index"],
                {"run_count": 0, "submit_count": 0, "best_score": None, "latest_score": None},
            )
            fscore = float(sub["final_score"])
            if ws_stat.get("final_best_score") is None or fscore > ws_stat["final_best_score"]:
                ws_stat["final_best_score"] = fscore
                ws_stat["best_submission_id"] = sub["id"]
                ws_stat["verdict"] = sub["verdict"]
                ws_stat["ast_pass"] = sub["ast_pass"]

        student_rows = []
        for entry in students_map.values():
            scores = [
                entry["worksheets"].get(i, {}).get("final_best_score")
                for i in range(n_ws)
            ]
            completed = sum(1 for sc in scores if sc is not None)
            avg = round(sum(sc or 0.0 for sc in scores) / n_ws, 2) if n_ws > 0 and completed > 0 else None
            entry["completed_worksheets"] = completed
            entry["total_worksheets"] = n_ws
            entry["average_score"] = avg
            if entry["total_submits"] > 0:
                entry["activity_state"] = "submitted"
            elif entry["total_runs"] > 0:
                entry["activity_state"] = "in_progress"
            else:
                entry["activity_state"] = "not_started"
            student_rows.append(entry)

        student_rows.sort(
            key=lambda s: (
                0 if s["activity_state"] == "submitted" else (1 if s["activity_state"] == "in_progress" else 2),
                -(s["average_score"] if s["average_score"] is not None else -1),
                s["student_code"],
            )
        )

        # Thống kê lỗi & tỉ lệ đạt theo từng phiếu
        verdict_counts: Dict[str, int] = {}
        ws_summary = []
        for idx, ws in enumerate(worksheets):
            ws_subs = [s for s in submissions if s["worksheet_index"] == idx]
            distinct_students = len({_norm_student_code(s["student_code"]) for s in ws_subs})
            ac_students = len({_norm_student_code(s["student_code"]) for s in ws_subs if s["passed_count"] == s["total_count"] and s["total_count"] > 0})
            avg_ws = round(sum(s["final_score"] for s in ws_subs) / len(ws_subs), 2) if ws_subs else None
            ws_summary.append(
                {
                    "index": idx,
                    "tier": ws.get("tier", f"Phiếu #{idx + 1}"),
                    "n_submissions": len(ws_subs),
                    "n_students": distinct_students,
                    "n_accepted_students": ac_students,
                    "avg_score": avg_ws,
                }
            )
        for s in submissions:
            verdict_counts[s["verdict"]] = verdict_counts.get(s["verdict"], 0) + 1

        n_active = sum(1 for s in student_rows if s["activity_state"] != "not_started")
        n_submitted = sum(1 for s in student_rows if s["activity_state"] == "submitted")
        n_not_started = sum(1 for s in student_rows if s["activity_state"] == "not_started")

        return {
            "assignment": assignment,
            "stats": {
                "roster_size": len(roster_rows),
                "n_active_students": n_active,
                "n_submitted_students": n_submitted,
                "n_not_started": n_not_started,
                "n_submissions": len(submissions),
                "n_open_questions": sum(1 for q in questions if q["status"] == "open"),
                "n_total_questions": len(questions),
                "verdict_counts": verdict_counts,
                "worksheet_summary": ws_summary,
            },
            "students": student_rows,
            "submissions": submissions,
            "questions": questions,
        }

    def export_grades_csv(self, assignment_id: int, owner_teacher_id: Optional[int] = None) -> Optional[str]:
        dash = self.get_teacher_dashboard(assignment_id, owner_teacher_id=owner_teacher_id)
        if not dash:
            return None
        worksheets = dash["assignment"]["worksheets"]
        buf = io.StringIO()
        buf.write("\ufeff")  # UTF-8 BOM để mở trực tiếp trên Microsoft Excel tiếng Việt không lỗi font
        writer = csv.writer(buf)
        headers = ["Mã SV/HS", "Họ và tên", "Trạng thái", "Số phiếu đã nộp", "Tổng lần chạy thử", "Tổng lần nộp"]
        for i, ws in enumerate(worksheets):
            headers.append(f"Điểm {ws.get('tier', f'Phiếu {i + 1}')}")
        headers.extend(["Điểm TB", "Hoạt động gần nhất"])
        writer.writerow(headers)

        state_vi = {"submitted": "Đã nộp", "in_progress": "Đang chạy thử", "not_started": "Chưa vào làm"}
        for st in dash["students"]:
            row = [
                st["student_code"],
                st["student_name"],
                state_vi.get(st.get("activity_state", ""), ""),
                f"{st['completed_worksheets']}/{st['total_worksheets']}",
                st["total_runs"],
                st["total_submits"],
            ]
            for i in range(len(worksheets)):
                sc = st["worksheets"].get(i, {}).get("final_best_score")
                row.append("" if sc is None else sc)
            row.append("" if st["average_score"] is None else st["average_score"])
            row.append(st["last_active_at"])
            writer.writerow(row)
        return buf.getvalue()

    # ------------------------------------------------------------------
    # Hộp thư Thắc mắc (Sinh viên ↔ Giảng viên)
    # ------------------------------------------------------------------

    def create_question(
        self,
        *,
        assignment_id: int,
        student_name: str,
        student_code: str,
        worksheet_index: int,
        tier: str,
        question_text: str,
        code_snapshot: str = "",
        student_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        norm = _norm_student_code(student_code)
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO student_questions (
                    assignment_id, student_code_norm, student_code, student_name,
                    worksheet_index, tier, question_text, code_snapshot, status, created_at, student_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'open', ?, ?)
                """,
                (
                    int(assignment_id),
                    norm,
                    student_code.strip(),
                    student_name.strip(),
                    int(worksheet_index),
                    tier,
                    question_text.strip(),
                    code_snapshot,
                    now,
                    student_id,
                ),
            )
            qid = int(cur.lastrowid)
        return self.get_question_by_id(qid)

    def _row_to_question(self, row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "assignment_id": row["assignment_id"],
            "student_code": row["student_code"],
            "student_name": row["student_name"],
            "worksheet_index": row["worksheet_index"],
            "tier": row["tier"],
            "question_text": row["question_text"],
            "code_snapshot": row["code_snapshot"],
            "teacher_reply": row["teacher_reply"],
            "status": row["status"],
            "created_at": row["created_at"],
            "replied_at": row["replied_at"],
        }

    def get_question_by_id(self, question_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM student_questions WHERE id = ?", (int(question_id),)).fetchone()
        return self._row_to_question(row) if row else None

    def list_questions(self, assignment_id: int, student_code: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            if student_code:
                norm = _norm_student_code(student_code)
                rows = conn.execute(
                    "SELECT * FROM student_questions WHERE assignment_id = ? AND student_code_norm = ? ORDER BY id DESC",
                    (int(assignment_id), norm),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM student_questions WHERE assignment_id = ? ORDER BY CASE WHEN status = 'open' THEN 0 ELSE 1 END, id DESC",
                    (int(assignment_id),),
                ).fetchall()
        return [self._row_to_question(r) for r in rows]

    def reply_question(self, question_id: int, teacher_reply: str) -> Optional[Dict[str, Any]]:
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            cur = conn.execute(
                "UPDATE student_questions SET teacher_reply = ?, status = 'answered', replied_at = ? WHERE id = ?",
                (teacher_reply.strip(), now, int(question_id)),
            )
            if cur.rowcount == 0:
                return None
        return self.get_question_by_id(question_id)

    # ------------------------------------------------------------------
    # Thống kê tất định cho Chatbot Phân tích Lớp học (tiết kiệm token)
    # ------------------------------------------------------------------

    def build_analytics_snapshot(
        self,
        assignment_id: int,
        focus_student_query: str = "",
        max_error_samples: int = 5,
    ) -> Optional[Dict[str, Any]]:
        """Tạo bản tóm tắt gọn, chính xác 100% từ dữ liệu lớp để gửi cho Chatbot (hoặc hiển thị offline)."""
        dash = self.get_teacher_dashboard(assignment_id)
        if not dash:
            return None

        assignment = dash["assignment"]
        stats = dash["stats"]
        students = dash["students"]
        submissions = dash["submissions"]
        questions = dash["questions"]

        # Tìm sinh viên cụ thể nếu giảng viên hỏi đích danh (theo mã SV hoặc tên)
        focus_student = None
        focus_subs: List[Dict[str, Any]] = []
        q_clean = " ".join((focus_student_query or "").strip().lower().split())
        if q_clean:
            for st in students:
                if (
                    st["student_code"].lower() in q_clean
                    or st["student_name"].lower() in q_clean
                ):
                    focus_student = st
                    norm = _norm_student_code(st["student_code"])
                    focus_subs = [s for s in submissions if _norm_student_code(s["student_code"]) == norm][:4]
                    break

        # Phân bố điểm & top sinh viên cần hỗ trợ
        scored_students = [s for s in students if s["average_score"] is not None]
        buckets = {"gioi_8_10": 0, "kha_65_8": 0, "tb_5_65": 0, "yeu_duoi_5": 0}
        for s in scored_students:
            sc = float(s["average_score"])
            if sc >= 8.0:
                buckets["gioi_8_10"] += 1
            elif sc >= 6.5:
                buckets["kha_65_8"] += 1
            elif sc >= 5.0:
                buckets["tb_5_65"] += 1
            else:
                buckets["yeu_duoi_5"] += 1

        struggling = sorted(scored_students, key=lambda s: float(s["average_score"]))[:6]

        # Chọn lọc 3–5 mẫu code lỗi tiêu biểu (ưu tiên đa dạng loại lỗi)
        error_samples: List[Dict[str, Any]] = []
        seen_verdicts: Dict[str, int] = {}
        for sub in submissions:
            if sub["verdict"] == "ACCEPTED" and sub["ast_pass"]:
                continue
            v = sub["verdict"] if sub["verdict"] != "ACCEPTED" else "AST_WARN"
            if seen_verdicts.get(v, 0) >= 2 and len(error_samples) >= 3:
                continue
            seen_verdicts[v] = seen_verdicts.get(v, 0) + 1
            failed_cases = [c for c in sub["cases"] if not c.get("passed")][:2]
            error_samples.append(
                {
                    "student_code": sub["student_code"],
                    "student_name": sub["student_name"],
                    "tier": sub["tier"],
                    "verdict": sub["verdict"],
                    "score": sub["final_score"],
                    "passed": f"{sub['passed_count']}/{sub['total_count']}",
                    "ast_pass": sub["ast_pass"],
                    "ast_messages": sub["ast_messages"][:2],
                    "code": (sub["code"] or "")[:500],
                    "failed_cases": [
                        {
                            "status": fc.get("status"),
                            "error_type": fc.get("error_type"),
                            "error_msg": (fc.get("error_msg") or "")[:120],
                            "error_line": fc.get("error_line"),
                        }
                        for fc in failed_cases
                    ],
                }
            )
            if len(error_samples) >= max_error_samples:
                break

        # Tóm tắt các câu hỏi SV chưa trả lời
        open_qs = [
            {
                "student_code": q["student_code"],
                "student_name": q["student_name"],
                "tier": q["tier"],
                "question": q["question_text"][:200],
            }
            for q in questions
            if q["status"] == "open"
        ][:5]

        return {
            "assignment": {
                "id": assignment["id"],
                "code": assignment["code"],
                "title": assignment["title"],
                "class_name": assignment["class_name"],
                "target_bai": assignment["target_bai"],
                "topic_name": assignment["topic_name"],
                "status": assignment["status"],
            },
            "stats": stats,
            "score_buckets": buckets,
            "struggling_students": [
                {
                    "student_code": s["student_code"],
                    "student_name": s["student_name"],
                    "average_score": s["average_score"],
                    "completed": f"{s['completed_worksheets']}/{s['total_worksheets']}",
                    "runs": s["total_runs"],
                }
                for s in struggling
            ],
            "error_samples": error_samples,
            "open_questions": open_qs,
            "focus_student": focus_student,
            "focus_submissions": [
                {
                    "id": s["id"],
                    "tier": s["tier"],
                    "score": s["final_score"],
                    "verdict": s["verdict"],
                    "passed": f"{s['passed_count']}/{s['total_count']}",
                    "ast_pass": s["ast_pass"],
                    "ast_messages": s["ast_messages"],
                    "code": (s["code"] or "")[:1200],
                    "failed_cases": [c for c in s["cases"] if not c.get("passed")][:3],
                }
                for s in focus_subs
            ],
        }

    # ------------------------------------------------------------------
    # Quản lý nhiều đoạn hội thoại Chatbot (SQLite persistent threads)
    # ------------------------------------------------------------------

    def create_chat_thread(
        self,
        *,
        title: str = "Hội thoại mới",
        target_bai: int = 20,
        scope_all: bool = False,
        lesson_thread_id: Optional[str] = None,
        assignment_id: Optional[int] = None,
        owner_teacher_id: Optional[int] = None,
        material_ids: Optional[List[str]] = None,
        source_mode: str = "hybrid",
    ) -> Dict[str, Any]:
        tid = "chat_" + secrets.token_hex(6)
        now = _utc_iso()
        clean_title = (title or "Hội thoại mới").strip()[:120]
        clean_mats = [str(m).strip() for m in (material_ids or []) if str(m).strip()]
        clean_mode = source_mode if source_mode in ("pdf_only", "hybrid", "sgk_only") else "hybrid"
        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO chat_threads (
                    id, title, target_bai, scope_all, lesson_thread_id, assignment_id,
                    owner_teacher_id, material_ids_json, source_mode, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tid,
                    clean_title,
                    int(target_bai),
                    1 if scope_all else 0,
                    lesson_thread_id,
                    assignment_id,
                    owner_teacher_id,
                    json.dumps(clean_mats, ensure_ascii=False),
                    clean_mode,
                    now,
                    now,
                ),
            )
        return self.get_chat_thread(tid, include_messages=True)

    @staticmethod
    def _parse_material_ids(raw: Any) -> List[str]:
        try:
            data = json.loads(raw or "[]")
            return [str(x) for x in data if x] if isinstance(data, list) else []
        except Exception:
            return []

    def list_chat_threads(self, limit: int = 40, owner_teacher_id: Optional[int] = None) -> List[Dict[str, Any]]:
        where = "WHERE t.owner_teacher_id = ?" if owner_teacher_id is not None else ""
        params = (int(owner_teacher_id), int(limit)) if owner_teacher_id is not None else (int(limit),)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT
                    t.*,
                    (SELECT COUNT(*) FROM chat_messages m WHERE m.thread_id = t.id) AS n_messages
                FROM chat_threads t
                {where}
                ORDER BY t.updated_at DESC
                LIMIT ?
                """,
                params,
            ).fetchall()
        out = []
        for r in rows:
            keys = set(r.keys())
            out.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "target_bai": r["target_bai"],
                    "scope_all": bool(r["scope_all"]),
                    "lesson_thread_id": r["lesson_thread_id"],
                    "assignment_id": r["assignment_id"],
                    "owner_teacher_id": r["owner_teacher_id"],
                    "material_ids": self._parse_material_ids(r["material_ids_json"]) if "material_ids_json" in keys else [],
                    "source_mode": (r["source_mode"] if "source_mode" in keys else "hybrid") or "hybrid",
                    "n_messages": int(r["n_messages"] or 0),
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
            )
        return out

    def get_chat_thread(
        self,
        chat_thread_id: str,
        include_messages: bool = True,
        owner_teacher_id: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            if owner_teacher_id is not None:
                row = conn.execute(
                    "SELECT * FROM chat_threads WHERE id = ? AND owner_teacher_id = ?",
                    (chat_thread_id, int(owner_teacher_id)),
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM chat_threads WHERE id = ?", (chat_thread_id,)).fetchone()
            if not row:
                return None
            msgs: List[Dict[str, Any]] = []
            if include_messages:
                mrows = conn.execute(
                    "SELECT * FROM chat_messages WHERE thread_id = ? ORDER BY id ASC",
                    (chat_thread_id,),
                ).fetchall()
                for m in mrows:
                    msgs.append(
                        {
                            "id": m["id"],
                            "role": m["role"],
                            "content": m["content"],
                            "intent": m["intent"],
                            "payload": json.loads(m["payload_json"] or "{}"),
                            "created_at": m["created_at"],
                        }
                    )
        keys = set(row.keys())
        out = {
            "id": row["id"],
            "title": row["title"],
            "target_bai": row["target_bai"],
            "scope_all": bool(row["scope_all"]),
            "lesson_thread_id": row["lesson_thread_id"],
            "assignment_id": row["assignment_id"],
            "owner_teacher_id": row["owner_teacher_id"],
            "material_ids": self._parse_material_ids(row["material_ids_json"]) if "material_ids_json" in keys else [],
            "source_mode": (row["source_mode"] if "source_mode" in keys else "hybrid") or "hybrid",
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        if include_messages:
            out["messages"] = msgs
        return out

    def update_chat_thread(
        self,
        chat_thread_id: str,
        *,
        owner_teacher_id: Optional[int] = None,
        title: Optional[str] = None,
        target_bai: Optional[int] = None,
        scope_all: Optional[bool] = None,
        material_ids: Optional[List[str]] = None,
        source_mode: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        cur = self.get_chat_thread(chat_thread_id, include_messages=False, owner_teacher_id=owner_teacher_id)
        if not cur:
            return None
        updates: List[str] = []
        vals: List[Any] = []
        if title is not None:
            clean_t = " ".join(title.strip().split())[:120]
            if not clean_t:
                raise ValueError("Tiêu đề hội thoại không được để trống.")
            updates.append("title = ?")
            vals.append(clean_t)
        if target_bai is not None:
            updates.append("target_bai = ?")
            vals.append(int(target_bai))
        if scope_all is not None:
            updates.append("scope_all = ?")
            vals.append(1 if scope_all else 0)
        if material_ids is not None:
            clean_mats = [str(m).strip() for m in material_ids if str(m).strip()]
            updates.append("material_ids_json = ?")
            vals.append(json.dumps(clean_mats, ensure_ascii=False))
        if source_mode is not None and source_mode in ("pdf_only", "hybrid", "sgk_only"):
            updates.append("source_mode = ?")
            vals.append(source_mode)
        if not updates:
            return cur
        updates.append("updated_at = ?")
        vals.append(_utc_iso())
        vals.append(chat_thread_id)
        with self._write_lock, self._connect() as conn:
            conn.execute(f"UPDATE chat_threads SET {', '.join(updates)} WHERE id = ?", vals)
        return self.get_chat_thread(chat_thread_id, include_messages=False, owner_teacher_id=owner_teacher_id)

    def append_chat_message(
        self,
        chat_thread_id: str,
        *,
        role: str,
        content: str,
        intent: str = "qa",
        payload: Optional[Dict[str, Any]] = None,
        update_title_if_default: bool = False,
        target_bai: Optional[int] = None,
        scope_all: Optional[bool] = None,
        lesson_thread_id: Optional[str] = None,
        assignment_id: Optional[int] = None,
        material_ids: Optional[List[str]] = None,
        source_mode: Optional[str] = None,
    ) -> int:
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO chat_messages (thread_id, role, content, intent, payload_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    chat_thread_id,
                    role,
                    content,
                    intent,
                    json.dumps(payload or {}, ensure_ascii=False, default=str),
                    now,
                ),
            )
            msg_id = int(cur.lastrowid)

            updates = ["updated_at = ?"]
            vals: List[Any] = [now]
            if update_title_if_default:
                row = conn.execute("SELECT title FROM chat_threads WHERE id = ?", (chat_thread_id,)).fetchone()
                if row and row["title"] in ("Hội thoại mới", ""):
                    snippet = " ".join((content or "").split())[:60]
                    if snippet:
                        updates.append("title = ?")
                        vals.append(snippet)
            if target_bai is not None:
                updates.append("target_bai = ?")
                vals.append(int(target_bai))
            if scope_all is not None:
                updates.append("scope_all = ?")
                vals.append(1 if scope_all else 0)
            if lesson_thread_id is not None:
                updates.append("lesson_thread_id = ?")
                vals.append(lesson_thread_id)
            if assignment_id is not None:
                updates.append("assignment_id = ?")
                vals.append(int(assignment_id))
            if material_ids is not None:
                clean_mats = [str(m).strip() for m in material_ids if str(m).strip()]
                updates.append("material_ids_json = ?")
                vals.append(json.dumps(clean_mats, ensure_ascii=False))
            if source_mode is not None and source_mode in ("pdf_only", "hybrid", "sgk_only"):
                updates.append("source_mode = ?")
                vals.append(source_mode)

            vals.append(chat_thread_id)
            conn.execute(f"UPDATE chat_threads SET {', '.join(updates)} WHERE id = ?", vals)
            return msg_id

    def delete_chat_thread(self, chat_thread_id: str, owner_teacher_id: Optional[int] = None) -> bool:
        with self._write_lock, self._connect() as conn:
            if owner_teacher_id is not None:
                cur = conn.execute(
                    "DELETE FROM chat_threads WHERE id = ? AND owner_teacher_id = ?",
                    (chat_thread_id, int(owner_teacher_id)),
                )
            else:
                cur = conn.execute("DELETE FROM chat_threads WHERE id = ?", (chat_thread_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Tài khoản Giảng viên, Phiên đăng nhập (RAM Cache) & Lịch sử Giáo án
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_teacher(row: sqlite3.Row) -> Dict[str, Any]:
        keys = set(row.keys())
        return {
            "id": row["id"],
            "username": row["username"],
            "full_name": row["full_name"],
            "email": row["email"] if "email" in keys else "",
            "phone": row["phone"] if "phone" in keys else "",
            "department": row["department"] if "department" in keys else "",
            "organization": row["organization"] if "organization" in keys else "",
            "avatar_url": row["avatar_url"] if "avatar_url" in keys else "",
            "google_linked": bool(row["google_sub"]) if "google_sub" in keys else False,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"] if "updated_at" in keys else "",
        }

    @staticmethod
    def _clean_avatar_url(raw: str) -> str:
        val = (raw or "").strip()
        if not val:
            return ""
        if val.startswith(("https://", "http://")):
            return val[:500]
        if re.match(r"^data:image/(png|jpeg|jpg|webp);base64,[A-Za-z0-9+/=]+$", val):
            if len(val) > 380000:
                raise ValueError("Ảnh đại diện quá lớn (tối đa khoảng 250 KB sau khi nén).")
            return val
        raise ValueError("Đường dẫn ảnh đại diện không hợp lệ.")

    def register_teacher(
        self,
        username: str,
        full_name: str,
        password: str,
        *,
        email: str = "",
        phone: str = "",
    ) -> Dict[str, Any]:
        from src.classroom.auth import normalize_phone

        u = " ".join((username or "").strip().split())
        unorm = u.lower()
        if not re.match(r"^[a-z0-9._-]{3,64}$", unorm):
            raise ValueError("Tên đăng nhập chỉ gồm chữ thường, số, dấu `.`, `_`, `-` (3–64 ký tự).")
        clean_email = (email or "").strip()
        enorm = clean_email.lower()
        if clean_email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", enorm):
            raise ValueError("Địa chỉ email không đúng định dạng.")
        clean_phone = (phone or "").strip()
        pnorm = normalize_phone(clean_phone)
        if clean_phone and len(pnorm) < 8:
            raise ValueError("Số điện thoại không hợp lệ (cần tối thiểu 8 chữ số).")

        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            if conn.execute("SELECT 1 FROM teachers WHERE username_norm = ?", (unorm,)).fetchone():
                raise ValueError(f"Tên đăng nhập '{u}' đã tồn tại.")
            if enorm and conn.execute("SELECT 1 FROM teachers WHERE email_norm = ? AND email_norm != ''", (enorm,)).fetchone():
                raise ValueError(f"Email '{clean_email}' đã được đăng ký cho tài khoản khác.")
            if pnorm and conn.execute("SELECT 1 FROM teachers WHERE phone_norm = ? AND phone_norm != ''", (pnorm,)).fetchone():
                raise ValueError(f"Số điện thoại '{clean_phone}' đã được đăng ký cho tài khoản khác.")
            cur = conn.execute(
                """
                INSERT INTO teachers (
                    username_norm, username, full_name, password_hash,
                    email, email_norm, phone, phone_norm, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (unorm, u, full_name.strip(), hash_password(password), clean_email, enorm, clean_phone, pnorm, now, now),
            )
            tid = int(cur.lastrowid)
        return self.get_teacher_by_id(tid)

    def get_teacher_by_id(self, teacher_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM teachers WHERE id = ?", (int(teacher_id),)).fetchone()
        return self._row_to_teacher(row) if row else None

    def authenticate_teacher(self, identifier: str, password: str) -> Optional[Dict[str, Any]]:
        """Đăng nhập linh hoạt bằng tên đăng nhập (username), email HOẶC số điện thoại."""
        from src.classroom.auth import normalize_phone

        raw = (identifier or "").strip()
        norm = raw.lower()
        pnorm = normalize_phone(raw)
        if not norm:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM teachers
                WHERE username_norm = ?
                   OR (email_norm != '' AND email_norm = ?)
                   OR (phone_norm != '' AND ? != '' AND phone_norm = ?)
                LIMIT 1
                """,
                (norm, norm, pnorm, pnorm),
            ).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None
        return self._row_to_teacher(row)

    def authenticate_or_create_google_teacher(
        self,
        *,
        google_sub: str,
        email: str,
        full_name: str,
        picture: str = "",
        allow_create: bool = True,
    ) -> Tuple[Dict[str, Any], bool]:
        """Đăng nhập GV theo `google_sub` đã liên kết; nếu chưa có thì tạo tài khoản mới (khi `allow_create`).

        KHÔNG tự ghép theo email: email khai lúc đăng ký bằng mật khẩu chưa từng được xác minh, nên ai đó có
        thể đăng ký trước bằng email của nạn nhân rồi chờ nạn nhân đăng nhập Google vào đúng tài khoản mà
        kẻ đó biết mật khẩu. Tài khoản có sẵn muốn dùng Google phải tự liên kết khi đã đăng nhập.

        Raises:
            GoogleEmailConflictError: email Google đã thuộc một tài khoản chưa liên kết Google.
            GoogleSignupNotAllowedError: chưa có tài khoản và `allow_create=False` (thiếu/sai mã mời).
        """
        sub = (google_sub or "").strip()
        if not sub:
            raise ValueError("Google không trả về mã định danh tài khoản.")
        enorm = (email or "").strip().lower()
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM teachers WHERE google_sub = ? LIMIT 1", (sub,)).fetchone()
            if row:
                new_avatar = row["avatar_url"] or (picture[:500] if picture.startswith("https://") else "")
                conn.execute(
                    "UPDATE teachers SET avatar_url = ?, updated_at = ? WHERE id = ?",
                    (new_avatar, now, int(row["id"])),
                )
                self._invalidate_user_sessions_cache()
                updated = conn.execute("SELECT * FROM teachers WHERE id = ?", (int(row["id"]),)).fetchone()
                return self._row_to_teacher(updated), False

            if enorm and conn.execute("SELECT 1 FROM teachers WHERE email_norm = ?", (enorm,)).fetchone():
                raise GoogleEmailConflictError(
                    f"Email {email} đã thuộc một tài khoản giảng viên chưa liên kết Google. "
                    "Hãy đăng nhập bằng tên đăng nhập / email / số điện thoại và mật khẩu."
                )
            if not allow_create:
                raise GoogleSignupNotAllowedError("Cần mã mời giảng viên hợp lệ để tạo tài khoản mới bằng Google.")

            base_u = re.sub(r"[^a-z0-9._-]", "_", enorm.split("@")[0])[:40] or "gv_google"
            if len(base_u) < 3:
                base_u = f"gv_{base_u}"
            candidate = base_u
            n = 1
            while conn.execute("SELECT 1 FROM teachers WHERE username_norm = ?", (candidate.lower(),)).fetchone():
                n += 1
                candidate = f"{base_u}{n}"

            random_pw = generate_session_token()
            cur = conn.execute(
                """
                INSERT INTO teachers (
                    username_norm, username, full_name, password_hash,
                    email, email_norm, google_sub, avatar_url, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    candidate.lower(),
                    candidate,
                    (full_name or candidate).strip()[:100],
                    hash_password(random_pw),
                    email,
                    enorm,
                    google_sub,
                    picture[:500] if picture.startswith("https://") else "",
                    now,
                    now,
                ),
            )
            tid = int(cur.lastrowid)
        return self.get_teacher_by_id(tid), True

    def link_google_to_teacher(self, teacher_id: int, *, google_sub: str, email: str, picture: str = "") -> Dict[str, Any]:
        enorm = (email or "").strip().lower()
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            other = conn.execute(
                "SELECT id FROM teachers WHERE google_sub = ? AND id != ?",
                (google_sub, int(teacher_id)),
            ).fetchone()
            if other:
                raise ValueError("Tài khoản Google này đã được liên kết với một giảng viên khác.")
            row = conn.execute("SELECT * FROM teachers WHERE id = ?", (int(teacher_id),)).fetchone()
            if not row:
                raise ValueError("Không tìm thấy tài khoản giảng viên.")
            new_email, new_enorm = row["email"], row["email_norm"]
            email_taken = enorm and conn.execute(
                "SELECT 1 FROM teachers WHERE email_norm = ? AND id != ?",
                (enorm, int(teacher_id)),
            ).fetchone()
            if not new_enorm and not email_taken:  # chỉ nhận email Google khi chưa có & không trùng GV khác
                new_email, new_enorm = email, enorm
            new_avatar = row["avatar_url"] or (picture[:500] if picture.startswith("https://") else "")
            conn.execute(
                "UPDATE teachers SET google_sub = ?, email = ?, email_norm = ?, avatar_url = ?, updated_at = ? WHERE id = ?",
                (google_sub, new_email, new_enorm, new_avatar, now, int(teacher_id)),
            )
        self._invalidate_user_sessions_cache()
        return self.get_teacher_by_id(teacher_id)

    def update_teacher_profile(
        self,
        teacher_id: int,
        *,
        full_name: Optional[str] = None,
        email: Optional[str] = None,
        phone: Optional[str] = None,
        department: Optional[str] = None,
        organization: Optional[str] = None,
        avatar_url: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        from src.classroom.auth import normalize_phone

        existing = self.get_teacher_by_id(teacher_id)
        if not existing:
            return None

        new_name = existing["full_name"] if full_name is None else full_name.strip()
        if len(new_name) < 2:
            raise ValueError("Họ và tên giảng viên cần tối thiểu 2 ký tự.")

        new_email = existing["email"] if email is None else email.strip()
        new_enorm = new_email.lower()
        if new_email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", new_enorm):
            raise ValueError("Địa chỉ email không đúng định dạng.")

        new_phone = existing["phone"] if phone is None else phone.strip()
        new_pnorm = normalize_phone(new_phone)
        if new_phone and len(new_pnorm) < 8:
            raise ValueError("Số điện thoại không hợp lệ (cần tối thiểu 8 chữ số).")

        new_dept = existing["department"] if department is None else department.strip()
        new_org = existing["organization"] if organization is None else organization.strip()
        new_avatar = existing["avatar_url"] if avatar_url is None else self._clean_avatar_url(avatar_url)
        now = _utc_iso()

        with self._write_lock, self._connect() as conn:
            if new_enorm and conn.execute(
                "SELECT 1 FROM teachers WHERE email_norm = ? AND id != ?",
                (new_enorm, int(teacher_id)),
            ).fetchone():
                raise ValueError(f"Email '{new_email}' đã được dùng cho tài khoản khác.")
            if new_pnorm and conn.execute(
                "SELECT 1 FROM teachers WHERE phone_norm = ? AND id != ?",
                (new_pnorm, int(teacher_id)),
            ).fetchone():
                raise ValueError(f"Số điện thoại '{new_phone}' đã được dùng cho tài khoản khác.")

            conn.execute(
                """
                UPDATE teachers
                SET full_name = ?, email = ?, email_norm = ?, phone = ?, phone_norm = ?,
                    department = ?, organization = ?, avatar_url = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_name, new_email, new_enorm, new_phone, new_pnorm, new_dept, new_org, new_avatar, now, int(teacher_id)),
            )
        self._invalidate_user_sessions_cache()
        return self.get_teacher_by_id(teacher_id)

    def change_teacher_password(self, teacher_id: int, old_password: str, new_password: str) -> bool:
        with self._write_lock, self._connect() as conn:
            row = conn.execute("SELECT password_hash FROM teachers WHERE id = ?", (int(teacher_id),)).fetchone()
            if not row or not verify_password(old_password, row["password_hash"]):
                return False
            conn.execute("UPDATE teachers SET password_hash = ? WHERE id = ?", (hash_password(new_password), int(teacher_id)))
            return True

    def create_session(
        self,
        role: str,
        user_id: int,
        ttl_seconds: int = SESSION_TTL_SECONDS,
        replace_existing: bool = False,
    ) -> str:
        token = generate_session_token()
        exp = time.time() + ttl_seconds
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            if replace_existing:
                conn.execute(
                    "DELETE FROM auth_sessions WHERE role = ? AND user_id = ?",
                    (role, int(user_id)),
                )
            conn.execute(
                "INSERT INTO auth_sessions (token, role, user_id, expires_at, created_at) VALUES (?, ?, ?, ?, ?)",
                (token, role, int(user_id), exp, now),
            )
        if replace_existing:
            self._invalidate_user_sessions_cache()
        return token

    def revoke_user_sessions(
        self,
        role: str,
        user_id: int,
        except_token: Optional[str] = None,
    ) -> int:
        with self._write_lock, self._connect() as conn:
            if except_token:
                cur = conn.execute(
                    "DELETE FROM auth_sessions WHERE role = ? AND user_id = ? AND token != ?",
                    (role, int(user_id), except_token),
                )
            else:
                cur = conn.execute(
                    "DELETE FROM auth_sessions WHERE role = ? AND user_id = ?",
                    (role, int(user_id)),
                )
            removed = cur.rowcount
        if removed:
            self._invalidate_user_sessions_cache()
        return removed

    def get_session_user(self, token: Optional[str], expected_role: str) -> Optional[Dict[str, Any]]:
        if not token:
            return None
        now_ts = time.time()
        with self._cache_lock:
            cached = self._session_cache.get(token)
            if cached is not None:
                exp, user_obj = cached
                if exp > now_ts and user_obj.get("_role") == expected_role:
                    return user_obj
                self._session_cache.pop(token, None)

        with self._connect() as conn:
            row = conn.execute(
                "SELECT role, user_id, expires_at FROM auth_sessions WHERE token = ?",
                (token,),
            ).fetchone()
        if not row or row["role"] != expected_role or float(row["expires_at"]) <= now_ts:
            return None

        user = self.get_teacher_by_id(row["user_id"]) if expected_role == "teacher" else self.get_student_by_id(row["user_id"])
        if not user:
            return None
        user_with_role = {**user, "_role": expected_role}
        with self._cache_lock:
            self._session_cache[token] = (min(float(row["expires_at"]), now_ts + 300.0), user_with_role)
        return user_with_role

    def delete_session(self, token: Optional[str]) -> None:
        if not token:
            return
        with self._cache_lock:
            self._session_cache.pop(token, None)
        with self._write_lock, self._connect() as conn:
            conn.execute("DELETE FROM auth_sessions WHERE token = ?", (token,))

    def _invalidate_user_sessions_cache(self) -> None:
        with self._cache_lock:
            self._session_cache.clear()

    # ------------------------------------------------------------------
    # Lịch sử Giáo án riêng của từng Giảng viên
    # ------------------------------------------------------------------

    def save_teacher_lesson(
        self,
        *,
        thread_id: str,
        teacher_id: int,
        request_dict: Dict[str, Any],
        plan_dict: Dict[str, Any],
        critic_dict: Optional[Dict[str, Any]] = None,
        verification_list: Optional[List[Dict[str, Any]]] = None,
        iterations: int = 1,
    ) -> Dict[str, Any]:
        now = _utc_iso()
        target_bai = int(request_dict.get("target_bai") or 20)
        topic_name = str(request_dict.get("topic_name") or "").strip()
        if not topic_name:
            lesson = SyllabusRules.load().lesson(target_bai) or {}
            topic_name = lesson.get("title", "")
        scope_mode = str(request_dict.get("scope_mode") or "45m_theory")
        target_minutes = int(request_dict.get("target_minutes") or (90 if scope_mode == "90m_full" else 45))

        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO teacher_lessons (
                    thread_id, teacher_id, target_bai, topic_name, scope_mode, target_minutes,
                    request_json, plan_json, critic_json, verification_json, iterations, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(thread_id) DO UPDATE SET
                    plan_json = excluded.plan_json,
                    critic_json = excluded.critic_json,
                    verification_json = excluded.verification_json,
                    iterations = excluded.iterations,
                    updated_at = excluded.updated_at
                """,
                (
                    thread_id,
                    int(teacher_id),
                    target_bai,
                    topic_name,
                    scope_mode,
                    target_minutes,
                    json.dumps(request_dict, ensure_ascii=False, default=str),
                    json.dumps(plan_dict, ensure_ascii=False, default=str),
                    json.dumps(critic_dict or {}, ensure_ascii=False, default=str),
                    json.dumps(verification_list or [], ensure_ascii=False, default=str),
                    int(iterations),
                    now,
                    now,
                ),
            )
        return self.get_teacher_lesson(thread_id, teacher_id=teacher_id)

    def list_teacher_lessons(self, teacher_id: int, limit: int = 50) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT thread_id, teacher_id, target_bai, topic_name, scope_mode, target_minutes,
                       critic_json, iterations, created_at, updated_at
                FROM teacher_lessons
                WHERE teacher_id = ?
                ORDER BY updated_at DESC
                LIMIT ?
                """,
                (int(teacher_id), int(limit)),
            ).fetchall()
        out = []
        for r in rows:
            critic = json.loads(r["critic_json"] or "{}")
            out.append(
                {
                    "thread_id": r["thread_id"],
                    "target_bai": r["target_bai"],
                    "topic_name": r["topic_name"],
                    "scope_mode": r["scope_mode"],
                    "target_minutes": r["target_minutes"],
                    "is_passed": bool(critic.get("is_passed", True)),
                    "iterations": r["iterations"],
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                }
            )
        return out

    def get_teacher_lesson(self, thread_id: str, teacher_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            if teacher_id is not None:
                row = conn.execute(
                    "SELECT * FROM teacher_lessons WHERE thread_id = ? AND teacher_id = ?",
                    (thread_id, int(teacher_id)),
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM teacher_lessons WHERE thread_id = ?", (thread_id,)).fetchone()
        if not row:
            return None
        return {
            "thread_id": row["thread_id"],
            "teacher_id": row["teacher_id"],
            "target_bai": row["target_bai"],
            "topic_name": row["topic_name"],
            "scope_mode": row["scope_mode"],
            "target_minutes": row["target_minutes"],
            "request": json.loads(row["request_json"] or "{}"),
            "plan": json.loads(row["plan_json"] or "{}"),
            "critic_report": json.loads(row["critic_json"] or "{}") or None,
            "verification": json.loads(row["verification_json"] or "[]"),
            "iterations": row["iterations"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def delete_teacher_lesson(self, thread_id: str, teacher_id: int) -> bool:
        with self._write_lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM teacher_lessons WHERE thread_id = ? AND teacher_id = ?",
                (thread_id, int(teacher_id)),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Quản lý Lớp học & Tài khoản Học sinh / Sinh viên
    # ------------------------------------------------------------------

    def create_class(
        self,
        *,
        teacher_id: int,
        name: str,
        academic_year: str = "",
        description: str = "",
        force_pwd_change: bool = False,
        single_session: bool = False,
    ) -> Dict[str, Any]:
        clean_name = " ".join((name or "").strip().split())
        if not clean_name:
            raise ValueError("Tên lớp không được để trống.")
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            if conn.execute(
                "SELECT 1 FROM classes WHERE teacher_id = ? AND LOWER(name) = LOWER(?)",
                (int(teacher_id), clean_name),
            ).fetchone():
                raise ValueError(f"Lớp '{clean_name}' đã tồn tại trong tài khoản của bạn.")
            cur = conn.execute(
                """
                INSERT INTO classes (teacher_id, name, academic_year, description, force_pwd_change, single_session, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    int(teacher_id),
                    clean_name,
                    academic_year.strip(),
                    description.strip(),
                    1 if force_pwd_change else 0,
                    1 if single_session else 0,
                    now,
                ),
            )
            cid = int(cur.lastrowid)
        return self.get_class_by_id(cid, teacher_id=teacher_id)

    def update_class(
        self,
        class_id: int,
        teacher_id: int,
        *,
        name: Optional[str] = None,
        academic_year: Optional[str] = None,
        description: Optional[str] = None,
        force_pwd_change: Optional[bool] = None,
        single_session: Optional[bool] = None,
    ) -> Optional[Dict[str, Any]]:
        current = self.get_class_by_id(class_id, teacher_id=teacher_id)
        if not current:
            return None
        new_name = current["name"] if name is None else " ".join(name.strip().split())
        if not new_name:
            raise ValueError("Tên lớp không được để trống.")
        new_year = current["academic_year"] if academic_year is None else academic_year.strip()
        new_desc = current["description"] if description is None else description.strip()
        new_force = int(current["force_pwd_change"] if force_pwd_change is None else bool(force_pwd_change))
        new_single = int(current["single_session"] if single_session is None else bool(single_session))

        with self._write_lock, self._connect() as conn:
            if new_name.lower() != current["name"].lower() and conn.execute(
                "SELECT 1 FROM classes WHERE teacher_id = ? AND LOWER(name) = LOWER(?) AND id != ?",
                (int(teacher_id), new_name, int(class_id)),
            ).fetchone():
                raise ValueError(f"Lớp '{new_name}' đã tồn tại trong tài khoản của bạn.")
            conn.execute(
                """
                UPDATE classes
                SET name = ?, academic_year = ?, description = ?, force_pwd_change = ?, single_session = ?
                WHERE id = ? AND teacher_id = ?
                """,
                (new_name, new_year, new_desc, new_force, new_single, int(class_id), int(teacher_id)),
            )
            if new_name != current["name"]:
                conn.execute("UPDATE assignments SET class_name = ? WHERE class_id = ?", (new_name, int(class_id)))
        self._invalidate_cache()
        self._invalidate_user_sessions_cache()
        return self.get_class_by_id(class_id, teacher_id=teacher_id)

    def list_classes(self, teacher_id: int) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    c.*,
                    (
                        SELECT COUNT(DISTINCT s.id)
                        FROM students s
                        LEFT JOIN class_enrollments ce ON ce.student_id = s.id
                        WHERE s.class_id = c.id OR ce.class_id = c.id
                    ) AS n_students,
                    (SELECT COUNT(*) FROM assignments a WHERE a.class_id = c.id) AS n_assignments
                FROM classes c
                WHERE c.teacher_id = ?
                ORDER BY c.id DESC
                """,
                (int(teacher_id),),
            ).fetchall()
        return [
            {
                "id": r["id"],
                "teacher_id": r["teacher_id"],
                "name": r["name"],
                "academic_year": r["academic_year"],
                "description": r["description"],
                "force_pwd_change": bool(r["force_pwd_change"]),
                "single_session": bool(r["single_session"]),
                "n_students": int(r["n_students"] or 0),
                "n_assignments": int(r["n_assignments"] or 0),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def get_class_by_id(self, class_id: int, teacher_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            if teacher_id is not None:
                row = conn.execute(
                    "SELECT * FROM classes WHERE id = ? AND teacher_id = ?",
                    (int(class_id), int(teacher_id)),
                ).fetchone()
            else:
                row = conn.execute("SELECT * FROM classes WHERE id = ?", (int(class_id),)).fetchone()
            if not row:
                return None
            students = conn.execute(
                """
                SELECT DISTINCT s.id, s.class_id, s.student_code, s.full_name,
                                s.must_change_password, s.initial_password,
                                s.is_active, s.last_login_at, s.created_at
                FROM students s
                LEFT JOIN class_enrollments ce ON ce.student_id = s.id
                WHERE s.class_id = ? OR ce.class_id = ?
                ORDER BY s.student_code ASC
                """,
                (int(class_id), int(class_id)),
            ).fetchall()
            # Tra cứu thêm các lớp khác mà từng sinh viên đang tham gia
            other_map: Dict[int, List[str]] = {}
            if students:
                s_ids = [int(s["id"]) for s in students]
                placeholders = ",".join("?" for _ in s_ids)
                en_rows = conn.execute(
                    f"""
                    SELECT ce.student_id, c.name
                    FROM class_enrollments ce
                    JOIN classes c ON c.id = ce.class_id
                    WHERE ce.student_id IN ({placeholders}) AND ce.class_id != ?
                    ORDER BY c.name ASC
                    """,
                    (*s_ids, int(class_id)),
                ).fetchall()
                for er in en_rows:
                    other_map.setdefault(int(er["student_id"]), []).append(er["name"])
        return {
            "id": row["id"],
            "teacher_id": row["teacher_id"],
            "name": row["name"],
            "academic_year": row["academic_year"],
            "description": row["description"],
            "force_pwd_change": bool(row["force_pwd_change"]),
            "single_session": bool(row["single_session"]),
            "created_at": row["created_at"],
            "students": [
                {
                    "id": s["id"],
                    "class_id": s["class_id"],
                    "student_code": s["student_code"],
                    "full_name": s["full_name"],
                    "must_change_password": bool(s["must_change_password"]),
                    "initial_password": decrypt_initial_password(s["initial_password"]) if s["must_change_password"] else "",
                    "is_active": bool(s["is_active"]),
                    "last_login_at": s["last_login_at"] or "",
                    "other_classes": other_map.get(int(s["id"]), []),
                    "created_at": s["created_at"],
                }
                for s in students
            ],
        }

    def delete_class(self, class_id: int, teacher_id: int) -> bool:
        with self._write_lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM classes WHERE id = ? AND teacher_id = ?",
                (int(class_id), int(teacher_id)),
            ).fetchone()
            if not row:
                return False
            affected = conn.execute(
                """
                SELECT DISTINCT s.id, s.class_id
                FROM students s
                LEFT JOIN class_enrollments ce ON ce.student_id = s.id
                WHERE s.class_id = ? OR ce.class_id = ?
                """,
                (int(class_id), int(class_id)),
            ).fetchall()

            conn.execute("DELETE FROM class_enrollments WHERE class_id = ?", (int(class_id),))
            for st in affected:
                sid = int(st["id"])
                other = conn.execute(
                    "SELECT class_id FROM class_enrollments WHERE student_id = ? ORDER BY enrolled_at ASC LIMIT 1",
                    (sid,),
                ).fetchone()
                if other:
                    if int(st["class_id"]) == int(class_id):
                        conn.execute("UPDATE students SET class_id = ? WHERE id = ?", (int(other["class_id"]), sid))
                else:
                    conn.execute("DELETE FROM auth_sessions WHERE role = 'student' AND user_id = ?", (sid,))
                    conn.execute("DELETE FROM students WHERE id = ?", (sid,))

            conn.execute("DELETE FROM classes WHERE id = ? AND teacher_id = ?", (int(class_id), int(teacher_id)))
        self._invalidate_cache()
        self._invalidate_user_sessions_cache()
        return True

    @staticmethod
    def parse_roster_text(raw_text: str) -> List[Dict[str, Optional[str]]]:
        """Tách danh sách dán từ Excel/Google Sheets/CSV (phân cách bằng Tab, dấu phẩy hoặc chấm phẩy)."""
        entries: List[Dict[str, Optional[str]]] = []
        for raw_line in (raw_text or "").replace("\r\n", "\n").split("\n"):
            line = raw_line.strip()
            if not line:
                continue
            if "\t" in line:
                parts = [p.strip() for p in line.split("\t")]
            elif ";" in line:
                parts = [p.strip() for p in line.split(";")]
            elif "," in line:
                parts = [p.strip() for p in line.split(",")]
            else:
                parts = line.split(None, 1)
            if len(parts) < 2:
                continue
            code, name = parts[0].strip(), parts[1].strip()
            pwd = parts[2].strip() if len(parts) >= 3 and parts[2].strip() else None
            # Bỏ qua dòng tiêu đề phổ biến từ Excel/CSV
            if code.lower() in ("mã sv", "ma sv", "mssv", "student_code", "stt", "mã hs", "ma hs"):
                continue
            if code and name:
                entries.append({"student_code": code, "full_name": name, "password": pwd})
        return entries

    def import_students(
        self,
        *,
        class_id: int,
        teacher_id: int,
        entries: List[Dict[str, Optional[str]]],
        password_mode: str = "same_as_code",
        default_password: str = "",
    ) -> Dict[str, Any]:
        cls_obj = self.get_class_by_id(class_id, teacher_id=teacher_id)
        if not cls_obj:
            raise ValueError("Không tìm thấy lớp học.")
        if password_mode == "custom" and len((default_password or "").strip()) < 4:
            raise ValueError("Mật khẩu chung phải có tối thiểu 4 ký tự.")

        now = _utc_iso()
        created: List[Dict[str, Any]] = []
        updated: List[Dict[str, Any]] = []
        skipped: List[Dict[str, str]] = []

        with self._write_lock, self._connect() as conn:
            for item in entries:
                raw_code = " ".join(str(item.get("student_code") or "").strip().split())
                full_name = " ".join(str(item.get("full_name") or "").strip().split())
                if not raw_code or not full_name:
                    continue
                norm = _norm_student_code(raw_code)
                existing = conn.execute("SELECT * FROM students WHERE student_code_norm = ?", (norm,)).fetchone()
                if existing:
                    if int(existing["teacher_id"]) != int(teacher_id):
                        skipped.append({"student_code": raw_code, "reason": "Mã SV đã thuộc tài khoản giảng viên khác"})
                        continue
                    # Cập nhật họ tên & GHI DANH THÊM vào lớp mới (không xoá sinh viên khỏi lớp cũ!)
                    conn.execute(
                        "UPDATE students SET student_code = ?, full_name = ? WHERE id = ?",
                        (raw_code, full_name, int(existing["id"])),
                    )
                    conn.execute(
                        "INSERT OR IGNORE INTO class_enrollments (student_id, class_id, enrolled_at) VALUES (?, ?, ?)",
                        (int(existing["id"]), int(class_id), now),
                    )
                    updated.append({"id": existing["id"], "student_code": raw_code, "full_name": full_name})
                    continue

                explicit_pwd = (item.get("password") or "").strip()
                if explicit_pwd:
                    plain_pwd = explicit_pwd
                elif password_mode == "custom":
                    plain_pwd = default_password.strip()
                elif password_mode == "random":
                    plain_pwd = generate_student_password(6)
                else:
                    plain_pwd = raw_code

                cur = conn.execute(
                    """
                    INSERT INTO students (
                        class_id, teacher_id, student_code_norm, student_code, full_name,
                        password_hash, must_change_password, initial_password, is_active, last_login_at, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, 1, '', ?)
                    """,
                    (
                        int(class_id),
                        int(teacher_id),
                        norm,
                        raw_code,
                        full_name,
                        hash_password(plain_pwd),
                        encrypt_initial_password(plain_pwd),
                        now,
                    ),
                )
                new_sid = int(cur.lastrowid)
                conn.execute(
                    "INSERT OR IGNORE INTO class_enrollments (student_id, class_id, enrolled_at) VALUES (?, ?, ?)",
                    (new_sid, int(class_id), now),
                )
                created.append(
                    {
                        "id": new_sid,
                        "student_code": raw_code,
                        "full_name": full_name,
                        "initial_password": plain_pwd,
                    }
                )
        self._invalidate_user_sessions_cache()
        return {
            "class": self.get_class_by_id(class_id, teacher_id=teacher_id),
            "created": created,
            "updated": updated,
            "skipped": skipped,
        }

    def update_student(
        self,
        student_id: int,
        teacher_id: int,
        *,
        student_code: Optional[str] = None,
        full_name: Optional[str] = None,
        is_active: Optional[bool] = None,
        class_id: Optional[int] = None,
        add_class_id: Optional[int] = None,
        clear_initial_password: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """Cập nhật thông tin sinh viên, đồng bộ lịch sử bài nộp khi đổi Mã SV/Họ tên, khoá/mở TK, chuyển/thêm lớp."""
        with self._write_lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM students WHERE id = ? AND teacher_id = ?",
                (int(student_id), int(teacher_id)),
            ).fetchone()
            if not row:
                return None

            old_norm = row["student_code_norm"]
            new_code = row["student_code"] if student_code is None else " ".join(student_code.strip().split())
            new_norm = _norm_student_code(new_code)
            if not new_code:
                raise ValueError("Mã sinh viên không được để trống.")
            if new_norm != old_norm and conn.execute(
                "SELECT 1 FROM students WHERE student_code_norm = ? AND id != ?",
                (new_norm, int(student_id)),
            ).fetchone():
                raise ValueError(f"Mã sinh viên '{new_code}' đã tồn tại trên hệ thống.")

            new_name = row["full_name"] if full_name is None else " ".join(full_name.strip().split())
            if not new_name:
                raise ValueError("Họ và tên sinh viên không được để trống.")

            new_active = int(row["is_active"]) if is_active is None else (1 if is_active else 0)
            new_primary_class = int(row["class_id"])
            if class_id is not None:
                c_ok = conn.execute(
                    "SELECT id FROM classes WHERE id = ? AND teacher_id = ?",
                    (int(class_id), int(teacher_id)),
                ).fetchone()
                if not c_ok:
                    raise ValueError("Không tìm thấy lớp đích thuộc quyền quản lý của bạn.")
                new_primary_class = int(class_id)
                conn.execute(
                    "INSERT OR IGNORE INTO class_enrollments (student_id, class_id, enrolled_at) VALUES (?, ?, ?)",
                    (int(student_id), new_primary_class, _utc_iso()),
                )

            if add_class_id is not None:
                a_ok = conn.execute(
                    "SELECT id FROM classes WHERE id = ? AND teacher_id = ?",
                    (int(add_class_id), int(teacher_id)),
                ).fetchone()
                if not a_ok:
                    raise ValueError("Không tìm thấy lớp cần ghi danh thêm.")
                conn.execute(
                    "INSERT OR IGNORE INTO class_enrollments (student_id, class_id, enrolled_at) VALUES (?, ?, ?)",
                    (int(student_id), int(add_class_id), _utc_iso()),
                )

            new_init_pwd = "" if clear_initial_password else (row["initial_password"] or "")
            conn.execute(
                """
                UPDATE students
                SET student_code = ?, student_code_norm = ?, full_name = ?,
                    is_active = ?, class_id = ?, initial_password = ?
                WHERE id = ? AND teacher_id = ?
                """,
                (new_code, new_norm, new_name, new_active, new_primary_class, new_init_pwd, int(student_id), int(teacher_id)),
            )

            # Đồng bộ lịch sử bài nộp, tiến độ & câu hỏi để không bao giờ mất điểm khi sửa Mã SV / Họ tên
            if new_norm != old_norm or new_name != row["full_name"] or new_code != row["student_code"]:
                # Tránh xung đột khoá chính trên `student_progress` nếu có dòng trùng
                if new_norm != old_norm:
                    conn.execute(
                        """
                        UPDATE OR IGNORE student_progress
                        SET student_code = ?, student_code_norm = ?, student_name = ?, student_id = ?
                        WHERE (student_id = ? OR student_code_norm = ?)
                          AND assignment_id IN (SELECT id FROM assignments WHERE owner_teacher_id = ?)
                        """,
                        (new_code, new_norm, new_name, int(student_id), int(student_id), old_norm, int(teacher_id)),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE student_progress
                        SET student_code = ?, student_name = ?, student_id = ?
                        WHERE (student_id = ? OR student_code_norm = ?)
                          AND assignment_id IN (SELECT id FROM assignments WHERE owner_teacher_id = ?)
                        """,
                        (new_code, new_name, int(student_id), int(student_id), old_norm, int(teacher_id)),
                    )
                conn.execute(
                    """
                    UPDATE submissions
                    SET student_code = ?, student_code_norm = ?, student_name = ?, student_id = ?
                    WHERE (student_id = ? OR student_code_norm = ?)
                      AND assignment_id IN (SELECT id FROM assignments WHERE owner_teacher_id = ?)
                    """,
                    (new_code, new_norm, new_name, int(student_id), int(student_id), old_norm, int(teacher_id)),
                )
                conn.execute(
                    """
                    UPDATE student_questions
                    SET student_code = ?, student_code_norm = ?, student_name = ?, student_id = ?
                    WHERE (student_id = ? OR student_code_norm = ?)
                      AND assignment_id IN (SELECT id FROM assignments WHERE owner_teacher_id = ?)
                    """,
                    (new_code, new_norm, new_name, int(student_id), int(student_id), old_norm, int(teacher_id)),
                )

            # Khoá tài khoản -> thu hồi ngay lập tức toàn bộ phiên đăng nhập đang mở
            if new_active == 0:
                conn.execute("DELETE FROM auth_sessions WHERE role = 'student' AND user_id = ?", (int(student_id),))

        self._invalidate_user_sessions_cache()
        return self.get_student_by_id(student_id)

    def delete_student(self, student_id: int, teacher_id: int, class_id: Optional[int] = None) -> bool:
        with self._write_lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id, class_id FROM students WHERE id = ? AND teacher_id = ?",
                (int(student_id), int(teacher_id)),
            ).fetchone()
            if not row:
                return False

            if class_id is not None:
                conn.execute(
                    "DELETE FROM class_enrollments WHERE student_id = ? AND class_id = ?",
                    (int(student_id), int(class_id)),
                )
                remaining = conn.execute(
                    "SELECT class_id FROM class_enrollments WHERE student_id = ? ORDER BY enrolled_at ASC LIMIT 1",
                    (int(student_id),),
                ).fetchone()
                if remaining:
                    if int(row["class_id"]) == int(class_id):
                        conn.execute(
                            "UPDATE students SET class_id = ? WHERE id = ?",
                            (int(remaining["class_id"]), int(student_id)),
                        )
                    self._invalidate_user_sessions_cache()
                    return True

            cur = conn.execute("DELETE FROM students WHERE id = ? AND teacher_id = ?", (int(student_id), int(teacher_id)))
            deleted = cur.rowcount > 0
            if deleted:
                conn.execute("DELETE FROM auth_sessions WHERE role = 'student' AND user_id = ?", (int(student_id),))
        if deleted:
            self._invalidate_user_sessions_cache()
        return deleted

    def reset_student_password(self, student_id: int, teacher_id: int, new_password: Optional[str] = None) -> Optional[Dict[str, Any]]:
        with self._write_lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id, student_code, full_name FROM students WHERE id = ? AND teacher_id = ?",
                (int(student_id), int(teacher_id)),
            ).fetchone()
            if not row:
                return None
            plain = (new_password or "").strip() or generate_student_password(6)
            conn.execute(
                "UPDATE students SET password_hash = ?, must_change_password = 1, initial_password = ? WHERE id = ?",
                (hash_password(plain), encrypt_initial_password(plain), int(student_id)),
            )
            conn.execute("DELETE FROM auth_sessions WHERE role = 'student' AND user_id = ?", (int(student_id),))
        self._invalidate_user_sessions_cache()
        return {"id": row["id"], "student_code": row["student_code"], "full_name": row["full_name"], "new_password": plain}

    def get_student_by_id(self, student_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT s.id, s.class_id, s.teacher_id, s.student_code, s.full_name,
                       s.must_change_password, s.is_active, s.last_login_at, s.created_at,
                       c.name AS class_name, c.force_pwd_change, c.single_session
                FROM students s
                JOIN classes c ON c.id = s.class_id
                WHERE s.id = ?
                """,
                (int(student_id),),
            ).fetchone()
            if not row:
                return None
            cls_rows = conn.execute(
                """
                SELECT DISTINCT c.id, c.name, c.force_pwd_change, c.single_session
                FROM classes c
                LEFT JOIN class_enrollments ce ON ce.class_id = c.id
                WHERE ce.student_id = ? OR c.id = ?
                ORDER BY c.name ASC
                """,
                (int(student_id), int(row["class_id"])),
            ).fetchall()
        class_ids = [int(r["id"]) for r in cls_rows]
        class_names = [r["name"] for r in cls_rows]
        force_pwd = any(bool(r["force_pwd_change"]) for r in cls_rows)
        single_sess = any(bool(r["single_session"]) for r in cls_rows)
        return {
            "id": row["id"],
            "class_id": row["class_id"],
            "class_name": row["class_name"],
            "class_ids": class_ids,
            "class_names": class_names,
            "teacher_id": row["teacher_id"],
            "student_code": row["student_code"],
            "full_name": row["full_name"],
            "must_change_password": bool(row["must_change_password"]),
            "is_active": bool(row["is_active"]),
            "last_login_at": row["last_login_at"] or "",
            "force_pwd_change": force_pwd,
            "single_session": single_sess,
            "created_at": row["created_at"],
        }

    def check_student_login(self, student_code: str, password: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        """Kiểm tra đăng nhập sinh viên -> `(student_dict, None)` hoặc `(None, 'invalid' | 'locked')`."""
        norm = _norm_student_code(student_code)
        if not norm:
            return None, "invalid"
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM students WHERE student_code_norm = ?", (norm,)).fetchone()
        if not row or not verify_password(password, row["password_hash"]):
            return None, "invalid"
        if not bool(row["is_active"]):
            return None, "locked"
        now = _utc_iso()
        with self._write_lock, self._connect() as conn:
            conn.execute("UPDATE students SET last_login_at = ? WHERE id = ?", (now, int(row["id"])))
        self._invalidate_user_sessions_cache()
        return self.get_student_by_id(row["id"]), None

    def authenticate_student(self, student_code: str, password: str) -> Optional[Dict[str, Any]]:
        st, _ = self.check_student_login(student_code, password)
        return st

    def change_student_password(
        self,
        student_id: int,
        old_password: str,
        new_password: str,
        except_token: Optional[str] = None,
    ) -> bool:
        with self._write_lock, self._connect() as conn:
            row = conn.execute("SELECT password_hash FROM students WHERE id = ?", (int(student_id),)).fetchone()
            if not row or not verify_password(old_password, row["password_hash"]):
                return False
            conn.execute(
                "UPDATE students SET password_hash = ?, must_change_password = 0, initial_password = '' WHERE id = ?",
                (hash_password(new_password), int(student_id)),
            )
            # Thu hồi mọi phiên đăng nhập cũ ở thiết bị khác (giữ lại đúng phiên đang thao tác nếu có)
            if except_token:
                conn.execute(
                    "DELETE FROM auth_sessions WHERE role = 'student' AND user_id = ? AND token != ?",
                    (int(student_id), except_token),
                )
            else:
                conn.execute(
                    "DELETE FROM auth_sessions WHERE role = 'student' AND user_id = ?",
                    (int(student_id),),
                )
        self._invalidate_user_sessions_cache()
        return True

    def list_assignments_for_student(self, student: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Lấy tất cả đợt bài tập gắn với mọi lớp của sinh viên (kèm tiến độ đã làm của riêng sinh viên đó)."""
        norm = _norm_student_code(student["student_code"])
        class_ids = [int(cid) for cid in (student.get("class_ids") or [student["class_id"]]) if cid is not None]
        if not class_ids:
            return []
        placeholders = ",".join("?" for _ in class_ids)
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT a.*
                FROM assignments a
                WHERE a.class_id IN ({placeholders})
                ORDER BY CASE WHEN a.status = 'open' THEN 0 ELSE 1 END, a.id DESC
                """,
                tuple(class_ids),
            ).fetchall()
            out = []
            for r in rows:
                ws = json.loads(r["worksheets_json"] or "[]")
                progs = conn.execute(
                    "SELECT worksheet_index, best_score, submit_count FROM student_progress WHERE assignment_id = ? AND student_code_norm = ?",
                    (int(r["id"]), norm),
                ).fetchall()
                completed = sum(1 for p in progs if p["best_score"] is not None)
                scores = [float(p["best_score"]) for p in progs if p["best_score"] is not None]
                avg = round(sum(scores) / len(ws), 2) if ws and scores else None
                out.append(
                    {
                        "id": r["id"],
                        "code": r["code"],
                        "title": r["title"],
                        "class_name": r["class_name"],
                        "target_bai": r["target_bai"],
                        "topic_name": r["topic_name"],
                        "status": r["status"],
                        "due_at": r["due_at"],
                        "created_at": r["created_at"],
                        "n_worksheets": len(ws),
                        "completed_worksheets": completed,
                        "average_score": avg,
                    }
                )
        return out

    # ------------------------------------------------------------------
    # Lịch trình giảng dạy & Sự kiện nổi bật (tách riêng từng Giảng viên)
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "teacher_id": row["teacher_id"],
            "title": row["title"],
            "event_date": row["event_date"],
            "start_time": row["start_time"],
            "end_time": row["end_time"],
            "event_type": row["event_type"],
            "class_id": row["class_id"],
            "class_name": row["class_name"],
            "target_bai": row["target_bai"],
            "location": row["location"],
            "notes": row["notes"],
            "is_highlighted": bool(row["is_highlighted"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _clean_hhmm(value: str) -> str:
        raw = (value or "").strip()
        if not raw:
            return ""
        if not re.match(r"^([01]\d|2[0-3]):[0-5]\d$", raw):
            raise ValueError("Giờ phải đúng định dạng HH:MM (ví dụ 07:30 hoặc 14:00).")
        return raw

    def create_teacher_events(
        self,
        *,
        teacher_id: int,
        title: str,
        event_date: str,
        start_time: str = "",
        end_time: str = "",
        event_type: str = "teaching",
        class_id: Optional[int] = None,
        class_name: str = "",
        target_bai: Optional[int] = None,
        location: str = "",
        notes: str = "",
        is_highlighted: bool = False,
        repeat_weeks: int = 1,
    ) -> List[Dict[str, Any]]:
        from datetime import date, timedelta

        clean_title = " ".join((title or "").strip().split())
        if not clean_title:
            raise ValueError("Tiêu đề sự kiện không được để trống.")
        try:
            base_date = date.fromisoformat(event_date.strip())
        except ValueError as exc:
            raise ValueError("Ngày sự kiện không hợp lệ (cần dạng YYYY-MM-DD).") from exc

        st = self._clean_hhmm(start_time)
        et = self._clean_hhmm(end_time)
        if st and et and et < st:
            raise ValueError("Giờ kết thúc phải sau hoặc bằng giờ bắt đầu.")

        resolved_class_id = None
        resolved_class_name = (class_name or "").strip()
        if class_id is not None:
            cls_obj = self.get_class_by_id(int(class_id), teacher_id=teacher_id)
            if not cls_obj:
                raise ValueError("Lớp học được chọn không tồn tại trong tài khoản của bạn.")
            resolved_class_id = int(cls_obj["id"])
            resolved_class_name = resolved_class_name or cls_obj["name"]

        weeks = max(1, min(int(repeat_weeks or 1), 16))
        now = _utc_iso()
        created_ids: List[int] = []
        with self._write_lock, self._connect() as conn:
            for w in range(weeks):
                ev_day = (base_date + timedelta(days=7 * w)).isoformat()
                cur = conn.execute(
                    """
                    INSERT INTO teacher_events (
                        teacher_id, title, event_date, start_time, end_time, event_type,
                        class_id, class_name, target_bai, location, notes, is_highlighted,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(teacher_id),
                        clean_title,
                        ev_day,
                        st,
                        et,
                        event_type,
                        resolved_class_id,
                        resolved_class_name,
                        int(target_bai) if target_bai is not None else None,
                        (location or "").strip(),
                        (notes or "").strip(),
                        1 if is_highlighted else 0,
                        now,
                        now,
                    ),
                )
                created_ids.append(int(cur.lastrowid))
        return [ev for eid in created_ids if (ev := self.get_teacher_event(eid, teacher_id=teacher_id))]

    def list_teacher_events(
        self,
        teacher_id: int,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses = ["teacher_id = ?"]
        params: List[Any] = [int(teacher_id)]
        if start_date:
            clauses.append("event_date >= ?")
            params.append(start_date.strip())
        if end_date:
            clauses.append("event_date <= ?")
            params.append(end_date.strip())
        sql = f"SELECT * FROM teacher_events WHERE {' AND '.join(clauses)} ORDER BY event_date ASC, start_time ASC, id ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_event(r) for r in rows]

    def get_teacher_event(self, event_id: int, teacher_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM teacher_events WHERE id = ? AND teacher_id = ?",
                (int(event_id), int(teacher_id)),
            ).fetchone()
        return self._row_to_event(row) if row else None

    def update_teacher_event(
        self,
        event_id: int,
        teacher_id: int,
        *,
        title: Optional[str] = None,
        event_date: Optional[str] = None,
        start_time: Optional[str] = None,
        end_time: Optional[str] = None,
        event_type: Optional[str] = None,
        class_id: Optional[int] = None,
        class_name: Optional[str] = None,
        target_bai: Optional[int] = None,
        location: Optional[str] = None,
        notes: Optional[str] = None,
        is_highlighted: Optional[bool] = None,
        clear_class: bool = False,
        clear_bai: bool = False,
    ) -> Optional[Dict[str, Any]]:
        from datetime import date

        existing = self.get_teacher_event(event_id, teacher_id=teacher_id)
        if not existing:
            return None

        new_title = " ".join(title.strip().split()) if title is not None else existing["title"]
        if not new_title:
            raise ValueError("Tiêu đề sự kiện không được để trống.")
        new_date = existing["event_date"]
        if event_date is not None:
            try:
                new_date = date.fromisoformat(event_date.strip()).isoformat()
            except ValueError as exc:
                raise ValueError("Ngày sự kiện không hợp lệ (cần dạng YYYY-MM-DD).") from exc

        new_st = self._clean_hhmm(start_time) if start_time is not None else existing["start_time"]
        new_et = self._clean_hhmm(end_time) if end_time is not None else existing["end_time"]
        if new_st and new_et and new_et < new_st:
            raise ValueError("Giờ kết thúc phải sau hoặc bằng giờ bắt đầu.")

        new_type = event_type if event_type is not None else existing["event_type"]
        new_class_id = existing["class_id"]
        new_class_name = existing["class_name"]
        if clear_class:
            new_class_id = None
            new_class_name = (class_name or "").strip() if class_name is not None else ""
        elif class_id is not None:
            cls_obj = self.get_class_by_id(int(class_id), teacher_id=teacher_id)
            if not cls_obj:
                raise ValueError("Lớp học được chọn không tồn tại trong tài khoản của bạn.")
            new_class_id = int(cls_obj["id"])
            new_class_name = (class_name.strip() if class_name is not None and class_name.strip() else cls_obj["name"])
        elif class_name is not None:
            new_class_name = class_name.strip()

        new_bai = None if clear_bai else (int(target_bai) if target_bai is not None else existing["target_bai"])
        new_loc = location.strip() if location is not None else existing["location"]
        new_notes = notes.strip() if notes is not None else existing["notes"]
        new_hl = (1 if is_highlighted else 0) if is_highlighted is not None else (1 if existing["is_highlighted"] else 0)
        now = _utc_iso()

        with self._write_lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE teacher_events
                SET title = ?, event_date = ?, start_time = ?, end_time = ?, event_type = ?,
                    class_id = ?, class_name = ?, target_bai = ?, location = ?, notes = ?,
                    is_highlighted = ?, updated_at = ?
                WHERE id = ? AND teacher_id = ?
                """,
                (
                    new_title,
                    new_date,
                    new_st,
                    new_et,
                    new_type,
                    new_class_id,
                    new_class_name,
                    new_bai,
                    new_loc,
                    new_notes,
                    new_hl,
                    now,
                    int(event_id),
                    int(teacher_id),
                ),
            )
        return self.get_teacher_event(event_id, teacher_id=teacher_id)

    def delete_teacher_event(self, event_id: int, teacher_id: int) -> bool:
        with self._write_lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM teacher_events WHERE id = ? AND teacher_id = ?",
                (int(event_id), int(teacher_id)),
            )
            return cur.rowcount > 0

    # ------------------------------------------------------------------
    # Hồ sơ phân hoá lớp mẫu (Class Differentiation Profiles) & Kiểm tra trùng bài
    # ------------------------------------------------------------------

    _DEFAULT_CLASS_PROFILES = (
        ("10A1 — Đại trà", "10", 0.30, 0.50, 0.20, "Phòng máy 1 HS/1 máy, có máy chiếu", "Lớp đại trà cân bằng 3 nhóm trình độ", 1),
        ("10A3 — Cần tăng hỗ trợ", "10", 0.55, 0.35, 0.10, "Phòng máy 2 HS/1 máy, ưu tiên ví dụ mẫu & bảng trace", "Lớp nhiều học sinh cần củng cố nền tảng", 0),
        ("10Chuyên — Nâng cao", "10", 0.15, 0.40, 0.45, "Phòng máy 1 HS/1 máy, tăng bài biên & tối ưu thuật toán", "Lớp mũi nhọn / khá giỏi", 0),
    )

    @staticmethod
    def _row_to_class_profile(row: sqlite3.Row) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "owner_teacher_id": row["owner_teacher_id"],
            "name": row["name"],
            "grade": row["grade"],
            "basic_ratio": float(row["basic_ratio"]),
            "standard_ratio": float(row["standard_ratio"]),
            "advanced_ratio": float(row["advanced_ratio"]),
            "lab_constraints": row["lab_constraints"],
            "notes": row["notes"],
            "is_default": bool(row["is_default"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _ensure_default_profiles(self, owner_teacher_id: Optional[int]) -> None:
        with self._write_lock, self._connect() as conn:
            if owner_teacher_id is None:
                existing = conn.execute(
                    "SELECT COUNT(*) FROM class_profiles WHERE owner_teacher_id IS NULL"
                ).fetchone()[0]
            else:
                existing = conn.execute(
                    "SELECT COUNT(*) FROM class_profiles WHERE owner_teacher_id = ?",
                    (int(owner_teacher_id),),
                ).fetchone()[0]
            if existing > 0:
                return
            now = _utc_iso()
            for name, grade, b, s, a, lab, notes, is_def in self._DEFAULT_CLASS_PROFILES:
                pid = f"prof_{secrets.token_hex(5)}"
                conn.execute(
                    """
                    INSERT INTO class_profiles (
                        id, owner_teacher_id, name, grade,
                        basic_ratio, standard_ratio, advanced_ratio,
                        lab_constraints, notes, is_default, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (pid, owner_teacher_id, name, grade, b, s, a, lab, notes, is_def, now, now),
                )

    def list_class_profiles(self, owner_teacher_id: Optional[int] = None) -> List[Dict[str, Any]]:
        self._ensure_default_profiles(owner_teacher_id)
        with self._connect() as conn:
            if owner_teacher_id is None:
                rows = conn.execute(
                    "SELECT * FROM class_profiles WHERE owner_teacher_id IS NULL ORDER BY is_default DESC, name ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM class_profiles WHERE owner_teacher_id = ? ORDER BY is_default DESC, name ASC",
                    (int(owner_teacher_id),),
                ).fetchall()
        return [self._row_to_class_profile(r) for r in rows]

    def get_class_profile(self, profile_id: str, owner_teacher_id: Optional[int] = None) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            if owner_teacher_id is None:
                row = conn.execute(
                    "SELECT * FROM class_profiles WHERE id = ? AND owner_teacher_id IS NULL",
                    (profile_id,),
                ).fetchone()
            else:
                row = conn.execute(
                    "SELECT * FROM class_profiles WHERE id = ? AND owner_teacher_id = ?",
                    (profile_id, int(owner_teacher_id)),
                ).fetchone()
        return self._row_to_class_profile(row) if row else None

    def create_class_profile(
        self,
        data: Dict[str, Any],
        *,
        owner_teacher_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        name = " ".join(str(data.get("name") or "").strip().split())
        if not name:
            raise ValueError("Tên hồ sơ lớp không được để trống.")
        pid = f"prof_{secrets.token_hex(5)}"
        now = _utc_iso()
        is_default = 1 if data.get("is_default") else 0
        with self._write_lock, self._connect() as conn:
            if is_default:
                if owner_teacher_id is None:
                    conn.execute("UPDATE class_profiles SET is_default = 0 WHERE owner_teacher_id IS NULL")
                else:
                    conn.execute(
                        "UPDATE class_profiles SET is_default = 0 WHERE owner_teacher_id = ?",
                        (int(owner_teacher_id),),
                    )
            conn.execute(
                """
                INSERT INTO class_profiles (
                    id, owner_teacher_id, name, grade,
                    basic_ratio, standard_ratio, advanced_ratio,
                    lab_constraints, notes, is_default, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    owner_teacher_id,
                    name,
                    str(data.get("grade") or "10").strip()[:20],
                    float(data.get("basic_ratio", 0.3)),
                    float(data.get("standard_ratio", 0.5)),
                    float(data.get("advanced_ratio", 0.2)),
                    str(data.get("lab_constraints") or "").strip()[:300],
                    str(data.get("notes") or "").strip()[:500],
                    is_default,
                    now,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM class_profiles WHERE id = ?", (pid,)).fetchone()
        return self._row_to_class_profile(row)

    def update_class_profile(
        self,
        profile_id: str,
        patch: Dict[str, Any],
        *,
        owner_teacher_id: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        cur = self.get_class_profile(profile_id, owner_teacher_id=owner_teacher_id)
        if not cur:
            return None
        allowed = ("name", "grade", "basic_ratio", "standard_ratio", "advanced_ratio", "lab_constraints", "notes", "is_default")
        fields: List[str] = []
        vals: List[Any] = []
        with self._write_lock, self._connect() as conn:
            if patch.get("is_default"):
                if owner_teacher_id is None:
                    conn.execute("UPDATE class_profiles SET is_default = 0 WHERE owner_teacher_id IS NULL")
                else:
                    conn.execute(
                        "UPDATE class_profiles SET is_default = 0 WHERE owner_teacher_id = ?",
                        (int(owner_teacher_id),),
                    )
            for k in allowed:
                if k in patch and patch[k] is not None:
                    v = patch[k]
                    if k == "name":
                        v = " ".join(str(v).strip().split())
                        if not v:
                            raise ValueError("Tên hồ sơ lớp không được để trống.")
                    elif k == "is_default":
                        v = 1 if v else 0
                    fields.append(f"{k} = ?")
                    vals.append(v)
            if not fields:
                return cur
            fields.append("updated_at = ?")
            vals.append(_utc_iso())
            vals.append(profile_id)
            conn.execute(f"UPDATE class_profiles SET {', '.join(fields)} WHERE id = ?", vals)
            row = conn.execute("SELECT * FROM class_profiles WHERE id = ?", (profile_id,)).fetchone()
        return self._row_to_class_profile(row) if row else None

    def delete_class_profile(self, profile_id: str, *, owner_teacher_id: Optional[int] = None) -> bool:
        with self._write_lock, self._connect() as conn:
            if owner_teacher_id is None:
                cur = conn.execute(
                    "DELETE FROM class_profiles WHERE id = ? AND owner_teacher_id IS NULL",
                    (profile_id,),
                )
            else:
                cur = conn.execute(
                    "DELETE FROM class_profiles WHERE id = ? AND owner_teacher_id = ?",
                    (profile_id, int(owner_teacher_id)),
                )
            return cur.rowcount > 0

    def check_existing_lessons(
        self,
        *,
        teacher_id: Optional[int],
        bai_so: int,
        class_profile_name: str = "",
        scope_mode: str = "",
    ) -> Dict[str, Any]:
        if teacher_id is None:
            return {"exists": False, "count": 0, "items": []}
        with self._connect() as conn:
            clauses = ["teacher_id = ?", "target_bai = ?"]
            params: List[Any] = [int(teacher_id), int(bai_so)]
            if scope_mode:
                clauses.append("scope_mode = ?")
                params.append(scope_mode)
            rows = conn.execute(
                f"SELECT thread_id, target_bai, topic_name, scope_mode, target_minutes, request_json, updated_at "
                f"FROM teacher_lessons WHERE {' AND '.join(clauses)} ORDER BY updated_at DESC LIMIT 10",
                params,
            ).fetchall()
        items: List[Dict[str, Any]] = []
        for r in rows:
            req_d = json.loads(r["request_json"] or "{}")
            prof = str(req_d.get("class_profile_name") or "")
            if class_profile_name and prof and prof.lower() != class_profile_name.strip().lower():
                continue
            items.append({
                "thread_id": r["thread_id"],
                "target_bai": r["target_bai"],
                "topic_name": r["topic_name"],
                "scope_mode": r["scope_mode"],
                "target_minutes": r["target_minutes"],
                "class_profile_name": prof,
                "updated_at": r["updated_at"],
            })
        return {"exists": bool(items), "count": len(items), "items": items}
