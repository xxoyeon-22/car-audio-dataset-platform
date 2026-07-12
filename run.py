"""WAV/MP3 파일을 사용자 지정 초 단위로 분할하고 라벨을 붙여 데이터셋을 구축하는 스크립트.

사용 예:
    python run.py --input recording.wav --seconds 5 --direction 정면 --distance 3.5 --car-type 현대 --place 백화점
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from tqdm import tqdm

from src.converter import ensure_wav
from src.labeler import Label, append_metadata, next_sequence_number, save_segment
from src.splitter import get_audio_info, split_wav
from src.stats import print_summary

DATASET_DIR = Path("dataset")

# Windows 콘솔의 기본 인코딩(cp949)에서도 한글/이모지 출력이 깨지지 않도록 강제
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def parse_args() -> argparse.Namespace:
    """커맨드라인 인자를 파싱합니다."""
    parser = argparse.ArgumentParser(description="WAV/MP3 파일을 지정 초 단위로 분할하고 라벨링합니다.")
    parser.add_argument("--input", required=True, type=Path, help="입력 WAV 또는 MP3 파일 경로")
    parser.add_argument("--seconds", required=True, type=float, help="분할 단위(초)")
    parser.add_argument("--direction", required=True, help="방향 (자유 텍스트, 예: 정면, 45도)")
    parser.add_argument("--distance", required=True, type=float, help="거리(미터)")
    parser.add_argument("--car-type", required=True, choices=["현대", "기아"])
    parser.add_argument("--place", required=True, choices=["백화점", "아파트"])
    parser.add_argument(
        "--last-chunk",
        default="discard",
        choices=["discard", "pad", "keep"],
        help="마지막 조각(지정 초 미만)의 처리 방식 (기본값: discard)",
    )
    return parser.parse_args()


def main() -> None:
    """오디오 파일을 분할하고 라벨을 붙여 dataset/ 폴더에 저장합니다."""
    args = parse_args()

    if not args.input.exists():
        print(f"❌ 파일을 찾을 수 없습니다. 경로를 확인해주세요: {args.input}")
        return

    try:
        wav_path = ensure_wav(args.input)
    except (RuntimeError, ValueError) as e:
        print(str(e))
        return

    try:
        label = Label(args.direction, args.distance, args.car_type, args.place)
    except ValueError as e:
        print(str(e))
        return

    samplerate, channels = get_audio_info(wav_path)
    segments = split_wav(wav_path, args.seconds, last_chunk_mode=args.last_chunk)

    DATASET_DIR.mkdir(exist_ok=True)
    start_sequence = next_sequence_number(DATASET_DIR, label)

    for i, segment in enumerate(tqdm(segments, desc="분할 및 저장 중")):
        out_path = save_segment(segment, samplerate, DATASET_DIR, label, start_sequence + i)
        start = i * args.seconds
        end = start + args.seconds
        source_range = f"{int(start // 60)}:{int(start % 60):02d}~{int(end // 60)}:{int(end % 60):02d}"
        append_metadata(
            DATASET_DIR, out_path.name, label, args.input.name, source_range,
            args.seconds, samplerate, channels,
        )

    print_summary(DATASET_DIR, len(segments))


if __name__ == "__main__":
    main()
