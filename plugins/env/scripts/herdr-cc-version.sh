#!/usr/bin/env bash
# herdr-cc-version.sh — SessionStart 훅. herdr 터미널 안에서 뜬 Claude Code 세션이면
# 실행 중인 Claude Code 버전을 ~/.local/state/herdr-cc-version/<터미널>.txt 에 적는다.
# herdr session-bar mod(로컬 패치)가 이 파일을 읽어 하단바에 버전 칩을 그린다.
#
# 버전은 설치본(`claude --version`)이 아니라 이 세션을 띄운 바이너리 기준이다 —
# 자동 업데이트 뒤에는 둘이 다를 수 있다. CLAUDE_CODE_EXECPATH 가
# .../versions/<버전>(.exe) 꼴일 때만 쓰고, 아니면 아무것도 하지 않는다.
# 어떤 경우에도 세션 시작을 막지 않도록 항상 0 으로 끝난다.

id=${HC_TERMINAL_ID:-}
exe=${CLAUDE_CODE_EXECPATH:-}
[ -n "$id" ] && [ -n "$exe" ] && [ -n "${HOME:-}" ] || exit 0
# 터미널 id 는 파일 이름이 되므로 경로 문자를 막는다(session-bar 플러그인과 같은 규칙).
case "$id" in *[!A-Za-z0-9_.-]* | .* ) exit 0 ;; esac

v=${exe##*/}
v=${v##*\\}
v=${v%.exe}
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
