"""JVM-Lab hook 공용 모듈 (Python 3.9+ 표준 라이브러리만 사용)."""
import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
EXP_DIR = ROOT / "experiments"
JOURNAL_DIR = ROOT / "journal"
LOG_DIR = ROOT / ".claude" / "logs"
HOME = str(Path.home())

# StepNN*.java  (Step01.java, Step2_Intern.java ...)
STEP_FILE_RE = re.compile(r"^Step0*(\d+)(?!\d).*\.java$", re.I)
# stepN/ 폴더 안의 파일 (step1/Main.java ...)
STEP_DIR_RE = re.compile(r"^step0*(\d+)$", re.I)
TODO_RE = re.compile(r"<!--\s*TODO")
FRONT_RE = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|\Z)", re.S)


class GitError(RuntimeError):
    pass


def run(cmd, env=None, input_text=None, check=True):
    r = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True,
                       env=env, input=input_text)
    if check and r.returncode != 0:
        raise GitError("$ {}\n{}".format(" ".join(cmd), (r.stderr or r.stdout).strip()))
    return r


def git(*args, env=None, input_text=None, check=True):
    return run(["git", *args], env=env, input_text=input_text, check=check).stdout.strip()


def rev(ref):
    r = run(["git", "rev-parse", "--verify", "-q", ref], check=False)
    return r.stdout.strip() if r.returncode == 0 else None


_IS_REPO = None


def is_git_repo():
    global _IS_REPO
    if _IS_REPO is None:
        _IS_REPO = run(["git", "rev-parse", "--is-inside-work-tree"], check=False).returncode == 0
    return _IS_REPO


def read_input():
    try:
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except Exception:
        return {}


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False))


def sanitize(text):
    """공개 저장소에 홈 디렉터리 경로(사용자 이름)가 남지 않게 ~ 로 바꾼다."""
    return (text or "").replace(HOME, "~")


def today():
    return datetime.date.today().isoformat()


def now_hm():
    return datetime.datetime.now().strftime("%H:%M")


def log(name, msg):
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_DIR / name, "a", encoding="utf-8") as f:
            f.write("[{}] {}\n".format(datetime.datetime.now().isoformat(timespec="seconds"), msg))
    except OSError:
        pass


def rel(path):
    return Path(path).resolve().relative_to(ROOT.resolve()).as_posix()


def project_files(subpath=""):
    """.gitignore 를 존중하는 파일 목록. git 저장소가 아니면 os.walk 로 대신한다."""
    if is_git_repo():
        args = ["ls-files", "--cached", "--others", "--exclude-standard", "-z"]
        if subpath:
            args += ["--", subpath]
        out = run(["git", *args], check=False).stdout
        paths = [ROOT / p for p in out.split("\0") if p]
    else:
        base = ROOT / subpath if subpath else ROOT
        paths = []
        for d, dirs, files in os.walk(str(base)):
            dirs[:] = [x for x in dirs if not x.startswith((".", "_")) and x not in ("out", "build", "target")]
            paths += [Path(d) / f for f in files if not f.endswith(".class")]
    return sorted({p for p in paths if p.is_file()})


def parse_frontmatter(text):
    meta = {}
    m = FRONT_RE.match(text)
    if not m:
        return meta
    for line in m.group(1).splitlines():
        if not line.strip() or line.lstrip().startswith("#") or ":" not in line:
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if v[:1] in ("'", '"'):
            end = v.find(v[0], 1)
            v = v[1:end] if end > 0 else v[1:]
        else:
            v = re.sub(r"\s+#.*$", "", v).strip()
        meta[k.strip().lower()] = v
    return meta


class Experiment:
    """experiments/<YYYY-MM-DD-slug>/ 하나."""

    def __init__(self, path):
        self.path = Path(path)
        self.slug = self.path.name
        self.rel = rel(self.path)
        self.note = self.path / "NOTE.md"
        self.text = self.note.read_text(encoding="utf-8") if self.note.is_file() else ""
        self.meta = parse_frontmatter(self.text)

    @property
    def status(self):
        return (self.meta.get("status") or "wip").strip().lower()

    @property
    def title(self):
        return self.meta.get("title") or self.slug

    def files(self):
        return [p for p in project_files(self.rel) if p.name != "NOTE.md" or p.parent != self.path]

    def stale_files(self):
        """NOTE.md 보다 나중에 바뀐 파일 = 아직 기록되지 않은 변경."""
        if not self.note.is_file():
            return self.files()
        t = self.note.stat().st_mtime
        return [p for p in self.files() if p.stat().st_mtime > t]

    def step_numbers(self):
        """코드가 있는 step 번호: StepNN*.java 파일, 또는 stepN/ 폴더 안의 파일."""
        nums = set()
        for p in self.files():
            parts = p.relative_to(self.path).parts
            m = STEP_DIR_RE.match(parts[0]) if len(parts) > 1 else None
            m = m or STEP_FILE_RE.match(p.name)
            if m:
                nums.add(int(m.group(1)))
        return sorted(nums)

    def missing_step_sections(self):
        return [n for n in self.step_numbers()
                if not re.search(r"^##\s+Step\s*0*{}(?!\d)".format(n), self.text, re.M | re.I)]

    def todo_count(self):
        return len(TODO_RE.findall(self.text))

    def checkboxes(self):
        done = len(re.findall(r"^\s*[-*]\s+\[[xX]\]", self.text, re.M))
        todo = len(re.findall(r"^\s*[-*]\s+\[ \]", self.text, re.M))
        return done, todo

    def section(self, heading):
        m = re.search(r"^##\s+{}[^\n]*\n(.*?)(?=^##\s|\Z)".format(re.escape(heading)),
                      self.text, re.M | re.S)
        if not m:
            return ""
        return re.sub(r"<!--.*?-->", "", m.group(1), flags=re.S).strip()

    def tags(self):
        raw = self.meta.get("tags", "").strip().strip("[]")
        return [t.strip().strip("'\"") for t in raw.split(",") if t.strip()]


def list_experiments():
    if not EXP_DIR.is_dir():
        return []
    return [Experiment(p) for p in sorted(EXP_DIR.iterdir())
            if p.is_dir() and not p.name.startswith((".", "_"))]


def stray_java():
    """experiments/<폴더>/ 밖에 있는 .java 파일."""
    out = []
    for p in project_files():
        if p.suffix != ".java":
            continue
        parts = Path(rel(p)).parts
        if len(parts) >= 3 and parts[0] == "experiments":
            continue
        out.append(p)
    return out
