#!/usr/bin/env python3
"""Hook 2 (Stop): 실험을 정리해서 commit → push → PR → merge.

작업 트리는 항상 main 에 둔 채, 임시 index 로 커밋을 만든다 (브랜치 전환 없음).

  status: wip   → exp/<slug> 브랜치에 로컬 WIP 커밋만 (step 진행 기록)
  status: done  → exp/<slug> 에 최종 커밋 → push → PR → squash merge
                  → 원격/로컬 브랜치 삭제 → 로컬 main 동기화 · README 실험 목록 갱신
  지난 날짜 journal/*.md → journal/<date> 브랜치 → PR → squash merge

NOTE.md 가 코드보다 오래됐거나(기록 안 됨) done 조건(TODO 0, 체크박스 전부 [x])이
안 맞으면 그 실험은 건너뛴다 — require_notes.py 가 먼저 기록을 요구한다.
원격(origin/main)이 없으면 아무것도 하지 않는다.
"""
import json
import os
import re
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_common import (JOURNAL_DIR, ROOT, GitError, emit, git, is_git_repo,  # noqa: E402
                        list_experiments, log, read_input, rel, rev, run, today)

TRAILER = os.environ.get("LAB_COMMIT_TRAILER", "Co-Authored-By: Claude <noreply@anthropic.com>")
PR_FOOTER = "🤖 Generated with [Claude Code](https://claude.com/claude-code)"
NET_ENV = dict(os.environ, GH_PROMPT_DISABLED="1", GIT_TERMINAL_PROMPT="0")
ORIGIN_MAIN = "refs/remotes/origin/main"
INDEX_START, INDEX_END = "<!-- EXPERIMENTS:START -->", "<!-- EXPERIMENTS:END -->"


# ------------------------------------------------------------------ git helpers
def gh(*args):
    return run(["gh", *args], env=NET_ENV).stdout.strip()


def tree_of(ref):
    return rev(ref + "^{tree}")


def exists_in(ref, path):
    return run(["git", "cat-file", "-e", "{}:{}".format(ref, path)], check=False).returncode == 0


def is_ancestor(a, b):
    return run(["git", "merge-base", "--is-ancestor", a, b], check=False).returncode == 0


def fetch_main():
    run(["git", "fetch", "-q", "origin", "main"], env=NET_ENV)
    return rev(ORIGIN_MAIN)


def build_tree(base, paths):
    """base 트리에 작업 트리의 paths 를 그대로 덮어쓴 트리 (임시 index 사용)."""
    tmpdir = tempfile.mkdtemp(prefix="lab-index-")
    env = dict(os.environ, GIT_INDEX_FILE=os.path.join(tmpdir, "index"))
    try:
        git("read-tree", base, env=env)
        present = [p for p in paths if (ROOT / p).exists()]
        if present:
            git("add", "-A", "--", *present, env=env)
        return git("write-tree", env=env)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def commit_tree(tree, parents, message):
    args = ["commit-tree", tree]
    for p in parents:
        args += ["-p", p]
    return git(*args, "-F", "-", input_text=message)


def changed_vs(base, paths):
    return build_tree(base, paths) != tree_of(base)


# ------------------------------------------------------------------ WIP
def wip_commit(exp):
    ref = "refs/heads/exp/" + exp.slug
    parent = rev(ref) or rev(ORIGIN_MAIN) or rev("HEAD")
    if not parent:
        return None
    tree = build_tree(parent, [exp.rel])
    if tree == tree_of(parent):
        return None
    done, todo = exp.checkboxes()
    msg = "wip({}): {} — step {}/{}\n\n{}\n".format(exp.slug, exp.title, done, done + todo, TRAILER)
    git("update-ref", ref, commit_tree(tree, [parent], msg))
    return "{}/{}".format(done, done + todo)


# ------------------------------------------------------------------ README 목록
def render_index(base, shipping):
    rows = [e for e in list_experiments()
            if e.status == "done" and (e.slug in shipping or exists_in(base, e.rel + "/NOTE.md"))]
    if not rows:
        return "_아직 완료된 실험이 없습니다._"
    rows.sort(key=lambda e: (e.meta.get("date") or "", e.slug), reverse=True)
    lines = ["| 날짜 | 실험 | 태그 | Steps |", "|---|---|---|---|"]
    for e in rows:
        done, todo = e.checkboxes()
        tags = " ".join("`{}`".format(t) for t in e.tags()) or "-"
        lines.append("| {} | [{}]({}/NOTE.md) | {} | {} |".format(
            e.meta.get("date") or "-", e.title.replace("|", "\\|"), e.rel, tags, done + todo))
    return "\n".join(lines)


