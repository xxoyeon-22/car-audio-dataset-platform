"""스펙트로그램 분석 페이지 - 저장된 세그먼트 1개를 골라 멜 스펙트로그램을 확인합니다."""

from __future__ import annotations

from pathlib import Path

import librosa
import librosa.display
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import soundfile as sf
import streamlit as st

from src.label_config import load_config
from src.segment_store import METADATA_FILENAME
from src.ui_theme import apply_theme

# 그래프의 한글 라벨(파형, 멜 스펙트로그램 등)이 깨지지 않도록 한글 폰트 지정
plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False

st.set_page_config(page_title="스펙트로그램 분석", page_icon="🎧", layout="centered")
apply_theme()

DATASET_DIR = Path(load_config().get("dataset_dir", "dataset"))

st.title("스펙트로그램 분석")
st.caption("저장된 세그먼트 하나를 선택해 파형과 멜 스펙트로그램을 확인합니다 (시각화 전용, 원본 파일에는 영향 없음).")

wav_files = sorted(DATASET_DIR.glob("*.wav"))
if not wav_files:
    st.info("아직 저장된 세그먼트가 없습니다. '구간 라벨링' 페이지에서 먼저 저장해주세요.")
    st.stop()

selected_name = st.selectbox("세그먼트 선택", [p.name for p in wav_files])
selected_path = DATASET_DIR / selected_name

samples, samplerate = sf.read(str(selected_path), dtype="float32", always_2d=True)
mono = samples.mean(axis=1)

st.audio(str(selected_path))

metadata_path = DATASET_DIR / METADATA_FILENAME
if metadata_path.exists():
    df = pd.read_csv(metadata_path, encoding="utf-8-sig")
    row = df[df["파일명"] == selected_name]
    if not row.empty:
        st.dataframe(row, use_container_width=True, hide_index=True)

n_mels = st.slider("Mel bin 수", 32, 256, 128, step=32)

mel_spec = librosa.feature.melspectrogram(y=mono, sr=samplerate, n_mels=n_mels)
mel_spec_db = librosa.power_to_db(mel_spec, ref=np.max)

fig, (ax_wave, ax_mel) = plt.subplots(2, 1, figsize=(8, 6), height_ratios=[1, 2])

ax_wave.plot(np.linspace(0, len(mono) / samplerate, len(mono)), mono, color="#2563EB", linewidth=0.6)
ax_wave.set_xlim(0, len(mono) / samplerate)
ax_wave.set_ylabel("Amplitude")
ax_wave.set_title(f"파형 - {selected_name}")

img = librosa.display.specshow(mel_spec_db, sr=samplerate, x_axis="time", y_axis="mel", ax=ax_mel, cmap="Blues")
fig.colorbar(img, ax=ax_mel, format="%+2.0f dB")
ax_mel.set_title("멜 스펙트로그램")

fig.tight_layout()
st.pyplot(fig)
