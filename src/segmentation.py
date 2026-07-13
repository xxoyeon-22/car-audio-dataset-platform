"""구간(Region) 리스트에 대한 순수 계산 유틸리티 (Streamlit 비의존)."""

from __future__ import annotations

import math


def generate_grid_regions(duration_sec: float, interval_sec: float) -> list[tuple[float, float]]:
    """오디오 전체 길이를 interval_sec 간격으로 균등하게 나눈 구간 목록을 반환합니다.

    마지막 구간은 duration_sec에서 잘리므로 interval_sec보다 짧을 수 있습니다.
    """
    if interval_sec <= 0:
        raise ValueError(f"❌ 분할 간격은 0보다 커야 합니다: {interval_sec}")
    if duration_sec <= 0:
        return []

    count = math.ceil(duration_sec / interval_sec)
    return [(i * interval_sec, min((i + 1) * interval_sec, duration_sec)) for i in range(count)]


def region_signature(regions: list[dict]) -> list[tuple[float, float]]:
    """구간 리스트를 (반올림된 시작, 끝) 튜플의 정렬된 리스트로 변환해 비교 가능하게 만듭니다."""
    return sorted((round(r["start"], 3), round(r["end"], 3)) for r in regions)
