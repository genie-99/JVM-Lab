#!/usr/bin/env python3
"""Hook 1-a: 학습 일지 자동 기록 → journal/YYYY-MM-DD.md

  journal.py prompt   (UserPromptSubmit)            사용자 질문
  journal.py run      (PostToolUse / PostToolUseFailure, Bash)
                      java · javac · jshell · javap · jcmd ... 실행 명령과 출력
  journal.py answer   (Stop)                        Claude 의 마지막 답변

어떤 경우에도 exit 0 — 기록 실패가 작업을 막지 않는다. (실패는 .claude/logs/journal.log)
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_common import EXP_DIR, JOURNAL_DIR, log, now_hm, read_input, sanitize, today  # noqa: E402

HEAD_LINES, TAIL_LINES, MAX_CHARS = 80, 40, 8000

JDK_TOOL_RE = re.compile(
    r"(?:^|[\s;&|(`])(?:[^\s;&|()`]*/)?"
    r"(?:java|javac|jshell|javap|jcmd|jstat|jmap|jstack|jinfo|jfr|jdeps|jlink|jar|jhsdb|jwebserver"
    r"|gradlew|gradle|mvnw|mvn)(?=[\s;&|)`]|$)"
)
NOT_A_RUN_RE = re.compile(
    r"^\s*(?:which|type|command\s+-v|whereis|brew|ls|cat|less|head|tail|grep|rg|find|echo|printf|sed|awk)\b"
)


def append(block):
    path = JOURNAL_DIR / "{}.md".format(today())
    JOURNAL_DIR.mkdir(parents=True, exist_ok=True)
    header = "" if path.exists() else (
        "# {} 학습 일지\n\n"
        "> hooks가 자동으로 남기는 원본 기록입니다 (질문 · 실행 · 답변). "
        "정리된 내용은 각 실험의 `NOTE.md`에 있습니다.\n".format(today())
    )
    with open(path, "a", encoding="utf-8") as f:
        f.write(header + block)


def fence(text, lang="text"):
    longest = max([len(m) for m in re.findall(r"`{3,}", text)] + [2])
    ticks = "`" * max(3, longest + 1)
    return "{t}{lang}\n{body}\n{t}\n".format(t=ticks, lang=lang, body=text.rstrip("\n"))


def truncate(text):
    lines = text.splitlines()
    if len(lines) > HEAD_LINES + TAIL_LINES:
        skipped = len(lines) - HEAD_LINES - TAIL_LINES
        lines = lines[:HEAD_LINES] + ["… ({}줄 생략) …".format(skipped)] + lines[-TAIL_LINES:]
    out = "\n".join(lines)
    if len(out) > MAX_CHARS:
        out = out[:MAX_CHARS] + "\n… (출력 일부 생략)"
    return out


def blocks_text(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n\n".join(b.get("text", "") for b in content
                           if isinstance(b, dict) and b.get("type") == "text" and b.get("text"))
    if isinstance(content, dict):
        return blocks_text(content.get("content"))
    return ""


# ---------------------------------------------------------------- prompt
PASTE_TAG_RE = re.compile(r"^\s*</?pasted_content\b[^>]*>\s*$")
CSS_BLOB_RE = re.compile(r"\{font-family:|@keyframes\s")
LONG_LINE, KEEP_CHARS = 1000, 200


def clean_line(line):
    """붙여넣은 자료의 노이즈 한 줄 정리. 지울 줄이면 None."""
    if PASTE_TAG_RE.match(line):
        return None
    if len(line) > LONG_LINE:
        if CSS_BLOB_RE.search(line):
            return "(붙여넣은 다이어그램 스타일 생략)"
        return "{}… ({}자 생략)".format(line[:KEEP_CHARS], len(line) - KEEP_CHARS)
    return line


def clean_prompt(text):
    return "\n".join(c for c in (clean_line(line) for line in text.splitlines()) if c is not None).strip()


def on_prompt(data):
    p = clean_prompt(data.get("prompt") or "")
    if not p:
        return
    quoted = "\n".join("> " + line if line.strip() else ">" for line in sanitize(p).splitlines())
    append("\n---\n\n### 💬 {} 질문\n\n{}\n".format(now_hm(), quoted))


# ---------------------------------------------------------------- run
def response_text(resp):
    if resp is None:
        return ""
    if isinstance(resp, str):
        return resp
    if isinstance(resp, dict):
        parts = [resp[k] for k in ("stdout", "stderr", "output")
                 if isinstance(resp.get(k), str) and resp[k].strip()]
        return "\n".join(parts)
    return json.dumps(resp, ensure_ascii=False)


def detect_experiment(cmd, cwd):
    m = re.search(r"experiments/([^/\s'\"]+)", cmd)
    if m:
        return m.group(1)
    try:
        parts = Path(cwd).resolve().relative_to(EXP_DIR.resolve()).parts
        return parts[0] if parts else None
    except (ValueError, OSError):
        return None


def on_run(data):
    if data.get("tool_name") not in (None, "Bash"):
        return
    cmd = ((data.get("tool_input") or {}).get("command") or "").strip()
    if not cmd or ".claude/hooks" in cmd or NOT_A_RUN_RE.match(cmd) or not JDK_TOOL_RE.search(cmd):
        return
    out = response_text(data.get("tool_response"))
    err = data.get("error")
    failed = bool(err) or data.get("hook_event_name") == "PostToolUseFailure"
    if err:
        out = (out + "\n" + (err if isinstance(err, str) else json.dumps(err, ensure_ascii=False))).strip()
    exp = detect_experiment(cmd, data.get("cwd") or "")
    title = "#### {} {} 실행".format("❌" if failed else "▶", now_hm())
    if exp:
        title += " · `{}`".format(exp)
    append("\n{}\n\n{}\n{}".format(title, fence(sanitize(cmd), "bash"),
                                   fence(truncate(sanitize(out)) or "(출력 없음)")))


# ---------------------------------------------------------------- answer
def from_transcript(path):
    """transcript JSONL 에서 마지막 사용자 질문 이후의 마지막 답변 텍스트."""
    try:
        lines = Path(path).read_text(encoding="utf-8").splitlines()
    except (OSError, TypeError):
        return ""
    parts = []
    for line in reversed(lines):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("isSidechain") or e.get("isMeta"):
            continue
        content = (e.get("message") or {}).get("content")
        if e.get("type") == "assistant":
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            for b in reversed(content or []):
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "text" and (b.get("text") or "").strip():
                    parts.insert(0, b["text"])
                elif b.get("type") == "tool_use" and parts:
                    return "\n\n".join(parts)
        elif e.get("type") == "user":
            if parts:
                break
            is_prompt = isinstance(content, str) or any(
                isinstance(b, dict) and b.get("type") == "text" for b in (content or []))
            if is_prompt:
                break
    return "\n\n".join(parts)


def on_answer(data):
    text = blocks_text(data.get("last_assistant_message")).strip() \
        or from_transcript(data.get("transcript_path")).strip()
    if not text:
        return
    label = "답변 (기록 보완)" if data.get("stop_hook_active") else "답변"
    append("\n<details>\n<summary>🤖 {} {}</summary>\n\n{}\n\n</details>\n".format(
        now_hm(), label, sanitize(text)))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    data = read_input()
    handler = {"prompt": on_prompt, "run": on_run, "answer": on_answer}.get(mode)
    if handler is None:
        log("journal.log", "알 수 없는 모드: {!r}".format(mode))
        return 0
    try:
        handler(data)
    except Exception as e:  # 기록 실패가 작업을 막지 않게
        log("journal.log", "{} 실패: {!r}".format(mode, e))
    return 0


if __name__ == "__main__":
    sys.exit(main())
