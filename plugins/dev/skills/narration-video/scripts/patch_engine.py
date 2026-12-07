#!/usr/bin/env python3
"""litbig-video 1.1.0 엔진을 작업 폴더(video/)에 복사한 뒤, narration-video 수정분을 덧씌운다.

  python3 patch_engine.py <video 폴더>          # 적용 (이미 적용된 항목은 건너뜀)
  python3 patch_engine.py <video 폴더> --check  # 적용 여부만 확인, 파일을 바꾸지 않음

수정분(왜 필요한지는 SKILL.md 「고정 규칙」):
  lib.mjs·capture.mjs  cfg.scale 로 기기 배율을 올려 4K(3840×2160)로 캡처
  assemble.py          H.264 level 5.1 고정(6.0 이면 macOS 하드웨어 디코더가 못 푼다), 입력별 30fps 격자 정렬(프레임 복제·멈춤 방지), 자막판 slow·crf-2
  qa.py                4K 규격 허용, --stt(ElevenLabs 전송) 차단
  plan.py·director.js  reveal 모드 draw·wipe·wipedown·pop

엔진 원본은 사내 마켓플레이스(claude-skill, 비공개) 소유라 찾을 원문은 싣지 않는다. 다만 바꿔 넣는 블록(53줄)에 원본과 비슷한 줄이 29줄(같은 줄 9) 남고, 1줄 앵커는 교체 줄에서 원문을 짐작해 해시로 확인할 수 있으며, director.js 블록은 applyReveal 골격을 담는다. 앵커는 바꿀 줄 블록의 SHA-256(줄 수 + 해시)이고,
원본에서 정확히 한 번 찾아져야 한다. 하나라도 없으면 아무 파일도 쓰지 않고 멈춘다(엔진 버전이 바뀐 것이다 — 앵커를 새 엔진에 맞춰 고친다).
"""
import hashlib
import sys
from pathlib import Path

ENGINE_VERSION = "1.1.0"

