"""Tests for SQLite WorkspaceStore (versioning, profiles, AI logs, chat threads, settings)."""

from __future__ import annotations

from pathlib import Path

from src.storage.workspace_store import WorkspaceStore


def test_default_profiles_seeded_and_crud(tmp_path: Path):
    store = WorkspaceStore(tmp_path / "ws.sqlite")
    try:
        profiles = store.list_profiles()
        assert len(profiles) == 3
        assert all("target_bloom_distribution" in p for p in profiles)

        created = store.create_profile({
            "name": "10A9 Test",
            "grade": "10",
            "basic_ratio": 0.4,
            "standard_ratio": 0.4,
            "advanced_ratio": 0.2,
            "lab_constraints": "1 HS/1 máy",
        })
        assert created["name"] == "10A9 Test"
        updated = store.update_profile(created["id"], {"name": "10A9 Updated"})
        assert updated is not None and updated["name"] == "10A9 Updated"
        assert store.delete_profile(created["id"]) is True
        assert store.delete_profile(created["id"]) is False
    finally:
        store.close()


def test_lesson_history_version_auto_increment(tmp_path: Path):
    store = WorkspaceStore(tmp_path / "ws.sqlite")
    try:
        req = {
            "target_bai": 20,
            "topic_name": "Câu lệnh lặp for",
            "class_profile_name": "10A1 — Đại trà",
            "scope_mode": "45m_theory",
        }
        plan = {"knowledge_goals": "For loop", "activities": [], "worksheets": []}
        critic = {"is_passed": True, "yccd_coverage": 1.0, "faithfulness_score": 0.9, "bloom_metrics": {"bloom_alignment": 0.85}}

        s1 = store.save_lesson(thread_id="t1", request_dict=req, plan_dict=plan, critic_dict=critic)
        assert s1["version"] == 1
        check = store.check_existing_lessons(20, "10A1 — Đại trà", "45m_theory")
        assert check["exists"] is True and check["next_version"] == 2

        s2 = store.save_lesson(thread_id="t2", request_dict=req, plan_dict=plan, critic_dict=critic)
        assert s2["version"] == 2

        # Same thread updates in place without bumping version
        s1_upd = store.save_lesson(thread_id="t1", request_dict=req, plan_dict=plan, critic_dict=critic)
        assert s1_upd["version"] == 1

        dash = store.dashboard_summary()
        assert dash["total_lessons"] == 2 and dash["passed_lessons"] == 2
        assert dash["avg_bloom_alignment"] == 0.85

        loaded = store.get_lesson(s2["id"])
        assert loaded is not None and loaded["version"] == 2
        assert store.delete_lesson(s1["id"]) is True
    finally:
        store.close()


def test_settings_logs_and_chat_threads(tmp_path: Path):
    store = WorkspaceStore(tmp_path / "ws.sqlite")
    try:
        st = store.update_settings({"school_name": "THPT Chu Văn An", "teacher_name": "Nguyễn Minh"})
        assert st["school_name"] == "THPT Chu Văn An" and st["department_name"] == "Tin học"
        store.log_ai_task("lesson_plan", "Soạn Bài 20", "ok", 120)
        assert len(store.list_ai_logs()) == 1

        th = store.create_chat_thread("Test", 20)
        store.append_chat_messages(th["id"], [{"role": "user", "content": "Hi"}])
        got = store.get_chat_thread(th["id"])
        assert got is not None and len(got["messages"]) == 1
        assert store.delete_chat_thread(th["id"]) is True
    finally:
        store.close()
