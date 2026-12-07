---
name: narration-video
description: claude.ai 아티팩트 슬라이드 덱을 발표자가 화면을 짚으며 설명하는 듯한 한국어 나레이션 영상(4K·FHD mp4 + 자막)으로 만든다. litbig-video 엔진을 감싸는 사내 래퍼다. 음성은 로컬 VoxCPM2 + t005 음색으로 고정이라 API 키도 비용도 없다. 줄마다 말하는 대상에 포커스를 두고, 구성도 허브로 섹션을 잇고, 덱 하단 대사 칸 대신 자막을 단다. 4K 떨림·화질·줄 끝 끊김·재생 멈춤 대책이 고정 규칙으로 들어 있다. "이 아티팩트 덱 영상으로 만들어줘", "아티팩트로 나레이션 영상", "/narration-video" 같은 요청에 쓴다. 입력이 아티팩트가 아닌 HTML(deck.html 등)이거나 사용자가 ElevenLabs·내 목소리를 명시하면 원본 litbig-video 를 쓴다. macOS Apple Silicon 전용.
allowed-tools: Read, Glob, Grep, Skill, Bash(mkdir -p *), Write(~/Downloads/decks/**), Edit(~/Downloads/decks/**), mcp__claude-artifacts__get_artifact, mcp__claude-artifacts__list_files, mcp__claude-artifacts__read_file, mcp__claude-artifacts__read_artifact
---

# dev:narration-video — 덱 → 발표형 나레이션 영상

이 스킬은 영상 엔진을 새로 만들지 않는다. 캡처·연출·조립·QA 엔진은 사내 `litbig-video` 1.1.0(claude-skill 마켓플레이스)이 갖고 있다. 이 스킬은 그 위에 세 가지를 덧씌운다.

- 로컬 고정 음성
- 사용자가 확정한 연출 기준
- 실제 납품에서 터진 결함의 고정 대책

기준 사례는 2026-12 아티팩트 슬라이드 덱(29장 → 9분)이다.

## 이 스킬이 부를 수 있는 것

- **확인 없이 도는 것** (`allowed-tools`)
  - 읽기
  - 작업 폴더 `~/Downloads/decks/<이름>/` 안의 쓰기
  - 아티팩트 읽기
- **매번 확인 창을 거치는 것:** 파이썬·node·ffmpeg 실행과 `cp`
- **하지 않는 것**
  - 아티팩트 게시·재게시: 덱은 대개 사내 기밀이라, 사용자가 반영을 요청할 때만 한다.
  - ElevenLabs 호출
  - 외부 업로드
- **절대 하지 않는 것:** `qa.py --stt`. 이 옵션은 완성 믹스를 ElevenLabs로 보낸다. 받아쓰기는 로컬 `tts/stt_local.py`로 한다.

경로와 변수:

- `SK` = 이 SKILL.md가 있는 폴더(`scripts/`·`references/`·`assets/`)
- `LV` = `python3 "$SK/scripts/setup.py" env --check`가 찍는 litbig-video 경로
- `TTS`, `SCORE` = 같은 명령이 끝에 찍는 두 파이썬 경로(`~/.cache/narration-video/venv-{tts,score}/bin/python`)

## 0. 준비와 원본 로드

1. `python3 "$SK/scripts/setup.py" env --check`를 돌린다. ✗가 있으면 아래대로 한다.
   - **venv가 없을 때:** `setup.py env`를 돌린다. 고정 버전(`assets/pins/*.txt`)으로 `~/.cache/narration-video`에 만든다. **scratchpad나 /tmp에 만들지 않는다.** 재부팅하면 지워지고, 버전이 흔들리면 음색과 정렬이 바뀐다.
   - **litbig-video가 없을 때:** `claude plugin install litbig-video@claude-skill`을 안내한다. 원본 없이 흉내 내지 않는다.
   - **고정 음성이 없을 때:** 멈추고 사용자에게 알린다(→ 「고정 음성」).
2. `$LV/SKILL.md`, `$LV/references/narration.md`, `$LV/references/sync.md`를 읽는다. 원본의 연출 규칙(`sync`, `reveal`, `focus`, `cam`, 스포트라이트, 큐 단어)과 대본 규칙은 아래 표가 덮는 것 말고는 모두 유효하다.
3. `$SK/references/style.md`를 읽는다. 사용자가 확정한 연출·말투 기준이다. 아티팩트 덱이면 `$SK/references/artifact-deck.md`도 읽는다.

## 원본을 덮는 규칙

| # | litbig-video 원본 | 이 스킬 | 이유 |
|---|---|---|---|
| 1 | ElevenLabs `eleven_v4` · 복제 음성 · `narrate.py` | **로컬 VoxCPM2 + t005 고정**. `tts/narrate_local.py` 사용 | 사용자가 비교 샘플을 듣고 고른 음색이다. 키·비용·외부 전송이 없다 |
| 2 | 말 빠르기 1.2배 | **tempo 1.0**, 대본 추정 속도 `cps` 8.2자/초 | t005는 합성 그대로가 자연스럽다 |
| 3 | 합성 → `--stt` 받아쓰기 → 쉼 정리 | 합성 → **align**(mlx-whisper) → `shrink_pauses` → `trim_tails` → **`end_fade`** | 줄 끝을 소리 끝 60ms 뒤에서 50ms 페이드로 정리한다. **늘이지 않는다** — 예전의 끝 0.16초 1.6배 늘이기는 줄 끝마다 소리를 깨뜨렸다 |
| 4 | 1080p | **4K**(`video.config.json` `"scale": 2`) + FHD 축소판을 함께 낸다 | FHD 캡처는 글자가 뭉개져 보였다 |
| 5 | 정지 장면에 미세 확대(drift) | **`drift: 0`** (장 옵션 기본값) | 글자가 매 프레임 다시 샘플링돼 떨려 보였다 |
| 6 | x264 level 자동 | **`-level:v 5.1`** 고정(패치) | 4K에서 자동으로 6.0이 잡히면 macOS 하드웨어 디코더가 실패해 재생 중 멈추고 깨진다 |
| 7 | 클립을 그대로 xfade | **클립마다 30fps 격자로 다시 정렬**(패치) | 시간 단위가 섞이면 중간 프레임이 복제돼 멈칫한다 |
| 8 | 캡처 확대 제한 없음 | **원본 대비 1.2배 넘게 확대하지 않음**(`cap_zoom`) | 작은 캡처를 4K에서 키우면 화소가 깨진다 |
| 9 | 덱 그대로 캡처 | **하단 대사 칸·노트·쪽 번호를 지우고 자막**으로 대신. 자막 입힌 판이 기본 납품 | 같은 말이 화면에 두 번 나온다 |
| 10 | QA = `qa.py --stt` | `qa.py`(옵션 없이) + **`scripts/qa_play.py`**(프레임 격자·level·videotoolbox 전체 디코딩) | 소프트웨어 디코딩 QA는 1차 납품의 멈춤·깨짐을 통과시켰다 |
| 11 | 대본 = 장 설명 | **발표자 말투 + 줄마다 포커스 + 구성도 허브** (`references/style.md`) | 1차본(노트 낭독)을 사용자가 "글자만 읽어 준다"며 반려했다 |

6·7번과 4K 캡처, 그리고 `qa.py --stt` 차단은 `scripts/patch_engine.py`가 엔진 사본에 덧씌운다.

- **앵커 방식:** 원본 엔진은 비공개 저장소 소유라 찾을 원문은 싣지 않는다. 앵커는 바꿀 줄 블록의 SHA-256이다. 다만 바꿔 넣는 블록 53줄 중 29줄은 원본과 비슷하고 9줄은 같다. director.js 블록에는 `applyReveal` 골격이 들어 있다.
- **안 맞을 때:** 하나라도 안 맞으면 아무 파일도 쓰지 않고 멈춘다. 엔진 버전이 바뀐 것이니 패치를 새 엔진에 맞춰 다시 만든다.
- **복사하지 않는 원본 합성기:** `setup.py project`는 원본 합성기 가운데 `shrink_pauses.py`만 복사한다. ElevenLabs로 보내는 `eleven.py`·`narrate.py`·`compare.py`는 복사하지 않는다.

## 고정 음성

- **모델:** `mlx-community/VoxCPM2-bf16`
- **참조 음성:** t005. 모델이 설계한 음색 후보 중 사용자가 고른 2번으로, 실제 인물이 아니다. 8.3초, 48kHz.
- **합성 설정:** `inference_timesteps 20` · `cfg_value 2.0` · `seed 0` · tempo 1.0
- **후처리 필터:** `post_af = deesser → highpass 100Hz ×2`
- **참조 음량:** t005 원본은 피크 0.99라 그대로 쓰면 모델 출력이 디코더 상한(tanh, 0.996)에 붙어 소리가 깨진다. `setup.py project`가 -10dB 사본 `voice/ref-vox-t005-m10.wav`를 만들고 `LOCAL_TTS`는 그 사본을 쓴다(음색은 같고 출력 피크 0.4~0.5). 합성 중 `⚠ 출력 포화`가 찍히면 원본을 쓰고 있는 것이다.
- **값이 박힌 곳:** 모두 `scripts/build_artifact.py`의 `LOCAL_TTS`에 들어 있다.
- **참조 음성 파일:**
  - **위치:** `~/.config/mccm/narration-video/voice/ref-vox-t005.{wav,txt}`. 환경변수 `NARRATION_VOICE_DIR`로 바꿀 수 있다.
  - **확인:** `setup.py`가 SHA-256 `03fe74fc…5248`을 확인한다. 파일이 없거나 지문이 다르면 멈춘다.
  - **보관:** 이 저장소는 공개라서 넣지 않는다. 다른 PC에는 사용자가 직접 복사한다.
- **사용자가 다른 음색을 원할 때:** 비교 샘플 7-1단계(원본)를 거쳐 고르게 한다. 작업자는 소리를 들을 수 없다.

## 작업 순서

작업 폴더 `W` = `~/Downloads/decks/<이름>/`이다. 이름은 `<제품>-<주제>-영상-<YYYY-MM-DD>` 꼴이고 `^[0-9A-Za-z가-힣][0-9A-Za-z가-힣._-]{0,79}$`에 맞아야 한다. `..`은 쓸 수 없다. 1단계 뒤의 명령은 모두 `W/video`에서 돈다.

1. **원본 가져오기**
   - `references/artifact-deck.md` 1절대로 `W/src/project`와 `W/src/blob`에 내려받는다. 이 스킬은 아티팩트 슬라이드 덱만 받는다. 다른 HTML이면 원본 litbig-video로 넘긴다.
2. **프로젝트:** `python3 "$SK/scripts/setup.py" project "W"`를 돌린다. 하는 일은 다음과 같다.
   - 엔진·TTS·변환 틀·고정 음성을 복사하고 엔진 패치를 적용한다.
   - `video.config.json`을 `scale 2`, `fullBleed`로 맞춘다.
3. **구성:** 덱을 읽고 구성도(시스템 전체 그림)가 있는지 본다. 있으면 그것을 축으로 섹션 구분 장을 「구성도 허브」로 바꾼다(`artifact-deck.md` 3절). 길이는 tts 글자 수 ÷ 8.2초로 잡는다.
4. **대본·연출 사양:** `narration.A.json`, `narration.B.json`처럼 장 묶음별로 쓴다(형식은 `build_artifact.py` 머리말). 지킬 것은 아래와 같다.
   - `style.md` 말투로 쓴다.
   - 줄마다 `focus`는 그 줄이 말하는 대상이어야 한다.
   - 항목은 말하는 순간 `reveal`로 나타나게 한다.
   - 연결선은 `draw`로 그린다.
   - 캡처는 `cam`으로 확대한다.
   - 덱 고유 이름과 숫자 읽기는 `READ` 표에 넣는다. 영문·숫자가 하나라도 남으면 멈춘다.
5. **검사:** `"$SCORE" build_artifact.py --check`로 큐 단어 누락, 없는 대상, 중복 reveal을 검사한 뒤 `"$SCORE" build_artifact.py`를 돌린다.
6. **독립 대본 검토:** `$LV/references/review-prompt.md`로 별도 에이전트(`dev:verifier`)를 띄운다. 쓴 사람이 자기 대본을 승인하지 않는다.
7. **합성과 후처리**
   ```bash
   "$TTS"   tts/narrate_local.py synth script.json
   "$SCORE" tts/narrate_local.py align script.json      # sim < 0.85 줄은 발음 확인
   "$SCORE" tts/shrink_pauses.py script.json
   "$SCORE" tts/trim_tails.py script.json
   "$SCORE" tts/end_fade.py script.json                 # 생략 금지(규칙 3)
   ```
   - align이 report를 다시 쓰면 end_fade 표시가 지워진다. 그러니 align 뒤에는 shrink → trim → end_fade를 늘 다시 돌린다.
   - 발음이 틀린 줄은 `READ` 표의 읽기를 고쳐 그 줄만 다시 합성한다(`--only`).
8. **렌더**
   ```bash
   NODE_PATH=~/.cache/litbig-video/node_modules node snap.mjs     # plan 전에 — source.json(장 측정)을 만든다. HTML 이 바뀌면 다시
   "$SCORE" plan.py
   NODE_PATH=~/.cache/litbig-video/node_modules node capture.mjs build/plan.json --workers 6
   "$SCORE" assemble.py --out "build/<이름>.mp4" --crf 16 --preset slow --burn
   ```
9. **FHD 판:** 자막 입힌 4K 판을 FHD로 줄인다. level 5.1 등 인코딩 옵션은 패치판과 같게 맞춘다.
   ```bash
   ffmpeg -i "build/<이름> (자막).mp4" -vf scale=1920:1080:flags=lanczos -c:v libx264 -preset slow -crf 18 -tune animation -profile:v high -level:v 5.1 -pix_fmt yuv420p -c:a copy -movflags +faststart "build/<이름> (자막, FHD).mp4"
   ```
10. **QA (건너뛰지 않는다)**
    - `"$SCORE" qa.py "build/<이름> (자막).mp4"`로 규격·음량·싱크·채움을 본다. `--stt`는 붙이지 않는다. 패치로 막혀 있다.
    - `"$SCORE" "$SK/scripts/qa_play.py"`에 납품할 mp4 **전부**를 넘긴다. 하나라도 ✗이면 납품하지 않는다.
    - 접촉 시트와, 장마다 포커스가 걸린 순간의 정지 화면을 **눈으로 본다.** 포커스가 말하는 대상을 짚는지, 확대 화면이 깨지지 않았는지 확인한다.
11. **전달**
    - **결과 파일:** `~/Downloads/<이름>-영상/`에 `(자막).mp4`(4K), `(자막, FHD).mp4`, 자막 없는 4K 판, `.srt`를 둔다.
    - **보고에 넣을 것:** 길이, 장·줄 수, QA 수치, 반영하지 않은 검토 항목.
    - **소리:** 작업자는 들을 수 없다고 밝히고, 거슬리는 줄은 그 줄만 다시 뽑을 수 있다고 알린다.
12. **(요청이 있을 때만) 원본 덱에 반영:** 영상에서 바꾼 장(허브·미니맵·연결선·발표 대사)을 원본 아티팩트에 반영하는 방법은 `artifact-deck.md` 4절에 있다. PDF 내보내기는 5절이다. 반영은 기존 아티팩트 재게시이므로 사용자가 요청했을 때만 한다.

## 흔한 실수

- **TTS venv를 scratchpad에 만든다.** 재부팅하면 6GB가 사라지고, 다시 깔면 버전이 달라질 수 있다. `setup.py env`만 쓴다.
- **align만 다시 돌리고 end_fade를 빠뜨린다.** 줄 끝에 페이드 없이 잘린 꼬리가 남는다.
- **말끝이 끊긴다고 끝을 늘인다.** rubberband 늘이기·짧은 교차 페이드는 줄 끝마다 소리를 깨뜨린다. 참조를 -10dB 사본으로 합성하면 말끝에 자연 감쇠가 생긴다.
- **원본 t005 로 합성한다.** 출력이 포화돼 소리가 깨진다. `LOCAL_TTS["ref"]` 가 `-m10` 사본인지 확인한다.
- **4K를 `-level` 없이 다시 인코딩한다.** FHD 축소판이나 따로 자른 클립도 `-level:v 5.1`을 넣는다. `qa_play.py`가 잡는다.
- **QA를 소프트웨어 디코딩으로만 한다.** 사용자 맥의 QuickTime은 하드웨어로 푼다. 반드시 `qa_play.py`를 돌린다.
- **장 옵션에 drift를 다시 켠다.** 정지 화면 글자가 떤다.
- **영상 연출 때문에 원본 덱의 도형을 바꿔 놓고 아티팩트에는 x-connector를 그대로 둔다.** 그러면 모양이 영상과 다르다. 반영할 때는 영상과 같은 인라인 SVG를 쓴다.
- **덱 내용을 스킬 폴더나 저장소에 남긴다.** 덱별 `READ`·`ZONES`·`NODE_KEYS`·`HUB_SECTIONS`·`MAP_LIT`는 작업 폴더의 `build_artifact.py` 사본에만 쓴다.
