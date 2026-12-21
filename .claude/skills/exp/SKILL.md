---
name: exp
description: JVM-Lab 에서 Java/JVM 실험을 step 단위로 진행한다 — new <주제>(새 실험 + step 계획), next(다음 step 과제), check(사용자가 친 코드 리뷰 · 실행 · 해설 · 기록), hint(힌트 한 단계 더), done(마무리 → PR merge), status(진행 현황). "실험 시작하자", "다음 step", "다 쳤어", "돌려봐", "힌트 줘", "실험 끝" 같은 말에도 쓴다.
argument-hint: "new <주제> | next | check [N] | hint | done | status"
---

# /exp — step 실험 진행

입력: `$ARGUMENTS` (비어 있으면 `status` 를 보여 주고 다음 할 일을 제안)

**현재 실험** = `experiments/` 에서 `status: wip` 인 가장 최근 폴더. 여러 개면 어느 것인지 묻는다.

원칙: 사용자가 직접 친다. Claude 는 정답 코드를 먼저 주지 않고, 예측을 듣기 전에 결과를 말하지 않는다.

## new <주제>

1. slug(영문 kebab-case)와 한국어 제목, 태그를 정한다.
2. `python3 scripts/new_exp.py <slug> "<제목>" <tag1,tag2>` 실행.
3. NOTE.md 를 채운다.
   - **질문**: 이 실험으로 확인할 것 1~2문장.
   - **Step 계획**: 3~6개. 쉬운 관찰에서 JVM 내부로 내려간다.
     흐름 예: 현상 관찰 → 조건 바꿔 보기 → 도구로 증거 보기(`javap`, `-Xlog`, `jcmd`, JFR) → 반례/경계.
     각 step 은 "직접 쳐서 실행하면 눈으로 확인되는 것" 하나.
4. Step 1 과제를 아래 형식으로 내고 사용자의 예측을 기다린다.

## 과제 형식 (new · next 공통)

```
### Step N — <제목>
- 목표: <이 step 에서 확인할 것>
- 만들 파일: experiments/<slug>/StepNN.java
- 할 일: 1) … 2) … 3) …
- 힌트: <필요한 API · 문법 · 옵션 이름만>
- 실행: java [JVM 옵션] experiments/<slug>/StepNN.java
- ❓ 예측: 실행하면 어떻게 나올까요? 그렇게 생각한 이유는?
```

- 파일 방식은 실험마다 하나로 통일한다: `StepNN.java` (단일 파일 실행) 또는 `stepN/Main.java`
  (`cd …/stepN && javac Main.java && java Main` — 자료가 javac/javap 를 그대로 쓰거나 step 마다 같은 클래스 이름을 쓸 때).
- 골격이 필요하면 빈칸(`/* ??? */`)이 있는 수준까지만 준다.
- NOTE.md 에 `## Step N — <제목>` 섹션을 만들고 **목표**를 적어 둔다.
- 사용자가 예측을 말하면 NOTE.md **예측** 칸에 그대로 적는다.

## check [N]

사용자가 "다 쳤어" / "돌려봐" 할 때. N 이 없으면 가장 최근 StepNN.java.

1. **리뷰**: 코드를 읽고 버그나 의도와 다른 부분을 짚는다. 고치는 건 사용자 (요청하면 Claude).
2. **실행**: 과제의 실행 명령 그대로. 출력은 journal 에 자동 기록된다.
   컴파일 에러면 메시지를 해석해 힌트만 주고 사용자가 고치게 한다.
3. **해설**: 예측 vs 실제, 왜 그런지 JVM 관점에서. 가능하면 증거를 함께 (`javap -c -v`, GC 로그 등).
4. **기록**: NOTE.md `## Step N` — 코드 발췌, 실행 명령, 실제 출력, 관찰 / 해설, 예측과 비교. 계획 체크박스 `[x]`.
5. 이 step 을 더 파볼지, 다음 step 으로 갈지 묻는다. 계획을 바꾸면 Step 계획도 고친다.

## next

다음 미완료 step 의 과제를 낸다 (과제 형식). 직전 step 기록이 비어 있으면 먼저 채운다.

## hint

한 번에 한 단계씩, 지금 몇 단계인지 표시한다.
1단계 개념 · API 이름 → 2단계 의사코드 → 3단계 빈칸 골격 → 4단계 전체 코드 (사용자가 원할 때만).

## done

1. 계획 체크박스가 전부 `[x]` 인지 확인. 안 한 step 은 사용자와 정해서 끝내거나 계획에서 뺀다.
2. **결론**(질문에 대한 답 + 핵심 배운 점 3줄)과 **더 파볼 것**을 쓰고 `<!-- TODO` 를 전부 지운다.
3. frontmatter 를 `status: done` 으로 바꾼다.
4. 응답이 끝나면 ship hook 이 `exp/<slug>` → PR → squash merge 한다. 결과 메시지를 사용자에게 전한다.
   다시 고칠 일이 생기면 `status: wip` 으로 돌리면 된다 (다시 done 이 되면 "업데이트" PR).

## status

`experiments/*/NOTE.md` 를 읽어 표로 보여 준다: 실험, status, step 진행(체크 수/전체), 다음 할 일.
