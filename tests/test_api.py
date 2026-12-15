"""Kiểm thử API FastAPI + SSE + Demo Cache + Frontend JS utilities (TV5)."""

import io
import json
import shutil
import subprocess

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402

import src.api.main as api_main  # noqa: E402
from src.api.main import app, record_demo  # noqa: E402
from src.tools.ast_guard import ROOT  # noqa: E402

client = TestClient(app)
client.post("/api/auth/teacher/login", json={"username": "admin", "password": "admin123"})
BODY = {
    "target_bai": 20,
    "topic_name": "Câu lệnh lặp for",
    "scope_mode": "45m_practice",
    "basic_ratio": 0.25,
    "standard_ratio": 0.5,
    "advanced_ratio": 0.25,
}


def events(resp):
    out = []
    for block in resp.text.split("\n\n"):
        if block.strip():
            ev = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
            out.append((ev["event"], json.loads(ev["data"])))
    return out


def assert_pairs(evs):
    open_ = set()
    for e, d in evs:
        if e == "node_start":
            assert d["node"] not in open_, f"node_start lặp: {d['node']}"
            open_.add(d["node"])
        elif e == "node_end":
            assert d["node"] in open_, f"node_end thiếu start: {d['node']}"
            open_.discard(d["node"])
    if any(e == "final" for e, _ in evs):
        assert not open_, f"node_start không có node_end: {open_}"


def test_meta_health_and_static_frontend():
    health = client.get("/api/health")
    assert health.status_code == 200 and health.json()["status"] == "ok"

    meta = client.get("/api/meta").json()
    assert [l["bai"] for l in meta["lessons"]] == list(range(16, 30))

    index_resp = client.get("/")
    assert index_resp.status_code == 200 and "Trợ lý Soạn Giáo án Tin học 10" in index_resp.text
    assert client.get("/app.js").status_code == 200
    assert client.get("/styles.css").status_code == 200


def test_full_flow_with_hitl():
    ev = events(client.post("/api/lesson/start", json={**BODY, "topic_name": ""}))
    names = [e for e, _ in ev]
    assert names[0] == "session" and names[-1] == "hitl_required" and "final" not in names
    assert_pairs(ev)

    tid = ev[0][1]["thread_id"]
    outline = ev[-1][1]["outline"]
    assert sum(outline["activity_minutes"]) == 45

    snap = client.get(f"/api/lesson/{tid}").json()
    assert snap["status"] == "waiting_hitl"
    assert snap["request"]["topic_name"] == "Câu lệnh lặp for"

    # Kiểm tra các ca lỗi validation của /resume
    assert client.post("/api/lesson/resume", json={"thread_id": tid, "outline": {**outline, "activity_minutes": [5, 5, 5, 5]}}).status_code == 422
    assert client.post("/api/lesson/resume", json={"thread_id": tid, "outline": {**outline, "activity_minutes": [50, -5, 0, 0]}}).status_code == 422
    assert client.post("/api/lesson/resume", json={"thread_id": tid, "outline": {**outline, "activity_titles": outline["activity_titles"][:2]}}).status_code == 422
    assert client.post("/api/lesson/resume", json={"thread_id": tid, "outline": {**outline, "activity_titles": ["", *outline["activity_titles"][1:]]}}).status_code == 422

    ev2 = events(client.post("/api/lesson/resume", json={"thread_id": tid, "outline": outline}))
    assert_pairs(ev2)
    assert [e for e, _ in ev2][-2:] == ["final", "done"]
    final = ev2[-2][1]
    assert all(v["ast_pass"] and v["sandbox_pass"] for v in final["verification"])
    assert client.get(f"/api/lesson/{tid}").json()["status"] == "done"
    assert client.post("/api/lesson/resume", json={"thread_id": tid, "outline": outline}).status_code == 409


def test_bypass_goes_straight_to_final():
    ev = events(client.post("/api/lesson/start", json={**BODY, "bypass_hitl": True, "scope_mode": "90m_full"}))
    assert_pairs(ev)
    names = [e for e, _ in ev]
    assert "hitl_required" not in names and names[-1] == "done"
    assert ev[-2][1]["plan"]["activities"] and sum(a["duration_minutes"] for a in ev[-2][1]["plan"]["activities"]) == 90


def test_validation_errors():
    assert client.post("/api/lesson/start", json={**BODY, "advanced_ratio": 0.6}).status_code == 422
    assert client.post("/api/lesson/start", json={**BODY, "basic_ratio": -0.2, "standard_ratio": 0.7, "advanced_ratio": 0.5}).status_code == 422
    assert client.post("/api/lesson/start", json={**BODY, "target_bai": 31}).status_code == 422
    assert client.get("/api/lesson/khongco").status_code == 404
    assert client.post("/api/lesson/resume", json={"thread_id": "khongco", "outline": {"activity_titles": ["A"], "activity_minutes": [45]}}).status_code == 404


def test_demo_stream_red_then_green():
    ev = events(client.get("/api/demo/stream?speed=1000"))
    assert [d["status"] for e, d in ev if e == "critic"] == ["red", "green"]
    assert not any(e.startswith("_") for e, _ in ev)
    assert client.get("/api/demo/stream?scenario=../secret").status_code == 404


