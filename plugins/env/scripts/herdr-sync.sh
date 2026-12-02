#!/usr/bin/env bash
# herdr-sync.sh — herdr 데스크톱 앱(~/.config/herdr-app)의 외부 mod·own mod·설정을
# herdr.json 으로 묶고(pack), 다른 PC 에 풀어 넣는다(apply).
#
#   herdr-sync.sh pack <out.json>
#   herdr-sync.sh apply <in.json> [--apply] [--take-keys] [--take-settings]
#
# 의존: bash, jq, git, diff, cp, mktemp (macOS BSD 도구 / Windows Git Bash 양쪽).
# herdr.json 은 외부 입력으로 취급해 쓰기 전에 모두 검증한다(fail-closed).
# 업로드·다운로드(Gist)는 하지 않는다 — 스킬이 한다.
set -u

PROG=${0##*/}

# Windows 의 jq 는 raw 출력(-r/-j)에서 문자열 안의 \n 까지 \r\n 으로 바꾼다.
# -b(binary) 를 지원하면 모든 jq 호출에 붙여 LF 를 유지한다(미지원이면 목록 출력의 tr -d '\r' 만 의존).
case "$(uname -s 2>/dev/null)" in
  MINGW* | MSYS* | CYGWIN*) JQ_WIN=1 ;;
  *) if command -v cygpath >/dev/null 2>&1; then JQ_WIN=1; else JQ_WIN=0; fi ;;
esac
if [ "$JQ_WIN" -eq 1 ] && command jq -b -n 1 >/dev/null 2>&1; then
  jq() { command jq -b "$@"; }
fi

# 앱이 자동 생성하는 파일 — 동기화·비교에서 항상 제외한다(어느 깊이에 있든).
GEN_NAMES=(gpui-kit.d.ts herdr.d.ts jsconfig.json)

H=${HERDR_APP_HOME:-$HOME/.config/herdr-app}
H=${H%/}
SRC_LIST=${MCCM_HERDR_SOURCES:-$HOME/.config/mccm/herdr-sources.json}
BACKUP_ROOT=$HOME/.config/mccm/backup

T=""

usage() {
  cat <<'EOF'
사용법:
  herdr-sync.sh pack <out.json>
      이 PC 의 herdr 상태를 herdr.json 으로 만든다(업로드는 하지 않음).
      rc 0 성공 / 3 herdr 앱·출처 목록 없음(건너뜀) / 4 민감 정보 의심 / 그 외 오류 1
  herdr-sync.sh apply <in.json> [--apply] [--take-keys] [--take-settings]
      기본은 미리보기(아무것도 쓰지 않음). --apply 일 때만 이 PC 에 쓴다.
      --take-keys      keys.json 충돌 시 herdr.json 값을 쓴다(기본: 이 PC 값 유지)
      --take-settings  settings.json 충돌 시 herdr.json 값을 쓴다
      rc 0 성공 / 3 herdr 앱 없음(건너뜀) / 5 herdr 창이 떠 있음 / 그 외 오류 1
환경: HERDR_APP_HOME(기본 ~/.config/herdr-app), MCCM_HERDR_SOURCES(기본 ~/.config/mccm/herdr-sources.json)
EOF
}

die() { echo "$PROG: 오류: $*" >&2; exit 1; }
warn() { echo "$PROG: 경고: $*" >&2; }

init_tmp() {
  T=$(mktemp -d "${TMPDIR:-/tmp}/herdr-sync.XXXXXX") || die "임시 디렉터리를 만들 수 없음"
  trap 'rm -rf "$T"' EXIT
  trap 'exit 130' INT TERM
}

need_tools() {
  local c
  for c in jq git diff cp mktemp; do
    command -v "$c" >/dev/null 2>&1 || die "필요한 명령이 없음: $c"
  done
}

# jq 의 줄 단위 출력(목록용). Windows 의 jq 가 CRLF 를 낼 수 있어 CR 을 지운다.
jl() { jq -r "$@" | tr -d '\r'; }

# git: 사용자 설정(autocrlf·훅·외부 diff 등)에 영향받지 않게 고정한다.
G() {
  git -c core.autocrlf=false -c core.safecrlf=false -c core.quotepath=false \
    -c core.fileMode=false -c core.excludesFile= -c commit.gpgsign=false \
    -c user.name=herdr-sync -c user.email=herdr-sync@localhost \
    -c diff.noprefix=false -c diff.mnemonicPrefix=false -c diff.renames=false "$@"
}

# 디렉터리 $1 에서 git apply. 상위 저장소를 찾지 않도록 천장을 부모로 둔다.
# 사용: gapply <dir> <git apply 인자...>
gapply() {
  local d=$1; shift
  (cd "$d" && GIT_CEILING_DIRECTORIES="$(dirname "$d")" git apply --whitespace=nowarn "$@")
}

os_name() {
  case "$(uname -s)" in
    Darwin) echo macos ;;
    MINGW* | MSYS* | CYGWIN*) echo windows ;;
    Linux) echo linux ;;
    *) echo other ;;
  esac
}

# ---------------------------------------------------------------- 검증

# jq 로 뽑은 이름 값의 허용 문자 검사(제어문자·개행 거부).
okchars_sh() { case "$1" in '' | *[!A-Za-z0-9_.@/:-]*) return 1 ;; esac; return 0; }

okmod_sh() { case "$1" in '' | [!a-z0-9]* | *[!a-z0-9_-]*) return 1 ;; esac; return 0; }