def update_readme(base, shipping):
    readme = ROOT / "README.md"
    if not readme.is_file():
        return
    text = readme.read_text(encoding="utf-8")
    if INDEX_START not in text or INDEX_END not in text:
        return
    head, rest = text.split(INDEX_START, 1)
    _, tail = rest.split(INDEX_END, 1)
    new = "{}{}\n{}\n{}{}".format(head, INDEX_START, render_index(base, shipping), INDEX_END, tail)
    if new != text:
        readme.write_text(new, encoding="utf-8")


# ------------------------------------------------------------------ ship
def ship(branch, title, body, paths, base):
    """paths 를 base 위에 올린 커밋을 branch 로 push → PR → squash merge. 변경 없으면 None."""
    ref = "refs/heads/" + branch
    tip = rev(ref)
    tree = build_tree(base, paths)
    if tree == tree_of(base):
        if tip:
            git("update-ref", "-d", ref)
        return None
    if tip and is_ancestor(base, tip):
        parents = [tip]
    elif tip:
        parents = [tip, base]  # WIP 기록을 보존하면서 최신 main 위로
    else:
        parents = [base]
    git("update-ref", ref, commit_tree(tree, parents, "{}\n\n{}\n".format(title, TRAILER)))
    run(["git", "push", "-q", "-f", "origin", "{0}:{0}".format(ref)], env=NET_ENV)

    existing = json.loads(gh("pr", "list", "--head", branch, "--state", "open",
                             "--json", "number,url", "--limit", "1") or "[]")
    if existing:
        num, url = existing[0]["number"], existing[0]["url"]
    else:
        url = gh("pr", "create", "--base", "main", "--head", branch,
                 "--title", title, "--body", body).splitlines()[-1].strip()
        num = url.rstrip("/").rsplit("/", 1)[-1]

    last = None
    for attempt in range(4):  # 막 만든 PR 은 mergeable 계산이 늦을 수 있다
        try:
            gh("pr", "merge", str(num), "--squash", "--body", TRAILER)
            last = None
            break
        except GitError as e:
            last = e
            time.sleep(3 * (attempt + 1))
    if last:
        raise last
    run(["git", "push", "-q", "origin", "--delete", branch], env=NET_ENV, check=False)
    git("update-ref", "-d", ref)
    return num, url


def exp_body(exp):
    done, todo = exp.checkboxes()
    parts = ["실험 노트: `{}/NOTE.md` · Steps {}/{}".format(exp.rel, done, done + todo)]
    for heading in ("질문", "결론"):
        sec = exp.section(heading)
        if sec:
            parts.append("### {}\n{}".format(heading, sec))
    parts.append(PR_FOOTER)
    return "\n\n".join(parts)


def stale_journals(base):
    out = []
    if not JOURNAL_DIR.is_dir():
        return out
    for p in sorted(JOURNAL_DIR.glob("*.md")):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem) or p.stem >= today():
            continue  # 오늘 일지는 아직 쓰는 중 → 다음 날 merge
        path = rel(p)
        if git("hash-object", "--", path) != rev("{}:{}".format(base, path)):
            out.append(path)
    return out


def sync_main(shipped):
    """로컬 main 을 origin/main 으로 fast-forward (작업 트리의 미커밋 변경은 보존)."""
    old, new = rev("HEAD"), fetch_main()
    if not new or old == new:
        return None
    if not is_ancestor(old, new):
        return "⚠️ 로컬 main 에 push 안 된 커밋이 있어 동기화를 건너뛰었어요 (`git status` 확인)."
    changed = [p for p in git("diff", "--name-only", "-z", old, new).split("\0") if p]
    git("reset", "-q", "--mixed", new)
    for path in changed:
        if any(path == s or path.startswith(s.rstrip("/") + "/") for s in shipped):
            continue  # 방금 올린 파일: 작업 트리가 원본
        fp = ROOT / path
        wt = git("hash-object", "--", path) if fp.is_file() else None
        if wt != rev("{}:{}".format(old, path)):
            continue  # 로컬에서 고친 파일은 건드리지 않음
        if exists_in(new, path):
            git("checkout", new, "--", path)
        elif fp.exists():
            fp.unlink()
    return "🔄 로컬 main 을 origin/main 과 맞췄어요."


