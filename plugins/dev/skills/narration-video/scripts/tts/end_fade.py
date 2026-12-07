#!/usr/bin/env python3
"""줄 끝 마무리: 파형은 늘이지 않는다. 소리 끝(-45dB) 뒤 60ms 까지 남기고 끝 50ms 에 raised-cosine 페이드, 뒤에 40ms 무음.
예전 방식(끝 0.16s 를 rubberband 로 1.6배 늘이고 8ms 교차 페이드)은 줄 끝마다 소리를 깨뜨렸다.
참조 음성을 -10dB 낮춰 합성하면 VoxCPM2 말끝에 자연 감쇠(중앙 약 100ms)가 생기므로 늘이기가 필요 없다.
줄 앞부분 시각은 그대로라 정렬은 유효하다. dur 만 바뀐다.
  python tts/end_fade.py script.json   # trim_tails 뒤, plan.py 앞. report 의 end_fade=3 인 줄은 건너뛴다(align 이 report 를 새로 쓰면 다시 처리)."""
import json, subprocess, sys, tempfile
from pathlib import Path
import numpy as np, soundfile as sf
SR, KEEP, FADE, PAD = 48000, 0.06, 0.05, 0.04
sp = Path(sys.argv[1]).resolve(); root = sp.parent
rp = root / "audio/vo/report.json"; rep = json.loads(rp.read_text(encoding="utf-8"))
tmp = Path(tempfile.mkdtemp())
def ff(*a): subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
n = 0
for l in json.loads(sp.read_text(encoding="utf-8"))["lines"]:
    r = rep.get(l["id"]); mp3 = root / "audio/vo" / f"{l['id']}.mp3"
    if not r or not mp3.exists() or r.get("end_fade") == 3: continue
    ff("-i", str(mp3), "-ac", "1", "-ar", str(SR), str(tmp / "a.wav")); x, _ = sf.read(tmp / "a.wav")
    w = 240; env = np.array([np.sqrt(np.mean(x[i:i + w] ** 2)) for i in range(0, len(x) - w, w)]) + 1e-9
    loud = np.nonzero(20 * np.log10(env / env.max()) > -45)[0]
    end = min(len(x), int((loud[-1] + 1) * w + KEEP * SR)) if len(loud) else len(x)
    y = x[:end].copy(); f = min(int(FADE * SR), len(y))
    y[-f:] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, f)))
    y = np.concatenate([y, np.zeros(int(PAD * SR))])
    sf.write(tmp / "o.wav", y, SR)
    ff("-i", str(tmp / "o.wav"), "-c:a", "libmp3lame", "-b:a", "192k", str(mp3))
    r["dur"] = round(len(y) / SR, 3); r["end_fade"] = 3; n += 1
rp.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"끝 마무리 {n}줄")
