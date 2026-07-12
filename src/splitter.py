"""WAV 파일을 사용자 지정 초 단위로 분할하는 모듈."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import numpy as np
import soundfile as sf

LastChunkMode = Literal["discard", "pad", "keep"]


def split_wav(
    wav_path: Path,
    segment_seconds: float,
    last_chunk_mode: LastChunkMode = "discard",
) -> list[np.ndarray]:
    """WAV 파일을 사용자가 지정한 초 단위로 분할합니다.

    원본 샘플레이트와 채널 수(모노/스테레오/멀티채널)를 그대로 유지합니다.
    음원 위치 추정용 데이터셋이므로 채널 정보를 절대 손실하지 않습니다
    (soundfile을 스트리밍으로 읽어 대용량 파일도 메모리 효율적으로 처리).

    Args:
        wav_path: 분할할 WAV 파일 경로.
        segment_seconds: 분할 단위(초). 고정값 없이 항상 사용자가 지정.
        last_chunk_mode: 마지막 조각이 지정 초 미만일 때 처리 방식.
            "discard"(버리기, 기본값) / "pad"(무음 패딩) / "keep"(그대로 저장)

    Returns:
        분할된 오디오 조각(numpy 배열) 리스트. 각 배열의 shape은 (samples, channels).
    """
    if segment_seconds <= 0:
        raise ValueError(f"❌ 분할 초는 0보다 커야 합니다: {segment_seconds}")
    if not wav_path.exists():
        raise FileNotFoundError(f"❌ WAV 파일을 찾을 수 없습니다. 경로를 확인해주세요: {wav_path}")

    with sf.SoundFile(str(wav_path)) as f:
        samplerate = f.samplerate
        segment_samples = int(segment_seconds * samplerate)

        chunks: list[np.ndarray] = []
        while True:
            data = f.read(segment_samples, dtype="float32", always_2d=True)
            if len(data) == 0:
                break
            if len(data) < segment_samples:
                if last_chunk_mode == "discard":
                    break
                if last_chunk_mode == "pad":
                    pad_width = segment_samples - len(data)
                    data = np.pad(data, ((0, pad_width), (0, 0)), mode="constant")
                # "keep"인 경우 짧은 길이 그대로 저장
            chunks.append(data)

    return chunks


def get_audio_info(wav_path: Path) -> tuple[int, int]:
    """WAV 파일의 샘플레이트와 채널 수를 반환합니다."""
    if not wav_path.exists():
        raise FileNotFoundError(f"❌ WAV 파일을 찾을 수 없습니다. 경로를 확인해주세요: {wav_path}")
    with sf.SoundFile(str(wav_path)) as f:
        return f.samplerate, f.channels
