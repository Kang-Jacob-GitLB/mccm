# mccm

**m**y-**c**laude-**c**ode-**m**arketplace — Claude Code 플러그인 마켓플레이스.

## 플러그인

### env — 환경 동기화

새 PC나 다른 장비에서 Claude Code를 쓸 때마다 플러그인, MCP 서버, hooks, settings를 하나씩 다시 설정해야 하고, 팀원에게 구두로 전달하거나 문서를 따로 만들어야 하며, 설정이 각 PC에 흩어져 있어서 어디가 최신인지 알 수 없고, settings.json을 직접 복사하면 경로(홈 디렉토리, 사용자명)가 달라서 그대로 안 된다.

env 플러그인은 `mccm.json` 파일 하나에 환경 전체를 선언적으로 정의하고, GitHub Gist에 저장해서 어디서든 동기화할 수 있게 한다. 경로의 머신 의존값은 `${HOME}`, `${USER}` 변수로 자동 치환되어 OS/사용자가 달라도 동작한다.

| 스킬 | 설명 |
|------|------|
| [download](plugins/env/skills/download/) | Gist → 로컬 적용 — 충돌 시 사용자 확인, 로컬 전용 항목 삭제 선택, herdr 설정 복원(미리보기 후 승인) |
| [upload](plugins/env/skills/upload/) | 로컬 → Gist 업로드 — Gist 전용 항목 삭제 선택, 사용자 확인 후 반영, herdr 설정 요약 확인 후 업로드 |

