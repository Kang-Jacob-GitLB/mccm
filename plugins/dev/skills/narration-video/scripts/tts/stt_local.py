#!/usr/bin/env python3
"""오디오 파일을 mlx-whisper 로 받아써서 전사 텍스트만 출력한다(qa 의 --stt 대체용). mlx-whisper 가상환경 python 으로 실행한다.

  python stt_local.py <audio>
"""
import sys


def main():
    if len(sys.argv) != 2:
        sys.exit("사용법: stt_local.py <audio>")
    import mlx_whisper
    res = mlx_whisper.transcribe(sys.argv[1], path_or_hf_repo="mlx-community/whisper-large-v3-turbo", language="ko",
                                 condition_on_previous_text=False)
    print((res.get("text") or "").strip())


if __name__ == "__main__":
    main()
