#!/usr/bin/env python3
"""새 실험 폴더 만들기.

  python3 scripts/new_exp.py <slug> "<제목>" [tag1,tag2]

  예) python3 scripts/new_exp.py string-intern "String.intern 과 String Pool" string,heap
      → experiments/string-intern/NOTE.md   (날짜는 NOTE.md 의 date: 에 기록)
"""
import datetime
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def jdk_version():
    try:
        err = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr
    except OSError:
        return "unknown"
    ver = re.search(r'version "([^"]+)"', err)
    vendor = re.search(r"Runtime Environment (\w+)", err)
    out = ver.group(1) if ver else "unknown"
    if vendor and vendor.group(1) not in ("OpenJDK", "Java"):
        out += " ({})".format(vendor.group(1))
    return out


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    slug = sys.argv[1].strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", slug):
        print("slug 는 영문 소문자 · 숫자 · 하이픈만 쓸 수 있어요: " + slug, file=sys.stderr)
        return 2
    title = sys.argv[2].strip()
    tags = [t.strip() for t in (sys.argv[3] if len(sys.argv) > 3 else "").split(",") if t.strip()]
    date = datetime.date.today().isoformat()
    name = slug
    target = ROOT / "experiments" / name
    if target.exists():
        print("이미 있어요: experiments/{0} — 다른 이름을 쓰세요 (예: {0}-2)".format(name), file=sys.stderr)
        return 1

    note = (ROOT / "templates" / "NOTE.md").read_text(encoding="utf-8")
    for key, value in {
        "{{TITLE_YAML}}": title.replace("\\", "\\\\").replace('"', '\\"'),
        "{{TITLE}}": title,
        "{{DATE}}": date,
        "{{SLUG}}": name,
        "{{JDK}}": jdk_version(),
        "{{TAGS}}": ", ".join(tags),
    }.items():
        note = note.replace(key, value)

    target.mkdir(parents=True)
    (target / "NOTE.md").write_text(note, encoding="utf-8")
    print("experiments/{}/NOTE.md".format(name))
    return 0


if __name__ == "__main__":
    sys.exit(main())
