"""CI Quality Gate cho Frontend (JS syntax, HTML DOM balance, duplicate IDs & tracked-DB guard)."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FRONTEND = ROOT / "frontend"

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}
SVG_VOID_TAGS = {
    "path", "circle", "rect", "line", "polyline", "polygon", "ellipse", "stop", "use",
}

SECRET_PATTERNS = [
    ("Google API Key", re.compile(r"AIzaSy[0-9A-Za-z_-]{33}")),
    ("Groq API Key", re.compile(r"gsk_[0-9A-Za-z]{40,}")),
    ("Cloudflare Tunnel JWT", re.compile(r"CLOUDFLARE_TUNNEL_TOKEN\s*=\s*eyJ[0-9A-Za-z+/=_-]{40,}")),
]


class DomAuditor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stack: list[str] = []
        self.ids: dict[str, int] = {}
        self.errors: list[str] = []
        self.in_svg = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        el_id = attr_map.get("id")
        if el_id:
            self.ids[el_id] = self.ids.get(el_id, 0) + 1
        if tag == "svg":
            self.in_svg += 1
        if tag not in VOID_TAGS and not (self.in_svg and tag in SVG_VOID_TAGS):
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = dict(attrs)
        el_id = attr_map.get("id")
        if el_id:
            self.ids[el_id] = self.ids.get(el_id, 0) + 1

    def handle_endtag(self, tag: str) -> None:
        if tag in VOID_TAGS or (self.in_svg and tag in SVG_VOID_TAGS):
            return
        if tag == "svg" and self.in_svg > 0:
            self.in_svg -= 1
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()
        else:
            top = self.stack[-1] if self.stack else None
            self.errors.append(f"Thẻ đóng </{tag}> không khớp (đang mở: <{top}>)")


def check_js_syntax() -> list[str]:
    failures: list[str] = []
    node_bin = shutil.which("node")
    js_files = sorted(FRONTEND.glob("*.js"))
    if not js_files:
        return ["Không tìm thấy file JS nào trong frontend/"]
    if not node_bin:
        print("[WARN] Máy không cài Node.js — bỏ qua bước node --check.")
        return []
    for js in js_files:
        proc = subprocess.run([node_bin, "--check", str(js)], capture_output=True, text=True)
        if proc.returncode != 0:
            failures.append(f"Lỗi cú pháp JS ở {js.name}:\n{proc.stderr.strip()}")
    print(f"[OK] Đã kiểm tra cú pháp {len(js_files)} file JavaScript.")
    return failures


def check_html_dom() -> list[str]:
    failures: list[str] = []
    html_files = sorted(FRONTEND.glob("*.html"))
    for html_file in html_files:
        auditor = DomAuditor()
        auditor.feed(html_file.read_text(encoding="utf-8"))
        dups = {k: v for k, v in auditor.ids.items() if v > 1}
        if auditor.stack:
            failures.append(f"{html_file.name}: Còn thẻ chưa đóng: {auditor.stack}")
        if auditor.errors:
            failures.append(f"{html_file.name}: {'; '.join(auditor.errors)}")
        if dups:
            failures.append(f"{html_file.name}: Trùng lặp thuộc tính id: {dups}")
    print(f"[OK] Đã kiểm tra cấu trúc DOM & ID trên {len(html_files)} file HTML.")
    return failures


def check_no_tracked_sqlite_or_secrets() -> list[str]:
    failures: list[str] = []
    git_bin = shutil.which("git")
    if git_bin and (ROOT / ".git").exists():
        proc = subprocess.run(
            [git_bin, "ls-files"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0:
            tracked = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
            bad_db = [f for f in tracked if f.endswith((".sqlite", ".sqlite-shm", ".sqlite-wal")) or f == ".env"]
            if bad_db:
                failures.append(
                    f"Phát hiện file nhạy cảm / database đang bị theo dõi trong Git: {bad_db}. "
                    "Hãy gỡ bằng `git rm --cached`."
                )

    scan_dirs = [FRONTEND, ROOT / "src"]
    for base in scan_dirs:
        if not base.exists():
            continue
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix not in {".py", ".js", ".html", ".css", ".yml", ".yaml"}:
                continue
            content = path.read_text(encoding="utf-8", errors="ignore")
            for label, pat in SECRET_PATTERNS:
                if pat.search(content):
                    failures.append(f"Phát hiện nghi vấn lộ {label} trong {path.relative_to(ROOT)}")
    print("[OK] Đã quét chống đẩy nhầm file SQLite/.env và khóa bí mật.")
    return failures


def main() -> int:
    errors: list[str] = []
    errors.extend(check_js_syntax())
    errors.extend(check_html_dom())
    errors.extend(check_no_tracked_sqlite_or_secrets())
    if errors:
        print("\n=== KIỂM TRA FRONTEND / BẢO MẬT THẤT BẠI ===", file=sys.stderr)
        for err in errors:
            print(f" - {err}", file=sys.stderr)
        return 1
    print("\n=== TẤT CẢ KIỂM TRA FRONTEND & AN TOÀN REPO ĐẠT 100% ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
