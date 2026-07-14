"""사용자 지정 코드 기반 세그먼트 저장 및 메타데이터(metadata.csv) 관리 모듈.

metadata.csv가 항상 정답(단일 진실 소스)입니다. 파일명은 대략적인 분류용 보조 수단일 뿐,
학습 파이프라인은 파일명이 아니라 metadata.csv를 읽어야 합니다.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import soundfile as sf

from src.label_config import filename_categories, resolve_code

METADATA_FILENAME = "metadata.csv"

REVIEW_STATUSES = ["대기", "승인", "반려", "수정 필요"]

_FIXED_PREFIX = ["파일명", "원본파일", "시작(s)", "종료(s)"]
_FIXED_SUFFIX = [
    "라벨코드", "구간초", "샘플레이트", "채널수",
    "마이크_배열", "마이크_간격(cm)", "녹음장비", "검수상태", "생성일시", "사용자",
]


@dataclass(frozen=True)
class SegmentLabel:
    """오디오 구간에 부여되는 라벨. 카테고리 key -> 값(문자열 또는 숫자) 매핑.

    카테고리 자체(방향/거리/차종/장소 외 사용자 정의 카테고리 포함)는
    `label_config.json`에서 관리되므로 고정된 필드를 두지 않고 dict로 일반화했습니다.
    """

    values: dict = field(default_factory=dict)

    def get(self, key: str, default=None):
        return self.values.get(key, default)


def build_csv_headers(presets: dict) -> list[str]:
    """현재 라벨 카테고리 구성에 맞는 metadata.csv 헤더를 만듭니다."""
    category_labels = [cat["label"] for cat in presets["categories"]]
    return [*_FIXED_PREFIX, *category_labels, *_FIXED_SUFFIX]


def category_columns(fieldnames: list[str]) -> list[str]:
    """CSV 헤더에서 라벨 카테고리에 해당하는 컬럼만 골라냅니다 (그 외 고정 컬럼 제외).

    현재 label_config.json 설정이 아니라 실제 CSV 헤더 기준으로 판단하므로, 카테고리 구성이
    바뀌기 전에 저장된 metadata.csv를 읽을 때도 안전합니다.
    """
    fixed = set(_FIXED_PREFIX) | set(_FIXED_SUFFIX)
    return [f for f in fieldnames if f not in fixed]


def codes_for_filename(presets: dict, label: SegmentLabel) -> list[str]:
    """파일명 코드 조합에 쓰일 코드 목록을 만듭니다 (open_ended가 아닌 카테고리만)."""
    return [resolve_code(presets, cat["key"], label.values[cat["key"]]) for cat in filename_categories(presets)]


def build_filename(codes: list[str], use_underscore: bool, sequence: int) -> str:
    """라벨 코드 조합과 순번으로 파일명을 만듭니다 (예: H_3.5m_F_D_001.wav 또는 HIFD001.wav)."""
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


def _check_header_compatible(csv_path: Path, expected_headers: list[str]) -> None:
    """기존 metadata.csv의 헤더가 지금 라벨 구성과 다르면(카테고리가 이후에 바뀌었으면) 명확히 에러를 냅니다."""
    if not csv_path.exists():
        return
    with open(csv_path, encoding="utf-8-sig") as f:
        existing_header = next(csv.reader(f), None)
    if existing_header is not None and existing_header != expected_headers:
        raise ValueError(
            "❌ 이 폴더의 metadata.csv는 지금과 다른 라벨 카테고리 구성으로 만들어졌습니다. "
            "라벨 카테고리를 추가/삭제하기 전에 만들어진 데이터와 섞이지 않도록, "
            "새 저장 위치(폴더)를 지정하거나 라벨 구성을 이전 상태로 되돌려주세요."
        )


def save_segment(
    dataset_dir: Path,
    segment: np.ndarray,
    samplerate: int,
    channels: int,
    label: SegmentLabel,
    presets: dict,
    source_file: str,
    start_sec: float,
    end_sec: float,
    mic_geometry: str = "",
    mic_spacing_cm: float | None = None,
    recording_device: str = "",
    review_status: str = "대기",
    username: str = "",
) -> Path:
    """세그먼트를 라벨 코드 기반 파일명으로 저장하고 metadata.csv에 한 행을 기록합니다."""
    try:
        dataset_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ValueError(
            f"❌ 저장 위치 '{dataset_dir}'를 만들 수 없습니다 (서버 컴퓨터 기준 경로가 맞는지 확인해주세요): {e}"
        ) from e
    use_underscore = presets["use_underscore"]
    codes = codes_for_filename(presets, label)
    headers = build_csv_headers(presets)
    csv_path = dataset_dir / METADATA_FILENAME
    _check_header_compatible(csv_path, headers)

    sequence = next_sequence_number(dataset_dir, codes, use_underscore)
    filename = build_filename(codes, use_underscore, sequence)
    out_path = dataset_dir / filename
    sf.write(str(out_path), segment, samplerate)

    sep = "_" if use_underscore else ""
    is_new = not csv_path.exists()
    with open(csv_path, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(headers)
        category_values = [label.values[cat["key"]] for cat in presets["categories"]]
        writer.writerow([
            filename, source_file, f"{start_sec:.3f}", f"{end_sec:.3f}",
            *category_values,
            sep.join(codes), f"{end_sec - start_sec:.3f}", samplerate, channels,
            mic_geometry, mic_spacing_cm if mic_spacing_cm else "", recording_device, review_status,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"), username,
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


def count_user_segments(dataset_dir: Path, username: str) -> int:
    """metadata.csv에서 특정 사용자 이름으로 저장된 행 수를 셉니다 (저장 위치와 무관한 사용자 태그 기준)."""
    csv_path = dataset_dir / METADATA_FILENAME
    if not csv_path.exists() or not username:
        return 0
    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if "사용자" not in (reader.fieldnames or []):
            return 0
        return sum(1 for row in reader if row.get("사용자") == username)


def _all_usernames(dataset_dir: Path) -> list[str]:
    """metadata.csv의 '사용자' 컬럼 값을 등장 순서대로(빈 값 제외) 모두 반환합니다."""
    csv_path = dataset_dir / METADATA_FILENAME
    if not csv_path.exists():
        return []
    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if "사용자" not in (reader.fieldnames or []):
            return []
        return [row["사용자"] for row in reader if row.get("사용자")]


def resolve_session_username(dataset_dir: Path, requested_name: str) -> str:
    """요청한 이름이 이미 histories에 있으면 겹치지 않도록 '-1', '-2'... 접미사를 붙여 반환합니다.

    같은 이름을 여러 사람(또는 여러 세션)이 쓸 수 있으므로, 히스토리가 서로 섞이지 않도록
    새 세션마다 고유한 이름을 배정합니다. 이미 이 이름을 쓴 적이 없다면 그대로 반환합니다.
    """
    if not requested_name:
        return requested_name
    existing = set(_all_usernames(dataset_dir))
    if requested_name not in existing:
        return requested_name
    n = 1
    while f"{requested_name}-{n}" in existing:
        n += 1
    return f"{requested_name}-{n}"


def list_user_sessions(dataset_dir: Path) -> list[str]:
    """metadata.csv에 기록된 고유한 사용자(히스토리) 이름 목록을 등장 순서대로 반환합니다."""
    seen: list[str] = []
    for name in _all_usernames(dataset_dir):
        if name not in seen:
            seen.append(name)
    return seen


def delete_user_session(dataset_dir: Path, username: str) -> int:
    """특정 사용자(히스토리) 이름으로 태그된 모든 세그먼트(wav 파일 + metadata.csv 행)를 삭제합니다.

    삭제한 행 수를 반환합니다. 되돌릴 수 없으므로 호출 전 확인 UI가 필요합니다.
    """
    csv_path = dataset_dir / METADATA_FILENAME
    if not csv_path.exists() or not username:
        return 0
    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        rows = list(reader)
    if "사용자" not in fieldnames:
        return 0

    keep_rows = [row for row in rows if row.get("사용자") != username]
    removed_rows = [row for row in rows if row.get("사용자") == username]
    if not removed_rows:
        return 0

    for row in removed_rows:
        wav_path = dataset_dir / row["파일명"]
        if wav_path.exists():
            wav_path.unlink()

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(keep_rows)
    return len(removed_rows)


def count_value_usage(dataset_dir: Path, category_label: str, value) -> int:
    """metadata.csv에서 특정 카테고리 컬럼이 주어진 값과 일치하는 행 수를 셉니다 (라벨 삭제 전 고아 데이터 확인용)."""
    csv_path = dataset_dir / METADATA_FILENAME
    if not csv_path.exists():
        return 0
    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        if category_label not in (reader.fieldnames or []):
            return 0
        return sum(1 for row in reader if row.get(category_label) == str(value))


def read_metadata_row(dataset_dir: Path, filename: str) -> dict | None:
    """metadata.csv에서 특정 파일명에 해당하는 한 행을 딕셔너리로 반환합니다."""
    csv_path = dataset_dir / METADATA_FILENAME
    if not csv_path.exists():
        return None
    with open(csv_path, encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row.get("파일명") == filename:
                return row
    return None


def update_metadata_row(dataset_dir: Path, filename: str, updates: dict) -> None:
    """metadata.csv에서 특정 파일명에 해당하는 행의 값을 갱신합니다 (라벨 수정/검수 상태 변경용)."""
    csv_path = dataset_dir / METADATA_FILENAME
    if not csv_path.exists():
        raise ValueError("❌ metadata.csv가 없습니다.")

    with open(csv_path, encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        rows = list(reader)

    found = False
    for row in rows:
        if row.get("파일명") == filename:
            for key, value in updates.items():
                if key in row:
                    row[key] = value
            found = True
            break

    if not found:
        raise ValueError(f"❌ metadata.csv에서 파일을 찾을 수 없습니다: {filename}")

    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
