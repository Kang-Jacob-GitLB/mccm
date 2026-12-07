#!/usr/bin/env python3
"""narrate_local 의 Whisper 단어 한글 정규화 테스트. mlx 없이 import 만으로 돈다.
  <score python> tts/test_norm.py"""
import difflib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import narrate_local as nl

fails = []


def check(name, ok, info=""):
    print(("✓ " if ok else "✗ ") + name + (f"  {info}" if info and not ok else ""))
    if not ok:
        fails.append(name)


def conv(word, say, after=""):
    return nl.to_hangul(word, nl.norm(say), after=after)


def sim(stt, say):
    return difflib.SequenceMatcher(None, nl.norm(stt), nl.norm(say)).ratio()


def stt_norm_sim(stt, say):
    words = [(w, 0.0, 0.0) for w in stt.split()]
    n = " ".join(w for w, _, _ in nl.normalize_words(words, nl.norm(say)))
    return sim(n, say)


# 큐 단어·사전·글자 이름
say = "첫 번째, 오티에이 업데이트입니다."
s = stt_norm_sim("첫 번째, OTA 업데이트입니다.", say)
check("OTA 문장 sim>=0.95", s >= 0.95, s)
check("OTA 원문 sim 은 낮다(정규화 효과)", sim("첫 번째, OTA 업데이트입니다.", say) < 0.95)
lexp = nl.stt_lexicon({"stt_lexicon": {"ABC1000X": "에이비씨천엑스", "AcmeView": "애크미뷰"}})
check("제품명은 stt_lexicon 으로", nl.to_hangul("ABC1000X", "", lexp) == "에이비씨천엑스")
check("제품명 소문자·마침표", nl.to_hangul("abc1000x.", "", lexp) == "에이비씨천엑스.")
check("Wi-Fi", conv("Wi-Fi", "와이파이") == "와이파이")
check("AcmeView Air", nl.to_hangul("AcmeView", "", lexp) + conv("Air", "") == "애크미뷰에어")
check("2x2·2×2", conv("2x2", "투바이투") == "투바이투" and conv("2×2", "투바이투") == "투바이투")
check("4x2", conv("4x2", "포바이투") == "포바이투")
check("G-sensor 는 stt_lexicon 으로", nl.to_hangul("G-sensor", "", nl.stt_lexicon({"stt_lexicon": {"G-Sensor": "지센서"}})) == "지센서")
check("대문자 글자 이름 ABR", conv("ABR", "") == "에이비알")
check("대문자 6자 이상은 미등록", conv("ABCDEF", "") == "ABCDEF")

# 숫자: 고유어/한자어
check("4채널 → 네 채널", conv("4채널", "네 채널을 봅니다") == "네채널", conv("4채널", "네 채널을 봅니다"))
check("4채널 say 에 사채널이면 한자어", conv("4채널", "사 채널") == "사채널")
check("8배 → 여덟", conv("8배", "여덟 배로 봅니다") == "여덟배", conv("8배", "여덟 배로 봅니다"))
check("8배 say 가 팔이면 한자어", conv("8배", "팔 배") == "팔배")
check("4 + 다음 단어 채널", conv("4", "네 채널", after="채널") == "네")
check("16배 한자어", conv("16배", "십육 배") == "십육배", conv("16배", "십육 배"))
check("16배 고유어", conv("16배", "열여섯 배") == "열여섯배")
check("3개 → 세", conv("3개", "세 개") == "세개")
check("20개 → 스무", conv("20개", "스무 개") == "스무개")
check("고유어 단독 둘", conv("2", "둘 중") == "둘", conv("2", "둘 중"))
check("없으면 한자어(5분)", conv("5분", "오 분") == "오분")
check("3000 → 삼천", conv("3000", "삼천") == "삼천")
check("0.2배 → 영점이배", conv("0.2배", "영점이 배") == "영점이배", conv("0.2배", "영점이 배"))
check("1.5배 → 일점오배", conv("1.5배", "일점오 배") == "일점오배")
check("문장 끝 마침표 보존", conv("OTA.", "오티에이") == "오티에이.")

# 미등록 목록
u = []
nl.to_hangul("Foobar", "", unreg=u)
check("미등록 수집", u == ["Foobar"], u)
check("사전에 있으면 미등록 아님", not (lambda l: (nl.to_hangul("Chrome", "", unreg=l), l)[1])([]))

# script.json stt_lexicon 병합
lex = nl.stt_lexicon({"stt_lexicon": {"Foo-Bar": "푸바"}})
check("stt_lexicon 병합(키 정규화)", nl.to_hangul("foobar", "", lex) == "푸바" and lex["wifi"] == "와이파이")

# build_align: 글자 보존 + 큐 단어가 보간이 아니라 실제 단어 시각
say = "첫 번째, 오티에이 업데이트입니다."
words = [(" 첫", 0.10, 0.30), (" 번째,", 0.30, 0.70), (" OTA", 1.00, 1.60), (" 업데이트입니다.", 1.70, 2.70)]
al = nl.build_align(say, nl.normalize_words(words, nl.norm(say)), 3.0)
check("''.join(characters)==say", "".join(al["characters"]) == say)
t0 = al["character_start_times_seconds"][say.index("오")]
check("오티에이 첫 글자 = OTA 단어 시작", abs(t0 - 1.00) < 0.05, t0)
al0 = nl.build_align(say, words, 3.0)
check("정규화 없으면 보간(대조)", abs(al0["character_start_times_seconds"][say.index("오")] - 1.00) > 0.05)

print("\n실패 %d" % len(fails) if fails else "\n전부 통과")
sys.exit(1 if fails else 0)