def test_record_demo_list_replay_and_export(tmp_path, monkeypatch):
    pytest.importorskip("docx")
    import docx

    monkeypatch.setattr(api_main, "DEMO_CACHE", tmp_path)

    rc = record_demo(["--bai", "21", "--mode", "45m_practice", "--name", "bai21_test"])
    assert rc == 0
    cache_file = tmp_path / "bai21_test.json"
    assert cache_file.exists()

    listing = client.get("/api/demo/list").json()
    assert "bai21_test" in listing["scenarios"]
    assert any(item["id"] == "bai21_test" and item["bai"] == 21 for item in listing["items"])

    replay = events(client.get("/api/demo/stream?speed=1000&scenario=bai21_test"))
    cached_tid = replay[0][1]["thread_id"]
    assert replay[-1][0] == "done"

    # Giả lập máy chủ mới khởi động (không còn thread_id trong MemorySaver) → vẫn tải được .docx từ DEMO_CACHE
    fresh_graph = api_main.build_graph(llm=None)
    monkeypatch.setattr(api_main, "GRAPH", fresh_graph)

    for export_id in (cached_tid, "bai21_test"):
        resp = client.get(f"/api/lesson/{export_id}/export")
        assert resp.status_code == 200 and "Bai21" in resp.headers["content-disposition"]
        doc_text = "\n".join(p.text for p in docx.Document(io.BytesIO(resp.content)).paragraphs)
        assert "KẾ HOẠCH BÀI DẠY" in doc_text


def test_export_docx_real_and_mock():
    pytest.importorskip("docx")
    import docx

    ev = events(client.post("/api/lesson/start", json={**BODY, "bypass_hitl": True}))
    tid = ev[0][1]["thread_id"]
    r = client.get(f"/api/lesson/{tid}/export")
    assert r.status_code == 200 and "Bai20" in r.headers["content-disposition"]
    text = "\n".join(p.text for p in docx.Document(io.BytesIO(r.content)).paragraphs)
    assert "KẾ HOẠCH BÀI DẠY" in text and "PHIẾU HỌC TẬP" in text
    assert client.get("/api/lesson/mock-bai20/export").status_code == 200
    assert client.get("/api/lesson/khongco/export").status_code == 404
    assert client.get("/api/demo/stream?scenario=khongco").status_code == 404


@pytest.mark.skipif(shutil.which("node") is None, reason="Cần Node.js để kiểm thử hàm thuần frontend/app.js")
def test_frontend_pure_js_helpers():
    app_js = (ROOT / "frontend" / "app.js").as_posix()
    chat_js = (ROOT / "frontend" / "chat.js").as_posix()
    script = f"""
const assert = require('node:assert/strict');
const {{
  createSSEParser,
  rebalanceRatios,
  sumRatios,
  parseJSONSafe,
  parseFencedBlocks,
}} = require({json.dumps(app_js)});
const {{
  normalizeChatMarkdown,
  tokenizeInline,
}} = require({json.dumps(chat_js)});

// 1. rebalanceRatios luôn bảo toàn tổng 100%
for (const [k, v] of [['basic', 0], ['basic', 100], ['standard', 47], ['advanced', 73]]) {{
  const next = rebalanceRatios({{ basic: 30, standard: 50, advanced: 20 }}, k, v);
  assert.equal(sumRatios(next), 100);
  assert.equal(next[k], v);
}}
const fromZero = rebalanceRatios({{ basic: 100, standard: 0, advanced: 0 }}, 'basic', 40);
assert.equal(sumRatios(fromZero), 100);

// 2. createSSEParser chịu được cắt chunk giữa chừng, BOM và CRLF
const seen = [];
const parser = createSSEParser((ev) => seen.push(ev));
parser.push('\\uFEFF: keep-alive\\r\\nevent: node_st');
parser.push('art\\r\\ndata: {{"node":"retriever"}}\\r');
parser.push('\\n\\r\\ndata: plain\\n\\n');
parser.end();
assert.equal(seen.length, 2);
assert.equal(seen[0].event, 'node_start');
assert.deepEqual(parseJSONSafe(seen[0].data), {{ node: 'retriever' }});
assert.equal(seen[1].event, 'message');
assert.equal(seen[1].data, 'plain');

// 3. parseFencedBlocks giữ nguyên thụt lề Python trong khối code
const sample = 'Ví dụ minh hoạ:\\n```python\\nfor i in range(5):\\n    if i % 2 == 0:\\n        print(i)\\n```\\nGhi chú cuối.';
const blocks = parseFencedBlocks(sample);
assert.equal(blocks.length, 3);
assert.equal(blocks[0].type, 'text');
assert.equal(blocks[1].type, 'code');
assert.equal(blocks[1].lang, 'python');
assert.ok(blocks[1].content.includes('    if i % 2 == 0:\\n        print(i)'));
assert.equal(blocks[2].type, 'text');

// 4. normalizeChatMarkdown & tokenizeInline cho khung chat hội thoại
const chatRaw = 'Dựa trên tài liệu gồm có: 1. **Ý nghĩa của `range()`**: Tạo dãy số [1]. 2. **Chức năng**: - Biết dùng `for` [2]. - Đếm số nhỏ hơn $n$.';
const normChat = normalizeChatMarkdown(chatRaw);
assert.ok(normChat.includes('\\n1. **Ý nghĩa'));
assert.ok(normChat.includes('\\n- Biết dùng'));
const toks = tokenizeInline('Hàm `range(n)` có **3 dạng** với $n$ [1]');
assert.ok(toks.some((t) => t.type === 'code' && t.value === 'range(n)'));
assert.ok(toks.some((t) => t.type === 'bold'));
assert.ok(toks.some((t) => t.type === 'math' && t.value === 'n'));
assert.ok(toks.some((t) => t.type === 'cite' && t.index === 1));
"""
    proc = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr or proc.stdout
