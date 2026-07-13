"""pydub 기반 무음 구간 자동 감지(VAD) 모듈.

자동차 엔진음처럼 넓은 주파수 대역의 소리가 대상이므로 음성 전용 VAD 모델 대신,
dBFS 임계값 + 최소 무음 길이 기반의 `pydub.silence.detect_nonsilent`를 사용합니다.
"""

from __future__ import annotations

import numpy as np
from pydub import AudioSegment
from pydub.silence import detect_nonsilent


def _to_audio_segment(samples: np.ndarray, samplerate: int) -> AudioSegment:
    """float32(-1~1) numpy 배열을 pydub AudioSegment(16bit PCM)로 변환합니다."""
    channels = samples.shape[1] if samples.ndim == 2 else 1
    int16_samples = np.clip(samples * 32767, -32768, 32767).astype(np.int16)
    return AudioSegment(
        int16_samples.tobytes(), frame_rate=samplerate, sample_width=2, channels=channels
    )


def detect_active_regions(
    samples: np.ndarray,
    samplerate: int,
    threshold_db: float = -40.0,
    min_silence_len_ms: int = 300,
    keep_silence_ms: int = 100,
) -> list[tuple[float, float]]:
    """소리가 있는(무음이 아닌) 구간의 (시작초, 끝초) 목록을 반환합니다.

    Args:
        samples: (frames, channels) 또는 (frames,) 형태의 오디오 샘플.
        samplerate: 샘플레이트(Hz).
        threshold_db: 이 값(dBFS)보다 조용하면 무음으로 판단.
        min_silence_len_ms: 이 길이(ms) 이상 조용해야 무음 구간으로 인정 (Min Silence Length).
        keep_silence_ms: 감지된 구간 앞뒤로 남길 여백(ms) (Keep Silence).

    Returns:
        (시작초, 끝초) 튜플의 리스트. 여백 적용 후 겹치는 구간은 병합됨.
    """
    audio = _to_audio_segment(samples, samplerate)
    nonsilent_ranges = detect_nonsilent(
        audio, min_silence_len=int(min_silence_len_ms), silence_thresh=threshold_db, seek_step=1
    )

    duration_ms = len(audio)
    padded = [
        (max(0, start_ms - keep_silence_ms), min(duration_ms, end_ms + keep_silence_ms))
        for start_ms, end_ms in nonsilent_ranges
    ]

    merged: list[tuple[int, int]] = []
    for start_ms, end_ms in padded:
        if merged and start_ms <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end_ms))
        else:
            merged.append((start_ms, end_ms))

    return [(s / 1000, e / 1000) for s, e in merged]
