"""라벨링, 파일명 생성, 메타데이터 CSV 기록 모듈."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf

CSV_FILENAME = "dataset_labels.csv"
CSV_HEADERS = [
    "파일명", "방향", "거리(m)", "차종", "장소",
    "원본파일", "원본구간", "구간초", "샘플레이트", "채널수", "생성일시",
]

CAR_TYPES = ["현대", "기아"]
PLACES = ["백화점", "아파트"]

_INVALID_CHARS = re.compile(r'[\\/:*?"<>|_]')


def sanitize_label_text(text: str, field_name: str) -> str:
    """자유 텍스트 라벨 값(방향 등)을 파일명에 안전하게 쓸 수 있도록 정리합니다.

    파일명으로 쓸 수 없는 문자와 필드 구분자(`_`)를 `-`로 치환합니다.
    """
    cleaned = _INVALID_CHARS.sub("-", text.strip())
    cleaned = re.sub(r"-{2,}", "-", cleaned).strip("-")
    if not cleaned:
        raise ValueError(f"❌ {field_name} 값이 비어 있거나 사용할 수 없는 문자로만 이루어져 있습니다: {text!r}")
    return cleaned


def format_distance(distance_m: float) -> str:
    """거리(미터)를 파일명에 쓸 문자열로 변환합니다 (예: 3.5 -> '3.5m', 5.0 -> '5m')."""
    if distance_m <= 0:
        raise ValueError(f"❌ 거리 값은 0보다 커야 합니다: {distance_m}")
    return f"{distance_m:g}m"


@dataclass(frozen=True)
class Label:
    """오디오 조각에 부여되는 라벨(방향/거리/차종/장소).

    방향은 사용자가 자유 텍스트로 입력하고, 거리는 미터 단위 숫자로 입력합니다.
    """

    direction: str
    distance_m: float
    car_type: str
    place: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "direction", sanitize_label_text(self.direction, "방향"))
        format_distance(self.distance_m)  # 값 검증(0 이하이면 예외 발생)
        if self.car_type not in CAR_TYPES:
            raise ValueError(f"❌ 알 수 없는 차종입니다: {self.car_type}")
        if self.place not in PLACES:
            raise ValueError(f"❌ 알 수 없는 장소입니다: {self.place}")

    @property
    def combo_name(self) -> str:
        """라벨 조합 폴더/파일명 접두어 (예: 정면_3.5m_현대_백화점)."""
        return f"{self.direction}_{format_distance(self.distance_m)}_{self.car_type}_{self.place}"


def next_sequence_number(dataset_dir: Path, label: Label) -> int:
    """해당 라벨 조합에서 다음에 사용할 순번(1부터)을 반환합니다.

    기존 파일이 있으면 이어서 번호를 매겨 덮어쓰기를 방지합니다.
    """
    combo_dir = dataset_dir / label.combo_name
    if not combo_dir.exists():
        return 1

    prefix = f"{label.combo_name}_"
    existing_numbers = [
        int(file.stem[len(prefix):])
        for file in combo_dir.glob(f"{prefix}*.wav")
        if file.stem[len(prefix):].isdigit()
    ]

    return max(existing_numbers, default=0) + 1


def build_filename(label: Label, sequence: int) -> str:
    """라벨과 순번으로 파일명 규칙({방향}_{거리}m_{차종}_{장소}_{순번}.wav)에 맞는 파일명을 생성합니다."""
    return f"{label.combo_name}_{sequence:03d}.wav"


def save_segment(
    segment: np.ndarray,
    samplerate: int,
    dataset_dir: Path,
    label: Label,
    sequence: int,
) -> Path:
    """분할된 오디오 조각을 라벨 조합 폴더에 저장합니다."""
    combo_dir = dataset_dir / label.combo_name
    combo_dir.mkdir(parents=True, exist_ok=True)

    out_path = combo_dir / build_filename(label, sequence)
    sf.write(str(out_path), segment, samplerate)
    return out_path


def append_metadata(
    dataset_dir: Path,
    filename: str,
    label: Label,
    source_file: str,
    source_range: str,
    segment_seconds: float,
    samplerate: int,
    channels: int,
) -> None:
    """메타데이터 CSV(dataset_labels.csv)에 한 행을 추가합니다."""
    csv_path = dataset_dir / CSV_FILENAME
    is_new = not csv_path.exists()

    with open(csv_path, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(CSV_HEADERS)
        writer.writerow([
            filename,
            label.direction,
            label.distance_m,
            label.car_type,
            label.place,
            source_file,
            source_range,
            segment_seconds,
            samplerate,
            channels,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        ])