**사전 요구사항:** [GitHub CLI (`gh`)](https://cli.github.com/) 설치 및 인증 (`gh auth login`)

> **⚠️ 보안 주의:**
> - **MCP 토큰:** `env` 키(API 토큰 등)가 포함된 MCP 서버는 업로드 시 기본 제외됩니다. 명시적으로 선택해야 포함됩니다.
> - **설정 토큰:** `settings.json`의 `env`에 든 인증 정보(키 이름에 `TOKEN`·`KEY`·`SECRET`·`AUTH`·`PASS`·`PWD`·`CREDENTIAL`·`HEADER`·`DSN` 등이 있거나, 값에 `Basic`/`Bearer` 또는 URL 자격증명(`://user:pass@host`)이 포함된 항목)도 업로드 시 기본 제외됩니다. 명시적으로 선택해야 포함됩니다.
> - **CLI 도구:** `clis`의 `check`/`install` 명령은 실행 전 사용자 승인이 필요합니다.
> - **hooks:** 새 hook 추가 시 사용자 확인을 거칩니다.
> - **Gist 선택:** 동일 파일명의 Gist가 여러 개이면 자동 선택 없이 사용자가 직접 고릅니다.
> - **Gist 공개 범위:** 기본 secret으로 생성되지만, 기존에 `--public`으로 만든 Gist가 있다면 secret Gist로 재생성하세요. secret Gist도 URL을 아는 사람은 접근할 수 있으므로 URL 공유에 주의하세요.

**mccm.json 관리 범위:**

| 항목 | mccm.json 키 | settings.json 매핑 |
|------|------------|-------------------|
| 마켓플레이스 | `marketplaces` | `extraKnownMarketplaces` |
| 플러그인 | `plugins` | `enabledPlugins` |
| CLI 도구 | `clis` | — (check/install 명령으로 관리) |
| MCP 서버 | `mcpServers` | `mcpServers` |
| hooks | `hooks` | `hooks` |
| 설정 | `settings` | 최상위 키 (language, env 등) |

**herdr 설정 동기화:** herdr 데스크톱 앱(`~/.config/herdr-app`, `HERDR_APP_HOME`으로 변경 가능)의 mod·layout·키·설정도 같은 secret Gist의 형제 파일 `herdr.json`으로 동기화한다. 실제 작업은 `plugins/env/scripts/herdr-sync.sh`(`pack`/`apply`)가 하고 스킬이 이를 부른다. herdr가 없는 PC에서는 조용히 건너뛴다.

- 외부 mod는 코드를 올리지 않고 출처(repo, 40자 commit, repo 안 경로)와 로컬 패치만 올린다. 출처 목록은 로컬 `~/.config/mccm/herdr-sources.json`에 직접 적는다. 출처 목록에 없는 mod는 직접 만든 mod로 보고 코드 전체를 올린다.
- 올리기 전에 민감정보 스캔(중단 시 경로만 표시)과 요약 확인을 거치고, 받을 때는 미리보기 → 키·설정 충돌을 키별로 질문 → herdr 창을 닫은 뒤 적용한다. 적용 전 `~/.config/mccm/backup/herdr-<시각>/`에 백업한다.
- `pluginPatches`는 Claude 플러그인 캐시를 고치므로 플러그인이 업데이트되면 사라지고 다음 `/download`에서 다시 적용된다.
- **하단바 Claude Code 버전:** env 플러그인의 SessionStart 훅(`plugins/env/scripts/herdr-cc-version.sh`)이 herdr 터미널(`HC_TERMINAL_ID`) 안의 세션이면 실행 중인 바이너리 버전(`CLAUDE_CODE_EXECPATH`의 `versions/<버전>`, 훅 환경에 그 변수가 없으면 `/proc/$CLAUDE_PID/exe` → `AI_AGENT`의 `claude-code_<a>-<b>-<c>` 순으로 대체)을 `~/.local/state/herdr-cc-version/<터미널>.txt`에 적는다. 설치본이 아니라 세션 기준이라 자동 업데이트 뒤에도 그 세션의 실제 버전이 보인다. session-bar mod의 로컬 패치가 이 파일을 읽어 하단바 오른쪽에 `v<버전>` 칩을 그린다(패치는 위 외부 mod 로컬 패치로 함께 동기화).

### dev — 개발 스킬팩

| 스킬 | 설명 |
|------|------|
| [commit](plugins/dev/skills/commit/) | Git 커밋 스킬 — 보안 검토, 브랜치 생성, 스테이징, 커밋 메시지 작성 |
| [pr](plugins/dev/skills/pr/) | PR 생성 스킬 — push, 제목/본문 생성, assignee, label 자동 설정, Actions 체크 추적 |
| [cleanup](plugins/dev/skills/cleanup/) | 리모트 동기화 스킬 — 기본 브랜치 이동, pull, prune, 로컬 브랜치 정리 |
| [report](plugins/dev/skills/report/) | 변경사항·PR 보고서 스킬 — 커밋/PR/브랜치 diff를 개발자 리뷰어용 HTML Artifact로. 변경 전후 대비 블록다이어그램·시퀀스 플로우를 인라인 SVG로 그리고 저장소 고유 용어 풀이와 리뷰 포인트를 붙인다 |
| [brief](plugins/dev/skills/brief/) | 비개발자용 브리핑 스킬 — 코드·PR부터 개념·기술 선택·일정까지 무엇이든 기획·PM·영업·경영진이 이해할 HTML Artifact로. 설명의 대부분을 인라인 SVG 그림이 지고 글은 그림이 못 하는 것만 남긴다. 은유는 독자의 업무(결재·재고·검사 라인 등)에서 가져오고, 「그래서 무엇을 하면 되는가」로 닫는다 |
| [deck](plugins/dev/skills/deck/) | litbig-deck 사내 래퍼 — 원본 리트빅 덱 계약은 그대로 두고 표지·엔드 곤색 고정, PDF 전에 HTML 아티팩트로 먼저 게시해 승인받기, 도식(아키텍처 다이어그램·시스템 플로우·시퀀스·상태도, 인라인 SVG) 위주 — 아이콘 카드는 비교·지표에만, 큰 제목=라벨·작은 제목=메시지 문장으로 교체, 그림자 카드 스타일을 덧씌운다. PDF만 기본(PPTX는 요청 시), 산출물은 `~/Downloads`. claude-skill 마켓플레이스의 `litbig-deck` 플러그인 필요 |
| [narration-video](plugins/dev/skills/narration-video/) | litbig-video 사내 래퍼 — claude.ai 아티팩트 슬라이드 덱을 발표자가 화면을 짚으며 말하듯 하는 나레이션 영상(4K·FHD + 자막)으로 만든다. 음성은 로컬 VoxCPM2 + t005 음색 고정(키·비용·외부 전송 없음, 참조 음성 파일은 저장소 밖 `~/.config/mccm/narration-video/voice`), 줄마다 포커스·구성도 허브·대사 칸 대신 자막. 엔진 수정분(4K 캡처·H.264 level 5.1·30fps 격자)은 앵커 패치로 덧씌우고 `qa_play.py` 로 하드웨어 디코딩까지 검수. macOS Apple Silicon 전용, claude-skill 마켓플레이스의 `litbig-video` 1.1.0 필요 |
| [meta-prompting](plugins/dev/skills/meta-prompting/) | goal 프롬프트 다듬기 — 대화형 인터뷰로 정보를 좁히고 `dev:explorer`로 코드 앵커를 찾아 4천 자 이내 명령형 프롬프트를 완성, 코드블록 출력 + 파일 저장 |

**서브에이전트 로스터 (모델 티어링)** — 워크플로·병렬 작업에서 `agentType`으로 라우팅하는 16종 전담 에이전트. 판단 난이도별 3티어(T0 haiku / T1 sonnet / T2 opus)와 위임 권한·부작용 축·강등 규칙은 [`model-routing.md`](plugins/dev/model-routing.md)에 정의되며, SessionStart 훅으로 메인 세션에 주입된다. 문서 최상단의 「위임 권한」 절은 위임을 억제하는 하네스 기본 지시와 충돌할 때 **이 정책이 우선**임을 규정한다 — 하네스는 위임 억제를 기본값으로 붙이지만, 사용자 통제 계층의 정책이 이를 덮는다.

| 티어 | 에이전트 | 역할 |
|------|---------|------|
| T0 `haiku` | explorer | 파일·심볼 위치 탐색 (읽기 전용) |
| T0 `haiku` | log-sifter | 큰 로그에서 에러·경고만 추출 |
| T0 `haiku` | build-runner | 빌드·테스트 실행 후 성패+에러 요약. 되돌릴 수 없는 명령(push·배포·하드웨어 송신)은 실행하지 않고 거부 반환 |
| T1 `sonnet` | researcher | 코드 동작 조사·호출 경로 추적·공식 문서 조회 |
| T1 `sonnet` | executor | 명세가 분명한 코드 수정 |
| T1 `sonnet` | test-writer | 테스트·재현 하네스 작성 |
| T1 `sonnet` | writer | 한국어 문서·주석·커밋/PR 본문 |
| T1 `sonnet` | code-simplifier | 기능 불변 단순화 (세션 diff 한정) |
| T1 `sonnet` | scientist | 데이터 통계 분석 (CAN 캡처·측정 로그) |
| T1 `sonnet` | designer | UI 구현 (프런트엔드 있는 저장소 한정) |
| T2 `opus` | architect | 설계·트레이드오프·구현 계획 (코드 안 씀) |
| T2 `opus` | code-reviewer | 코드 리뷰 (작성자와 다른 패스) |
| T2 `opus` | security-reviewer | 보안 결함 판정 (악용성×피해범위, 읽기 전용) |
| T2 `opus` | verifier | 적대적 검증 (반증 시도) |
| T2 `opus` | synthesizer | 다중 결과 합성·최종 판정 |
| T2 `opus` | debugger | 증상→원인 동적 진단 (유일한 T2 쓰기 권한) |

쓰기·실행 에이전트 8종(build-runner·code-simplifier·debugger·designer·executor·scientist·test-writer·verifier)의 프롬프트에는 「셸 명령 — rm」 절이 들어 있다. 하네스가 대상을 확정할 수 없는 `rm`(변수·`cd` 뒤 상대 경로·글롭·서브셸)을 `bypassPermissions`에서도 사용자 프롬프트로 넘겨 작업이 멈추기 때문에, 리터럴 절대 경로·단독 명령으로 쓰게 한다.

**감독관 모드** — [`manager-mode.md`](plugins/dev/manager-mode.md)가 `model-routing.md`와 같은 SessionStart 훅으로 주입된다. 파일 3개 이상 수정·단계가 둘 이상·독립 작업이 둘 이상인 요청이면, 사용자가 "팀"을 언급하지 않아도 메인 세션(팀 리드)이 감독관이 되어 착수(DoD 확정) → 계획 → 분배·추적 → 검증 게이트(T2 개별 호출) → 종료(체크리스트·보고, 커밋은 사용자 요청 시)를 관리한다. 팀원·서브에이전트로 스폰된 세션은 적용하지 않으며, "그냥 해" / "직접 해"로 끌 수 있다.

**작업 정책** — [`work-policy.md`](plugins/dev/work-policy.md)가 같은 SessionStart 훅으로 주입된다. 워크트리(항상 `.claude/worktrees/<slug>`, `.gitignore` 확인, 브랜치 이름을 정할 땐 `git worktree add` 후 `EnterWorktree(path=...)`), PR 머지는 항상 squash, gstack 이 있으면 웹은 `/browse`로만, graphify 조회 순서(`GRAPH_REPORT.md` → `/graphify query` → Grep)를 정한다. 예전에는 mccm Gist의 `claudeMd`로 PC마다 덮어쓰던 내용이라 PC 사이에 어긋났다 — 플러그인으로 옮겨 버전·리뷰를 거치게 했고, Gist의 `claudeMd`에는 `dev` 플러그인이 없는 세션을 위한 위임 폴백과 워크트리·squash 머지를 가리키는 한 줄 포인터만 남긴다. 서브에이전트에는 주입되지 않을 수 있어, 걸리는 규칙은 위임 프롬프트에 적어 보낸다.

### mods — Claude Code mod 모음

Claude Code mod(세션 안에서 도는 TypeScript 훅 모듈) 여러 개를 플러그인 하나에 담는다. 플러그인 하나는 hooks 모듈을 하나만 가질 수 있어, 진입점 `hooks/register.tsx`가 각 mod(`hooks/<mod>/index.tsx`)를 불러 등록한다. 특정 mod를 끄려면 `/plugin configure mods@mccm`의 `disabled`에 이름을 쉼표로 적는다.

| mod | 설명 |
|------|------|
| [pr-line](plugins/mods/hooks/pr-line/) | 내가 연 열린 PR(최대 5개)의 제목과 CI 상태를 한 줄씩. [Flightdeck](https://github.com/scasella/claude-flightdeck) 패널이 열려 있으면 그 맨 아래 `pull requests` 상자로, 닫혀 있으면 입력창 위에 표시. `#번호` 노랑, 제목·CI 수는 draft면 회색·아니면 흰색, 줄 끝은 CI 결과(✔ ✘ ◐). `gh pr list --author @me`로 15초마다·턴 끝마다 읽기만 한다. `#번호`는 누르면(터미널에 따라 Ctrl+클릭) GitHub 웹페이지로 가는 링크다(OSC 8 — 미지원 터미널에서는 번호 뒤에 URL이 흐리게 덧붙어 줄이 길어진다). |
| [action-line](plugins/mods/hooks/action-line/) | 현재 저장소의 GitHub Actions 실행(PR 실행 포함)을 workflow마다 가장 최근 것 하나씩(최대 3개), GitHub Actions 목록과 같은 생성 시각 최근 순으로. Flightdeck 패널이 열려 있으면 pr-line의 `pull requests` 상자 바로 아래 `actions` 상자로, 닫혀 있으면 입력창 위에 표시. 한 줄은 workflow 이름(흰색)·실행 번호(노란 `#324`)·브랜치/태그·이벤트(회색)·상태(✔ 성공 / ✘ 실패·시간 초과 / ◐ 진행 중 / ◌ 대기 / ⊘ 취소). 끝난 실행이면 상태 왼쪽에 완료 시각(회색, 오늘이면 `18:30`, 아니면 `11/9 18:30`). `gh run list --limit 100`으로 30초마다·턴 끝마다 읽기만 한다. `#번호`는 누르면(터미널에 따라 Ctrl+클릭) GitHub 웹페이지로 가는 링크다(OSC 8 — 미지원 터미널에서는 번호 뒤에 URL이 흐리게 덧붙어 줄이 길어진다). |
| [where-line](plugins/mods/hooks/where-line/) | 입력창 위에 지금 작업 위치를 한 줄로: `📦 저장소`(📦와 비슷한 황갈색, 맨 앞) · `⎇ 브랜치`(파랑) · `🏠 main`(노랑, 주 체크아웃) 또는 `🌿 <워크트리 이름>`(초록) · `📁 cwd`(흐림) · 현재 브랜치의 PR `#52`(노랑, draft면 흐리게 — 열린 PR일 때만, 머지·닫힘·PR 없음이면 표시 안 함. 저장소의 모든 PR은 pr-line이 보여 준다). 주 체크아웃을 노랑으로 띄워 워크트리 규칙을 상기시킨다. band 폭(`bodyColumns`)과 항목 칸 수로 줄을 직접 나눠, 다 들어가면 한 줄, 창이 좁아지면 항목 단위로 다음 줄로 넘어간다(구분점은 앞 줄 끝에 남고, PR 번호는 cwd와 함께 넘어간다) — 항목 하나가 중간에서 접히지 않고, 한 줄보다 긴 항목만 `…`로 자른다(cwd는 앞쪽, 나머지는 끝). 세션 시작·턴 끝·툴 호출 직후에 `git rev-parse`로 다시 읽고 값이 바뀔 때만 다시 그린다. PR은 인자 없는 `gh pr view`로 읽어 (toplevel, 브랜치) 단위로 30초 캐시하고, 브랜치·워크트리가 바뀌거나 Bash·PowerShell 결과에 PR 동작(`gitOperation.pr` — 생성·머지 등)이 실리면 바로 다시 읽는다. detached HEAD·git 아님이면 조회하지 않는다. `#번호`는 누르면(터미널에 따라 Ctrl+클릭) GitHub 웹페이지로 가는 링크다(OSC 8 — 미지원 터미널에서는 번호 뒤에 URL이 흐리게 덧붙어 줄이 길어진다). |
| [version-tag](plugins/mods/hooks/version-tag/) | where-line 줄 맨 오른쪽에 Claude Code 버전(`v2.1.319`, Claude 주황 — 테마 색 `claude`)을 붙인다. 세션 시작에 `$.session.version()`으로 한 번 읽어 두고, 그리는 것은 where-line이 한다(where-line을 끄면 버전도 안 보인다) |

```
╭──────────────────────────────────────────────╮
│ pull requests · 2 open                       │
│ #43 feat: WDSW2D2510-700 라이브 화면…  ✔ 6/6 │
│ #42 test: 시험용 PR (draft)            ✘ 4/6 │
╰──────────────────────────────────────────────╯
```

**사전 요구사항:** Claude Code 2.1.289 이상. pr-line은 `gh`(`gh auth login`)와 `git`, action-line은 `gh`(`gh auth login`), where-line은 `git`과 `gh`(PR 표시용, 없으면 PR만 빠진다). [Flightdeck](https://github.com/scasella/claude-flightdeck)에 의존한다(`dependencies`) — Flightdeck 패널 훅은 `next`를 부르지 않아 mods 훅이 그보다 바깥에서 돌아야 패널에 상자를 붙일 수 있고, 의존 관계 없는 사용자 설치 mod 끼리의 순서는 문서에 정해져 있지 않다. 문서화된 규칙 "의존하는 mod 가 먼저(바깥)"로 순서를 고정한다. 또 `ui.render` 매처의 `plugin` 키는 생략하면 자기 플러그인이 연 패널만 듣기 때문에, Flightdeck 패널 훅은 `plugin: '*'`를 적어야 불린다(빠지면 상자가 입력창 위로 밀려난다). mods를 설치하면 Flightdeck도 함께 설치되고, Flightdeck을 끄면 mods도 꺼진다.

**mod 추가 규칙:** `hooks/<mod>/index.tsx`에 matcher 있는 훅은 그 mod의 `register`로, matcher 없는 공용 이벤트(`session.start`·`turn.complete` 등)는 함수로 내보내 진입점이 한 번만 걸고 부른다(같은 이벤트를 matcher 없이 두 번 걸면 엔진이 거부한다). 상태 키는 mod 이름을 앞에 붙이고(`prLinePrs`), 타입은 `types/index.d.ts` 한 곳에 둔다.

### worklog — 일일/주간 워크로그 · Jira 작업 티켓

`today`는 Claude Code가 세션마다 남기는 트랜스크립트(`~/.claude/projects/<cwd-slug>/<session-id>.jsonl`)를 직접 파싱해 하루치 작업을 정리한다. 별도 hook 설치가 필요 없어 새 머신에서도 셋업 0으로 동작한다. 데이터 수집은 `prep.sh` 한 번 호출로 활동·커밋·Jira 후보·당일 워크로그를 **동시 수집**해 압축 리포트로 내며(트랜스크립트 스캔과 Jira 조회를 병렬 실행, 시각변환·경로 basename·프로젝트 해결을 스크립트가 처리해 빠르고 토큰을 아낀다), 하루를 30분 슬롯 타임라인으로 시각화한다. 선택적으로 `jira` CLI로 워크로그 입력 후보를 추정·dry-run 미리보기·실제 입력까지 반자동화한다(30분 반올림, 같은 날 기존 워크로그·점심시간 회피, 멀티라인 코멘트). 주간보고가 필요하면 `week`가 이번 주(또는 지난주) 내 Jira 워크로그를 집계해 문서 도구 등에 붙여넣을 주간보고 텍스트를 만든다(읽기 전용).

| 스킬 | 설명 |
|------|------|
| [today](plugins/worklog/skills/today/) | 오늘(또는 지정일) 트랜스크립트(로컬·WSL + `~/.config/mccm/worklog-roots`에 적은 원격 마운트 + `~/.config/mccm/worklog-remotes`에 적은 ssh 원격 머신 — 연결돼 있을 때만) → `prep.sh` 동시 수집(활동·커밋·회의·Jira 후보·당일 워크로그) → 출근·퇴근 예정(또는 총 근무시간) 확인 → 시간대·프로젝트·커밋·prompt 주제 요약 + 30분 슬롯 타임라인 + 근무시간에 맞춘 Jira 워크로그 dry-run/apply(멀티라인 코멘트, 내 담당 이슈에만 — 후보는 내 담당 미완료만, 입력 시 행마다 담당자 검사) · 맞는 활성 티켓이 없는 작업은 `jira-task-create`로 새 티켓 생성 추천 · 볼트 경로(`~/.config/mccm/vault-path`, `set-vault` 로 저장)가 설정돼 있으면 워크로그 입력 단계 이후에 PMO 볼트 프로젝트 작업이 있던 세션별 볼트 log(`log/{YYMMDD}-{slug}.md`)를 작성(전문 확인 후 `Write`) → 그 프로젝트 저장소(`projects/<key>` 는 각각 독립 git 저장소)에 지정 파일만 커밋 → push 내용 재확인 후 push(전부 `vault_log.sh`, 첫 질문에서 건너뛰기 가능·경로 설정이 없고 볼트 후보가 보이면 한 번 묻고 없으면 조용히 생략·`워크로그만` 으로 생략·`볼트 log만` 으로 단독 실행, ssh 원격 세션은 그날 트랜스크립트를 로컬 캐시로 받아 포함·코드 저장소 세션은 vault-project-map·source_repos 대응으로 포함, Jira 는 건드리지 않음) · `11:30예약` 처럼 시각을 주면 그 시각에 실행하도록 예약 |
| [week](plugins/worklog/skills/week/) | 이번 주(또는 지난주/지정 범위) 내 Jira 워크로그 집계 → 프로젝트별(이슈 제목 `[태그]` → 로컬 프로필의 프로젝트 표시명, 태그 없으면 `경상`) `■ 프로젝트` / 번호 항목 / `◦` 세부 형식에 완료일(해결일)·진행 마감(~End date)·경상 워크로그별 날짜를 붙인 작업 서술을 문서 도구에 붙여넣을 일반 텍스트 주간보고로 출력 (Jira 읽기 전용, 시간·이슈키는 본문 제외) |
| [jira-task-create](plugins/worklog/skills/jira-task-create/) | 세션 작업(커밋·PR·산출물) → 상위 에픽 아래 Jira "작업" 티켓 초안. 에픽이 없으면 최근 담당 티켓의 상위 에픽·프로필 프로젝트 미완료 에픽에서 후보 3개 추천, 참고 티켓 필드 구성 승계, createmeta 사전 확인·중복 확인·영업일 원래 추정치 → **승인 후에만** REST 생성 → 필드 검증 표 |
| [jira-epic-create](plugins/worklog/skills/jira-epic-create/) | 참고 에픽의 필드 구성(프로젝트·워크 스페이스·참조자·우선순위·레이블·제목 형식) → 새 Jira 에픽 초안. createmeta 사전 확인·같은 주제 에픽 중복 확인·영업일 원래 추정치 → **승인 후에만** REST 생성(`create-epic`: parent 포함·에픽 아닌 유형은 POST 전 거부) → 필드 검증 표. 그 아래 작업은 `jira-task-create`로 이어 생성 |

**사전 요구사항:** `today` 요약은 `jq`만 있으면 동작(트랜스크립트 직접 파싱). Jira 워크로그 입력(`today`)·주간 집계(`week`)·티켓 생성(`jira-task-create`·`jira-epic-create`)은 [`jira` CLI](https://github.com/ankitpokhrel/jira-cli)(`jira init` + `JIRA_API_TOKEN` env) + `curl`·`base64`·`jq` 필요.

**개인화(선택):** 표시 이름·보고서 문체·이슈키 예시·주간보고 템플릿 등을 자신에게 맞추려면 `plugins/worklog/worklog.example.json`을 `~/.config/mccm/worklog.json`으로 복사해 값을 채운다. 설정이 없어도 `today`·`week`는 SKILL.md 기본 규칙 그대로 동작한다 — 개인화는 선택이지 필수가 아니다. 자세한 위치·검증 방법은 아래 「워크로그 개인화」 절 참고. `jira-task-create`는 별도 프로필 `~/.config/mccm/jira-task.json`(예시 `plugins/worklog/jira-task.example.json`)에서 기본 프로젝트·에픽 후보 프로젝트·참조자·레이블을 읽는다 — 참고 티켓을 주면 그 값이 우선하되 **작업 티켓 프로젝트는 프로필 `project`로 고정**된다(참고 티켓·에픽이 다른 프로젝트여도 바뀌지 않고, 스크립트가 불일치 payload를 POST 전에 거부한다). 프로필이 없어도 동작하며, `project`가 비어 있으면 처음 한 번 묻고 프로필에 저장한다.

### pmo — PMO 볼트 질문

PMO 볼트(Obsidian, `projects/<key>` 가 각각 독립 git 저장소)에 대한 질문에 어느 디렉터리에서 연 세션이든 답한다. 답하기 전에 볼트 루트와 대상 프로젝트 저장소만 fetch → fast-forward 로 가볍게 최신화하고(30분 이내 sync 는 생략, 로컬 커밋이 앞서거나 갈라졌거나 미커밋 변경과 충돌하거나 루트 원격이 `projects/` 를 건드리면 받지 않음, 실패해도 로컬 기준으로 답하며 끝에 최신화 상태를 표시), 볼트의 `vault-search-order` 규칙 순서로 찾아 출처와 함께 답한다. 볼트에는 아무것도 쓰지 않는다.

| 스킬 | 설명 |
|------|------|
| [ask](plugins/pmo/skills/ask/) | PMO 볼트 질문 답변 — `vault_ask.sh` 로 볼트 위치·프로젝트 표(key·고객사·코드·별칭)·가벼운 sync 를 처리하고, 프로젝트가 모호하면 되묻는다. 검색 순서는 프로젝트 `context/` → `log/` → `output/` → 공통 `resources/`·`knowledge/` → Drive 지식 DB. 답은 결론 먼저, 근거는 볼트 `파일:줄`·Drive `web_link`, 끝에 최신화 상태 한 줄(수치가 문서끼리 다르면 출처·날짜와 판단 근거를 함께 보인다) |

**볼트 경로:** `worklog` 의 `vault_log.sh set-vault DIR` 와 같은 설정(`~/.config/mccm/vault-path`, env `MCCM_VAULT_PATH` 로 덮어쓰기)을 공유한다 — 한쪽에서 저장하면 다른 쪽도 쓴다. 설정이 없으면 안내만 하고 멈춘다.

**Drive 지식 DB:** `drive_search`·`drive_read`(vault-search MCP)는 볼트 루트의 `.mcp.json` 으로만 연결되므로 볼트 밖 세션에서는 미연결일 수 있다. 그때는 "Drive 지식 DB 미연결"이라고 밝히고 볼트 파일만으로 답한다.

**사전 요구사항:** `git` 필수, `timeout`/`gtimeout`(GNU coreutils)은 권장(둘 다 없으면 lowSpeed 설정과 백그라운드 감시로 fetch 시간을 제한). 네트워크 sync 가 실패해도 로컬 볼트 기준으로 답한다.

## 설치 방법

```bash
claude plugin marketplace add Kang-Jacob-GitLB/mccm
claude plugin install env@mccm
```

설치 후 `/download` 실행하면 Gist의 mccm.json 기반으로 전체 환경(플러그인, MCP, hooks, settings)이 구성된다.

환경을 변경한 후 `/upload`로 Gist에 반영하면 다른 PC에서 `/download`로 동기화할 수 있다.

## 프로젝트별 커스터마이즈

각 스킬은 프로젝트의 `CLAUDE.md`에서 해당 섹션을 찾아 **명시된 슬롯만** 오버라이드한다. 명시되지 않은 슬롯은 기본값을 사용한다. 각 슬롯의 기본값은 해당 SKILL.md를 참조한다.

| 스킬 | CLAUDE.md 섹션 | 슬롯 |
|------|---------------|------|
| commit | `## mccm:Commit Conventions` | language, title-format, types, title-max-length, body, branch-prefixes, branch-format |
| pr | `## mccm:PR Conventions` | base-branch, language, title-format, types, title-max-length, body-format, label-map, auto-assignee, checks-timeout |
| cleanup | `## mccm:Cleanup Conventions` | default-branch, protected-branches |

예시 (`CLAUDE.md`):

```markdown
## mccm:Commit Conventions
- language: 한글
- title-format: {제목}
- types: add, fix, update, remove
- title-max-length: 40
- body: 필수

## mccm:PR Conventions
- language: 한글
- title-format: [{타입}] {제목}
- label-map: feat→enhancement, fix→bug

## mccm:Cleanup Conventions
- protected-branches: main, master, develop
```

## 워크로그 개인화

`worklog` 플러그인(`today`·`week`)은 표시 이름·보고서 문체·이슈키 예시·주간보고 템플릿 같은 개인·사내 고유값을 **저장소 밖** `~/.config/mccm/worklog.json`에서 읽는다. 이 저장소는 public이므로 저장소 안에는 중립 값의 `plugins/worklog/worklog.example.json`만 커밋되어 있다.

**설정 파일 탐색 순서** (`_profile.sh`가 첫 번째로 존재하는 경로 1개만 사용, 병합하지 않음):

1. `MCCM_WORKLOG_CONFIG` 환경변수가 가리키는 경로
2. `$XDG_CONFIG_HOME/mccm/worklog.json`
3. `$HOME/.config/mccm/worklog.json`
4. `%USERPROFILE%\.config\mccm\worklog.json` / `%APPDATA%\mccm\worklog.json` (Git Bash의 `HOME`이 Windows 사용자 폴더와 갈릴 때 대비)

**적용 방법:**

```bash
cp plugins/worklog/worklog.example.json ~/.config/mccm/worklog.json
# 이후 identity·examples·report 값을 자신에게 맞게 편집
```

**프로젝트 표시명** (`week` 전용): 주간보고의 `■` 블록 이름은 Jira 제목 태그(`[PROJ-A]`) 대신 `report.project_names`(`{"태그": "표시명"}`)에 등록한 이름을 쓴다. `jira_week.sh`가 집계 전에 바꿔 넣고, 등록이 없는 태그는 그대로 두되 SUMMARY에 `[표시명 미등록 태그]`로 알려 준다. 태그가 없는 이슈는 `경상` 블록으로 모인다. 수시로 추가·변경할 수 있다 — 파일을 직접 고치거나 아래 명령을 쓴다(또는 `week` 실행 중에 "PROJ-B는 OOO로 해줘"라고 말하면 스킬이 대신 등록한다).

```bash
bash plugins/worklog/skills/week/_profile.sh set-project-name PROJ-A "{프로젝트 A 정식 명칭}"
bash plugins/worklog/skills/week/_profile.sh unset-project-name PROJ-A
bash plugins/worklog/skills/week/_profile.sh project-names   # 현재 매핑
```
명령으로 등록할 때 태그는 글자·숫자·`. _ -`·공백만 1~40자, 표시명은 제어문자 없이 1~80자다(`[R&D]`처럼 특수문자가 든 태그는 파일을 직접 고쳐 등록한다). 기존 파일은 `worklog.json.bak.pn-*`로 백업되고 최근 5개만 남는다. 스킬(모델)은 셸 해석을 피하려고 같은 기능을 `set-project-name-stdin`(quoted heredoc 의 stdin)으로 호출한다.

**설정이 없어도 정상 동작한다.** `_profile.sh`가 존재하지 않는 설정을 rc0으로 처리하고, `today`·`week`는 각 SKILL.md의 기본 규칙으로 그대로 동작한다 — 개인화는 기능이 아니라 표현·문체에만 영향을 준다.

**검사:**

```bash
bash plugins/worklog/skills/today/_profile.sh --check
```
설정 없음(INFO), 스키마 위반(WARN), 파일 손상(FAIL) 상태를 알려준다. 겸해서 `today`·`week`의 `_profile.sh` 두 사본이 어긋났는지 `cmp`로 검사한다 — 이 파일은 프롬프트 주입 필터라 한쪽만 고치면 나머지 스킬이 조용히 취약해진다. 어긋나면 rc2로 실패하며, 어느 쪽 경로로 실행해도 발화한다.

**원격 머신 트랜스크립트(선택):** `today`는 로컬과 같은 PC의 WSL 트랜스크립트를 자동으로 읽는다. 다른 머신(원격 우분투 등)에서 돌린 Claude Code 작업도 합치려면, 그 머신 홈을 네트워크 드라이브로 마운트한 뒤 `~/.config/mccm/worklog-roots`에 `.claude/projects` 경로를 한 줄씩 적는다(`#` 주석 가능, `WORKLOG_ROOTS_FILE` env로 위치 변경). 이 파일은 저장소 밖 로컬 전용이고 동기화하지 않는다 — PC마다 드라이브 문자가 다르기 때문이다.

```text
# ~/.config/mccm/worklog-roots
/z/.claude/projects
```

마운트 없이 **ssh로 닿는 머신**은 `~/.config/mccm/worklog-remotes`에 `<ssh 호스트> [linux|windows]`를 한 줄씩 적는다(`WORKLOG_REMOTES_FILE` env로 위치 변경). `collect.sh`가 자기 자신을 ssh로 보내 원격에서 돌리고 이벤트만 받아 합친다 — 원격에는 `bash`·`jq`만 있으면 되고 플러그인을 설치할 필요가 없다. `windows`는 기본 셸이 PowerShell인 Windows OpenSSH용으로, Git Bash로 실행한다. 비밀번호 없이(`BatchMode`) 접속되는 호스트만 쓸 수 있고, 연결이 안 되면 기다리지 않고(접속 대기 6초) 건너뛴다. 이 파일도 로컬 전용이며 동기화하지 않는다.

```text
# ~/.config/mccm/worklog-remotes
build-server   linux     # 우분투 빌드서버 (~/.ssh/config 의 Host 별칭)
win-pc         windows   # Windows PC
```

`prep.sh` 출력의 `SOURCES` 섹션에 실제로 읽은 루트가 나오고(ssh 원격은 `env@호스트`), 마운트가 끊긴 루트나 연결되지 않은 ssh 원격은 `⚠ 미연결`로 표시된다. ACTIVITY에서는 ssh 원격 활동이 `[호스트:디렉터리]`로 구분된다.

**macOS:** BSD `date`·`awk`·`find`로는 동작하지 않는다. `brew install coreutils gawk findutils`를 설치하면 스크립트가 Homebrew GNU 도구를 PATH 앞에 자동으로 둔다.

> **⚠️ 비밀을 넣지 말 것:**
> - Jira API 토큰은 `worklog.json`이 아니라 `JIRA_API_TOKEN` 환경변수가 담당한다.
> - Jira 서버 주소·로그인 이메일은 `worklog.json`이 아니라 `~/.config/.jira/.config.yml`이 담당한다.
> - 여러 PC 동기화가 필요하면 `sync: true`로 두고 `/upload`가 env gist의 형제 파일 `worklog.json`으로 함께 올리게 할 수 있다. 다만 gist의 "secret"은 비공개가 아니라 **URL을 아는 누구나 접근 가능**하다는 뜻이므로 URL 공유에 주의한다.
> - `jira-task-create` 프로필 `~/.config/mccm/jira-task.json`도 같은 방식이다. 최상위 `sync: true`이면 `/upload`가 형제 파일 `jira-task.json`으로 올리고, `/download`가 같은 승인 게이트(내용 해시, 승인 변수 `JT_APPROVED`)로 복원한다. 두 파일은 각각 따로 켜고 끌 수 있다. 이 파일에는 참조자 실명·accountId가 들어간다. 민감정보 스캔은 `reference_users[].accountId`가 Jira accountId 형식에 정확히 맞을 때만 그 값을 예외로 둔다.
>
> **금칙어:** 향후 `worklog.json`의 스칼라 값을 `settings.json`의 `env`로 빼서 관리할 경우, 변수명에 `TOKEN`·`KEY`·`SECRET`·`AUTH`·`PASS`·`PWD`·`CREDENTIAL`·`HEADER`·`DSN`이 들어가면 `/upload`가 gist에서 **조용히 지운다**(`plugins/env/skills/upload/SKILL.md`의 민감정보 필터).

## 플러그인 구조

```
mccm/
├── .claude-plugin/
│   └── marketplace.json
└── plugins/
    ├── env/
    │   ├── .claude-plugin/
    │   │   └── plugin.json
    │   ├── scripts/
    │   │   ├── herdr-sync.sh        ← herdr 설정 pack/apply (herdr.json은 gist 형제 파일)
    │   │   └── herdr-cc-version.sh  ← SessionStart 훅: herdr 하단바용 Claude Code 실행 버전 기록
    │   └── skills/              ← mccm.json은 gist로 관리
    │       ├── download/
    │       │   └── SKILL.md
    │       └── upload/
    │           └── SKILL.md
    ├── dev/
    │   ├── .claude-plugin/
    │   │   └── plugin.json
    │   ├── model-routing.md         ← 티어 정책 (SessionStart 훅으로 주입)
    │   ├── manager-mode.md          ← 감독관 절차 (SessionStart 훅으로 주입)
    │   ├── work-policy.md           ← 워크트리·squash 머지·gstack·graphify 정책 (SessionStart 훅으로 주입)
    │   ├── agents/                  ← 서브에이전트 16종 (*.md)
    │   └── skills/
    │       ├── commit/
    │       │   └── SKILL.md
    │       ├── pr/
    │       │   └── SKILL.md
    │       ├── cleanup/
    │       │   └── SKILL.md
    │       ├── report/
    │       │   ├── SKILL.md
    │       │   └── references/
    │       │       └── diagram-recipes.md      ← SVG 좌표 레시피 (개발자용)
    │       ├── brief/
    │       │   ├── SKILL.md
    │       │   └── references/
    │       │       └── visual-vocabulary.md    ← 비개발자용 그림 어휘·은유·레시피
    │       ├── deck/
    │       │   ├── SKILL.md
    │       │   ├── scripts/
    │       │   │   └── pdf_raster.py           ← 그림자 카드가 미리보기에서 상자로 깨지지 않는 PDF(2배 래스터 + 투명 글자 층)
    │       │   ├── assets/
    │       │   │   ├── house.css               ← litbig-deck 위에 덧씌우는 사내 스타일(제목 교체·그림자 카드·표지 흐름·SVG 도식)
    │       │   │   └── house.js                ← 아티팩트 미리보기 축소(file:// 에선 꺼짐)
    │       │   └── references/
    │       │       └── components.md           ← 그림 고르기 표·도식 좌표 골격·보조 카드·인라인 아이콘 세트
    │       ├── narration-video/
    │       │   ├── SKILL.md
    │       │   ├── assets/pins/            ← TTS 가상환경 고정 버전(tts: mlx-audio · score: mlx-whisper)
    │       │   ├── references/
    │       │   │   ├── style.md            ← 발표자 말투·줄마다 포커스·구성도 허브·읽기 표기
    │       │   │   └── artifact-deck.md    ← 아티팩트 덱 내려받기·허브·원본 덱 반영·PDF
    │       │   └── scripts/
    │       │       ├── setup.py            ← venv(~/.cache) 설치·프로젝트 생성·고정 음성 지문 확인
    │       │       ├── patch_engine.py     ← litbig-video 1.1.0 엔진에 4K·level 5.1·30fps 격자·reveal 모드 앵커 패치
    │       │       ├── build_artifact.py   ← 아티팩트 덱 + 나레이션 사양 → 영상용 덱·script.json 틀
    │       │       ├── qa_play.py          ← 프레임 격자·level·videotoolbox 전체 디코딩 재생 검수
    │       │       ├── pdf_raster.mjs      ← 덱 PDF: 2배 래스터 배경 + 투명 글자 층(그림자가 미리보기에서 상자로 깨지지 않게)
    │       │       └── tts/                ← narrate_local(VoxCPM2 합성·Whisper 정렬)·trim_tails·end_fade·stt_local·test_norm
    │       └── meta-prompting/
    │           └── SKILL.md
    ├── mods/                        ← Claude Code mod 모음 (skills 아님)
    │   ├── .claude-plugin/
    │   │   └── plugin.json          ← userConfig.disabled: 끌 mod 이름
    │   ├── hooks/
    │   │   ├── hooks.json
    │   │   ├── register.tsx         ← 진입점: 각 mod 등록 + 공용 이벤트·Flightdeck 패널·입력창 위 band 한 번만
    │   │   ├── shared/
    │   │   │   ├── pane.ts          ← Flightdeck 패널 부착 상태(pr-line·action-line 공용)
    │   │   │   ├── clean.ts         ← GitHub 글자의 제어·방향 문자 제거
    │   │   │   └── url.ts           ← #번호 링크용 GitHub PR·실행 URL 검사
    │   │   ├── pr-line/
    │   │   │   └── index.tsx        ← gh 로 PR 읽기 · 패널 상자/입력창 위 줄
    │   │   ├── action-line/
    │   │   │   ├── index.tsx        ← gh run list 읽기 · 패널 상자(PR 상자 아래)/입력창 위 줄
    │   │   │   └── runs.ts          ← 실행 목록 판정: PR 이벤트 제외·workflow 별 최신·상태 기호(순수 함수)
    │   │   ├── where-line/
    │   │   │   ├── index.tsx        ← git 으로 브랜치·워크트리·cwd, gh 로 브랜치 PR 읽기 · 입력창 위 한 줄
    │   │   │   ├── parse.ts         ← git rev-parse 출력 파서(순수 함수, git < 2.31 호환)
    │   │   │   ├── branch-pr.ts     ← 현재 브랜치 PR 판정: gh JSON·TTL·무효화(순수 함수)
    │   │   │   └── layout.ts        ← 줄 나누기: 터미널 칸 폭·band 폭으로 항목 단위 줄바꿈(순수 함수)
    │   │   └── version-tag/
    │   │       └── index.tsx        ← Claude Code 버전 읽기 · where-line 줄 맨 오른쪽에 표시
    │   ├── tests/
    │   │   ├── action-line.test.ts  ← runs.ts 테스트 (claude plugin test plugins/mods)
    │   │   ├── pane.test.tsx        ← Flightdeck 패널에 PR·actions 상자가 순서대로 붙는지 그려 보기
    │   │   ├── where-line.test.ts   ← parse.ts 테스트
    │   │   ├── where-line-branch-pr.test.ts ← branch-pr.ts·PR 키 테스트
    │   │   └── where-line-layout.test.ts ← layout.ts 줄 나누기 테스트
    │   └── types/
    │       └── index.d.ts           ← 모든 mod 의 세션 상태 타입 계약
    ├── pmo/
    │   ├── .claude-plugin/
    │   │   └── plugin.json
    │   └── skills/
    │       └── ask/
    │           ├── SKILL.md
    │           └── vault_ask.sh     ← 볼트 위치(where)·프로젝트 표(projects)·가벼운 ff sync(sync)·--check
    └── worklog/
        ├── .claude-plugin/
        │   └── plugin.json
        ├── worklog.example.json     ← 개인화 프로필 예시(중립값, 실값은 ~/.config/mccm/worklog.json)
        ├── jira-task.example.json   ← jira-task-create 프로필 예시(실값은 ~/.config/mccm/jira-task.json)
        └── skills/
            ├── today/
            │   ├── SKILL.md
            │   ├── _tz.sh
            │   ├── _jira.sh         ← jira config·REST 공통 헬퍼(jira-task-create 도 source)
            │   ├── _profile.sh      ← 개인화 프로필 로더(+ --check 진단 CLI)
            │   ├── collect.sh
            │   ├── prep.sh
            │   ├── timeline.sh
            │   ├── vault_log.sh     ← 선택 단계(절차 6): 세션 목록(list)·대화 덤프(dump)·저장소 prepare/commit/preview/push
            │   └── jira_worklog.sh
            ├── jira-epic-create/
            │   └── SKILL.md         ← 스크립트는 ../jira-task-create/jira_task.sh 공용(epictype·create-epic)
            ├── jira-task-create/
            │   ├── SKILL.md
            │   └── jira_task.sh     ← 조회·에픽 추천·createmeta·생성(--confirm)·에픽 생성(create-epic)·검증
            └── week/
                ├── SKILL.md
                ├── _tz.sh
                ├── _profile.sh      ← today/_profile.sh 의 바이트 사본
                └── jira_week.sh
```

## 새 스킬 추가 방법

1. `plugins/{플러그인}/skills/{skill-name}/SKILL.md` 작성
2. PR 생성 → 리뷰 → 머지
3. 사용자는 세션 시작 시 자동 업데이트 — `dev` 플러그인의 SessionStart 훅이 **하루 1회**만 `claude plugin marketplace update mccm`을 돌린다(스탬프: `~/.config/mccm/marketplace-update.date`). 즉시 반영하려면 직접 실행하거나 스탬프 파일을 지운다
