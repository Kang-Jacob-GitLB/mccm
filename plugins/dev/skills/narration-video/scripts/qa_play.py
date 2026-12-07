#!/usr/bin/env python3
"""재생 검수: 실제 플레이어가 겪는 멈춤·깨짐을 잡는다. qa.py(소프트웨어 디코딩·규격·음량) 뒤에 파일마다 돌린다.

  python3 qa_play.py <mp4> [<mp4> …]

1. 프레임 수 = 길이 × 30 (±1)          어긋나면 이음(xfade)에서 프레임이 복제·누락됐다 → 재생 중 멈칫
2. 프레임 시각 간격이 전부 1/30 초     한 곳이라도 튀면 그 자리에서 멈춘 듯 보인다
3. H.264 level ≤ 5.1                   4K 를 자동 level(6.0)로 내면 macOS 하드웨어 디코더가 못 풀어 멈추고 깨진다
4. videotoolbox 하드웨어 디코딩 끝까지 오류 0    소프트웨어 디코딩만으로는 3 의 실패가 안 보인다
"""
import json
import subprocess
import sys

FPS = 30


def probe(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                        "stream=level,width,height,nb_frames:format=duration", "-of", "json", path],
                       capture_output=True, text=True, check=True)
    j = json.loads(r.stdout)
    return j["streams"][0], float(j["format"]["duration"])


def frame_times(path):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "frame=pts_time",
                        "-of", "csv=p=0", path], capture_output=True, text=True, check=True)
    vals = (x.strip().strip(",").split(",")[0] for x in r.stdout.splitlines())
    return [float(v) for v in vals if v and v != "N/A"]


def hw_errors(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-hwaccel", "videotoolbox", "-hwaccel_output_format", "videotoolbox_vld",
                        "-i", path, "-f", "null", "-"], capture_output=True, text=True)
    lines = [ln for ln in r.stderr.splitlines() if ln.strip()]
    return r.returncode, lines


def check(path):
    ok = True
    st, dur = probe(path)
    ts = frame_times(path)
    want = round(dur * FPS)
    good = abs(len(ts) - want) <= 1
    ok &= good
    print(f"  {'✓' if good else '✗'} 프레임 {len(ts)} / 기대 {want}  ({st['width']}×{st['height']}, {dur:.2f}s)")
    gaps = [(a, b - a) for a, b in zip(ts, ts[1:]) if abs((b - a) - 1 / FPS) > 0.25 / FPS]
    ok &= not gaps
    print(f"  {'✓' if not gaps else '✗'} 프레임 간격 이상 {len(gaps)}곳" + "".join(f"\n      {t:.3f}s 간격 {g * 1000:.1f}ms" for t, g in gaps[:10]))
    lv = int(st.get("level") or 0)
    good = 0 < lv <= 51
    ok &= good
    print(f"  {'✓' if good else '✗'} H.264 level {lv / 10:.1f} (≤ 5.1)")
    rc, errs = hw_errors(path)
    good = rc == 0 and not errs
    ok &= good
    print(f"  {'✓' if good else '✗'} videotoolbox 끝까지 디코딩 오류 {len(errs)}건" + "".join(f"\n      {e}" for e in errs[:5]))
    return ok


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    allok = True
    for p in sys.argv[1:]:
        print(p)
        allok &= check(p)
    print("✓ 재생 검수 통과" if allok else "✗ 재생 검수 실패")
    sys.exit(0 if allok else 1)


if __name__ == "__main__":
    main()
