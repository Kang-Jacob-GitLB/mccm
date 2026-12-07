#!/usr/bin/env python3
"""script.json 의 나레이션 줄을 로컬 모델로 합성(Chatterbox / Qwen3-TTS·VoxCPM2 음성 복제)하고 Whisper 로 글자 정렬·받아쓰기 검증을 한다. narrate.py(ElevenLabs)의 로컬 대체.

두 단계를 서로 다른 가상환경에서 돌린다(import 는 서브커맨드·엔진 안에서 지연한다).
  <엔진 python> tts/narrate_local.py synth script.json [--only n03,n07] [--force]   # chatterbox: cb venv, qwen-clone·vox-clone: mlx-audio venv
  <mlx-whisper python> tts/narrate_local.py align script.json [--only n03,n07]

script.json 최상위 local_tts (없으면 기본 음성)
  {"engine": "chatterbox", "ref": "/abs/ref.wav", "exaggeration": 0.5, "cfg_weight": 0.5, "seed": 0}
  {"engine": "qwen-clone", "model": "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16", "ref": "voice/ref.wav", "ref_text_file": "voice/ref.txt", "seed": 0}
  {"engine": "vox-clone", "model": "mlx-community/VoxCPM2-bf16", "ref": "voice/ref.wav", "ref_text_file": "voice/ref.txt", "inference_timesteps": 20, "cfg_value": 2.0, "seed": 0}
  ref·ref_text_file 이 상대 경로면 script.json 폴더 기준. ref_text 로 대사를 직접 줄 수도 있다.
  seed 가 있으면 줄마다 torch.manual_seed(seed)(chatterbox) / mx.random.seed(seed)(qwen-clone·vox-clone) 후 생성한다.
tempo: 줄 tempo → 최상위 tempo → 1.2. 1.0 이 아니면 ffmpeg atempo 후 mp3 192k.
local_tts.post_af (모든 엔진 공통, 선택): ffmpeg -af 체인 문자열. mp3 만들 때 atempo 앞에 붙는다("<post_af>,atempo=…").
  raw sig 에는 넣지 않는다. synth 는 매번 raw→mp3 를 다시 만들므로 post_af 만 바꿔도 재합성 없이 mp3 에 반영되고, align 이 report 에 post_af 를 기록한다.
  align 은 mp3 기준이라 길이·타이밍을 바꾸지 않는 필터만 쓴다(atempo 외 길이 변경 필터 금지).

출력(작업 폴더 = script.json 폴더): audio/vo/<id>.mp3, <id>.align.json, report.json
  _raw/<sig>.wav  합성 원본. sig = sha1([id, tts, ref, seed, exaggeration, cfg_weight])[:16]
  (qwen-clone 은 [id, tts, engine, model, ref, ref_text, seed], vox-clone 은 [id, tts, engine, model, ref, ref_text, seed, inference_timesteps, cfg_value]. chatterbox sig 는 엔진 도입 전과 같다). 같은 sig 가 있으면 다시 합성하지 않고 tempo 만 다시 적용한다(--force 면 다시 합성).
  align: 최종 mp3 에 Whisper 를 돌려 단어 시각을 tts 글자에 대응시킨다. ''.join(characters) == tts 가 항상 성립한다.
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_TEMPO = 1.2
QWEN_MODEL = "mlx-community/Qwen3-TTS-12Hz-1.7B-Base-bf16"
VOX_MODEL = "mlx-community/VoxCPM2-bf16"
ENGINES = ("chatterbox", "qwen-clone", "vox-clone")
WHISPER_REPO = "mlx-community/whisper-large-v3-turbo"
CHAR_RE = re.compile(r"[0-9A-Za-z가-힣]")
SEC_PER_CHAR = (0.05, 0.4)   # 글자당 길이가 이 범위를 벗어나면 합성 실패로 본다
RETRIES = 2

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def norm(s):
    return "".join(CHAR_RE.findall(s.lower()))


def tempo_of(value):
    try:
        t = DEFAULT_TEMPO if value is None else float(value)
    except (TypeError, ValueError):
        sys.exit(f"✗ tempo {value!r} 는 숫자여야 한다")
    if not 0.5 <= t <= 2.0:
        sys.exit(f"✗ tempo {t:g} 는 0.5~2.0 사이여야 한다(ffmpeg atempo 범위)")
    return t


def duration(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return float(r.stdout.strip() or 0)


def to_mp3(src, dst, tempo, post_af=None):
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src)]
    chain = [post_af] if post_af else []
    if abs(tempo - 1.0) >= 1e-9:
        chain.append(f"atempo={tempo:.4f}")
    if chain:
        cmd += ["-af", ",".join(chain)]
    cmd += ["-c:a", "libmp3lame", "-b:a", "192k", str(dst)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        sys.exit(f"✗ ffmpeg 실패({src}): {r.stderr[-300:]}")


def load(a):
    sp = Path(a.script).resolve()
    cfg = json.loads(sp.read_text(encoding="utf-8"))
    lines = cfg["lines"]
    ids = [l["id"] for l in lines]
    if len(ids) != len(set(ids)):
        sys.exit("✗ 줄 id 가 중복됐다")
    for l in lines:
        if not (l.get("tts") or l.get("text", "")).strip():
            sys.exit(f"✗ {l['id']}: 텍스트가 비어 있다")
        tempo_of(l.get("tempo", cfg.get("tempo")))
    out = sp.parent / "audio" / "vo"
    out.mkdir(parents=True, exist_ok=True)
    only = set(a.only.split(",")) if a.only else None
    if only and only - set(ids):
        sys.exit(f"✗ --only 에 없는 id: {', '.join(sorted(only - set(ids)))}")
    return sp, cfg, [l for l in lines if only is None or l["id"] in only], out


def abspath(sp, p):
    return p if not p or os.path.isabs(p) else str((sp.parent / p).resolve())


def post_af_of(cfg):
    pa = (cfg.get("local_tts") or {}).get("post_af")
    return pa.strip() if isinstance(pa, str) and pa.strip() else None


def qwen_cfg(lt, sp, default_model=QWEN_MODEL):
    """qwen-clone·vox-clone 공통 설정 → (model, ref 절대경로, ref_text). ref_text 는 직접 값이 우선, 없으면 ref_text_file."""
    ref = abspath(sp, lt.get("ref"))
    if not ref:
        sys.exit("✗ local_tts.ref 가 필요하다(qwen-clone)")
    rt = lt.get("ref_text")
    if rt is None and lt.get("ref_text_file"):
        f = Path(abspath(sp, lt["ref_text_file"]))
        if not f.exists():
            sys.exit(f"✗ ref_text_file 없음: {f}")
        rt = f.read_text(encoding="utf-8")
    if not (rt or "").strip():
        sys.exit("✗ local_tts.ref_text 또는 ref_text_file 이 필요하다(qwen-clone)")
    return lt.get("model", default_model), ref, rt.strip()


def vox_cfg(lt, sp):
    """vox-clone 설정 → (model, ref, ref_text, inference_timesteps, cfg_value)."""
    model, ref, rt = qwen_cfg(lt, sp, VOX_MODEL)
    return model, ref, rt, lt.get("inference_timesteps", 20), lt.get("cfg_value", 2.0)


def params(cfg, l, sp):
    lt = cfg.get("local_tts") or {}
    engine = lt.get("engine", "chatterbox")
    if engine not in ENGINES:
        sys.exit(f"✗ local_tts.engine {engine!r} 는 {' / '.join(ENGINES)} 중 하나여야 한다")
    ref = abspath(sp, lt.get("ref"))
    say = (l.get("tts") or l["text"]).strip()
    seed, exa, cfgw = lt.get("seed"), lt.get("exaggeration", 0.5), lt.get("cfg_weight", 0.5)
    if engine == "qwen-clone":
        model, ref, rt = qwen_cfg(lt, sp)
        key = [l["id"], say, engine, model, ref, rt, seed]
    elif engine == "vox-clone":
        model, ref, rt, steps, cfgv = vox_cfg(lt, sp)[:5]
        key = [l["id"], say, engine, model, ref, rt, seed, steps, cfgv]
    else:
        key = [l["id"], say, ref, seed, exa, cfgw]
    sig = hashlib.sha1(json.dumps(key, ensure_ascii=False).encode()).hexdigest()[:16]
    return say, ref, seed, exa, cfgw, sig, tempo_of(l.get("tempo", cfg.get("tempo")))


class Chatterbox:
    def __init__(self, ref, exa, cfgw):
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
        import torch
        import torchaudio
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        self.torch, self.torchaudio, self.ref, self.exa, self.cfgw = torch, torchaudio, ref, exa, cfgw
        dev = "mps" if torch.backends.mps.is_available() else "cpu"
        self.model = ChatterboxMultilingualTTS.from_pretrained(device=dev)

    def generate(self, say, sd, dst):
        """say 를 합성해 dst(wav)에 쓰고 길이(초)를 돌려준다."""
        if sd is not None:
            self.torch.manual_seed(sd)
        wav = self.model.generate(say, language_id="ko", audio_prompt_path=self.ref, exaggeration=self.exa, cfg_weight=self.cfgw)
        self.torchaudio.save(str(dst), wav.cpu(), self.model.sr)
        return wav.shape[-1] / self.model.sr


class QwenClone:
    def __init__(self, model, ref, ref_text, work):
        import mlx.core as mx
        from mlx_audio.tts.generate import generate_audio
        from mlx_audio.tts.utils import load_model
        self.mx, self.gen, self.ref, self.ref_text, self.work = mx, generate_audio, ref, ref_text, work
        self.model = load_model(model)

    def generate(self, say, sd, dst):
        if sd is not None:
            self.mx.random.seed(sd)   # mlx-audio 의 토큰 샘플링이 mx.random.categorical 을 쓴다
        self.work.mkdir(parents=True, exist_ok=True)
        stem = "qwen_tmp"
        for f in self.work.glob(f"{stem}*"):
            f.unlink()
        self.gen(model=self.model, text=say, ref_audio=self.ref, ref_text=self.ref_text, lang_code="Korean",
                 file_prefix=str(self.work / stem), audio_format="wav", join_audio=True, verbose=False)
        got = sorted(self.work.glob(f"{stem}*.wav"))
        if not got:
            sys.exit(f"✗ Qwen3-TTS 출력 파일이 없다: {say}")
        shutil.move(str(got[0]), str(dst))
        for f in self.work.glob(f"{stem}*"):
            f.unlink()
        return duration(dst)


class VoxClone:
    SR = 48000

    def __init__(self, model, ref, ref_text, steps, cfgv):
        import mlx.core as mx
        import numpy as np
        import soundfile as sf
        from mlx_audio.tts.utils import load
        self.mx, self.np, self.sf = mx, np, sf
        self.ref, self.ref_text, self.steps, self.cfgv = ref, ref_text, steps, cfgv
        self.model = load(model)

    def generate(self, say, sd, dst):
        if sd is not None:
            self.mx.random.seed(sd)
        parts = [self.np.array(r.audio) for r in self.model.generate(
            text=say, ref_audio=self.ref, prompt_audio=self.ref, prompt_text=self.ref_text,
            inference_timesteps=self.steps, cfg_value=self.cfgv)]
        if not parts:
            sys.exit(f"✗ VoxCPM2 출력이 없다: {say}")
        audio = self.np.concatenate(parts)
        hot = float(self.np.mean(self.np.abs(audio) > 0.95))
        if hot > 1e-3:   # 디코더 tanh 상한에 붙었다 = 참조 음성이 너무 크다(-10dB 사본을 쓰는지 확인)
            print(f"⚠ 출력 포화: |x|>0.95 샘플 {hot * 1e6:.0f}ppm — 소리가 깨진다. LOCAL_TTS ref 가 -m10 사본인지 확인")
        self.sf.write(str(dst), audio, self.SR)
        return len(audio) / self.SR


# ───────── synth ─────────
def cmd_synth(a):
    sp, cfg, lines, out = load(a)
    model = None
    paf = post_af_of(cfg)
    for l in lines:
        say, ref, seed, exa, cfgw, sig, tempo = params(cfg, l, sp)
        raw = out / "_raw" / f"{sig}.wav"
        state = "캐시"
        if a.force or not raw.exists():
            if model is None:
                lt = cfg.get("local_tts") or {}
                eng = lt.get("engine", "chatterbox")
                if eng == "qwen-clone":
                    model = QwenClone(*qwen_cfg(lt, sp), out / "_raw" / "_qwen")
                elif eng == "vox-clone":
                    model = VoxClone(*vox_cfg(lt, sp))
                else:
                    model = Chatterbox(ref, exa, cfgw)
            raw.parent.mkdir(parents=True, exist_ok=True)
            n = max(1, len(CHAR_RE.findall(say)))
            tmp = raw.with_suffix(".tmp.wav")
            for k in range(RETRIES + 1):
                sd = seed if k == 0 else (seed or 0) + 1000 * k   # 재시도는 다른 시드
                d = model.generate(say, sd, tmp)
                if SEC_PER_CHAR[0] <= d / n <= SEC_PER_CHAR[1]:
                    break
                print(f"⚠ {l['id']}: 길이 {d:.2f}s / {n}자 = {d / n:.3f}s/자 비정상" + (f" → 시드 {(seed or 0) + 1000 * (k + 1)} 로 재시도" if k < RETRIES else " → 재시도 소진, 그대로 쓴다"))
            tmp.replace(raw)
            state = "합성"
        mp3 = out / f"{l['id']}.mp3"
        to_mp3(raw, mp3, tempo, paf)
        print(f"{l['id']:6s} {state} tempo={tempo:g} raw={duration(raw):6.2f}s mp3={duration(mp3):6.2f}s  {say}")
    print(f"→ 다음: <whisper python> {Path(__file__).as_posix()} align {a.script}")


# ───────── Whisper 단어 한글 정규화 ─────────
# Whisper 는 「OTA」「4채널」처럼 영문·숫자로 적는데 tts(say)는 한글 발음이다. 글자 매칭이 안 되면 그 글자는 보간으로 밀려 큐 시각이 틀어진다.
# 그래서 Whisper 단어에만 한글 발음을 대입해 정렬·유사도에 쓴다. say·characters 는 건드리지 않는다.
# 기본 사전은 일반 낱말만. 덱 고유 이름·화면 문구는 script.json 최상위 "stt_lexicon" 으로 넣는다(stt_lexicon() 이 병합).
STT_LEXICON = {
    "2x2": "투바이투", "4x2": "포바이투", "lan": "랜", "wifi": "와이파이", "air": "에어",
    "server": "서버", "download": "다운로드", "upload": "업로드", "google": "구글", "chrome": "크롬", "demo": "데모",
}
LETTER_NAMES = dict(zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "에이 비 씨 디 이 에프 지 에이치 아이 제이 케이 엘 엠 엔 오 피 큐 알 에스 티 유 브이 더블유 엑스 와이 제트".split()))
EN_DIGITS = "영 원 투 쓰리 포 파이브 식스 세븐 에이트 나인".split()
SINO_DIGITS = "영일이삼사오육칠팔구"
NATIVE_TENS = ["", "열", "스물", "서른", "마흔", "쉰", "예순", "일흔", "여든", "아흔"]
NATIVE_ATTR = ["", "한", "두", "세", "네", "다섯", "여섯", "일곱", "여덟", "아홉"]   # 뒤에 단위가 붙는 꼴
NATIVE_ALONE = ["", "하나", "둘", "셋", "넷", "다섯", "여섯", "일곱", "여덟", "아홉"]
TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9.\-×]*")


def lex_key(t):
    return t.lower().replace("-", "").replace("×", "x")


def sino(n):
    """0 이상 정수 → 한자어 수(99999까지). 그 위는 자리별로 읽는다."""
    if n == 0:
        return "영"
    if n >= 100000:
        return "".join(SINO_DIGITS[int(d)] for d in str(n))
    out = ""
    for unit, name in ((10000, "만"), (1000, "천"), (100, "백"), (10, "십")):
        q, n = divmod(n, unit)
        if q:
            out += (sino(q) if q > 1 or unit == 10000 else "") + name
    return out + (SINO_DIGITS[n] if n else "")


def native_forms(n):
    """1~99 고유어 수 후보(관형형·단독형). 20 은 스무/스물."""
    if not 1 <= n <= 99:
        return []
    t, u = divmod(n, 10)
    if u == 0:
        return [NATIVE_TENS[t]] + (["스무"] if t == 2 else [])
    return list(dict.fromkeys([NATIVE_TENS[t] + NATIVE_ATTR[u], NATIVE_TENS[t] + NATIVE_ALONE[u]]))


def read_number(digits, say_n, suffix):
    """숫자 문자열 → 한글. 고유어 후보 중 「후보+뒤따르는 글자」가 say 에 있는 것, 없으면 한자어."""
    n = int(digits)
    if len(digits) > 1 and digits[0] == "0":
        return "".join(SINO_DIGITS[int(d)] for d in digits)
    for c in native_forms(n):
        if norm(c + suffix) in say_n:
            return c
    return sino(n)


def conv_token(tok, say_n, suffix, lex):
    """영문·숫자 덩어리 하나 → 한글. 못 바꾸면 None."""
    t = tok.rstrip(".-")
    if lex_key(t) in lex:
        return lex[lex_key(t)]
    m = re.fullmatch(r"(\d)[x×](\d)", t, re.I)
    if m:
        return EN_DIGITS[int(m[1])] + "바이" + EN_DIGITS[int(m[2])]
    if re.fullmatch(r"\d+", t):
        return read_number(t, say_n, suffix)
    m = re.fullmatch(r"(\d+)\.(\d+)", t)
    if m:
        return sino(int(m[1])) + "점" + "".join(SINO_DIGITS[int(d)] for d in m[2])
    if re.fullmatch(r"[A-Z]{1,5}", t):
        return "".join(LETTER_NAMES[c] for c in t)
    return None


def to_hangul(word, say_n, lex=None, after="", unreg=None):
    """Whisper 단어 하나의 영문·숫자 덩어리를 한글 발음으로 바꾼다. say_n = norm(say).
    after = 다음 단어의 앞부분(이 단어에 뒤따르는 한글이 없을 때 숫자의 고유어/한자어를 가르는 단서). 바꾸지 못한 덩어리는 그대로 두고 unreg 에 모은다."""
    lex = STT_LEXICON if lex is None else lex

    def sub(m):
        tok = m.group(0)
        rest = word[m.end():]
        hang = re.match(r"[가-힣]*", rest).group(0) or "".join(CHAR_RE.findall(after))[:3]
        r = conv_token(tok, say_n, hang, lex)
        if r is None:
            if unreg is not None:
                unreg.append(tok.rstrip(".-"))
            return tok
        return r + tok[len(tok.rstrip(".-")):]
    return TOKEN_RE.sub(sub, word)


def normalize_words(words, say_n, lex=None, unreg=None):
    """[(text, start, end)] 의 text 만 한글로 바꾼다. 시각은 그대로."""
    out = []
    for i, (t, s, e) in enumerate(words):
        after = words[i + 1][0] if i + 1 < len(words) else ""
        out.append((to_hangul(t, say_n, lex, after, unreg), s, e))
    return out


def stt_lexicon(cfg):
    """기본 사전 + script.json 최상위 stt_lexicon(키는 대소문자·하이픈 무시)."""
    lex = dict(STT_LEXICON)
    for k, v in (cfg.get("stt_lexicon") or {}).items():
        lex[lex_key(k)] = v
    return lex


# ───────── align ─────────
def build_align(say, words, dur):
    """say 의 모든 글자에 시각을 채운다. words = [(text, start, end)] (Whisper 단어).
    정규화 글자열끼리 SequenceMatcher 로 정렬 → 대응 글자는 단어 안 글자 수로 균등 분배한 시각, 나머지는 앞뒤 대응 글자 사이 선형 보간."""
    wch = []   # Whisper 글자 (글자, 시작, 끝)
    for t, s, e in words:
        cs = CHAR_RE.findall(t.lower())
        for i, c in enumerate(cs):
            wch.append((c, s + (e - s) * i / len(cs), s + (e - s) * (i + 1) / len(cs)))
    sidx = [i for i, c in enumerate(say) if CHAR_RE.match(c)]
    sn = "".join(say[i].lower() for i in sidx)
    wn = "".join(c for c, _, _ in wch)
    tm = [None] * len(sn)   # (start, end) 또는 None
    for blk in difflib.SequenceMatcher(None, sn, wn, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            tm[blk.a + k] = (wch[blk.b + k][1], wch[blk.b + k][2])
    if not any(tm):
        for k in range(len(tm)):
            tm[k] = (dur * k / len(tm), dur * (k + 1) / len(tm))
    k = 0
    while k < len(tm):
        if tm[k] is not None:
            k += 1
            continue
        j = k
        while j < len(tm) and tm[j] is None:
            j += 1
        n = j - k
        lo = tm[k - 1][1] if k > 0 else 0.0
        hi = tm[j][0] if j < len(tm) else dur
        if k == 0:
            lo = max(lo, hi - n * 0.15)
        if j == len(tm):
            hi = min(hi, lo + n * 0.15)
        hi = max(hi, lo)
        for m in range(n):
            tm[k + m] = (lo + (hi - lo) * m / n, lo + (hi - lo) * (m + 1) / n)
        k = j
    st, en, pos, last_s, last_e = [], [], {i: t for i, t in zip(sidx, tm)}, 0.0, 0.0
    for i in range(len(say)):
        if i in pos:
            s, e = pos[i]
            s = min(max(s, last_s, 0.0), dur)
            e = min(max(e, s), dur)
        else:   # 공백·문장부호: 앞 글자 끝 시각
            s = e = last_e
        st.append(round(s, 3))
        en.append(round(e, 3))
        last_s, last_e = s, e
    return {"characters": list(say), "character_start_times_seconds": st, "character_end_times_seconds": en}


def transcribe(mlx_whisper, path, prompt):
    return mlx_whisper.transcribe(str(path), path_or_hf_repo=WHISPER_REPO, language="ko", word_timestamps=True,
                                  initial_prompt=prompt, condition_on_previous_text=False)


def cmd_align(a):
    import mlx_whisper
    sp, cfg, lines, out = load(a)
    rep_path = out / "report.json"
    report = json.loads(rep_path.read_text(encoding="utf-8")) if rep_path.exists() else {}
    bad, unreg_all, lex = [], {}, stt_lexicon(cfg)
    print(f"{'id':6s} {'길이':>6s} {'발화':>6s} {'자/초':>5s} {'유사':>5s}  텍스트")
    for l in lines:
        say, ref, seed, exa, cfgw, sig, tempo = params(cfg, l, sp)
        mp3 = out / f"{l['id']}.mp3"
        if not mp3.exists():
            sys.exit(f"✗ {mp3} 없음 — 먼저 synth 를 돌린다")
        dur = duration(mp3)
        res = transcribe(mlx_whisper, mp3, say)
        words = [(w["word"], float(w["start"]), float(w["end"])) for seg in res.get("segments", []) for w in seg.get("words", [])]
        unreg = []
        nwords = normalize_words(words, norm(say), lex, unreg)   # 정렬·유사도에만 한글 발음을 쓴다. say 는 그대로
        if unreg:
            unreg_all[l["id"]] = sorted(set(unreg))
        al = build_align(say, nwords, dur)
        mp3.with_suffix(".align.json").write_text(json.dumps(al, ensure_ascii=False), encoding="utf-8")
        idx = [i for i, c in enumerate(say) if c.isalnum()]
        s0 = al["character_start_times_seconds"][idx[0]] if idx else 0.0
        s1 = al["character_end_times_seconds"][idx[-1]] if idx else dur
        if s1 <= s0:
            s1 = min(s0 + 0.01, dur + 0.05)
        stt = (res.get("text") or "").strip()
        stt_norm = " ".join(t.strip() for t, _, _ in nwords) if words else stt
        ratio = lambda x, y: difflib.SequenceMatcher(None, norm(x), norm(y)).ratio()
        sim_raw = ratio(stt, say)
        sim = max(sim_raw, ratio(stt_norm, say), ratio(stt, l.get("text", say)))
        chars = len(CHAR_RE.findall(say))
        r = {"file": mp3.name, "raw": f"{sig}.wav", "sig": sig, "text": l.get("text", say), "tts": say, "tempo": tempo, "post_af": post_af_of(cfg),
             "dur": round(dur, 3), "speech_start": round(s0, 3), "speech_end": round(s1, 3), "chars": chars,
             "rate": round(chars / max(0.1, s1 - s0), 2), "takes": None, "stt": stt, "stt_norm": stt_norm, "sim": round(sim, 3), "sim_raw": round(sim_raw, 3), "ok": sim >= 0.85}
        report[l["id"]] = r
        if not r["ok"]:
            bad.append(l["id"])
        print(f"{l['id']:6s} {dur:6.2f} {s1 - s0:6.2f} {r['rate']:5.1f} {sim:5.2f}{'✓' if r['ok'] else '✗'} {say}")
        if not r["ok"]:
            print(f"       STT: {stt}\n       정규화: {stt_norm}")
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    if bad:
        print(f"✗ 발음 확인 필요(sim<0.85): {', '.join(bad)}")
    if unreg_all:
        print("미등록 영문(stt_lexicon 에 추가하거나 대본을 고친다): " + "; ".join(f"{k}: {', '.join(v)}" for k, v in unreg_all.items()))
    else:
        print("미등록 영문: 없음")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("synth", cmd_synth), ("align", cmd_align)):
        p = sub.add_parser(name)
        p.add_argument("script")
        p.add_argument("--only")
        if name == "synth":
            p.add_argument("--force", action="store_true")
        p.set_defaults(fn=fn)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