# 상대경로: 비어 있지 않고, 선행 /, 백슬래시, 드라이브 문자, `.`/`..`/빈 세그먼트, 따옴표 금지.
okpath_sh() {
  case "$1" in '' | /* | *\\* | [A-Za-z]:* | *'"'*) return 1 ;; esac
  case "/$1/" in */../* | */./* | *//*) return 1 ;; esac
  return 0
}

VALIDATE_JQ=$(cat <<'EOF'
def isobj: type == "object";
def nocc: test("\\p{Cc}") | not;
def okmod: type == "string" and nocc and test("^[a-z0-9][a-z0-9_-]*\\z");
def okpath: type == "string" and length > 0
  and (test("[\\\\\"]|\\p{Cc}") | not)
  and (test("^[A-Za-z]:") | not)
  and (("/" + . + "/") | test("/\\.\\./|/\\./|//") | not);
def okrepo: type == "string" and nocc and test("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\\z")
  and (split("/") | all(. != "." and . != ".."));
def okcommit: type == "string" and nocc and test("^[0-9a-f]{40}\\z");
def okplugin: type == "string" and nocc and test("^[A-Za-z0-9_.-]+@[A-Za-z0-9_.-]+\\z")
  and (split("@") | all(. != "." and . != ".." and (endswith(".") | not)));
def okfilekey: type == "string" and nocc and (. == "keys.json" or . == "settings.json"
  or test("^layouts/[A-Za-z0-9][A-Za-z0-9_.-]*\\.json\\z"));
def okname: type == "string" and nocc and test("^[A-Za-z0-9:_.+{}\\[\\]=,/;<>-]{1,64}\\z");
def hasdot: split("/") | any(startswith("."));
def gen: ["gpui-kit.d.ts", "herdr.d.ts", "jsconfig.json"];
def errs:
  (if isobj then empty else "최상위가 객체가 아님" end),
  (if .version == 1 then empty else "version 이 1 이 아님" end),
  (if (.sources | type) == "array" then
     (.sources | to_entries[] | .key as $i | .value as $s |
       if ($s | isobj | not) then "sources[\($i)]: 객체가 아님" else
         (if ($s.repo | okrepo) then empty else "sources[\($i)].repo 형식 오류" end),
         (if ($s.commit | okcommit) then empty else "sources[\($i)].commit 형식 오류" end),
         (if ($s.mods | isobj) and ($s.mods | length) > 0 then
            ($s.mods | to_entries[] |
              (if (.key | okmod) then empty else "sources[\($i)] mod 이름 오류: \(.key)" end),
              (if (.value | okpath) then empty else "sources[\($i)] mod 경로 오류: \(.key)" end))
          else "sources[\($i)].mods 가 비어 있거나 객체가 아님" end),
         (if ($s | has("install")) then
            (if ($s.install | isobj) then
               ($s.install | to_entries[] |
                 (if .value == "go-helper" then empty else "sources[\($i)].install 값은 go-helper 만 허용: \(.key)" end),
                 (.key as $k | if (($s.mods | isobj) and ($s.mods | has($k))) then empty else "sources[\($i)].install 이 mods 에 없는 mod: \(.key)" end))
             else "sources[\($i)].install 이 객체가 아님" end)
          else empty end)
       end),
     ([.sources[] | select(isobj) | .mods | select(isobj) | keys[]] | group_by(.) | map(select(length > 1) | .[0]) | .[] | "mod 가 여러 출처에 중복: \(.)")
   else "sources 가 배열이 아님" end),
  (if ((.pluginPatches // []) | type) == "array" then
     ((.pluginPatches // []) | to_entries[] | .key as $i | .value as $p |
       if ($p | isobj | not) then "pluginPatches[\($i)]: 객체가 아님" else
         (if ($p.plugin | okplugin) then empty else "pluginPatches[\($i)].plugin 형식 오류" end),
         (if ($p.plugin | type) == "string" and ($p.plugin | contains("@")) and (($p.plugin | split("@") | last | ascii_downcase | sub("\\.+$"; "")) == "mccm") then "pluginPatches[\($i)]: mccm marketplace 플러그인은 패치할 수 없음" else empty end),
         (if ($p.os | IN("windows", "macos", "linux")) then empty else "pluginPatches[\($i)].os 값 오류" end),
         (if ($p.patch | type) == "string" then empty else "pluginPatches[\($i)].patch 가 문자열이 아님" end)
       end)
   else "pluginPatches 가 배열이 아님" end),
  (. as $d | (if (($d.patches // {}) | isobj) then
     (($d.patches // {}) | to_entries[] |
       (.key as $k | if ([$d.sources[]?.mods | keys[]] | index($k)) then empty else "patches 의 mod 가 sources 에 없음: \(.key)" end),
       (if (.value | type) == "string" then empty else "patches[\(.key)] 가 문자열이 아님" end))
   else "patches 가 객체가 아님" end)),
  (. as $d | (if (($d.own // {}) | isobj) then
     (($d.own // {}) | to_entries[] | .key as $m |
       (if ($m | okmod) then empty else "own mod 이름 오류: \($m)" end),
       (if ([$d.sources[]?.mods | keys[]] | index($m)) then "own mod 가 sources 에도 있음: \($m)" else empty end),
       (if ($defaults | index($m)) then "own mod 이름이 herdr 기본 mod 와 같음: \($m)" else empty end),
       (if (.value | isobj) then
          (.value | to_entries[] |
            (if (.key | okpath) then empty else "own[\($m)] 파일 경로 오류: \(.key)" end),
            (if (.key | okpath) and (.key | hasdot) then "own[\($m)] 파일 경로에 . 로 시작하는 세그먼트가 있음: \(.key)" else empty end),
            (if (.key | split("/") | last | IN(gen[])) then "own[\($m)] 에 생성 파일이 들어 있음: \(.key)" else empty end),
            (if (.value | type) == "string" then empty else "own[\($m)][\(.key)] 가 문자열이 아님" end))
        else "own[\($m)] 가 객체가 아님" end))
   else "own 이 객체가 아님" end)),
  (if (((.files // {}) | isobj)) then
     ((.files // {}) | to_entries[] |
       (if (.key | okfilekey) then empty else "files 키가 허용 목록 밖: \(.key)" end),
       (if (.value | isobj) then empty else "files[\(.key)] 가 객체가 아님" end))
   else "files 가 객체가 아님" end),
  (((.files // {})["keys.json"]? // {}) | if isobj then
     (to_entries[] |
       (if (.key | okname) then empty else "keys.json 섹션 이름 오류: \(.key | tojson)" end),
       (.value | if isobj then (keys[] | select(okname | not) | "keys.json 키 이름 오류: \(tojson)") else empty end))
   else empty end),
  (((.files // {})["settings.json"]? // {}) | if isobj then
     (keys[] | select(okname | not) | "settings.json 키 이름 오류: \(tojson)")
   else empty end),
  (if (((.shared // {}) | isobj)) then
     ((.shared // {}) | keys[] | select(IN("layout", "workspace.panels", "sidebar.options") | not) | "shared 키가 허용 목록 밖: \(.)")
   else "shared 가 객체가 아님" end);
[try errs catch "검증 중 예외: \(.)"] | .[]
EOF
)

# 구조·형식 검증. 하나라도 걸리면 실패(rc 1).
validate_doc() { # <file> [기본 mod 이름 JSON 배열]
  local out rc
  out=$(jq -r --argjson defaults "${2:-[]}" "$VALIDATE_JQ" "$1" 2>&1); rc=$?
  if [ $rc -ne 0 ]; then
    echo "$PROG: 오류: 검증 실패: $1 을(를) JSON 으로 읽을 수 없음" >&2
    return 1
  fi
  if [ -n "$out" ]; then
    printf '%s\n' "$out" | tr -d '\r' | sed "s/^/$PROG: 오류: 검증 실패: /" >&2
    return 1
  fi
  return 0
}

# 패치 파일이 건드리는 경로를 검증한다(경로 탈출·심볼릭 링크·이름 변경·바이너리 금지).
#   실행 비트 부여(100755)는 모든 패치에서 금지. kind=plugin 이면 새 파일 생성·삭제도 금지(기존 파일 수정만).
check_patch() { # <patchfile> <label> [plugin]
  local f=$1 label=$2 kind=${3:-mod} a d p n=0
  if grep -Eq '^(old mode|new mode|new file mode|deleted file mode) 120000|^index [0-9a-f]+\.\.[0-9a-f]+ 120000|^(rename|copy) (from|to) |^GIT binary patch' "$f"; then
    echo "$PROG: 오류: 검증 실패: $label 패치에 심볼릭 링크·이름 변경·바이너리가 있음" >&2
    return 1
  fi
  if grep -E '^(old mode|new mode|new file mode|deleted file mode) ' "$f" | grep -Evq '^(old mode|new mode|new file mode|deleted file mode) 100644[[:space:]]*$'; then
    echo "$PROG: 오류: 검증 실패: $label 패치가 100644 가 아닌 파일 모드를 다룸" >&2
    return 1
  fi
  local stat summ
  stat=$(gapply "$T" --numstat "$f" 2>&1) || {
    echo "$PROG: 오류: 검증 실패: $label 패치를 해석할 수 없음" >&2
    return 1
  }
  summ=$(gapply "$T" --summary "$f" 2>&1) || summ=""
  if printf '%s\n' "$summ" | grep -E 'mode' | grep -Evq '100644'; then
    echo "$PROG: 오류: 검증 실패: $label 패치가 실행 비트를 부여함" >&2
    return 1
  fi
  if [ "$kind" = plugin ] && printf '%s\n' "$summ" | grep -Eq '^ (create|delete) '; then
    echo "$PROG: 오류: 검증 실패: $label 패치가 파일을 만들거나 삭제함(plugin 패치는 기존 파일 수정만 허용)" >&2
    return 1
  fi
  local hdr
  hdr=$(tr -d '\r' < "$f" | awk -v kind="$kind" '
    function err(m) { print m; bad = 1 }
    /^diff --git / {
      s = substr($0, 12); isnew = 0; isdel = 0; hp = ""; ha = 0
      n = length(s); l = (n - 5) / 2
      if (n % 2 == 0 || l < 1) { err("diff 헤더 형식 오류: " s); next }
      pp = substr(s, 3, l)
      if (s != "a/" pp " b/" pp) { err("diff 헤더의 a/ 와 b/ 경로가 다름: " s); next }
      hp = pp; next
    }
    /^new file mode / { isnew = 1; next }
    /^deleted file mode / { isdel = 1; next }
    /^--- / { a = $0; sub(/^--- /, "", a); sub(/\t.*/, "", a); ha = NR; next }
    /^\+\+\+ / {
      if (NR != ha + 1) next
      b = $0; sub(/^\+\+\+ /, "", b); sub(/\t.*/, "", b)
      if (a == "/dev/null" || b == "/dev/null") {
        if (kind == "plugin") { err("plugin 패치에 /dev/null 이 있음"); next }
        if (a == "/dev/null" && !isnew) err("/dev/null 인데 new file 헤더가 없음")
        if (b == "/dev/null" && !isdel) err("/dev/null 인데 deleted file 헤더가 없음")
        o = (a == "/dev/null") ? substr(b, 3) : substr(a, 3)
        if (hp != "" && o != hp) err("--- / +++ 경로가 diff 헤더와 다름: " o)
      } else {
        if (substr(a, 1, 2) != "a/" || substr(b, 1, 2) != "b/" || substr(a, 3) != substr(b, 3)) err("--- / +++ 경로가 서로 다름(이름 변경 의심): " a " -> " b)
        else if (hp != "" && substr(a, 3) != hp) err("--- / +++ 경로가 diff 헤더와 다름: " a)
      }
      next
    }
    END { exit 0 }')
  if [ -n "$hdr" ]; then
    echo "$PROG: 오류: 검증 실패: $label 패치 헤더가 일관되지 않음(파일을 만들거나 지우거나 이름을 바꿈)" >&2
    printf '%s\n' "$hdr" | head -3 | sed "s/^/  /" >&2
    return 1
  fi
  while IFS=$'\t' read -r a d p; do
    [ -n "$a$d$p" ] || continue
    n=$((n + 1))
    p=${p%$'\r'}
    if ! okpath_sh "$p"; then
      echo "$PROG: 오류: 검증 실패: $label 패치의 경로가 안전하지 않음: $p" >&2
      return 1
    fi
    case "/$p" in */.*)
      echo "$PROG: 오류: 검증 실패: $label 패치가 . 로 시작하는 경로를 건드림: $p" >&2
      return 1 ;;
    esac
  done <<EOF
