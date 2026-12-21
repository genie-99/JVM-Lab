#!/usr/bin/env python3
"""Hook 1-b (Stop): 실험 기록(NOTE.md)이 코드보다 뒤처져 있으면 종료를 막는다.

검사 항목
  1. experiments/<실험>/ 에 코드가 있는데 NOTE.md 가 없음
  2. NOTE.md 보다 나중에 바뀐 파일이 있음 (= 아직 기록 안 한 변경)
  3. StepNN.java 가 있는데 NOTE.md 에 '## Step N' 섹션이 없음
  4. status: done 인데 '<!-- TODO' 가 남았거나 체크 안 된 step 이 있음
  5. experiments/ 밖에 .java 파일이 있음

이미 한 번 막았는데(stop_hook_active) 또 남아 있으면, 무한 루프를 피하려고
막지 않고 사용자에게 경고만 보여 준다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lab_common import emit, list_experiments, read_input, rel, stray_java  # noqa: E402


def names(paths, limit=5):
    shown = ", ".join("`{}`".format(Path(p).name) for p in paths[:limit])
    return shown + (" 외 {}개".format(len(paths) - limit) if len(paths) > limit else "")


def problems():
    out = []
    for exp in list_experiments():
        if not exp.note.is_file():
            files = exp.files()
            if files:
                out.append("- `{}`: NOTE.md 가 없어요 ({}) → `templates/NOTE.md` 형식으로 만들고 "
                           "step 기록을 남기세요.".format(exp.rel, names(files)))
            continue
        stale = exp.stale_files()
        if stale:
            out.append("- `{}`: NOTE.md 이후에 바뀐 파일 {} → 해당 `## Step N` 섹션"
                       "(코드 발췌 · 실행 명령 · 실제 출력 · 관찰)을 갱신하세요.".format(exp.slug, names(stale)))
        missing = exp.missing_step_sections()
        if missing:
            out.append("- `{}`: Step {} 코드에 대응하는 `## Step N` 섹션이 없어요.".format(
                exp.slug, ", ".join(str(n) for n in missing)))
        if exp.status == "done":
            _, todo = exp.checkboxes()
            if exp.todo_count():
                out.append("- `{}`: status: done 인데 `<!-- TODO` 가 {}개 남았어요.".format(
                    exp.slug, exp.todo_count()))
            if todo:
                out.append("- `{}`: status: done 인데 체크 안 된 step 이 {}개 있어요 "
                           "(끝내거나 계획에서 빼세요).".format(exp.slug, todo))
    stray = stray_java()
    if stray:
        out.append("- experiments/ 밖의 Java 파일 {} → `experiments/<날짜-주제>/` 로 옮기고 NOTE.md 에 "
                   "기록하세요 (사용자가 만든 파일이면 옮기기 전에 확인).".format(
                       ", ".join("`{}`".format(rel(p)) for p in stray[:5])))
    return out


def main():
    data = read_input()
    found = problems()
    if not found:
        return 0
    body = "\n".join(found)
    if data.get("stop_hook_active"):
        emit({"systemMessage": "📝 아직 기록되지 않은 실험이 있어요:\n" + body})
    else:
        emit({
            "decision": "block",
            "reason": "📝 JVM-Lab 기록 규칙: 끝내기 전에 아래를 md 에 기록하세요.\n" + body +
                      "\n(형식: templates/NOTE.md, 규칙: CLAUDE.md '기록 규칙')",
        })
    return 0


if __name__ == "__main__":
    sys.exit(main())