# 파일 → [(줄 수, 원본 블록 SHA-256, 바꿀 블록)]
PATCHES = {
    'lib.mjs': [
        (1, 'bc2216fa9cad356e217d211d35899ebe00cf6eff65a0d3beba2a018416dc6abd',
         "  const ctx = await browser.newContext({ viewport: { width: vw, height: vh }, deviceScaleFactor: (1920 / vw) * (cfg.scale || 1), reducedMotion: 'no-preference' });\n"),
    ],
    'capture.mjs': [
        (3, 'f7e804df6a13e659f91257df9ddbf4b24df4f0bd1f194f3867901e2232f0ba1d',
         "  // 고해상도(cfg.scale>1): 기기 배율로 그린 화면을 clip.scale 로 받아야 3840×2160 이 나온다(clip 없이 찍으면 1920 으로 줄여서 준다)\n  if ((cfg.viewport && cfg.viewport[0] !== 1920) || (cfg.scale || 1) !== 1) {\n    const [sx, sy] = await w.page.evaluate(() => [window.scrollX, window.scrollY]);\n    const vw = cfg.viewport ? cfg.viewport[0] : 1920, vh = cfg.viewport ? cfg.viewport[1] : 1080;\n    w.clip = { x: sx, y: sy, width: vw, height: vh, scale: (1920 / vw) * (cfg.scale || 1) };\n"),
    ],
    'assemble.py': [
        (1, '32538240208ce7133016a973c75072e669ac7e1d8e6d01fcb4ad7ed370a435b8',
         "    enc = [\"-c:v\", \"libx264\", \"-preset\", preset, \"-crf\", str(crf), \"-tune\", \"animation\", \"-profile:v\", \"high\", \"-level:v\", \"5.1\", \"-maxrate\", \"40M\", \"-bufsize\", \"80M\", \"-g\", str(fps * 5), \"-pix_fmt\", \"yuv420p\", \"-r\", str(fps),\n"),
        (1, '3888105f372c25012906aacf226495a246d53a9fdd3edeccb89a842553d65e1e',
         "    # 입력마다 30fps 프레임 격자로 시각을 다시 매긴다(컨테이너 시간 단위가 달라 xfade·-r 이 중간에 프레임을 복제·누락해 끊겨 보였다)\n    parts = [f\"[{k}:v]settb=1/{fps},setpts=N,fps={fps}[i{k}]\" for k in range(len(clips))]\n    prev = \"[i0]\"\n"),
        (2, 'f254b2831383623f72fd3e9d248c58ff900f04eba24914848c3c403d2fe06696',
         "        off = round(clips[k][\"start\"] * fps) / fps\n        parts.append(f\"{prev}[i{k}]xfade=transition={clips[k].get('xf', 'fade')}:duration={xf / fps:.4f}:offset={off:.4f}{tag}\")\n"),
        (2, '07e5e96a94357479c0ab154f6fb9f124d17a6a83655fc9c54c3dea11a9a569d4',
         "    style = (f\"FontName={face},Bold=1,FontSize=10,PrimaryColour=&H00FFFFFF,OutlineColour=&H80000000,BackColour=&H80000000,\"\n             \"BorderStyle=3,Outline=4,Shadow=0,MarginV=14,MarginL=40,MarginR=40,Alignment=2\")\n"),
        (2, '7231a80210604bc393c393d47d88734a6d1984a0d78c4ddf1439d0fa427e765b',
         "    run([\"ffmpeg\", \"-v\", \"error\", \"-y\", \"-i\", str(out), \"-vf\", vf, \"-c:v\", \"libx264\", \"-preset\", \"slow\", \"-crf\", str(max(10, crf - 2)),\n         \"-tune\", \"animation\", \"-profile:v\", \"high\", \"-level:v\", \"5.1\", \"-maxrate\", \"40M\", \"-bufsize\", \"80M\", \"-pix_fmt\", \"yuv420p\", \"-c:a\", \"copy\", \"-movflags\", \"+faststart\", str(dst)], cwd=HERE)\n"),
    ],
    'qa.py': [
        (1, 'c4ac9eec35e3eff8deb799acb1ac341396da5762d7ccab64a5deb1ad786cb31b',
         "    good = spec in [(\"h264\", w, h, \"30/1\", \"yuv420p\", \"aac\", \"48000\") for w, h in ((1920, 1080), (3840, 2160))]\n"),
        (2, '388ab270b14f7ba9be8faffb23d29cba15365f15073aca70e9fa03c3bd61af26',
         "    if stt:\n        raise SystemExit(\"narration-video: --stt 금지(완성 믹스를 ElevenLabs 로 보낸다) — tts/stt_local.py 로 받아쓴다\")\n"),
    ],
    'plan.py': [
        (2, 'd4f64cb1f31671b196aaee716b16c1d13039c35aa51809b3c579be6797987623',
         "            for item in L.get('reveal') or []:   # [말, \"sel:…\", 모드(선택)]\n                tt, tg = segs([item[:2]])[0]\n                mode = item[2] if len(item) > 2 else L.get('reveal_mode', o.get('reveal_mode', 'up'))\n                dur = {'draw': .9, 'wipe': .7, 'wipedown': .6, 'pop': .5}.get(mode, .55)\n                reveals.append({'t': tt, 'sel': tg, 'mode': mode, 'dur': dur})\n"),
    ],
    'director.js': [
        (7, '4074e80ce7c641d14327263ebf00ec0e83913d3e781490884f665f7ccaf6df6a',
         "  const REVEAL_FROM = {up: [0, 16], fade: [0, 0], faint: [.22, 0], pop: [0, 0]};\n  const imp = (el, k, v) => el.style.setProperty(k, v, 'important');\n  function applyReveal(r, p) {\n    for (const el of r.els) {\n      if (r.mode === 'draw') {\n        // 선 그리기: 선(.ln)은 길이만큼 나타나고, 화살촉(.ah)은 끝에서, 흐르는 점(.fl)은 다 그린 뒤 켠다\n        imp(el, 'opacity', p > 0 ? '1' : '0');\n        for (const ln of el.querySelectorAll('.ln')) {\n          const len = ln.__len || (ln.__len = ln.getTotalLength());\n          const dashed = ln.getAttribute('stroke-dasharray');\n          if (dashed) { ln.style.clipPath = ''; imp(ln, 'opacity', p.toFixed(4)); continue; }\n          ln.style.strokeDasharray = `${len} ${len}`; ln.style.strokeDashoffset = String(len * (1 - p));\n        }\n        for (const ah of el.querySelectorAll('.ah')) imp(ah, 'opacity', clamp((p - .85) / .15, 0, 1).toFixed(4));\n        for (const fl of el.querySelectorAll('.fl')) imp(fl, 'opacity', p >= 1 ? '.95' : '0');\n        continue;\n      }\n      if (r.mode === 'wipe' || r.mode === 'wipedown') {\n        imp(el, 'opacity', p > 0 ? '1' : '0');\n        const q = ((1 - p) * 100).toFixed(2);\n        if (p >= 1) el.style.removeProperty('clip-path');\n        else imp(el, 'clip-path', r.mode === 'wipe' ? `inset(0 ${q}% 0 0)` : `inset(0 0 ${q}% 0)`);\n        continue;\n      }\n      const [o0, dy] = REVEAL_FROM[r.mode] || REVEAL_FROM.up;\n      imp(el, 'opacity', (o0 + (1 - o0) * p).toFixed(4));\n      if (dy) imp(el, 'translate', `0px ${((1 - p) * dy).toFixed(2)}px`);\n      if (r.mode === 'pop') imp(el, 'scale', (.85 + .15 * p).toFixed(4));\n    }\n"),
    ],
}


def find(lines, n, h):
    hits = [i for i in range(len(lines) - n + 1) if hashlib.sha256("".join(lines[i:i + n]).encode()).hexdigest() == h]
    return hits


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    check = "--check" in sys.argv
    if len(args) != 1:
        sys.exit(__doc__)
    root = Path(args[0]).resolve()
    out, errors, done, todo = {}, [], 0, 0
    for name, rows in PATCHES.items():
        f = root / name
        if not f.is_file():
            errors.append(f"{name}: 파일 없음 — litbig-video {ENGINE_VERSION} engine/ 을 먼저 복사한다")
            continue
        s = f.read_text(encoding="utf-8")
        for k, (n, h, new) in enumerate(rows, 1):
            if s.count(new) == 1:
                done += 1
                continue
            lines = s.splitlines(keepends=True)
            hits = find(lines, n, h)
            if len(hits) != 1:
                errors.append(f"{name} #{k}: 앵커 {len(hits)}회 (1회여야 함) — 엔진이 {ENGINE_VERSION} 과 다르다")
                continue
            i = hits[0]
            s = "".join(lines[:i]) + new + "".join(lines[i + n:])
            todo += 1
        out[f] = s
    if errors:
        print("✗ 패치 중단(아무 파일도 쓰지 않음)")
        for e in errors:
            print("  " + e)
        sys.exit(2)
    if check:
        print(f"{'✓ 전부 적용됨' if todo == 0 else f'! 미적용 {todo}건'} (적용됨 {done})")
        sys.exit(0 if todo == 0 else 1)
    for f, s in out.items():
        f.write_text(s, encoding="utf-8")
    print(f"✓ 엔진 패치 {todo}건 적용 · 이미 적용 {done}건")


if __name__ == "__main__":
    main()
