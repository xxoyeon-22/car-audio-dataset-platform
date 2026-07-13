"""사용자 지정 코드 기반 세그먼트 저장 및 메타데이터(metadata.csv) 관리 모듈."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf

METADATA_FILENAME = "metadata.csv"
CSV_HEADERS = [
    "파일명", "원본파일", "시작(s)", "종료(s)", "방향", "거리(m)", "차종", "장소",
    "라벨코드", "구간초", "샘플레이트", "채널수", "생성일시",
]


@dataclass(frozen=True)
class SegmentLabel:
    """오디오 구간에 부여되는 라벨. 값은 항상 "라벨 설정" 페이지의 프리셋 중에서 선택됨."""

    direction: str
    distance_m: float
    car_type: str
    place: str


def build_filename(codes: list[str], use_underscore: bool, sequence: int) -> str:
    """라벨 코드 조합과 순번으로 파일명을 만듭니다 (예: H_I_F_D_001.wav 또는 HIFD001.wav)."""
    sep = "_" if use_underscore else ""
    return sep.join([*codes, f"{sequence:03d}"]) + ".wav"


def next_sequence_number(dataset_dir: Path, codes: list[str], use_underscore: bool) -> int:
    """해당 라벨 코드 조합에서 다음에 사용할 순번(1부터)을 반환합니다.

    기존 파일이 있으면 이어서 번호를 매겨 덮어쓰기를 방지합니다.
    """
    sep = "_" if use_underscore else ""
    prefix = sep.join(codes) + sep
    if not dataset_dir.exists():
        return 1

    existing_numbers = [
        int(p.stem[len(prefix):])
        for p in dataset_dir.glob(f"{prefix}*.wav")
        if len(p.stem[len(prefix):]) == 3 and p.stem[len(prefix):].isdigit()
    ]
    return max(existing_numbers, default=0) + 1


def save_segment(
    dataset_dir: Path,
    segment: np.ndarray,
    samplerate: int,
    channels: int,
    label: SegmentLabel,
    codes: list[str],
    use_underscore: bool,
    source_file: str,
    start_sec: float,
    end_sec: float,
) -> Path:
    """세그먼트를 라벨 코드 기반 파일명으로 저장하고 metadata.csv에 한 행을 기록합니다."""
    dataset_dir.mkdir(parents=True, exist_ok=True)
    sequence = next_sequence_number(dataset_dir, codes, use_underscore)
    filename = build_filename(codes, use_underscore, sequence)
    out_path = dataset_dir / filename
    sf.write(str(out_path), segment, samplerate)

    sep = "_" if use_underscore else ""
    csv_path = dataset_dir / METADATA_FILENAME
    is_new = not csv_path.exists()
    with open(csv_path, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(CSV_HEADERS)
        writer.writerow([
            filename,
            source_file,
            f"{start_sec:.3f}",
            f"{end_sec:.3f}",
            label.direction,
            label.distance_m,
            label.car_type,
            label.place,
            sep.join(codes),
            f"{end_sec - start_sec:.3f}",
            samplerate,
            channels,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ])
    return out_path


def count_metadata_rows(dataset_dir: Path) -> int:
    """metadata.csv의 데이터 행 수(헤더 제외)를 반환합니다."""
    csv_path = dataset_dir / METADATA_FILENAME
    if not csv_path.exists():
        return 0
    with open(csv_path, encoding="utf-8-sig") as f:
        return max(0, sum(1 for _ in csv.reader(f)) - 1)


def truncate_metadata(dataset_dir: Path, keep_rows: int) -> None:
    """metadata.csv를 앞의 keep_rows개 데이터 행만 남기고 잘라냅니다 (저장 취소용)."""
    csv_path = dataset_dir / METADATA_FILENAME
    if not csv_path.exists():
        return
    with open(csv_path, encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if not rows:
        return
    header, data = rows[0], rows[1:]
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(data[:keep_rows])
