"""wavesurfer.js 파형/스펙트로그램 구간 선택기 커스텀 컴포넌트."""

from __future__ import annotations

import base64
from pathlib import Path

import streamlit.components.v1 as components

_COMPONENTS_DIR = Path(__file__).resolve().parent.parent / "components"

_waveform_component = components.declare_component(
    "waveform_regions", path=str(_COMPONENTS_DIR / "waveform")
)


def audio_bytes_to_data_url(audio_bytes: bytes, mime: str = "audio/wav") -> str:
    """오디오 바이트를 브라우저에서 바로 재생 가능한 data URL로 변환합니다."""
    encoded = base64.b64encode(audio_bytes).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def waveform_regions(
    audio_url: str,
    regions: list[dict] | None,
    sync_token: int,
    channels: int,
    key: str,
) -> dict:
    """파형+스펙트로그램을 그리고 드래그로 만든 구간 목록을 반환하는 컴포넌트.

    Args:
        audio_url: 재생할 오디오의 data URL.
        regions: 강제로 동기화할 구간 목록(예: VAD 결과, undo 복원). sync_token이
            바뀔 때만 실제로 반영됨. 사용자가 직접 드래그한 상태를 덮어쓰지 않으려면
            변경이 없을 때는 sync_token을 유지해야 함.
        sync_token: regions를 강제로 재동기화할 때마다 값을 바꿔야 하는 토큰.
        channels: 오디오 채널 수. 2 이상이면 채널별로 파형을 분리해서 표시함
            (마이크 배열 채널 간 신호를 육안으로 비교할 수 있도록).
        key: Streamlit 위젯 key.

    Returns:
        {"regions": [{"id": str, "start": float, "end": float}, ...]}
    """
    result = _waveform_component(
        audio_url=audio_url,
        regions=regions,
        sync_token=sync_token,
        channels=channels,
        key=key,
        default={"regions": []},
    )
    return result or {"regions": []}