$stat
EOF
  return 0
}

# 패치가 건드리는 파일 경로 목록(줄 단위). check_patch 를 통과한 패치에만 쓴다.
patch_files() { gapply "$T" --numstat "$1" 2>/dev/null | cut -f3- | tr -d '\r'; }

# 줄 목록을 "a","b" 형태의 @json 인용 목록으로(사용자 유래 문자열이 한 줄을 넘지 못하게).
qlist() { jq -rR @json | paste -sd, -; }

# ---------------------------------------------------------------- 파일 도구

# 앱 생성 파일·.DS_Store 를 뺀 복사본. go-helper mod 는 bin/ 도 뺀다.
copy_filtered() { # <src> <dst> [install]
  local g args=()
  mkdir -p "$2" || return 1
  cp -R "$1/." "$2/" || return 1
  for g in "${GEN_NAMES[@]}"; do args+=(-o -name "$g"); done
  find "$2" -type f \( -name .DS_Store "${args[@]}" \) -exec rm -f {} +
  if [ "${3:--}" = go-helper ]; then rm -rf "$2/bin"; fi
  return 0
}

tree_files() { (cd "$1" && find . -type f | sed 's|^\./||' | LC_ALL=C sort); }

# 두 트리(이미 필터링됨)의 차이 파일 목록. 같으면 아무것도 출력하지 않는다.
tree_diff() { # <a> <b>
  { tree_files "$1"; tree_files "$2"; } | LC_ALL=C sort -u | while IFS= read -r f; do
    if [ -f "$1/$f" ] && [ -f "$2/$f" ]; then
      cmp -s "$1/$f" "$2/$f" || printf '%s\n' "$f"
    else
      printf '%s\n' "$f"
    fi
  done
}

# 출처 저장소를 $T/clone/<idx> 에 받는다(한 번만). 경로를 출력한다.
ensure_clone() { # <doc> <idx>
  local d=$T/clone/$2 repo commit
  if [ ! -f "$d/.herdr-sync-ok" ]; then
    repo=$(jq -r ".sources[$2].repo" "$1" | tr -d '\r')
    commit=$(jq -r ".sources[$2].commit" "$1" | tr -d '\r')
    okchars_sh "$repo" && okchars_sh "$commit" || { echo "원본 정보에 허용되지 않는 문자가 있음" >&2; return 1; }
    mkdir -p "$d"
    {
      G init -q --template= "$d" &&
        GIT_TERMINAL_PROMPT=0 G -C "$d" fetch -q --depth 1 "https://github.com/$repo.git" "$commit" &&
        G -C "$d" checkout -q FETCH_HEAD
    } </dev/null >&2 2>&1 || { echo "원본 받기 실패: $repo@$commit" >&2; return 1; }
    : > "$d/.herdr-sync-ok"
  fi
  printf '%s\n' "$d"
}

# 원본 트리($1)를 설치본 트리($2)로 만드는 패치를 $3 에 쓴다. 바이너리 차이면 rc 1.
make_patch() {
  local r=$T/pr
  rm -rf "$r"; mkdir -p "$r"
  cp -R "$1/." "$r/" || return 1
  G init -q --template= "$r" || return 1
  G -C "$r" add -A -f >/dev/null 2>&1
  G -C "$r" commit -q --allow-empty -m base >/dev/null 2>&1 || return 1
  find "$r" -mindepth 1 -maxdepth 1 ! -name .git -exec rm -rf {} +
  cp -R "$2/." "$r/" || return 1
  G -C "$r" add -A -f >/dev/null 2>&1
  if G -C "$r" diff --cached --numstat --no-ext-diff | grep -q '^-	-	'; then
    return 1
  fi
  G -C "$r" diff --cached --no-ext-diff --no-color --no-renames > "$3"
}

backup_dir_init() {
  [ -n "${BK:-}" ] && return 0
  BK=$BACKUP_ROOT/herdr-$(date +%Y%m%d-%H%M%S)-$$
  mkdir -p "$BK" || die "백업 디렉터리를 만들 수 없음: $BK"
  echo "BACKUP $BK"
}

# ---------------------------------------------------------------- pack

# 민감 정보 패턴(문자열 값과 객체 키 모두 검사). JSON 경로를 한 줄씩 출력한다.
SENS_JQ=$(cat <<'EOF'
def bad:
  test("(ATATT|ATCTT|ghp_|github_pat_|gho_|ghs_|xox[baprs]-|xapp-|AIza|AKIA|glpat-)")
  or test("(^|[^A-Za-z0-9])sk-[A-Za-z0-9_-]{16,}")
  or test("-----BEGIN [A-Z ]*PRIVATE KEY-----")
  or test("(npm_|ghu_|ghr_|hf_|pypi-)[A-Za-z0-9_-]{20,}")
  or test("eyJ[A-Za-z0-9_-]{8,}\\.eyJ[A-Za-z0-9_-]{8,}\\.")
  or test("://[^/@ ]+:[^/@ ]+@")
  or test("(basic|bearer)( |%20)[A-Za-z0-9+/=._-]{16,}"; "i")
  or test("(_authToken=|aws_secret_access_key|authorization:[[:space:]]*token[[:space:]])"; "i");
paths as $p | getpath($p) as $v
  | select((($v | type) == "string" and ($v | bad)) or (($p | last | type) == "string" and ($p | last | bad)))
  | $p | map(tostring) | join(".")
EOF
)

# 경고만 하는 패턴(홈 경로·사설 IP 형태). 값에만 적용한다.
WARN_JQ=$(cat <<'EOF'
def kind:
  if test("/Users/[^/ ]{2,}") or test("/home/[^/ ]{2,}") or test("[A-Za-z]:[\\\\/]Users[\\\\/]") or test("/c/Users/[^/ ]{2,}") then "홈 경로 형태"
  elif test("\\b(10|192\\.168|172\\.(1[6-9]|2[0-9]|3[01]))\\.[0-9]+\\.[0-9]+") then "사설 IP 형태"
  else empty end;
paths as $p | getpath($p) as $v
  | select(($v | type) == "string") | ($v | kind) as $k
  | "\($k)\t" + ($p | map(tostring) | join("."))
EOF
)

