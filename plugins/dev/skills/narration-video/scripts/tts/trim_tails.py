#!/usr/bin/env python3
"""audio/vo/<id>.mp3 의 줄 끝 꼬리(말이 끝난 뒤 이어지는 숨소리·잡음)를 말 끝 뒤 첫 조용한 틈 안에서 자른다.
Chatterbox 가 EOS 를 늦게 쓰면 줄 끝에 -20dB 안팎 잡음이 1초 넘게 남아 줄 사이가 비어 보이고 지직거린다.
  python tts/trim_tails.py script.json [--only id1,id2]    # 합성·정렬·shrink_pauses 뒤, plan.py 앞에 돌린다
--only 가 없어도 report·mp3 가 없는 줄은 건너뛰고 알린다. 일부 줄만 합성한 작업 폴더에서도 돈다.
말 끝 = 정렬이 짚은 말 끝 뒤 첫 100ms 이상 조용한 틈(최대치 - 32dB 아래). 틈 뒤의 소리 덩어리는 버린다. 정렬 JSON 의 글자 시각은 앞쪽만 쓰므로 그대로 둔다."""
import argparse, json, subprocess, sys, wave
from pathlib import Path
import numpy as np

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("script"); ap.add_argument("--only")
a = ap.parse_args()
sp = Path(a.script).resolve(); root = sp.parent
cfg = json.loads(sp.read_text(encoding="utf-8"))
tmp = root / "build" / "_trim.wav"; tmp.parent.mkdir(exist_ok=True)
rp = root / "audio" / "vo" / "report.json"; rep = json.loads(rp.read_text(encoding="utf-8"))
lines = cfg["lines"]
if a.only:
    only = set(a.only.split(","))
    if only - {l["id"] for l in lines}:
        print(f"⚠ --only 에 script.json 에 없는 id: {', '.join(sorted(only - {l['id'] for l in lines}))}")
    lines = [l for l in lines if l["id"] in only]
for l in lines:
    mp3 = root / "audio" / "vo" / f"{l['id']}.mp3"
    if l["id"] not in rep or not mp3.exists():
        print(f"{l['id']}  건너뜀 (report 또는 mp3 없음)"); continue
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-ar", "16000", "-ac", "1", str(tmp)], check=True)
    w = wave.open(str(tmp)); x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(float); w.close()
    n = 800; db = [20 * np.log10(np.sqrt(np.mean(x[i * n:(i + 1) * n] ** 2)) + 1) for i in range(len(x) // n)]   # 50ms 구간
    total = len(x) / 16000; r = rep[l["id"]]; pk = max(db)
    # 정렬이 짚은 말 끝부터 앞으로 걸어 첫 조용한 틈(100ms 이상, 최대치 - 32dB 아래)을 찾는다. 그 뒤에 남는 소리 덩어리(숨·클릭)는 말이 아니다
    i = max(0, int((r.get("speech_end", 0) - 0.1) / 0.05)); gap = None
    while i < len(db) - 1:
        if db[i] < pk - 32 and db[i + 1] < pk - 32:
            gap = i * 0.05; break
        i += 1
    if gap is None:
        r["dur"] = round(total, 3); print(f"{l['id']}  유지 {total:.2f}s (틈 없음)"); continue
    end = round(gap + 0.12, 2)
    if end >= total - 0.05:
        r["dur"] = round(total, 3); r["speech_end"] = round(gap, 2); print(f"{l['id']}  유지 {total:.2f}s"); continue
    out = mp3.with_suffix(".trim.mp3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mp3), "-t", f"{end}", "-af", f"afade=t=out:st={end - 0.08}:d=0.08", "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)
    out.replace(mp3)
    r["dur"] = round(end, 3); r["speech_end"] = round(gap, 2)   # plan.py 는 report.json 의 dur 로 줄 간격을 잡는다
    print(f"{l['id']}  {total:.2f}s → {end:.2f}s")
rp.write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
tmp.unlink(missing_ok=True)
