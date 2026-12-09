#!/usr/bin/env bash
# herdr-cc-version.sh — SessionStart 훅. herdr 터미널 안에서 뜬 Claude Code 세션이면
# 실행 중인 Claude Code 버전을 ~/.local/state/herdr-cc-version/<터미널>.txt 에 적는다.
# herdr session-bar mod(로컬 패치)가 이 파일을 읽어 하단바에 버전 칩을 그린다.
#
# 버전은 설치본(`claude --version`)이 아니라 이 세션을 띄운 바이너리 기준이다 —
# 자동 업데이트 뒤에는 둘이 다를 수 있다. 아래 순서로 처음 얻은 값을 쓴다.
#   1. CLAUDE_CODE_EXECPATH 가 .../versions/<버전>(.exe) 꼴이면 그 <버전>.
#      셸에서 새로 띄운 세션의 훅 환경에는 이 변수가 없다(Linux 2.1.340 실측) —
#      Claude Code 가 툴 자식에게만 넣고 훅에는 넣지 않는다. 그래서 아래 대체가 있다.
#   2. /proc/$CLAUDE_PID/exe 링크 대상의 파일 이름(Linux·WSL). 1과 같은 바이너리 기준.
#   3. AI_AGENT 의 claude-code_<a>-<b>-<c>_… 앞부분(꼬리 `_agent`·`_harness` 는 상황마다 다름).
# 어느 것도 버전 꼴이 아니면 아무것도 하지 않는다.
# 어떤 경우에도 세션 시작을 막지 않도록 항상 0 으로 끝난다.

id=${HC_TERMINAL_ID:-}
[ -n "$id" ] && [ -n "${HOME:-}" ] || exit 0
# 터미널 id 는 파일 이름이 되므로 경로 문자를 막는다(session-bar 플러그인과 같은 규칙).
case "$id" in *[!A-Za-z0-9_.-]* | .* ) exit 0 ;; esac

# 경로에서 버전 꼴 파일 이름을 뽑는다. 아니면 빈 문자열 — 그래야 다음 대체로 넘어간다
# (예: 지워진 바이너리의 /proc 링크는 `2.1.334 (deleted)` 로 끝나 여기서 걸러진다).
ver_of_path() {
  local v=${1##*/}
  v=${v##*\\}
  v=${v%.exe}
  case "$v" in *[!0-9A-Za-z.+-]*) return 0 ;; esac
  case "$v" in [0-9]*.[0-9]*.[0-9]*) printf '%s' "$v" ;; esac
}

v=$(ver_of_path "${CLAUDE_CODE_EXECPATH:-}")

if [ -z "$v" ]; then
  pid=${CLAUDE_PID:-}
  case "$pid" in '' | *[!0-9]*) ;; *) v=$(ver_of_path "$(readlink "/proc/$pid/exe" 2>/dev/null)") ;; esac
fi

if [ -z "$v" ]; then
  a=${AI_AGENT:-}
  case "$a" in
    claude-code_[0-9]*-[0-9]*-[0-9]*)
      a=${a#claude-code_}
      a=${a%%_*}
      case "$a" in *[!0-9-]* | *-*-*-*) ;; [0-9]*-[0-9]*-[0-9]*) v=$(printf '%s' "$a" | tr - .) ;; esac
      ;;
  esac
fi

case "$v" in
  [0-9]*.[0-9]*.[0-9]*) ;;
  *) exit 0 ;;
esac
case "$v" in *[!0-9A-Za-z.+-]*) exit 0 ;; esac

dir="$HOME/.local/state/herdr-cc-version"
mkdir -p "$dir" 2>/dev/null || exit 0
tmp="$dir/.$id.$$"
printf '%s\n' "$v" > "$tmp" 2>/dev/null && mv -f "$tmp" "$dir/$id.txt" 2>/dev/null
rm -f "$tmp" 2>/dev/null
exit 0
