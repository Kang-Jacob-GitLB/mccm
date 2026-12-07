#!/usr/bin/env python3
"""narration-video 준비 (macOS Apple Silicon 전용 — 로컬 TTS 가 MLX 를 쓴다)

  python3 setup.py env                      # 처음 한 번: venv 2개·playwright-core 설치 + 준비물 점검
  python3 setup.py env --check              # 설치하지 않고 점검만
  python3 setup.py project <작업 폴더> [--force]   # <작업>/video 에 엔진·패치·로컬 TTS·변환 틀·고정 음성을 깐다

env
  venv-tts   mlx-audio 0.6.9 — VoxCPM2 합성 전용                                ← assets/pins/tts.txt
  venv-score mlx-whisper 0.4.3 + numpy + Pillow — 정렬·후처리·엔진 python(plan·assemble·qa·sheet) ← assets/pins/score.txt
    둘 다 고정 버전 + 해시 확인(--require-hashes)으로 ~/.cache/narration-video 에 만든다.
    임시 폴더(scratchpad·/tmp)에 만들지 않는다 — 재부팅에 지워진다. uv 가 있으면 uv, 없으면 python3.12 -m venv + pip.
  playwright-core (캡처) — ~/.cache/litbig-video/node_modules 에 고정 버전으로 npm 설치(브라우저는 받지 않고 설치된 Chrome 사용)
  점검: ffmpeg·ffprobe·node·npm·Chrome·Pretendard·litbig-video 1.1.0·고정 음성
  모델 가중치(mlx-community/VoxCPM2-bf16, whisper-large-v3-turbo)는 첫 합성 때 Hugging Face 캐시로 받는다.

project
  <작업> 은 ~/Downloads/decks/<이름> 이고, 아티팩트 슬라이드 덱을 내려받은 <작업>/src/project(deck.json·deck.css·slides/)·<작업>/src/blob 이 있어야 한다.
  litbig-video 엔진을 복사하고 patch_engine.py 로 수정분을 덧씌운다. 원본 합성기 가운데 shrink_pauses 만 복사한다.
  고정 음성 참조(t005)를 VOICE_DIR 에서 복사하고 SHA-256 을 확인한다. 없거나 다르면 멈춘다(다른 음성으로 대체하지 않는다).
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent
CACHE = Path.home() / ".cache" / "narration-video"
VENVS = {"tts": ("3.12", "mlx_audio"), "score": ("3.12", "mlx_whisper, numpy, PIL")}
NODE_DIR = Path.home() / ".cache" / "litbig-video"
PLAYWRIGHT = "playwright-core@1.65.2"
CHROME = Path("/Applications/Google Chrome.app")
VOICE_DIR = Path(os.environ.get("NARRATION_VOICE_DIR", Path.home() / ".config" / "mccm" / "narration-video" / "voice"))
REF_ATTEN_DB = 10   # 참조 음성 감쇠 — build_artifact.py LOCAL_TTS["ref"] 의 -m10 과 짝
VOICE = {"ref-vox-t005.wav": "03fe74fcaabf7bb1407a85a758d22bc4c351c7c74b835cecc49d57a2f23f5248", "ref-vox-t005.txt": None}
ENGINE_VERSION = "1.1.0"
UPSTREAM_TTS = ("shrink_pauses.py",)
NAME = re.compile(r"^[0-9A-Za-z가-힣][0-9A-Za-z가-힣._-]{0,79}$")


def engine_root():
    """litbig-video 스킬 폴더: 설치된 플러그인 캐시 → 마켓플레이스 사본 순. 버전이 ENGINE_VERSION 이어야 한다."""
    base = Path.home() / ".claude" / "plugins"
    cands = sorted((base / "cache" / "claude-skill" / "litbig-video").glob("*/skills/litbig-video"), reverse=True)
    cands.append(base / "marketplaces" / "claude-skill" / "plugins" / "litbig-video" / "skills" / "litbig-video")
    for c in cands:
        pj = c.parent.parent / ".claude-plugin" / "plugin.json"
        if (c / "engine").is_dir() and pj.is_file():
            v = json.loads(pj.read_text(encoding="utf-8")).get("version")
            if v == ENGINE_VERSION:
                return c
            print(f"  ! {c} 는 litbig-video {v} — 패치 기준은 {ENGINE_VERSION}")
    return None


def py(name):
    return CACHE / f"venv-{name}" / "bin" / "python"


def venv_ok(name):
    p = py(name)
    return p.exists() and subprocess.run([str(p), "-c", f"import {VENVS[name][1]}"], capture_output=True).returncode == 0


def playwright_ok():
    return (NODE_DIR / "node_modules" / "playwright-core" / "package.json").is_file()


def has_pretendard():
    dirs = [Path.home() / "Library" / "Fonts", Path("/Library/Fonts")]
    return any(d.is_dir() and any(f.name.lower().startswith("pretendard") for f in d.iterdir()) for d in dirs)


def mark(ok):
    return "✓" if ok else "✗"


def cmd_env(a):
    if sys.platform != "darwin" or os.uname().machine != "arm64":
        sys.exit("✗ 로컬 TTS(MLX)는 macOS Apple Silicon 에서만 돈다")
    bad = 0
    for tool in ("ffmpeg", "ffprobe", "node", "npm"):
        ok = bool(shutil.which(tool))
        bad += not ok
        print(f"  {mark(ok)} {tool}" + ("" if ok else "  — brew install " + ("ffmpeg" if tool.startswith("ff") else "node")))
    uv = shutil.which("uv")
    for name, (ver, mod) in VENVS.items():
        if not venv_ok(name) and not a.check:
            d = CACHE / f"venv-{name}"
            pins = SKILL / "assets" / "pins" / f"{name}.txt"
            CACHE.mkdir(parents=True, exist_ok=True)
            if uv:
                subprocess.run([uv, "venv", "--allow-existing", "--python", ver, str(d)], check=True)
                subprocess.run([uv, "pip", "install", "--require-hashes", "--python", str(py(name)), "-r", str(pins)], check=True)
            else:
                subprocess.run([f"python{ver}", "-m", "venv", str(d)], check=True)
                subprocess.run([str(py(name)), "-m", "pip", "install", "--require-hashes", "-r", str(pins)], check=True)
        ok = venv_ok(name)
        bad += not ok
        print(f"  {mark(ok)} venv-{name} ({mod})")
    if not playwright_ok() and not a.check and shutil.which("npm"):
        NODE_DIR.mkdir(parents=True, exist_ok=True)
        subprocess.run(["npm", "install", "--prefix", str(NODE_DIR), "--no-audit", "--no-fund", PLAYWRIGHT], check=True)
    ok = playwright_ok()
    bad += not ok
    print(f"  {mark(ok)} playwright-core ({NODE_DIR}/node_modules)")
    ok = CHROME.exists()
    bad += not ok
    print(f"  {mark(ok)} Google Chrome" + ("" if ok else "  — brew install --cask google-chrome"))
    ok = has_pretendard()
    bad += not ok
    print(f"  {mark(ok)} Pretendard" + ("" if ok else "  — brew install --cask font-pretendard"))
    root = engine_root()
    bad += root is None
    print(f"  {mark(root)} litbig-video {ENGINE_VERSION}" + (f" {root}" if root else "  — claude plugin install litbig-video@claude-skill"))
    ok = voice_ok()
    bad += not ok
    print(f"  {mark(ok)} 고정 음성 {VOICE_DIR}")
    print(f"TTS={py('tts')}\nSCORE={py('score')}\nLV={root}")
    sys.exit(1 if bad else 0)


def voice_ok():
    for f, sha in VOICE.items():
        p = VOICE_DIR / f
        if not p.is_file():
            print(f"  ✗ {p} 없음 — 이 PC 에 t005 참조 음성을 복사해야 한다(저장소에는 넣지 않는다)")
            return False
        if sha and hashlib.sha256(p.read_bytes()).hexdigest() != sha:
            print(f"  ✗ {p} 지문이 다르다 — 다른 음성이다")
            return False
    return True


def cmd_project(a):
    base = (Path.home() / "Downloads" / "decks").resolve()
    work = Path(a.work).expanduser().resolve()
    if work.parent != base or not NAME.fullmatch(work.name) or ".." in work.name:
        sys.exit(f"✗ 작업 폴더는 {base}/<이름> 이어야 한다(이름: 한글·영문·숫자·. _ -, 80자 이하)")
    if not (work / "src" / "project" / "deck.json").is_file() or not (work / "src" / "blob").is_dir():
        sys.exit(f"✗ {work}/src/project/deck.json·src/blob 이 없다 — 아티팩트 슬라이드 덱을 먼저 내려받는다(references/artifact-deck.md 1절)")
    vid = work / "video"
    if vid.exists() and any(vid.iterdir()) and not a.force:
        sys.exit(f"✗ {vid} 가 이미 있다 — 이어서 작업하거나 --force(대본·오디오가 덮일 수 있다)")
    if not voice_ok():
        sys.exit(1)
    root = engine_root()
    if root is None:
        sys.exit(f"✗ litbig-video {ENGINE_VERSION} 를 찾지 못했다 — claude plugin install litbig-video@claude-skill")
    (vid / "tts").mkdir(parents=True, exist_ok=True)
    (vid / "voice").mkdir(exist_ok=True)
    for f in (root / "engine").iterdir():
        if f.is_file():
            shutil.copy2(f, vid / f.name)
    # 원본 합성기는 shrink_pauses 만 쓴다. eleven·narrate·compare 는 ElevenLabs 로 보내므로 복사하지 않는다
    for name in UPSTREAM_TTS:
        shutil.copy2(root / "scripts" / "tts" / name, vid / "tts" / name)
    for f in (HERE / "tts").glob("*.py"):
        shutil.copy2(f, vid / "tts" / f.name)
    for f in VOICE:
        shutil.copy2(VOICE_DIR / f, vid / "voice" / f)
    # t005 원본은 피크 0.99 라 VoxCPM2 가 그 음량을 따라 tanh 상한(0.996)에 붙어 소리가 깨진다. -10dB 사본으로 합성한다(음색 동일)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(vid / "voice" / "ref-vox-t005.wav"), "-af", f"volume=-{REF_ATTEN_DB}dB",
                    "-c:a", "pcm_s16le", str(vid / "voice" / "ref-vox-t005-m10.wav")], check=True)
    subprocess.run([sys.executable, str(HERE / "patch_engine.py"), str(vid)], check=True)
    shutil.copy2(HERE / "build_artifact.py", vid / "build_artifact.py")
    cfgp = vid / "video.config.json"
    cfg = json.loads(cfgp.read_text(encoding="utf-8")) if cfgp.exists() else {}
    cfg.update({"html": "../deck.video.html", "scene": "section.slide", "fullBleed": True, "viewport": [1920, 1080], "scale": 2})
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    (vid / ".gitignore").write_text("build/\naudio/vo/\n.env\nvoice/\n__pycache__/\n", encoding="utf-8")
    print(f"✓ {vid}")
    print(f"  TTS={py('tts')}\n  SCORE={py('score')}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("env")
    e.add_argument("--check", action="store_true")
    p = sub.add_parser("project")
    p.add_argument("work")
    p.add_argument("--force", action="store_true")
    a = ap.parse_args()
    {"env": cmd_env, "project": cmd_project}[a.cmd](a)


if __name__ == "__main__":
    main()