cmd_pack() {
  [ $# -eq 1 ] || { usage >&2; exit 2; }
  local out=$1
  if [ ! -d "$H" ]; then echo "herdr 앱 홈이 없어 건너뜀: $H"; exit 3; fi
  if [ ! -f "$SRC_LIST" ]; then echo "herdr 출처 목록이 없어 건너뜀: $SRC_LIST"; exit 3; fi
  need_tools
  init_tmp
  validate_doc "$SRC_LIST" || exit 1
  [ -f "$H/installed.json" ] || die "$H/installed.json 이 없음"
  jl 'keys[]' "$H/installed.json" > "$T/default.list" || die "installed.json 을 읽을 수 없음"

  # 출처 목록의 mod 표: idx<TAB>mod<TAB>path<TAB>install
  jl '.sources | to_entries[] | .key as $i | .value as $s | $s.mods | to_entries[]
      | [$i, .key, .value, ($s.install[.key] // "-")] | @tsv' "$SRC_LIST" > "$T/ext.tsv"

  mkdir -p "$T/orig" "$T/inst" "$T/clone"
  echo '{}' > "$T/patches.json"
  echo '{}' > "$T/own.json"
  : > "$T/inst_ext.list"
  : > "$T/own.list"
  : > "$T/patched.list"
  : > "$T/extcount.list"

  local d m idx path ins clone n f line
  for d in "$H"/mods/*/; do
    [ -d "$d" ] || continue
    m=$(basename "$d")
    if ! okmod_sh "$m"; then warn "mod 폴더 이름이 규칙에 맞지 않아 제외: $m"; continue; fi
    if [ -L "${d%/}" ]; then warn "mod 폴더가 심볼릭 링크라 제외: $m"; continue; fi
    if grep -Fxq -- "$m" "$T/default.list"; then continue; fi
    line=$(awk -F'\t' -v m="$m" '$2 == m { print $1 "\t" $3 "\t" $4 }' "$T/ext.tsv" | tr -d '\r')
    idx=""; path=""; ins=""
    [ -z "$line" ] || IFS=$'\t' read -r idx path ins <<<"$line"
    if [ -n "$idx" ]; then
      # external
      clone=$(ensure_clone "$SRC_LIST" "$idx" </dev/null) || exit 1
      [ -d "$clone/$path" ] || die "원본 $clone 에 경로가 없음: $path ($m)"
      copy_filtered "$clone/$path" "$T/orig/$m" "$ins" || die "복사 실패: $m"
      copy_filtered "$d" "$T/inst/$m" "$ins" || die "복사 실패: $m"
      if [ -n "$(tree_diff "$T/orig/$m" "$T/inst/$m")" ]; then
        make_patch "$T/orig/$m" "$T/inst/$m" "$T/$m.patch" || die "$m: 원본과의 차이에 바이너리가 있어 패치를 만들 수 없음"
        if [ -s "$T/$m.patch" ]; then
          check_patch "$T/$m.patch" "mod $m" || die "$m: 원본과의 차이가 안전하지 않아 중단"
          jq --arg m "$m" --rawfile p "$T/$m.patch" '.[$m] = $p' "$T/patches.json" > "$T/patches.tmp" &&
            mv -f "$T/patches.tmp" "$T/patches.json" || die "patches 기록 실패: $m"
          echo "$m" >> "$T/patched.list"
        fi
      fi
      echo "$m" >> "$T/inst_ext.list"
      echo "$idx" >> "$T/extcount.list"
    else
      # own
      copy_filtered "$d" "$T/inst/$m" || die "복사 실패: $m"
      jq --arg m "$m" '.[$m] //= {}' "$T/own.json" > "$T/own.tmp" && mv -f "$T/own.tmp" "$T/own.json"
      n=0
      while IFS= read -r f; do
        okpath_sh "$f" || die "own mod $m: 파일 경로가 안전하지 않음: $f"
        case "/$f" in */.*) die "own mod $m: . 로 시작하는 파일·폴더는 동기화할 수 없음: $f" ;; esac
        local sz nonul
        sz=$(wc -c < "$T/inst/$m/$f"); sz=$((sz))
        [ "$sz" -le 262144 ] || die "own mod $m: $f 가 256KB 를 넘음 ($sz 바이트)"
        nonul=$(tr -d '\000' < "$T/inst/$m/$f" | wc -c); nonul=$((nonul))
        [ "$nonul" -eq "$sz" ] || die "own mod $m: $f 가 텍스트가 아님(NUL 바이트)"
        if command -v iconv >/dev/null 2>&1; then
          iconv -f UTF-8 -t UTF-8 "$T/inst/$m/$f" >/dev/null 2>&1 || die "own mod $m: $f 가 UTF-8 텍스트가 아님"
        fi
        jq --arg m "$m" --arg p "$f" --rawfile c "$T/inst/$m/$f" '.[$m][$p] = $c' "$T/own.json" > "$T/own.tmp" &&
          mv -f "$T/own.tmp" "$T/own.json" || die "own 기록 실패: $m/$f"
        n=$((n + 1))
      done <<EOF
$(tree_files "$T/inst/$m")
EOF
      echo "$m($n)" >> "$T/own.list"
    fi
  done

  # 출처 목록에 있는데 설치돼 있지 않은 mod
  while IFS=$'\t' read -r idx m path ins; do
    if ! grep -Fxq -- "$m" "$T/inst_ext.list"; then
      grep -Fxq -- "$m" "$T/default.list" && continue
      warn "출처 목록의 mod 가 설치돼 있지 않아 herdr.json 에서 뺌: $m"
    fi
  done < "$T/ext.tsv"

  # files
  echo '{}' > "$T/files.json"
  local fn
  for fn in keys.json settings.json; do
    [ -f "$H/$fn" ] || continue
    jq --arg k "$fn" --slurpfile v "$H/$fn" '.[$k] = $v[0]' "$T/files.json" > "$T/files.tmp" &&
      mv -f "$T/files.tmp" "$T/files.json" || die "$fn 을 JSON 으로 읽을 수 없음"
  done
  local lf name
  for lf in "$H"/layouts/*.json; do
    [ -f "$lf" ] || continue
    name=$(basename "$lf" .json)
    if ! [[ "$name" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]]; then warn "layout 이름이 규칙에 맞지 않아 제외: $name"; continue; fi
    grep -Fxq -- "layout:$name" "$T/default.list" && continue
    jq --arg k "layouts/$name.json" --slurpfile v "$lf" '.[$k] = $v[0]' "$T/files.json" > "$T/files.tmp" &&
      mv -f "$T/files.tmp" "$T/files.json" || die "layouts/$name.json 을 JSON 으로 읽을 수 없음"
  done

  # shared
  echo '{}' > "$T/shared.json"
  if [ -f "$H/shared.json" ]; then
    jq 'with_entries(select(.key | IN("layout", "workspace.panels", "sidebar.options")))' "$H/shared.json" > "$T/shared.json" ||
      die "shared.json 을 읽을 수 없음"
  fi

  # 조립
  jq -n --slurpfile src "$SRC_LIST" --slurpfile pa "$T/patches.json" --slurpfile ow "$T/own.json" \
    --slurpfile fl "$T/files.json" --slurpfile sh "$T/shared.json" \
    --argjson inst "$(jq -R . "$T/inst_ext.list" | jq -s .)" '
    {
      version: 1,
      sources: ($src[0].sources
        | map(.mods |= with_entries(select(.key | IN($inst[])))
              | if has("install") then .install |= with_entries(select(.key | IN($inst[]))) else . end
              | if (.install // {} | length) == 0 then del(.install) else . end)
        | map(select(.mods | length > 0))),
      pluginPatches: ($src[0].pluginPatches // []),
      patches: $pa[0],
      own: $ow[0],
      files: $fl[0],
      shared: $sh[0]
    }' > "$T/herdr.json" || die "herdr.json 조립 실패"

  validate_doc "$T/herdr.json" "$(jq -c 'keys' "$H/installed.json")" || die "만든 herdr.json 이 검증을 통과하지 못함"

  # 민감 정보 스캔
  local hits
  hits=$(jq -r "$SENS_JQ" "$T/herdr.json" | tr -d '\r')
  if [ -n "$hits" ]; then
    echo "민감 정보로 의심되는 값이 있어 중단합니다. JSON 경로:" >&2
    printf '%s\n' "$hits" | sed 's/^/  /' >&2
    echo "(patches 의 diff 안 코드도 검사 대상입니다. 확인 후 판단하세요.)" >&2
    rm -f "$out"
    exit 4
  fi
  local wl
  wl=$(jq -r "$WARN_JQ" "$T/herdr.json" | tr -d '\r')
  if [ -n "$wl" ]; then
    printf '%s\n' "$wl" | while IFS=$'\t' read -r k jp; do
      warn "$k 값이 들어 있음 — JSON 경로: $jp"
    done
  fi
  local hn
  hn=$(hostname 2>/dev/null | tr -d '\r')
  if [ -n "$hn" ] && grep -qiF -- "$hn" "$T/herdr.json"; then
    warn "herdr.json 에 머신 이름($hn)이 들어 있음 — 확인 필요"
  fi

  mkdir -p "$(dirname "$out")" 2>/dev/null
  cp "$T/herdr.json" "$out" || die "출력 파일을 쓸 수 없음: $out"

  # 요약(stderr)
  {
    echo "== herdr-sync pack 요약 =="
    echo "external mod: $(wc -l < "$T/inst_ext.list" | tr -d ' ')개"
    jq -r '.sources[] | "  \(.repo)@\(.commit[0:7]): \(.mods | keys | join(", "))"' "$out" | tr -d '\r'
    echo "패치 있는 mod: $(paste -sd, "$T/patched.list" 2>/dev/null | sed 's/,/, /g')"
    while IFS= read -r m; do
      [ -n "$m" ] || continue
      echo "  patch $m 파일: $(patch_files "$T/$m.patch" | qlist | sed 's/,/, /g')"
    done < "$T/patched.list"
    echo "own mod: $(paste -sd, "$T/own.list" | sed 's/,/, /g')"
    jq -r '.own | to_entries[] | "  own \(.key) 파일: \(.value | keys | map(tojson) | join(", "))"' "$out" | tr -d '\r'
    echo "files: $(jq -r '.files | keys | join(", ")' "$out" | tr -d '\r')"
    echo "shared 키: $(jq -r '.shared | keys | join(", ")' "$out" | tr -d '\r')"
    echo "pluginPatches: $(jq -r '[.pluginPatches[] | .plugin + "(" + .os + ")"] | join(", ")' "$out" | tr -d '\r')"
  } >&2
  exit 0
}

# ---------------------------------------------------------------- apply

# herdr 창이 떠 있나(HERDR_APP_HOME 기준). 명령이 없으면 떠 있지 않은 것으로 본다.
herdr_running() {
  command -v herdr-app >/dev/null 2>&1 || return 1
  HERDR_APP_HOME="$H" herdr-app status >/dev/null 2>&1
}

# 설정 병합 jq 정의
MERGE_JQ=$(cat <<'EOF'
def mergekeys($G; $take):
  . as $T0
  | reduce ($G | to_entries[]) as $e ($T0;
      if has($e.key) | not then .[$e.key] = $e.value
      elif (.[$e.key] | type) == "object" and ($e.value | type) == "object" then
        .[$e.key] |= (reduce ($e.value | to_entries[]) as $k (.;
          if has($k.key) | not then .[$k.key] = $k.value
          elif .[$k.key] == $k.value then .
          elif $take then .[$k.key] = $k.value
          else . end))
      elif .[$e.key] == $e.value then .
      elif $take then .[$e.key] = $e.value
      else . end);
def keyconflicts($G):
  . as $T
  | [$G | to_entries[] | . as $e | select($T | has($e.key))
     | if ($T[$e.key] | type) == "object" and ($e.value | type) == "object" then
         ($e.value | to_entries[] | . as $k | select(($T[$e.key] | has($k.key)) and $T[$e.key][$k.key] != $k.value) | [$e.key, $k.key, $k.value, $T[$e.key][$k.key]])
       elif $T[$e.key] != $e.value then [$e.key, "*", $e.value, $T[$e.key]]
       else empty end];
def keyadds($G):
  . as $T
  | [$G | to_entries[] | . as $e
     | if ($T | has($e.key) | not) then [$e.key, "*", $e.value]
       elif ($T[$e.key] | type) == "object" and ($e.value | type) == "object" then
         ($e.value | to_entries[] | . as $k | select($T[$e.key] | has($k.key) | not) | [$e.key, $k.key, $k.value])
       else empty end];
def hassend: [.. | strings | select(startswith("send:"))] | length > 0;
def hasexec: ([.. | objects | select(has("argv") or has("task"))] | length > 0)
  or ([.. | strings | select(test("^\\s*(terminal\\.open|tab\\.new|space\\.new|pane\\.split)\\s*:"; "i"))] | length > 0);
def sendmark: (.[2] | (if hassend then " !send" else "" end) + (if hasexec then " !exec" else "" end));
def setmark($k): if $k == "core" or hasexec then " !exec" else "" end;
def flatmerge($G; $take):
  . as $T0 | reduce ($G | to_entries[]) as $e ($T0;
    if has($e.key) | not then .[$e.key] = $e.value
    elif .[$e.key] == $e.value then .
    elif $take then .[$e.key] = $e.value
    else . end);
EOF
)

cmd_apply() {
  local in="" DO_APPLY=0 TAKE_KEYS=false TAKE_SETTINGS=false a
  for a in "$@"; do
    case "$a" in
      --apply) DO_APPLY=1 ;;
      --take-keys) TAKE_KEYS=true ;;
      --take-settings) TAKE_SETTINGS=true ;;
      -*) echo "$PROG: 알 수 없는 옵션: $a" >&2; usage >&2; exit 2 ;;
      *) if [ -z "$in" ]; then in=$a; else usage >&2; exit 2; fi ;;
    esac
  done
  [ -n "$in" ] || { usage >&2; exit 2; }
  [ -f "$in" ] || die "입력 파일이 없음: $in"

  if [ ! -d "$H" ] && ! command -v herdr-app >/dev/null 2>&1; then
    echo "이 PC 에는 herdr 앱이 없어 건너뜀"
    exit 3
  fi
  need_tools
  init_tmp
  local defaults='[]'
  [ -f "$H/installed.json" ] && defaults=$(jq -c 'keys' "$H/installed.json" 2>/dev/null || echo '[]')
  validate_doc "$in" "$defaults" || exit 1
  if [ -f "$SRC_LIST" ]; then validate_doc "$SRC_LIST" || exit 1; fi

  mkdir -p "$T/pp" "$T/stage" "$T/cur" "$T/st" "$T/clone" "$T/new"

  # 패치 파일 준비·검증
  local m i
  while IFS= read -r m; do
    [ -n "$m" ] || continue
    okmod_sh "$m" || die "patches mod 이름이 올바르지 않음"
    jq -j --arg m "$m" '.patches[$m]' "$in" > "$T/pp/$m.patch"
    [ -s "$T/pp/$m.patch" ] && { check_patch "$T/pp/$m.patch" "mod $m" || exit 1; }
  done <<EOF
$(jl '(.patches // {}) | keys[]' "$in")
EOF
  local np
  np=$(jq '(.pluginPatches // []) | length' "$in")
  i=0
  while [ "$i" -lt "$np" ]; do
    jq -j ".pluginPatches[$i].patch" "$in" > "$T/pp/plugin-$i.patch"
    [ -s "$T/pp/plugin-$i.patch" ] && { check_patch "$T/pp/plugin-$i.patch" "pluginPatches[$i]" plugin || exit 1; }
    i=$((i + 1))
  done

  if [ "$DO_APPLY" -eq 1 ] && herdr_running; then
    echo "herdr 창이 떠 있어 중단합니다($H)."
    echo "창을 닫고 다시 실행하세요(터미널은 herdr-core 가 유지합니다)."
    exit 5
  fi

  echo "== herdr-sync apply ($([ "$DO_APPLY" -eq 1 ] && echo 적용 || echo 미리보기)) 대상: $H =="
  PARTIAL=0; BK=""
  local idx path ins clone

  plan_sources "$in"

  jl '.sources | to_entries[] | .key as $i | .value as $s | $s.mods | to_entries[]
      | [$i, .key, .value, ($s.install[.key] // "-")] | @tsv' "$in" > "$T/ext.tsv"
  : > "$T/replace.list"   # 폴더를 교체할 mod
  : > "$T/go.list"        # go-helper 로 설치할 mod: mod<TAB>idx<TAB>path
  : > "$T/synced.list"    # seen.json 에 넣을 mod

  # --- external 스테이징
  local st
  while IFS=$'\t' read -r idx m path ins; do
    [ -n "$m" ] || continue
    okmod_sh "$m" || die "mod 이름이 올바르지 않음"
    okpath_sh "$path" || die "mod 경로가 올바르지 않음: $m"
    clone=$(ensure_clone "$in" "$idx" </dev/null) || exit 1
    [ -d "$clone/$path" ] || die "원본에 경로가 없음: $path ($m)"
    copy_filtered "$clone/$path" "$T/stage/$m" "$ins" || die "복사 실패: $m"
    if [ -s "$T/pp/$m.patch" ]; then
      rm -rf "$T/prepatch/$m"; mkdir -p "$T/prepatch"; cp -R "$T/stage/$m" "$T/prepatch/$m"
      if ! gapply "$T/stage/$m" "$T/pp/$m.patch" >"$T/apply.err" 2>&1; then
        echo "MOD patch-failed $m 패치 실패, 기존 설치 유지"
        echo patch-failed > "$T/st/$m"
        PARTIAL=1
        continue
      fi
    fi
    report_mod "$m" "$ins"
    st=$(cat "$T/st/$m")
    case "$st" in
      new | changed)
        if [ "$ins" = go-helper ]; then
          printf '%s\t%s\t%s\n' "$m" "$idx" "$path" >> "$T/go.list"
          echo "EXEC go-run $(jq -r ".sources[$idx] | .repo + \"@\" + .commit[0:7]" "$in" | tr -d '\r') $m"
        else echo "$m" >> "$T/replace.list"; fi ;;
    esac
    echo "$m" >> "$T/synced.list"
  done < "$T/ext.tsv"

  # --- own 스테이징
  local p
  while IFS= read -r m; do
    [ -n "$m" ] || continue
    okmod_sh "$m" || die "own mod 이름이 올바르지 않음"
    mkdir -p "$T/stage/$m"
    while IFS= read -r p; do
      [ -n "$p" ] || continue
      okpath_sh "$p" || die "own 경로가 올바르지 않음: $m"
      mkdir -p "$(dirname "$T/stage/$m/$p")" || die "own 경로 충돌: $m/$p"
      jq -j --arg m "$m" --arg p "$p" '.own[$m][$p]' "$in" > "$T/stage/$m/$p" || die "own 쓰기 실패: $m/$p"
    done <<EOF
$(jl --arg m "$m" '.own[$m] | keys[]' "$in")
EOF
    report_mod "$m" "-"
    st=$(cat "$T/st/$m")
    case "$st" in new | changed) echo "$m" >> "$T/replace.list" ;; esac
    echo "$m" >> "$T/synced.list"
  done <<EOF
$(jl '(.own // {}) | keys[]' "$in")
EOF

  # --- 설정 파일 계획
  plan_settings "$in"

  # --- plugin 패치 판정(미리보기)·적용
  local os
  os=$(os_name)

  if [ "$DO_APPLY" -eq 1 ]; then
    do_apply "$in"
  fi

  apply_plugins "$in" "$os" "$DO_APPLY"

  if [ "$DO_APPLY" -eq 0 ]; then
    echo "(미리보기입니다. 아무것도 쓰지 않았습니다. 적용하려면 --apply)"
  fi
  [ "$PARTIAL" -eq 0 ] || exit 6
  exit 0
}

# 대상 PC 의 출처 목록과 in.json 을 비교·병합한다. SOURCE 줄을 출력하고 $T/sources.new 를 만든다.
plan_sources() { # <in.json>
  local tgt=$T/target-sources.json
  if [ -f "$SRC_LIST" ]; then cp "$SRC_LIST" "$tgt"; else echo '{"version":1,"sources":[],"pluginPatches":[]}' > "$tgt"; fi
  jq -n --slurpfile i "$1" --slurpfile t "$tgt" '
    def flat: [.[]? | . as $s | ($s.mods // {}) | to_entries[]
      | {m: .key, repo: $s.repo, commit: $s.commit, path: .value, inst: (($s.install // {})[.key])}];
    ($i[0].sources) as $is | ($t[0].sources // []) as $ts
    | ($ts | flat) as $tf | ($is | map(.mods | keys) | add // []) as $inm
    | ($i[0].pluginPatches // []) as $ip
    | [$ts[] | .mods |= with_entries(select(.key | IN($inm[]) | not))
        | (if has("install") then .install |= with_entries(select(.key | IN($inm[]) | not)) else . end)
        | (if (.install // {} | length) == 0 then del(.install) else . end)
        | select(.mods | length > 0)] as $kept
    | {
        lines: ([$is[] | . as $s | ($s.mods | keys) as $ms
            | ([$s] | flat | map(. as $x | (($tf | map(select(.m == $x.m)) | first) // null) as $y
                | if $y == null then "n" elif $y == $x then "s" else "c" end)) as $st
            | "SOURCE \(if ($st | all(. == "n")) then "new" elif ($st | all(. == "s")) then "same" else "changed" end) \($s.repo)@\($s.commit[0:7]) mods=\($ms | join(","))"]
          + [$kept[] | "SOURCE kept \(.repo)@\(.commit[0:7]) mods=\(.mods | keys | join(","))"]),
        doc: {version: 1, sources: ($is + $kept),
              pluginPatches: ($ip + [($t[0].pluginPatches // [])[] | select((.plugin + "|" + .os) as $k | ($ip | map(.plugin + "|" + .os) | index($k)) | not)])}
      }' > "$T/sources.plan.json" || die "출처 목록 병합 실패"
  jq -r '.lines[]' "$T/sources.plan.json" | tr -d '\r'
  jq '.doc' "$T/sources.plan.json" > "$T/sources.new"
  if [ -f "$SRC_LIST" ] && [ "$(jq -S -c . "$SRC_LIST")" = "$(jq -S -c . "$T/sources.new")" ]; then
    rm -f "$T/sources.changed"
  else
    : > "$T/sources.changed"
  fi
}

# 스테이징된 mod($T/stage/<m>)를 설치본과 비교해 MOD 줄을 출력하고 상태를 기록한다.
report_mod() { # <mod> <install>
  local m=$1 ins=$2 files
  if [ ! -d "$H/mods/$m" ]; then
    echo new > "$T/st/$m"
    if [ -d "$T/prepatch/$m" ]; then echo "MOD new $m patch=$(tree_diff "$T/prepatch/$m" "$T/stage/$m" | qlist)"; else echo "MOD new $m"; fi
    return
  fi
  rm -rf "$T/cur/$m"
  copy_filtered "$H/mods/$m" "$T/cur/$m" "$ins" || die "복사 실패: $m"
  files=$(tree_diff "$T/stage/$m" "$T/cur/$m" | qlist)
  if [ -z "$files" ]; then
    echo same > "$T/st/$m"
    echo "MOD same $m"
  else
    echo changed > "$T/st/$m"
    echo "MOD changed $m files=$files"
  fi
}

# keys/settings/layouts/shared/seen 계획. 결과 파일은 $T/new/ 아래에 만들고 변경 여부를 $T/new/*.changed 로 표시.
plan_settings() {
  local in=$1 cur conflicts adds fn name
  # keys.json
  if jq -e '.files["keys.json"]' "$in" >/dev/null 2>&1; then
    cur=$H/keys.json; [ -f "$cur" ] || { echo '{}' > "$T/empty.json"; cur=$T/empty.json; }
    jq '.files["keys.json"]' "$in" > "$T/g.keys.json"
    jq -r --slurpfile g "$T/g.keys.json" "$MERGE_JQ"' keyadds($g[0]) | .[] | "KEY add \(.[0]) \(.[1]) \(.[2] | tojson)\(sendmark)"' "$cur" | tr -d '\r'
    jq -r --slurpfile g "$T/g.keys.json" "$MERGE_JQ"' keyconflicts($g[0]) | .[] | "KEY conflict \(.[0]) \(.[1]) \(.[2] | tojson) \(.[3] | tojson)\(sendmark)"' "$cur" | tr -d '\r'
    jq --indent 2 --slurpfile g "$T/g.keys.json" --argjson take "$TAKE_KEYS" "$MERGE_JQ"' mergekeys($g[0]; $take)' "$cur" > "$T/new/keys.json" || die "keys.json 병합 실패"
    if [ -f "$H/keys.json" ] && [ "$(jq -S -c . "$H/keys.json")" = "$(jq -S -c . "$T/new/keys.json")" ]; then
      echo "FILE same keys.json"
    else
      echo "FILE merge keys.json"; : > "$T/new/keys.json.changed"
    fi
  fi
  # settings.json
  if jq -e '.files["settings.json"]' "$in" >/dev/null 2>&1; then
    cur=$H/settings.json; [ -f "$cur" ] || { echo '{}' > "$T/empty.json"; cur=$T/empty.json; }
    jq '.files["settings.json"]' "$in" > "$T/g.settings.json"
    jq -r --slurpfile g "$T/g.settings.json" "$MERGE_JQ"'. as $T | $g[0] | to_entries[] | . as $e | select($T | has($e.key) | not) | "SETTING add \(.key) \(.value | tojson)\(.value | setmark($e.key))"' "$cur" | tr -d '\r'
    jq -r --slurpfile g "$T/g.settings.json" "$MERGE_JQ"'. as $T | $g[0] | to_entries[] | . as $e | select(($T | has($e.key)) and $T[$e.key] != $e.value) | "SETTING diff \(.key) \(.value | tojson) \($T[.key] | tojson)\(.value | setmark($e.key))"' "$cur" | tr -d '\r'
    jq --indent 2 --slurpfile g "$T/g.settings.json" --argjson take "$TAKE_SETTINGS" "$MERGE_JQ"' flatmerge($g[0]; $take)' "$cur" > "$T/new/settings.json" || die "settings.json 병합 실패"
    if [ -f "$H/settings.json" ] && [ "$(jq -S -c . "$H/settings.json")" = "$(jq -S -c . "$T/new/settings.json")" ]; then
      echo "FILE same settings.json"
    else
      echo "FILE merge settings.json"; : > "$T/new/settings.json.changed"
    fi
  fi
  # layouts
  : > "$T/new/layouts.list"
  while IFS= read -r fn; do
    [ -n "$fn" ] || continue
    okpath_sh "$fn" && case "$fn" in layouts/*.json) true ;; *) false ;; esac || die "layout 이름이 올바르지 않음"
    name=${fn#layouts/}
    jq --indent 2 --arg k "$fn" '.files[$k]' "$in" > "$T/new/layout-$name"
    if [ ! -f "$H/$fn" ]; then
      echo "FILE new $fn"; echo "$fn" >> "$T/new/layouts.list"
    elif [ "$(jq -S -c . "$H/$fn" 2>/dev/null)" = "$(jq -S -c . "$T/new/layout-$name")" ]; then
      echo "FILE same $fn"
    else
      echo "FILE replace $fn"; echo "$fn" >> "$T/new/layouts.list"
    fi
  done <<EOF
$(jl '(.files // {}) | keys[] | select(startswith("layouts/"))' "$in")
EOF
  # shared.json
  if [ "$(jq '(.shared // {}) | length' "$in")" -gt 0 ]; then
    cur=$H/shared.json; [ -f "$cur" ] || { echo '{}' > "$T/empty.json"; cur=$T/empty.json; }
    jq '.shared' "$in" > "$T/g.shared.json"
    jq -c --slurpfile g "$T/g.shared.json" '. + $g[0]' "$cur" > "$T/new/shared.json" || die "shared.json 병합 실패"
    jq -r --slurpfile g "$T/g.shared.json" '. as $T | $g[0] | to_entries[] | . as $e | "SHARED \(if ($T | has($e.key)) and $T[$e.key] == $e.value then "same" else "set" end) \(.key) \(.value | tojson)"' "$cur" | tr -d '\r'
    if [ -f "$H/shared.json" ] && [ "$(jq -S -c . "$H/shared.json")" = "$(jq -S -c . "$T/new/shared.json")" ]; then
      :
    else
      : > "$T/new/shared.json.changed"
    fi
  fi
  # seen.json
  local names
  names=$(for fn in $(cat "$T/synced.list"); do printf '%s\n' "$fn"; done | jq -R . | jq -s -c .)
  cur=$H/seen.json; [ -f "$cur" ] || { echo '[]' > "$T/empty.seen"; cur=$T/empty.seen; }
  jq -e 'type == "array"' "$cur" >/dev/null 2>&1 || die "seen.json 이 배열이 아님"
  jq -c --argjson n "$names" 'reduce $n[] as $x (.; if index($x) then . else . + [$x] end)' "$cur" > "$T/new/seen.json" || die "seen.json 병합 실패"
  if [ "$(jq -c . "$cur")" = "$(cat "$T/new/seen.json")" ]; then
    echo "SEEN same"
  else
    echo "SEEN add $(jq -r --slurpfile o "$cur" '. - $o[0] | join(", ")' "$T/new/seen.json" | tr -d '\r')"
    : > "$T/new/seen.json.changed"
  fi
}

# 변경될 설치본을 백업하고 실제로 쓴다.
do_apply() {
  local in=$1 m fn line idx path root clone
  # 쓰기 직전 재확인(스테이징에 시간이 걸리는 사이 창이 열렸을 수 있다).
  if herdr_running; then
    echo "herdr 창이 떠 있어 중단합니다($H). 아무것도 쓰지 않았습니다."
    echo "창을 닫고 다시 실행하세요(터미널은 herdr-core 가 유지합니다)."
    exit 5
  fi
  mkdir -p "$H" "$H/mods" || die "herdr 홈을 만들 수 없음"

  # 백업: 바뀔 mod 폴더·설정 파일
  while IFS= read -r m; do
    [ -n "$m" ] || continue
    [ -d "$H/mods/$m" ] || continue
    backup_dir_init; mkdir -p "$BK/mods"; cp -R "$H/mods/$m" "$BK/mods/" || die "백업 실패: $m"
  done < "$T/replace.list"
  while IFS=$'\t' read -r m idx path; do
    [ -n "$m" ] || continue
    [ -d "$H/mods/$m" ] || continue
    backup_dir_init; mkdir -p "$BK/mods"; cp -R "$H/mods/$m" "$BK/mods/" || die "백업 실패: $m"
  done < "$T/go.list"
  for fn in keys.json settings.json shared.json seen.json; do
    [ -f "$T/new/$fn.changed" ] && [ -f "$H/$fn" ] || continue
    backup_dir_init; cp -p "$H/$fn" "$BK/" || die "백업 실패: $fn"
  done
  while IFS= read -r fn; do
    [ -n "$fn" ] || continue
    [ -f "$H/$fn" ] || continue
    backup_dir_init; mkdir -p "$BK/layouts"; cp -p "$H/$fn" "$BK/layouts/" || die "백업 실패: $fn"
  done < "$T/new/layouts.list"
  if [ -f "$SRC_LIST" ] && [ -f "$T/sources.changed" ]; then
    backup_dir_init; cp -p "$SRC_LIST" "$BK/herdr-sources.json" || die "백업 실패: $SRC_LIST"
  fi

  # seen.json
  if [ -f "$T/new/seen.json.changed" ]; then
    cp "$T/new/seen.json" "$H/seen.json" || die "seen.json 쓰기 실패"
    echo "WROTE seen.json"
  fi

  # mod 폴더 교체
  while IFS= read -r m; do
    [ -n "$m" ] || continue
    okmod_sh "$m" || die "mod 이름 오류: $m"
    local g
    # 앱이 만든 파일은 새 폴더에도 남긴다.
    if [ -d "$H/mods/$m" ]; then
      (cd "$H/mods/$m" && find . -type f \( -name gpui-kit.d.ts -o -name herdr.d.ts -o -name jsconfig.json \)) | while IFS= read -r g; do
        g=${g#./}
        if [ ! -e "$T/stage/$m/$g" ]; then
          mkdir -p "$(dirname "$T/stage/$m/$g")" && cp -p "$H/mods/$m/$g" "$T/stage/$m/$g"
        fi
      done
    fi
    rm -rf "$H/mods/.herdr-sync-new"
    cp -R "$T/stage/$m" "$H/mods/.herdr-sync-new" || die "복사 실패: $m"
    rm -rf "$H/mods/$m"
    mv "$H/mods/.herdr-sync-new" "$H/mods/$m" || die "교체 실패: $m"
    echo "WROTE mod $m"
  done < "$T/replace.list"

  # go-helper mod
  while IFS=$'\t' read -r m idx path; do
    [ -n "$m" ] || continue
    if ! command -v go >/dev/null 2>&1; then
      echo "MOD skipped $m Go 없음: $m 건너뜀"
      continue
    fi
    root=${path%/mods/$m}
    if [ "$root" = "$path" ]; then
      echo "MOD skipped $m 경로 형식이 <루트>/mods/$m 이 아님: $path"; PARTIAL=1; continue
    fi
    clone=$T/clone/$idx
    # 폴더를 비우고 설치기를 돌려 수렴시킨다. 사용자 설정이 든 mod.json 만 남겨 설치기가 보존하게 한다(전체는 위에서 백업).
    if [ -d "$H/mods/$m" ]; then
      rm -f "$T/keep-mod.json"
      [ -f "$H/mods/$m/mod.json" ] && cp -p "$H/mods/$m/mod.json" "$T/keep-mod.json"
      rm -rf "$H/mods/$m"
      if [ -f "$T/keep-mod.json" ]; then mkdir -p "$H/mods/$m" && cp -p "$T/keep-mod.json" "$H/mods/$m/mod.json"; fi
    fi
    if (cd "$clone/$root" && HERDR_APP_HOME="$H" go -C helper run ./install --update) </dev/null; then
      echo "WROTE mod $m (go-helper)"
      if [ -s "$T/pp/$m.patch" ]; then
        if gapply "$H/mods/$m" "$T/pp/$m.patch"; then echo "WROTE patch $m"; else echo "MOD patch-failed $m 설치 후 패치 실패"; PARTIAL=1; fi
      fi
    else
      echo "MOD install-failed $m"; PARTIAL=1
    fi
  done < "$T/go.list"

  # 설정 파일
  for fn in keys.json settings.json shared.json; do
    if [ -f "$T/new/$fn.changed" ]; then
      cp "$T/new/$fn" "$H/$fn" || die "$fn 쓰기 실패"
      echo "WROTE $fn"
    fi
  done
  while IFS= read -r fn; do
    [ -n "$fn" ] || continue
    mkdir -p "$H/layouts"
    cp "$T/new/layout-${fn#layouts/}" "$H/$fn" || die "$fn 쓰기 실패"
    echo "WROTE $fn"
  done < "$T/new/layouts.list"

  # mod 검사
  if command -v herdr-app >/dev/null 2>&1; then
    while IFS= read -r m; do
      [ -n "$m" ] || continue
      if HERDR_APP_HOME="$H" herdr-app check "$H/mods/$m" >"$T/check.out" 2>&1; then
        echo "CHECK ok $m"
      else
        echo "CHECK fail $m"; sed 's/^/  /' "$T/check.out"; PARTIAL=1
      fi
    done < "$T/replace.list"
  else
    echo "CHECK skipped herdr-app 명령이 없어 mod 검사를 생략"
  fi

  # 출처 목록 기록
  mkdir -p "$(dirname "$SRC_LIST")" || die "출처 목록 디렉터리를 만들 수 없음"
  if [ ! -f "$T/sources.changed" ]; then
    echo "SOURCES same"
  else
    cp "$T/sources.new" "$SRC_LIST" || die "출처 목록 쓰기 실패: $SRC_LIST"
    echo "WROTE sources $SRC_LIST"
  fi
  return 0
}

apply_plugins() { # <doc> <os> <do_apply>
  local in=$1 os=$2 doit=$3 np i plugin pos name market d found pf ver files f pc real rfiles ok
  mkdir -p "$T/pc"
  np=$(jq '(.pluginPatches // []) | length' "$in")
  i=0
  while [ "$i" -lt "$np" ]; do
    plugin=$(jq -r ".pluginPatches[$i].plugin" "$in" | tr -d '\r')
    pos=$(jq -r ".pluginPatches[$i].os" "$in" | tr -d '\r')
    pf=$T/pp/plugin-$i.patch
    i=$((i + 1))
    okchars_sh "$plugin" && okchars_sh "$pos" || die "pluginPatches 정보에 허용되지 않는 문자가 있음"
    files=""
    [ -s "$pf" ] && files=$(patch_files "$pf" | qlist)
    if [ "$pos" != "$os" ]; then echo "PLUGIN skipped $plugin - files=$files (os=$pos, 이 PC=$os)"; continue; fi
    name=${plugin%@*}; market=${plugin#*@}
    case "$(printf '%s' "$market" | tr 'A-Z' 'a-z' | sed 's/\.*$//')" in
      mccm) echo "PLUGIN skipped $plugin - files=$files (mccm marketplace 는 패치하지 않음)"; continue ;;
    esac
    found=0
    # 대소문자 무시·끝 점 무시 파일시스템에서 다른 디렉터리를 열지 않도록 이름이 바이트 정확히 일치할 때만 연다.
    local cache=$HOME/.claude/plugins/cache
    if ! ls -1 "$cache" 2>/dev/null | grep -Fxq -- "$market" || ! ls -1 "$cache/$market" 2>/dev/null | grep -Fxq -- "$name"; then
      echo "PLUGIN missing $plugin - files=$files 플러그인 미설치"
      continue
    fi
    for d in "$cache/$market/$name"/*/; do
      [ -d "$d" ] || continue
      found=1
      d=${d%/}; ver=$(basename "$d")
      if [ ! -s "$pf" ]; then echo "PLUGIN skipped $plugin $ver files= 패치가 비어 있음"; continue; fi
      # 판정은 diff 텍스트가 아니라 임시 사본에 실제로 적용한 결과로 한다.
      pc=$T/pc/$i-$ver
      rm -rf "$pc"; mkdir -p "$pc"
      cp -R "$d/." "$pc/" || die "plugin 사본 복사 실패: $plugin $ver"
      if gapply "$pc" "$pf" >/dev/null 2>&1; then
        if [ -n "$(tree_files "$pc" | LC_ALL=C sort | diff - <(tree_files "$d" | LC_ALL=C sort))" ]; then
          die "검증 실패: pluginPatches 의 패치가 파일을 만들거나 지우거나 이름을 바꿈($plugin $ver)"
        fi
        real=$(tree_diff "$pc" "$d")
        rfiles=$(printf '%s' "$real" | qlist)
        if [ "$doit" -eq 1 ]; then
          backup_dir_init
          while IFS= read -r f; do
            [ -n "$f" ] || continue
            { mkdir -p "$(dirname "$BK/plugins/$market/$name/$ver/$f")" && cp -p "$d/$f" "$BK/plugins/$market/$name/$ver/$f"; } || die "백업 실패: $plugin $f"
          done <<EOF
$real
EOF
          ok=1
          while IFS= read -r f; do
            [ -n "$f" ] || continue
            cp "$pc/$f" "$d/$f" || ok=0
          done <<EOF
$real
EOF
          if [ "$ok" -eq 1 ]; then echo "PLUGIN applied $plugin $ver files=$rfiles"; else echo "PLUGIN fail $plugin $ver files=$rfiles 적용 실패"; PARTIAL=1; fi
        else
          echo "PLUGIN apply $plugin $ver files=$rfiles"
        fi
      elif gapply "$d" -R --check "$pf" >/dev/null 2>&1; then
        echo "PLUGIN applied $plugin $ver files=$files (이미 적용)"
      else
        echo "PLUGIN mismatch $plugin $ver files=$files 맞지 않음(플러그인 버전 변경?)"
        PARTIAL=1
      fi
    done
    [ "$found" -eq 1 ] || echo "PLUGIN missing $plugin - files=$files 플러그인 미설치"
  done
  return 0
}

# ---------------------------------------------------------------- main

case "${1:-}" in
  pack) shift; cmd_pack "$@" ;;
  apply) shift; cmd_apply "$@" ;;
  -h | --help | help) usage; exit 0 ;;
  *) usage >&2; exit 2 ;;
esac
