"""Lightweight SQLite persistence for the teacher-focused Multi-Agent lesson planning workspace."""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.tools.ast_guard import ROOT
from src.tools.bloom_metrics import compute_target_bloom_distribution

DEFAULT_DB_PATH = ROOT / "data" / "workspace.sqlite"

DEFAULT_CLASS_PROFILES = [
    {
        "name": "10A1 — Đại trà",
        "grade": "10",
        "basic_ratio": 0.30,
        "standard_ratio": 0.50,
        "advanced_ratio": 0.20,
        "lab_constraints": "Phòng máy 2 HS/1 máy, có máy chiếu",
        "notes": "Cân bằng giữa hướng dẫn mẫu và thực hành độc lập.",
        "is_default": 1,
    },
    {
        "name": "10A3 — Cần tăng hỗ trợ",
        "grade": "10",
        "basic_ratio": 0.55,
        "standard_ratio": 0.35,
        "advanced_ratio": 0.10,
        "lab_constraints": "Phòng máy 2 HS/1 máy, cần in code mẫu",
        "notes": "Ưu tiên bảng chạy tay (trace), gợi ý từng bước và điền khuyết.",
        "is_default": 0,
    },
    {
        "name": "10Chuyên — Nâng cao",
        "grade": "10",
        "basic_ratio": 0.10,
        "standard_ratio": 0.40,
        "advanced_ratio": 0.50,
        "lab_constraints": "Phòng máy 1 HS/1 máy",
        "notes": "Rút gọn làm mẫu, tập trung phân tích trường hợp biên, tối ưu và sáng tạo.",
        "is_default": 0,
    },
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class WorkspaceStore:
    """Thread-safe SQLite store backing lesson history/versioning, profiles, AI logs, chat, and DOCX settings."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()
        self._seed_defaults()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS lesson_history (
                    id TEXT PRIMARY KEY,
                    thread_id TEXT UNIQUE NOT NULL,
                    bai_so INTEGER NOT NULL,
                    lesson_title TEXT NOT NULL,
                    class_profile_name TEXT NOT NULL DEFAULT '',
                    scope_mode TEXT NOT NULL,
                    lesson_mode TEXT NOT NULL DEFAULT 'programming',
                    version INTEGER NOT NULL DEFAULT 1,
                    status TEXT NOT NULL DEFAULT 'WARN',
                    bloom_alignment REAL NOT NULL DEFAULT 0.0,
                    yccd_coverage REAL NOT NULL DEFAULT 0.0,
                    faithfulness REAL NOT NULL DEFAULT 0.0,
                    iterations INTEGER NOT NULL DEFAULT 1,
                    plan_json TEXT NOT NULL,
                    critic_json TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    verification_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_lesson_bai_profile
                    ON lesson_history(bai_so, class_profile_name, scope_mode);

                CREATE TABLE IF NOT EXISTS class_profiles (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    grade TEXT NOT NULL DEFAULT '10',
                    basic_ratio REAL NOT NULL,
                    standard_ratio REAL NOT NULL,
                    advanced_ratio REAL NOT NULL,
                    lab_constraints TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    is_default INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS ai_task_logs (
                    id TEXT PRIMARY KEY,
                    task_type TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    status TEXT NOT NULL,
                    latency_ms INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chat_threads (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    target_bai INTEGER NOT NULL DEFAULT 20,
                    messages_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS teacher_settings (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    school_name TEXT NOT NULL DEFAULT '',
                    department_name TEXT NOT NULL DEFAULT 'Tin học',
                    teacher_name TEXT NOT NULL DEFAULT ''
                );
                """
            )
            self._conn.commit()

    def _seed_defaults(self) -> None:
        with self._lock:
            row = self._conn.execute("SELECT COUNT(*) FROM class_profiles").fetchone()
            if row and row[0] == 0:
                now = _now_iso()
                for p in DEFAULT_CLASS_PROFILES:
                    self._conn.execute(
                        """
                        INSERT INTO class_profiles
                            (id, name, grade, basic_ratio, standard_ratio, advanced_ratio, lab_constraints, notes, is_default, updated_at)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            f"prof_{uuid.uuid4().hex[:8]}",
                            p["name"],
                            p["grade"],
                            p["basic_ratio"],
                            p["standard_ratio"],
                            p["advanced_ratio"],
                            p["lab_constraints"],
                            p["notes"],
                            p["is_default"],
                            now,
                        ),
                    )
            self._conn.execute(
                "INSERT OR IGNORE INTO teacher_settings (id, school_name, department_name, teacher_name) VALUES (1, '', 'Tin học', '')"
            )
            self._conn.commit()

    # ---------------- Teacher Settings ----------------

    def get_settings(self) -> dict[str, str]:
        with self._lock:
            row = self._conn.execute(
                "SELECT school_name, department_name, teacher_name FROM teacher_settings WHERE id = 1"
            ).fetchone()
            if not row:
                return {"school_name": "", "department_name": "Tin học", "teacher_name": ""}
            return dict(row)

    def update_settings(self, payload: dict[str, str]) -> dict[str, str]:
        cur = self.get_settings()
        school = str(payload.get("school_name", cur["school_name"])).strip()
        dept = str(payload.get("department_name", cur["department_name"])).strip() or "Tin học"
        teacher = str(payload.get("teacher_name", cur["teacher_name"])).strip()
        with self._lock:
            self._conn.execute(
                "UPDATE teacher_settings SET school_name = ?, department_name = ?, teacher_name = ? WHERE id = 1",
                (school, dept, teacher),
            )
            self._conn.commit()
        return {"school_name": school, "department_name": dept, "teacher_name": teacher}

    # ---------------- Class Profiles ----------------

    def _enrich_profile(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["is_default"] = bool(d.get("is_default"))
        d["target_bloom_distribution"] = compute_target_bloom_distribution(
            d["basic_ratio"], d["standard_ratio"], d["advanced_ratio"], "45m_theory"
        )
        return d

    def list_profiles(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM class_profiles ORDER BY is_default DESC, updated_at DESC"
            ).fetchall()
        return [self._enrich_profile(r) for r in rows]

    def create_profile(self, data: dict[str, Any]) -> dict[str, Any]:
        pid = f"prof_{uuid.uuid4().hex[:8]}"
        is_def = 1 if data.get("is_default") else 0
        now = _now_iso()
        with self._lock:
            if is_def:
                self._conn.execute("UPDATE class_profiles SET is_default = 0")
            self._conn.execute(
                """
                INSERT INTO class_profiles
                    (id, name, grade, basic_ratio, standard_ratio, advanced_ratio, lab_constraints, notes, is_default, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    str(data["name"]).strip(),
                    str(data.get("grade") or "10").strip(),
                    float(data["basic_ratio"]),
                    float(data["standard_ratio"]),
                    float(data["advanced_ratio"]),
                    str(data.get("lab_constraints") or "").strip(),
                    str(data.get("notes") or "").strip(),
                    is_def,
                    now,
                ),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM class_profiles WHERE id = ?", (pid,)).fetchone()
        return self._enrich_profile(row)

    def update_profile(self, profile_id: str, data: dict[str, Any]) -> dict[str, Any] | None:
        with self._lock:
            existing = self._conn.execute("SELECT * FROM class_profiles WHERE id = ?", (profile_id,)).fetchone()
            if not existing:
                return None
            cur = dict(existing)
            is_def = 1 if data.get("is_default", bool(cur["is_default"])) else 0
            if is_def:
                self._conn.execute("UPDATE class_profiles SET is_default = 0")
            self._conn.execute(
                """
                UPDATE class_profiles
                SET name = ?, grade = ?, basic_ratio = ?, standard_ratio = ?, advanced_ratio = ?,
                    lab_constraints = ?, notes = ?, is_default = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    str(data.get("name", cur["name"])).strip(),
                    str(data.get("grade", cur["grade"])).strip(),
                    float(data.get("basic_ratio", cur["basic_ratio"])),
                    float(data.get("standard_ratio", cur["standard_ratio"])),
                    float(data.get("advanced_ratio", cur["advanced_ratio"])),
                    str(data.get("lab_constraints", cur["lab_constraints"])).strip(),
                    str(data.get("notes", cur["notes"])).strip(),
                    is_def,
                    _now_iso(),
                    profile_id,
                ),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM class_profiles WHERE id = ?", (profile_id,)).fetchone()
        return self._enrich_profile(row)

    def delete_profile(self, profile_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM class_profiles WHERE id = ?", (profile_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # ---------------- Lesson History & Versioning ----------------

    def check_existing_lessons(
        self,
        bai_so: int,
        class_profile_name: str = "",
        scope_mode: str = "",
    ) -> dict[str, Any]:
        clauses = ["bai_so = ?"]
        params: list[Any] = [int(bai_so)]
        if class_profile_name:
            clauses.append("class_profile_name = ?")
            params.append(class_profile_name)
        if scope_mode:
            clauses.append("scope_mode = ?")
            params.append(scope_mode)
        sql = f"SELECT id, thread_id, bai_so, lesson_title, class_profile_name, scope_mode, version, status, created_at FROM lesson_history WHERE {' AND '.join(clauses)} ORDER BY version DESC, created_at DESC LIMIT 5"
        with self._lock:
            rows = [dict(r) for r in self._conn.execute(sql, params).fetchall()]
        next_ver = (max((r["version"] for r in rows), default=0) + 1) if rows else 1
        return {"exists": bool(rows), "next_version": next_ver, "matches": rows}

    def save_lesson(
        self,
        *,
        thread_id: str,
        request_dict: dict[str, Any],
        plan_dict: dict[str, Any],
        critic_dict: dict[str, Any] | None = None,
        verification_list: list[dict[str, Any]] | None = None,
        iterations: int = 1,
    ) -> dict[str, Any]:
        bai_so = int(request_dict.get("target_bai") or 0)
        title = str(request_dict.get("topic_name") or (f"Bài {bai_so}" if bai_so else "Bài học từ PDF"))
        profile_name = str(request_dict.get("class_profile_name") or "").strip()
        scope_mode = str(request_dict.get("scope_mode") or "45m_theory")
        lesson_mode = str(request_dict.get("lesson_mode") or "programming")
        critic = critic_dict or {}
        bloom = critic.get("bloom_metrics") or {}
        status = "PASS" if critic.get("is_passed") else "WARN"

        with self._lock:
            existing_thread = self._conn.execute(
                "SELECT id, version FROM lesson_history WHERE thread_id = ?", (thread_id,)
            ).fetchone()
            if existing_thread:
                lesson_id = existing_thread["id"]
                version = existing_thread["version"]
                self._conn.execute(
                    """
                    UPDATE lesson_history
                    SET lesson_title=?, status=?, bloom_alignment=?, yccd_coverage=?, faithfulness=?,
                        iterations=?, plan_json=?, critic_json=?, request_json=?, verification_json=?, created_at=?
                    WHERE id=?
                    """,
                    (
                        title,
                        status,
                        float(bloom.get("bloom_alignment") or 0.0),
                        float(critic.get("yccd_coverage") or 0.0),
                        float(critic.get("faithfulness_score") or 0.0),
                        int(iterations),
                        json.dumps(plan_dict, ensure_ascii=False),
                        json.dumps(critic, ensure_ascii=False),
                        json.dumps(request_dict, ensure_ascii=False),
                        json.dumps(verification_list or [], ensure_ascii=False),
                        _now_iso(),
                        lesson_id,
                    ),
                )
            else:
                lesson_id = f"les_{uuid.uuid4().hex[:10]}"
                ver_row = self._conn.execute(
                    "SELECT MAX(version) FROM lesson_history WHERE bai_so = ? AND class_profile_name = ? AND scope_mode = ?",
                    (bai_so, profile_name, scope_mode),
                ).fetchone()
                version = int((ver_row[0] or 0) + 1)
                self._conn.execute(
                    """
                    INSERT INTO lesson_history
                        (id, thread_id, bai_so, lesson_title, class_profile_name, scope_mode, lesson_mode, version,
                         status, bloom_alignment, yccd_coverage, faithfulness, iterations,
                         plan_json, critic_json, request_json, verification_json, created_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        lesson_id,
                        thread_id,
                        bai_so,
                        title,
                        profile_name,
                        scope_mode,
                        lesson_mode,
                        version,
                        status,
                        float(bloom.get("bloom_alignment") or 0.0),
                        float(critic.get("yccd_coverage") or 0.0),
                        float(critic.get("faithfulness_score") or 0.0),
                        int(iterations),
                        json.dumps(plan_dict, ensure_ascii=False),
                        json.dumps(critic, ensure_ascii=False),
                        json.dumps(request_dict, ensure_ascii=False),
                        json.dumps(verification_list or [], ensure_ascii=False),
                        _now_iso(),
                    ),
                )
            self._conn.commit()
        return {"id": lesson_id, "thread_id": thread_id, "version": version, "status": status}

    def list_lessons(
        self,
        *,
        search: str = "",
        bai_so: int | None = None,
        status: str = "",
        date_from: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if search.strip():
            like = f"%{search.strip()}%"
            clauses.append("(lesson_title LIKE ? OR class_profile_name LIKE ?)")
            params.extend([like, like])
        if bai_so is not None:
            clauses.append("bai_so = ?")
            params.append(int(bai_so))
        if status.strip().upper() in ("PASS", "WARN"):
            clauses.append("status = ?")
            params.append(status.strip().upper())
        if date_from.strip():
            clauses.append("created_at >= ?")
            params.append(date_from.strip())
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = (
            "SELECT id, thread_id, bai_so, lesson_title, class_profile_name, scope_mode, lesson_mode, "
            "version, status, bloom_alignment, yccd_coverage, faithfulness, iterations, created_at "
            f"FROM lesson_history {where} ORDER BY created_at DESC LIMIT ?"
        )
        params.append(max(1, min(limit, 500)))
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params).fetchall()]

    def get_lesson(self, id_or_thread: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM lesson_history WHERE id = ? OR thread_id = ?",
                (id_or_thread, id_or_thread),
            ).fetchone()
        if not row:
            return None
        d = dict(row)
        d["plan"] = json.loads(d.pop("plan_json"))
        d["critic_report"] = json.loads(d.pop("critic_json"))
        d["request"] = json.loads(d.pop("request_json"))
        d["verification"] = json.loads(d.pop("verification_json"))
        return d

    def delete_lesson(self, id_or_thread: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "DELETE FROM lesson_history WHERE id = ? OR thread_id = ?",
                (id_or_thread, id_or_thread),
            )
            self._conn.commit()
            return cur.rowcount > 0

    # ---------------- AI Task Logs ----------------

    def log_ai_task(self, task_type: str, summary: str, status: str = "ok", latency_ms: int = 0) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO ai_task_logs (id, task_type, summary, status, latency_ms, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (f"log_{uuid.uuid4().hex[:8]}", task_type, summary[:280], status, int(latency_ms), _now_iso()),
            )
            self._conn.commit()

    def list_ai_logs(self, limit: int = 12) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM ai_task_logs ORDER BY created_at DESC LIMIT ?",
                (max(1, min(limit, 100)),),
            ).fetchall()
        return [dict(r) for r in rows]

    # ---------------- Chat Threads ----------------

    def list_chat_threads(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT id, title, target_bai, updated_at, messages_json FROM chat_threads ORDER BY updated_at DESC LIMIT 50"
            ).fetchall()
        out = []
        for r in rows:
            msgs = json.loads(r["messages_json"])
            out.append({
                "id": r["id"],
                "title": r["title"],
                "target_bai": r["target_bai"],
                "message_count": len(msgs),
                "updated_at": r["updated_at"],
            })
        return out

    def create_chat_thread(self, title: str = "Hội thoại mới", target_bai: int = 20) -> dict[str, Any]:
        tid = f"chat_{uuid.uuid4().hex[:10]}"
        now = _now_iso()
        with self._lock:
            self._conn.execute(
                "INSERT INTO chat_threads (id, title, target_bai, messages_json, updated_at) VALUES (?, ?, ?, '[]', ?)",
                (tid, (title or "Hội thoại mới").strip()[:120], int(target_bai), now),
            )
            self._conn.commit()
        return {"id": tid, "title": title, "target_bai": int(target_bai), "messages": [], "updated_at": now}

    def get_chat_thread(self, thread_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM chat_threads WHERE id = ?", (thread_id,)).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "title": row["title"],
            "target_bai": row["target_bai"],
            "messages": json.loads(row["messages_json"]),
            "updated_at": row["updated_at"],
        }

    def append_chat_messages(self, thread_id: str, new_messages: list[dict[str, Any]], *, title: str | None = None) -> None:
        with self._lock:
            row = self._conn.execute("SELECT messages_json, title FROM chat_threads WHERE id = ?", (thread_id,)).fetchone()
            if not row:
                return
            msgs = json.loads(row["messages_json"])
            msgs.extend(new_messages)
            final_title = (title or row["title"]).strip()[:120]
            self._conn.execute(
                "UPDATE chat_threads SET messages_json = ?, title = ?, updated_at = ? WHERE id = ?",
                (json.dumps(msgs[-80:], ensure_ascii=False), final_title, _now_iso(), thread_id),
            )
            self._conn.commit()

    def delete_chat_thread(self, thread_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM chat_threads WHERE id = ?", (thread_id,))
            self._conn.commit()
            return cur.rowcount > 0

    # ---------------- Dashboard KPIs ----------------

    def dashboard_summary(self) -> dict[str, Any]:
        with self._lock:
            stats = self._conn.execute(
                """
                SELECT COUNT(*) AS total,
                       COALESCE(AVG(bloom_alignment), 0.0) AS avg_bloom,
                       COALESCE(AVG(yccd_coverage), 0.0) AS avg_yccd,
                       SUM(CASE WHEN status = 'PASS' THEN 1 ELSE 0 END) AS passed_count
                FROM lesson_history
                """
            ).fetchone()
            profiles_count = self._conn.execute("SELECT COUNT(*) FROM class_profiles").fetchone()[0]
        return {
            "total_lessons": int(stats["total"] or 0),
            "passed_lessons": int(stats["passed_count"] or 0),
            "avg_bloom_alignment": round(float(stats["avg_bloom"] or 0.0), 4),
            "avg_yccd_coverage": round(float(stats["avg_yccd"] or 0.0), 4),
            "total_profiles": int(profiles_count or 0),
            "recent_lessons": self.list_lessons(limit=5),
            "recent_ai_tasks": self.list_ai_logs(limit=6),
        }


__all__ = ["WorkspaceStore", "DEFAULT_DB_PATH"]
