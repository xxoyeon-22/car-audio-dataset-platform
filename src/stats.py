"""데이터셋 통계 요약 계산/출력 모듈."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import TypedDict

from src.labeler import CSV_FILENAME


class SummaryData(TypedDict):
    new_file_count: int
    total_files: int
    total_seconds: float
    total_duration_text: str
    combo_counts: dict[str, int]


def _format_duration(total_seconds: float) -> str:
    """초 단위 시간을 'N시간 N분 N초' 형태의 한국어 문자열로 변환합니다."""
    rounded = int(round(total_seconds))
    hours, remainder = divmod(rounded, 3600)
    minutes, seconds = divmod(remainder, 60)
    parts = []
    if hours:
        parts.append(f"{hours}시간")
    if hours or minutes:
        parts.append(f"{minutes}분")
    parts.append(f"{seconds}초")
    return " ".join(parts)


def compute_summary(dataset_dir: Path, new_file_count: int) -> SummaryData:
    """데이터셋 현황을 계산합니다.

    방향/거리가 자유값이라 조합 총수가 고정되어 있지 않으므로,
    실제로 존재하는 라벨 조합만 집계합니다.
    """
    csv_path = dataset_dir / CSV_FILENAME
    combo_counts: dict[str, int] = {}
    total_seconds = 0.0

    if csv_path.exists():
        with open(csv_path, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                combo = Path(row["파일명"]).stem.rsplit("_", 1)[0]
                combo_counts[combo] = combo_counts.get(combo, 0) + 1
                total_seconds += float(row["구간초"])

    return {
        "new_file_count": new_file_count,
        "total_files": sum(combo_counts.values()),
        "total_seconds": total_seconds,
        "total_duration_text": _format_duration(total_seconds),
        "combo_counts": combo_counts,
    }


def print_summary(dataset_dir: Path, new_file_count: int) -> None:
    """분할/라벨링 작업 후 데이터셋 현황을 한국어로 출력합니다."""
    data = compute_summary(dataset_dir, new_file_count)

    print("=" * 30)
    print("📊 데이터셋 현황 요약")
    print("=" * 30)
    print(f"✅ 이번에 생성된 파일: {data['new_file_count']}개")
    print(f"📁 전체 파일 수: {data['total_files']}개")
    print(f"⏱️ 총 재생 시간: {data['total_duration_text']}")
    print("-" * 30)
    print("라벨 조합별 분포:")
    for combo, count in data["combo_counts"].items():
        print(f"  {combo} : {count}개")
    print("=" * 30)
