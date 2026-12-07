#!/usr/bin/env python3
"""줄 끝 마무리: VoxCPM2 는 문장 끝 음절을 짧게 내고 곧바로 완전 무음으로 떨어뜨려(정지 뒤 더 생성해도 같다) 말을 끝까지 안 하고 끊은 듯 들린다.
마지막 소리 구간 끝 0.16s 를 음높이 그대로 1.6배로 늘이고(rubberband), 늘인 꼬리에 지수 페이드아웃을 건 뒤 8ms 교차 페이드로 잇는다. 뒤에 40ms 무음.
줄 앞부분 시각은 그대로라 정렬은 유효하다. dur 만 늘어난다.
  python tts/end_fade.py script.json        # trim_tails 뒤, plan.py 앞. report 의 end_fade=2 인 줄은 건너뛴다(align 이 report 를 새로 쓰면 다시 처리)."""
import json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np, soundfile as sf
SR, L, STRETCH = 48000, 0.16, 1.6
sp = Path(sys.argv[1]).resolve(); root = sp.parent
rp = root / "audio/vo/report.json"; rep = json.loads(rp.read_text(encoding="utf-8"))
tmp = Path(tempfile.mkdtemp())
def ff(*a): subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
n = 0
for l in json.loads(sp.read_text(encoding="utf-8"))["lines"]:
    r = rep.get(l["id"]); mp3 = root / "audio/vo" / f"{l['id']}.mp3"
    if not r or not mp3.exists() or r.get("end_fade") == 2: continue
    ff("-i", str(mp3), "-ac", "1", "-ar", str(SR), str(tmp / "a.wav")); x, _ = sf.read(tmp / "a.wav")
    pk = np.abs(x).max(); w = 960
    env = np.array([np.sqrt(np.mean(x[i:i + w] ** 2)) for i in range(0, len(x) - w, w)])
    loud = np.nonzero(20 * np.log10(env / pk + 1e-9) > -45)[0]
    end = int((loud[-1] + 1) * w) if len(loud) else len(x)
    cut = end - int(L * SR); xf = int(0.008 * SR)
    sf.write(tmp / "t.wav", x[cut - xf:end], SR)
    ff("-i", str(tmp / "t.wav"), "-af", f"rubberband=tempo={1 / STRETCH:.4f}:pitchq=quality:transients=smooth", str(tmp / "s.wav"))
    t, _ = sf.read(tmp / "s.wav")
    m = len(t); fs = int(m * 0.25)                     # 늘인 꼬리 앞 1/4 은 그대로, 나머지는 지수 감쇠
    g = np.ones(m); k = np.arange(m - fs); g[fs:] = np.exp(-5.0 * k / (m - fs)) * (1 - k / (m - fs))
    t = t * g
    head = x[:cut].copy(); ramp = np.linspace(0, 1, xf)
    head[-xf:] = head[-xf:] * (1 - ramp) + t[:xf] * ramp   # 교차 페이드
    y = np.concatenate([head, t[xf:], np.zeros(int(0.04 * SR))])
    sf.write(tmp / "o.wav", y, SR)
    ff("-i", str(tmp / "o.wav"), "-c:a", "libmp3lame", "-b:a", "192k", str(mp3))
    r["dur"] = round(len(y) / SR, 3); r["end_fade"] = 2; n += 1
rp.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"끝 마무리 {n}줄")
