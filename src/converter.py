"""MP3 등 비-WAV 오디오 파일을 WAV로 자동 변환하는 모듈."""

from __future__ import annotations

import shutil
from pathlib import Path


def ensure_wav(audio_path: Path, work_dir: Path | None = None) -> Path:
    """입력 오디오 파일이 WAV가 아니면 WAV로 변환한 경로를 반환합니다.

    이미 WAV면 원본 경로를 그대로 반환합니다.
    MP3 변환은 ffmpeg가 설치되어 있어야 하며(pydub가 내부적으로 사용),
    채널 수와 샘플레이트는 원본 그대로 보존됩니다.

    Args:
        audio_path: 입력 오디오 파일 경로(.wav 또는 .mp3).
        work_dir: 변환된 WAV를 저장할 폴더. 지정하지 않으면 원본과 같은 폴더에 저장.

    Returns:
        처리에 사용할 WAV 파일 경로.
    """
    if not audio_path.exists():
        raise FileNotFoundError(f"❌ 오디오 파일을 찾을 수 없습니다. 경로를 확인해주세요: {audio_path}")

    suffix = audio_path.suffix.lower()
    if suffix == ".wav":
        return audio_path
    if suffix != ".mp3":
        raise ValueError(f"❌ 지원하지 않는 오디오 형식입니다: {suffix} (wav, mp3만 지원)")

    if shutil.which("ffmpeg") is None:
        raise RuntimeError(
            "❌ MP3를 WAV로 변환하려면 ffmpeg가 필요합니다. "
            "https://ffmpeg.org/download.html 에서 설치한 뒤 PATH에 추가하고 다시 시도해주세요."
        )

    from pydub import AudioSegment  # ffmpeg 확인 후에만 임포트(불필요한 의존성 오류 방지)

    audio = AudioSegment.from_mp3(str(audio_path))
    out_dir = work_dir or audio_path.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{audio_path.stem}.wav"
    audio.export(str(out_path), format="wav")
    print(f"🔄 MP3를 WAV로 변환했습니다: {audio_path.name} → {out_path.name}")
    return out_path
