# 아티팩트 슬라이드 덱 → 영상 (→ 다시 덱)

claude.ai 아티팩트의 Slides 타입 덱(`project/deck.json`·`deck.css`·`slides/*.html`, 이미지·글꼴은 blob)을 영상으로 만들고, 영상에서 바꾼 장을 원본 덱에 되돌리는 방법이다.

## 1. 내려받기

1. `get_artifact`로 slug·version·read 범위를 확인한다. 공유 범위가 owner·org인 사내 자료로 본다.
2. `list_files`로 파일 목록을 받는다. `read_file`로 `project/deck.json`, `project/deck.css`, `project/slides/*.html`을 읽고, blob(`<32자리 hex>.png|jpg|otf`)도 읽는다.
   - 읽은 파일은 클라이언트가 scratchpad의 `artifact-files/<slug>/` 아래에 내려 둔다.
3. 내려받은 파일을 옮긴다.
   - project는 `W/src/project/`로 복사한다.
   - blob은 `W/src/blob/<hex>.<확장자>`로 복사한다.
   - 슬라이드 HTML 안의 `/_blob/<hex>` 경로는 `build_artifact.py`가 `src/blob/…`으로 바꾼다.
4. 내용은 사용자의 기밀 자료로 다룬다. 로컬에서만 쓰고, 새 아티팩트로 게시하지 않는다.

## 2. build_artifact.py 틀

`setup.py project`가 `W/video/build_artifact.py`로 복사한다. 「덱별 표」 절만 채운다.

| 표 | 내용 |
|---|---|
| `READ` | 덱 고유 이름·영문·숫자 → 읽기. 긴 것부터 적는다 |
| `SPELL` | 자막 표기 고정 |
| `ZONES` | `{blob hex: {이름: [x0,y0,x1,y1]}}`. 캡처 이미지의 실제 그림 영역에 대한 비율이다. `focus "#sNN-z-이름"`으로 짚는다 |
| `SYSTEM_SLIDE` | 구성도(전체 그림) 원본 슬라이드 id. 없으면 `None`이고, 그때는 허브·미니맵을 쓰지 않는다 |
| `NODE_KEYS` | `[(키, 노드 안 글자)]`. 구성도 노드에 `sNN-n-<키>` id를 붙이고, 미니맵 상자 좌표를 잰다 |
| `HUB_SECTIONS` | `{섹션 구분 장 id: (번호, 라벨, 밝힐 노드 키 목록, 밝힐 연결선 번호 목록)}`. 이 장이 구성도 허브가 된다 |
| `MAP_LIT` | `{내용 장 id: (밝힐 노드 키 목록, 밝힐 연결선 번호 목록)}`. 오른쪽 위에 미니맵이 붙는다 |
| `CONN_LABELS` | `{연결선 번호: [라벨 여는 태그 앞부분]}`. 허브에서 선이 꺼지면 라벨도 흐리게 한다 |
| `MAP_DASHED`·`MAP_CORE` | 미니맵에서 점선으로만 그릴 노드, 꺼져 있어도 진하게 둘 중심 노드 |

- 요소 id 규칙은 파일 머리말에 있다. 예: `sNN-shot-k`, `sNN-step-k`, `sNN-c-k`(연결선).
- 정적 덱이라도 `<x-connector>`는 인라인 SVG(`.ln`·`.ah`·`.fl`)로 바뀐다. 그래서 `draw`로 그릴 수 있다.
- `--check`는 HTML을 쓰지 않고 사양 오류만 본다. 검사 대상은 다음 셋이다.
  - tts에 없는 큐 단어
  - 없는 대상 id
  - 같은 요소의 중복 reveal

## 3. 구성도 허브 만들기

허브와 미니맵 코드는 틀에 들어 있다. 2절의 표만 채운다. 이 코드는 2026-12 기준 덱 29장에서 원본 파이프라인과 바이트 단위로 같은 결과를 냈다.

1. 구성도 장을 열어 노드마다 그 노드에만 있는 글자(needle)를 고른다. 노드는 그 글자 앞의 가장 가까운 `<div class=…>`다. 연결선 번호는 구성도 HTML에서 `<x-connector>`가 나오는 순서(1부터)다.
2. 섹션 구분 장마다 밝힐 노드와 선을 `HUB_SECTIONS`에 적는다.
   - 나머지 노드에는 `class="off …"`, 선에는 `class="xc off"`가 붙어 흐려진다(`.hub .off{opacity:.22}`).
   - 선 옆 라벨이 남아 보이면 `CONN_LABELS`에 넣는다.
3. 허브 장의 모양은 다음과 같다.
   - eyebrow: `NN · 전체 구성에서 보기`(주황 30px)
   - 제목: 라벨
   - 본문: 구성도 전체. 진입할 때 `fade`로 넘긴다.