# ------------------------------------------------------------------ main
def lock_path():
    return ROOT / git("rev-parse", "--git-dir") / "lab-ship.lock"


def acquire(lock):
    try:
        if lock.exists() and time.time() - lock.stat().st_mtime > 600:
            lock.unlink()
        fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return True
    except FileExistsError:
        return False


def work(notes, errors):
    branch = git("symbolic-ref", "--short", "-q", "HEAD", check=False)
    if branch != "main":
        notes.append("ℹ️ 현재 브랜치가 main 이 아니라서({}) 자동 commit/merge 를 건너뛰었어요.".format(
            branch or "detached HEAD"))
        return

    ready = []
    for exp in list_experiments():
        if not exp.note.is_file() or exp.stale_files() or exp.missing_step_sections():
            continue  # 기록이 먼저
        try:
            if exp.status == "done":
                _, todo = exp.checkboxes()
                if todo == 0 and exp.todo_count() == 0 and changed_vs(ORIGIN_MAIN, [exp.rel]):
                    ready.append(exp)
            else:
                r = wip_commit(exp)
                if r:
                    notes.append("💾 `{}` 로컬 WIP 커밋 (step {})".format(exp.slug, r))
        except GitError as e:
            errors.append("`{}` WIP 커밋 실패: {}".format(exp.slug, e))

    journals = stale_journals(ORIGIN_MAIN)
    if not ready and not journals:
        return

    shipped = []
    try:
        base = fetch_main()
        for exp in ready:
            try:
                update_readme(base, {exp.slug})
                title = "exp({}): {}{}".format(exp.slug, exp.title,
                                               " (업데이트)" if exists_in(base, exp.rel + "/NOTE.md") else "")
                res = ship("exp/" + exp.slug, title, exp_body(exp), [exp.rel, "README.md"], base)
                shipped += [exp.rel, "README.md"]
                if res:
                    notes.append("🚀 `{}` → PR #{} merge 완료: {}".format(exp.slug, *res))
                    base = fetch_main()
            except GitError as e:
                errors.append("`{}` ship 실패: {}".format(exp.slug, e))

        journals = stale_journals(base)
        if journals:
            try:
                dates = [Path(p).stem for p in journals]
                label = dates[0] if len(dates) == 1 else "{} ~ {}".format(dates[0], dates[-1])
                body = "학습 일지 {}\n\n{}".format(", ".join("`{}`".format(p) for p in journals), PR_FOOTER)
                res = ship("journal/" + dates[-1], "journal: " + label, body, journals, base)
                shipped += journals
                if res:
                    notes.append("📓 journal {} → PR #{} merge 완료: {}".format(label, *res))
            except GitError as e:
                errors.append("journal ship 실패: {}".format(e))
    finally:
        if shipped:
            try:
                msg = sync_main(shipped)
                if msg:
                    notes.append(msg)
            except GitError as e:
                errors.append("로컬 main 동기화 실패: {}".format(e))


def main():
    data = read_input()
    if not is_git_repo() or not rev(ORIGIN_MAIN):
        return 0
    lock = lock_path()
    if not acquire(lock):
        return 0
    notes, errors = [], []
    try:
        work(notes, errors)
    except GitError as e:
        errors.append(str(e))
    finally:
        try:
            lock.unlink()
        except OSError:
            pass

    for line in notes + errors:
        log("ship.log", line)
    if errors and not data.get("stop_hook_active"):
        emit({
            "decision": "block",
            "reason": "🚀 ship hook 실패 — 원인을 확인해 고치거나(인증·네트워크·충돌), "
                      "직접 해결이 어려우면 사용자에게 보고하세요. main 에 직접 push 하지 마세요.\n"
                      + "\n".join(errors + notes),
        })
    elif notes or errors:
        emit({"systemMessage": "\n".join(notes + errors)})
    return 0


if __name__ == "__main__":
    sys.exit(main())
