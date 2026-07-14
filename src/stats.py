"""데이터셋 통계 계산/출력 모듈."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import TypedDict

from src.segment_store import METADATA_FILENAME, category_columns


class SummaryData(TypedDict):
    new_file_count: int
    total_files: int
    total_seconds: float
    total_duration_text: str
    combo_counts: dict[str, int]
    category_distributions: dict[str, dict[str, int]]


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

    metadata.csv의 실제 헤더를 기준으로 라벨 카테고리 컬럼을 판단하므로(고정 4개가 아님),
    카테고리를 추가/삭제/이름변경한 뒤에도 예전에 저장된 metadata.csv를 안전하게 읽습니다.
    """
    csv_path = dataset_dir / METADATA_FILENAME
    combo_counts: dict[str, int] = {}
    category_distributions: dict[str, dict[str, int]] = {}
    total_seconds = 0.0

    if csv_path.exists():
        with open(csv_path, encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            cat_cols = category_columns(reader.fieldnames or [])
            for row in reader:
                combo = "_".join(str(row[c]) for c in cat_cols)
                combo_counts[combo] = combo_counts.get(combo, 0) + 1
                total_seconds += float(row["구간초"])
                for c in cat_cols:
                    dist = category_distributions.setdefault(c, {})
                    dist[row[c]] = dist.get(row[c], 0) + 1

    total_files = sum(combo_counts.values())
    return {
        "new_file_count": new_file_count,
        "total_files": total_files,
        "total_seconds": total_seconds,
        "total_duration_text": _format_duration(total_seconds),
        "combo_counts": combo_counts,
        "category_distributions": category_distributions,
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