4. 미니맵은 영상에서 오른쪽 위 `right:96px;top:40px;width:346px;height:130px`에 놓인다. 밝힌 것은 `#F36B21`로 칠한다.
5. `--check`가 통과한 뒤 허브 장과 미니맵 장의 정지 화면을 떠서 밝힌 부분이 말과 맞는지 본다.

## 4. 원본 덱에 반영 (사용자가 요청할 때만)

목표: 영상을 본 사람이 같은 모양의 덱을 천천히 넘겨 볼 수 있게 한다. **도형이 영상과 같아야 한다.**

- `<x-connector>`를 남겨 두지 않는다. 플랫폼 렌더가 영상의 SVG와 달라 보인다. 영상과 같은 `connector_svg` 출력을 넣되 다음을 맞춘다.
  - 인라인 `style`에 `position:absolute;overflow:visible`을 넣는다.
  - `aria-label="연결선"`을 붙인다.
  - id는 뺀다.
- `<x-icon>`도 영상과 같은 인라인 SVG로 바꾼다.
- 허브 장은 3절의 마크업을 쓰고, 쪽 번호(`.pg`), 대사 칸(`.cap`), `<aside>`를 다시 붙인다. 대사 칸과 노트에는 새 나레이션(SPELL 적용)을 넣는다.
- 내용 장은 대사 칸과 `<aside>`를 새 나레이션으로 바꾸고 미니맵을 넣는다. 덱에서는 미니맵 위치를 `right:230px;top:44px;width:300px;height:113px`로 해서 쪽 번호를 피한다.
- `deck.css`에 다음을 덧붙인다. 그 앞에 주석 표지를 달아 두어야 다시 반영할 때 교체할 수 있다.
  - `.hub .off`
  - `.hub .body > div:not(.off)` 등장
  - `svg.xc` · `.fl` · `@keyframes xc-flow`
  - `.hub .dnum2`
  - `svg.minimap`
- 영상에 없는 장식(강조 링 등)을 더하지 않는다.
- 플랫폼 제약이 있다.
  - 한 div 안에 absolute 자식은 24개까지다.
  - 인라인 SVG에는 `aria-label`을 붙인다.
- 게시는 기존 아티팩트에 `publish_files` patch 모드로, `base_version`과 `shared_live`를 맞춰서 한다. 기존 공유 범위로 나가는 외부 쓰기이므로 사용자 확인을 받은 뒤 메인이 직접 한다.
- 게시한 뒤 장마다 화면을 떠서 영상의 같은 장 프레임과 나란히 비교한다.

## 5. PDF로 (요청 시)

1. 반영한 project 파일로 HTML 한 장을 만든다.
   - 글꼴 `@font-face`, `deck.css`, 장마다 `section`을 넣는다.
   - 애니메이션은 끄고(`animation:none!important`, 최종 상태로 둔다), `@page{size:1920px 1080px;margin:0}`으로 한 장에 한 쪽이 되게 한다.
   - `p,h1,h2,h3{margin:0}`을 넣는다. 덱 CSS가 기본 여백을 지우지 않았으면 장이 벌어져 넘친다.
   - 대사 칸(`.cap`)과 노트(`aside`)를 빼고 빈 영역을 줄여 달라고 하면, 장마다 내용 아래쪽 끝을 재서 가장 큰 값에 여백을 더한 높이로 쪽 크기를 정한다(2026-12 사례 1920×880).
2. **`page.pdf`를 바로 찍지 않는다.** Chrome이 PDF에 넣는 벡터 `box-shadow`를 macOS 미리보기(Quartz)가 회색 상자로 그린다. 그래서 `$SK/scripts/pdf_raster.mjs`로 찍는다. 이 스크립트는 장마다 2배 래스터를 배경으로 깔고, 원래 글자는 투명 층으로 남겨 선택과 검색이 되게 한다.
   ```bash
   cp "$SK/scripts/pdf_raster.mjs" "W/video/"                     # launch 는 video/lib.mjs 의 것
   cd "W/video" && NODE_PATH=~/.cache/litbig-video/node_modules node pdf_raster.mjs <deck.pdf.html> <out.pdf> 1920 <높이>
   ```
3. **검수는 Quartz로 한다.** `pdftoppm`·PyMuPDF는 그림자 결함을 정상으로 그려 놓친다. 그림자 카드가 있는 쪽을 골라 `pdfseparate -f N -l N out.pdf pN.pdf && sips -s format png pN.pdf --out pN.png`로 떠서 눈으로 본다. 전 쪽 썸네일 시트는 `pdftoppm`으로 떠도 된다. `pdftotext`로 글자가 뽑히는지도 확인한다.
4. 보고에 적을 것:
   - 플랫폼 내보내기가 아니라 로컬 렌더라는 점과, 노트(`aside`)가 빠진다는 점.
   - 글자가 래스터라 아주 크게 확대하면 벡터보다 덜 선명하다는 점(2배 해상도라 화면과 인쇄에는 충분하다).
