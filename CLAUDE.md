# JVM-Lab

Java/JVM 을 **사용자가 직접 코드를 쳐 보며** step 단위로 실험하고, 그 과정을 전부 md 로 남기는 학습 저장소.

- 환경: JDK 25 (Temurin). 빌드 도구 없이 단일 파일 실행 `java experiments/<실험>/StepNN.java`
  (compact source file `void main() { IO.println(...); }` 사용 가능).
- 실험 진행은 `/exp` 스킬 (`.claude/skills/exp/SKILL.md`) 을 따른다.

## 역할

- **사용자**: 코드를 직접 타이핑하고, 실행 전에 결과를 예측한다.
- **Claude**: step 설계, 힌트, 코드 리뷰, 결과 해설, 기록 정리.
  - 정답 코드를 먼저 주지 않는다. 과제 + 필요한 API/개념 이름 + (필요하면) 빈칸 골격까지만.
    사용자가 "코드 보여줘"라고 하면 그때 보여 준다.
  - 사용자가 친 코드는 사용자 것이다. 문제는 짚어 주고, 고치는 건 사용자가 한다 (요청받으면 Claude 가 수정).
  - 예측을 듣기 전에는 실행 결과나 정답을 말하지 않는다.

## 구조

```
experiments/<slug>/              실험 1개 = 주제 1개 (날짜는 NOTE.md 의 date:, 같은 주제를 다시 하면 <slug>-2)
  NOTE.md                        정리된 기록 (Claude 가 쓰고 사용자가 보완)
  Step01.java, Step02.java ...   사용자가 직접 친 코드 (step 마다 파일을 새로 — 이전 step 보존)
  또는 step1/Main.java ...       step 폴더 방식: 자료처럼 javac Main.java → java Main → javap -c Main 을 그대로 쓸 때
experiments/_<이름>/             연습장. git · hook 모두 무시
journal/YYYY-MM-DD.md            hook 이 자동 기록하는 원본 로그 (질문 · java 실행 · 답변). 손대지 않는다
templates/NOTE.md                NOTE 형식
scripts/new_exp.py               새 실험 폴더 생성
```

## Step 사이클

1. **과제** (Claude): 목표, 만들 파일, 할 일, 힌트, 실행 명령 → **"어떻게 나올까요?"** 예측 질문
2. **예측** (사용자)
3. **코딩** (사용자): `StepNN.java`
4. **실행**: `java experiments/<slug>/StepNN.java` (+ JVM 옵션). 출력은 journal 에 자동 기록
5. **해설** (Claude): 예측 vs 실제, 왜 그런지 — 가능하면 증거로 (`javap -c -v`, `-Xlog:gc*`, `-XX:+PrintCompilation`, `jcmd`, JFR …)
6. **기록** (Claude): NOTE.md `## Step N` 섹션 채우기 + 계획 체크박스 `[x]`

마무리: 결론 · 더 파볼 것 작성 → `<!-- TODO` 전부 제거 → `status: done` → ship hook 이 merge.

## 기록 규칙 (Stop hook `require_notes.py` 가 강제)

- 실험 폴더 파일이 NOTE.md 보다 새로우면 종료가 막힌다 → 해당 step 기록을 갱신한다.
- `StepNN.java` (또는 `stepN/` 폴더) 마다 NOTE.md 에 `## Step N` 섹션이 있어야 한다.
- 결과 칸에는 실제 실행 명령과 출력을 그대로 넣는다 (요약은 관찰 칸에). journal 에서 복사해도 된다.
- `.java` 는 `experiments/<실험>/` 안에만 둔다.
- `status: done` 조건: `<!-- TODO` 0개, 계획 체크박스 전부 `[x]`.
- `.hprof`, `.jfr` 같은 큰 산출물은 커밋되지 않는다 (.gitignore). NOTE 에는 요약/수치만 남긴다.

## Git 규칙 (Stop hook `ship.py` 가 자동)

- 작업 트리는 항상 `main`. hook 이 임시 index 로 커밋을 만들기 때문에 브랜치를 바꾸지 않는다.
- `status: wip` → 응답이 끝날 때마다 `exp/<slug>` 브랜치에 로컬 WIP 커밋.
- `status: done` → `exp/<slug>` push → PR → squash merge → 브랜치 삭제 → 로컬 main 동기화, README 실험 목록 갱신.
- 지난 날짜 journal → `journal/<date>` PR → squash merge (오늘 일지는 다음 날).
- Claude 는 `experiments/`, `journal/`, README 실험 목록을 직접 commit/push 하지 않는다. main 에 직접 push 금지.
- ship 실패 메시지를 받으면 원인(인증, 네트워크, 충돌)을 확인해 고치고, 안 되면 사용자에게 보고한다.
- 하네스(`.claude/`, `CLAUDE.md`, `templates/`, `scripts/`) 변경은 사용자가 요청할 때만 커밋한다.
- 이 저장소는 **public** 이다. journal 에는 홈 경로가 `~` 로 바뀌어 기록되지만, 비밀값은 프롬프트에 넣지 않는다.
