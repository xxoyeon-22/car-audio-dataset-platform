"""Streamlit session_state를 통한 전역 상태 관리 헬퍼.

라벨 프리셋과 구간 라벨링 작업 상태를 한 곳에서 초기화/변경하도록 모아,
여러 페이지에서 session_state 키가 흩어지거나 서로 꼬이지 않게 합니다.
"""

from __future__ import annotations

import numpy as np
import streamlit as st

from src.label_config import load_config
from src.segment_store import SegmentLabel
from src.segmentation import region_signature


def get_label_presets() -> dict[str, list]:
    """라벨 프리셋을 세션 동안 캐싱해서 반환합니다 (불필요한 디스크 재조회 방지)."""
    if "label_presets" not in st.session_state:
        st.session_state.label_presets = load_config()
    return st.session_state.label_presets


def refresh_label_presets() -> dict[str, list]:
    """라벨 프리셋을 디스크에서 다시 읽어 세션 캐시를 갱신합니다 (설정 변경 직후 호출)."""
    st.session_state.label_presets = load_config()
    return st.session_state.label_presets


def has_segment_workspace() -> bool:
    """구간 라벨링 작업 상태(오디오 업로드 결과)가 초기화되어 있는지 확인합니다."""
    return "seg_samples" in st.session_state


def init_segment_workspace(
    source_name: str, samples: np.ndarray, samplerate: int, channels: int, audio_url: str
) -> None:
    """새 오디오 업로드 시 구간 라벨링 작업 상태를 초기화합니다."""
    st.session_state.seg_source_name = source_name
    st.session_state.seg_samples = samples
    st.session_state.seg_samplerate = samplerate
    st.session_state.seg_channels = channels
    st.session_state.seg_audio_url = audio_url
    st.session_state.seg_regions = []
    st.session_state.seg_region_labels = {}
    st.session_state.seg_confirmed_regions_sig = region_signature([])
    st.session_state.seg_edit_history = []
    st.session_state.seg_sync_token = 0
    st.session_state.seg_last_save = None


def push_region_history() -> None:
    """현재 구간 상태를 실행 취소 스택에 저장합니다 (최근 20개까지 유지)."""
    history = st.session_state.seg_edit_history
    history.append([dict(r) for r in st.session_state.seg_regions])
    st.session_state.seg_edit_history = history[-20:]


def apply_forced_regions(regions: list[dict]) -> None:
    """VAD/그리드 분할/전체 지우기 등, 파이썬 쪽에서 구간을 강제로 교체할 때 사용합니다.

    직전 상태를 실행 취소 스택에 남기고, 프론트엔드 컴포넌트에 강제로 재동기화되도록
    sync_token을 증가시킵니다.
    """
    push_region_history()
    st.session_state.seg_regions = regions
    st.session_state.seg_sync_token += 1


def _region_key(region: dict) -> tuple[float, float]:
    """구간을 (시작, 끝) 시그니처로 식별합니다.

    컴포넌트가 부여하는 id는 강제 동기화(그리드/VAD) 왕복 과정에서
    placeholder id -> 프론트엔드 실제 id로 바뀔 수 있어 라벨 매핑 키로 쓰기에 불안정합니다.
    반면 시작/끝 시간은 그 왕복 동안 값이 그대로 유지되므로 안정적인 키로 사용합니다.
    """
    return (round(region["start"], 3), round(region["end"], 3))


def get_region_label(region: dict) -> SegmentLabel | None:
    """구간에 지정된 라벨을 반환합니다 (없으면 None)."""
    return st.session_state.seg_region_labels.get(_region_key(region))


def paint_region_labels(regions: list[dict], label: SegmentLabel) -> None:
    """지정된 구간들에 라벨(현재 브러시)을 칠합니다."""
    labels = dict(st.session_state.seg_region_labels)
    for region in regions:
        labels[_region_key(region)] = label
    st.session_state.seg_region_labels = labels


def prune_region_labels(current_regions: list[dict]) -> None:
    """더 이상 존재하지 않는 구간에 대한 라벨을 정리합니다."""
    valid_keys = {_region_key(r) for r in current_regions}
    st.session_state.seg_region_labels = {
        k: v for k, v in st.session_state.seg_region_labels.items() if k in valid_keys
    }
