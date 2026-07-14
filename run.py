"""WAV/MP3 파일을 사용자 지정 초 단위로 분할하고 라벨을 붙여 데이터셋을 구축하는 스크립트.

라벨 카테고리마다 --<카테고리 key> 옵션이 자동으로 생깁니다 (라벨 설정 페이지에서 관리).

사용 예:
    python run.py --input recording.wav --seconds 5 --directions 정면 --distances 3.5 \
        --car_types 현대 --places 백화점 --azimuth_deg 12.5
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from tqdm import tqdm

from src.converter import ensure_wav
from src.label_config import load_config
from src.segment_store import SegmentLabel, save_segment
from src.splitter import get_audio_info, split_wav
from src.stats import print_summary

DATASET_DIR = Path("dataset")

# Windows 콘솔의 기본 인코딩(cp949)에서도 한글/이모지 출력이 깨지지 않도록 강제
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def parse_args(presets: dict) -> argparse.Namespace:
    """커맨드라인 인자를 파싱합니다. 값들은 라벨 설정(label_config.json)에 등록된 프리셋 중에서만 선택 가능합니다
    (매번 직접 입력하는 카테고리는 예외)."""
    parser = argparse.ArgumentParser(description="WAV/MP3 파일을 지정 초 단위로 분할하고 라벨링합니다.")
    parser.add_argument("--input", required=True, type=Path, help="입력 WAV 또는 MP3 파일 경로")
    parser.add_argument("--seconds", required=True, type=float, help="분할 단위(초)")

    for cat in presets["categories"]:
        kwargs: dict = {"required": True, "type": float if cat["numeric"] else str, "help": cat["label"]}
        if not cat["open_ended"]:
            kwargs["choices"] = [item["value"] for item in cat["items"]]
        parser.add_argument(f"--{cat['key']}", **kwargs)

    parser.add_argument(
        "--last-chunk",
        default="discard",
        choices=["discard", "pad", "keep"],
        help="마지막 조각(지정 초 미만)의 처리 방식 (기본값: discard)",
    )
    return parser.parse_args()


def main() -> None:
    """오디오 파일을 분할하고 라벨을 붙여 dataset/ 폴더에 라벨 코드 기반 파일명으로 저장합니다."""
    presets = load_config()
    args = parse_args(presets)

    if not args.input.exists():
        print(f"❌ 파일을 찾을 수 없습니다. 경로를 확인해주세요: {args.input}")
        return

    try:
        wav_path = ensure_wav(args.input)
    except (RuntimeError, ValueError) as e:
        print(str(e))
        return

    label = SegmentLabel({cat["key"]: getattr(args, cat["key"]) for cat in presets["categories"]})
    samplerate, channels = get_audio_info(wav_path)
    segments = split_wav(wav_path, args.seconds, last_chunk_mode=args.last_chunk)

    for i, segment in enumerate(tqdm(segments, desc="분할 및 저장 중")):
        start = i * args.seconds
        end = start + args.seconds
        save_segment(DATASET_DIR, segment, samplerate, channels, label, presets, args.input.name, start, end)

    print_summary(DATASET_DIR, len(segments))


if __name__ == "__main__":
    main()
