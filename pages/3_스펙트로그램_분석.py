"""스펙트로그램 분석 페이지 - 저장된 세그먼트 1개를 골라 확인하고 검수 상태/라벨을 관리합니다."""

from __future__ import annotations

from pathlib import Path

import librosa
import librosa.display
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import soundfile as sf
import streamlit as st

from src.auth import require_password
from src.label_config import load_config
from src.segment_store import REVIEW_STATUSES, read_metadata_row, update_metadata_row
from src.ui_theme import apply_theme

# 그래프의 한글 라벨(파형, 멜 스펙트로그램 등)이 깨지지 않도록 한글 폰트 지정.
# 서버 OS마다 설치된 한글 폰트가 다르므로(Windows="Malgun Gothic", 클라우드 리눅스는
# packages.txt로 설치한 fonts-nanum의 "NanumGothic" 등) 실제 설치된 폰트 중 첫 번째로
# 찾아지는 것을 씀 — 하나도 없으면 조용히 기본 폰트로 남아 한글이 깨질 수 있음(경고 없음).
_KOREAN_FONT_CANDIDATES = ["Malgun Gothic", "AppleGothic", "NanumGothic", "Noto Sans CJK KR", "Noto Sans KR"]
_installed_fonts = {f.name for f in fm.fontManager.ttflist}
_korean_font = next((name for name in _KOREAN_FONT_CANDIDATES if name in _installed_fonts), None)
if _korean_font:
    plt.rcParams["font.family"] = _korean_font
plt.rcParams["axes.unicode_minus"] = False

st.set_page_config(page_title="스펙트로그램 분석", page_icon="🎧", layout="wide")
apply_theme()
require_password()

presets = load_config()
DATASET_DIR = Path(presets.get("dataset_dir", "dataset"))

st.title("스펙트로그램 분석")
st.caption(
    "저장된 세그먼트 하나를 선택해 파형과 멜 스펙트로그램을 확인하고, 검수 상태를 기록하거나 "
    "라벨이 잘못됐으면 바로 고칠 수 있습니다 (시각화는 전용, 원본 파일 자체는 바뀌지 않음)."
)

wav_files = sorted(DATASET_DIR.glob("*.wav"))
if not wav_files:
    st.info("아직 저장된 세그먼트가 없습니다. '구간 라벨링' 페이지에서 먼저 저장해주세요.")
    st.stop()

left_col, right_col = st.columns([1, 2])

with left_col:
    selected_name = st.selectbox("세그먼트 선택", [p.name for p in wav_files])
    selected_path = DATASET_DIR / selected_name

    samples, samplerate = sf.read(str(selected_path), dtype="float32", always_2d=True)
    mono = samples.mean(axis=1)

    st.audio(str(selected_path))

    row = read_metadata_row(DATASET_DIR, selected_name)
    if row:
        st.dataframe(pd.DataFrame([row]).astype(str).T, use_container_width=True)

        st.markdown("#### 검수 상태")
        current_status = row.get("검수상태") or REVIEW_STATUSES[0]
        status_index = REVIEW_STATUSES.index(current_status) if current_status in REVIEW_STATUSES else 0
        new_status = st.selectbox("상태", REVIEW_STATUSES, index=status_index, key=f"status_{selected_name}")
        if new_status != current_status:
            update_metadata_row(DATASET_DIR, selected_name, {"검수상태": new_status})
            st.success(f"✅ 검수 상태를 '{new_status}'(으)로 변경했습니다.")
            st.rerun()

        with st.expander("✏️ 라벨 수정"):
            st.caption("파일명은 그대로 유지되고 metadata.csv의 값만 바뀝니다 (metadata.csv가 항상 정답입니다).")
            edited_values: dict[str, object] = {}
            for cat in presets["categories"]:
                col_label = cat["label"]
                current_raw = row.get(col_label, "")
                widget_key = f"edit_{selected_name}_{cat['key']}"

                if cat["open_ended"]:
                    if cat["numeric"]:
                        try:
                            default_val = float(current_raw)
                        except (TypeError, ValueError):
                            default_val = 0.0
                        edited_values[col_label] = st.number_input(
                            col_label, value=default_val, step=0.1, key=widget_key
                        )
                    else:
                        edited_values[col_label] = st.text_input(col_label, value=current_raw, key=widget_key)
                    continue

                options = [item["value"] for item in cat["items"]]
                if cat["numeric"]:
                    try:
                        current_value = float(current_raw)
                    except (TypeError, ValueError):
                        current_value = None
                else:
                    current_value = current_raw

                display_options = list(options)
                if current_value is not None and current_value not in display_options:
                    display_options = [current_value, *display_options]
                idx = display_options.index(current_value) if current_value in display_options else 0
                edited_values[col_label] = st.selectbox(col_label, display_options, index=idx, key=widget_key)

            if st.button("라벨 수정 저장", type="primary", use_container_width=True):
                update_metadata_row(DATASET_DIR, selected_name, edited_values)
                st.success("✅ 라벨을 수정했습니다.")
                st.rerun()

with right_col:
    n_mels = st.slider("Mel bin 수", 32, 256, 128, step=32)

    mel_spec = librosa.feature.melspectrogram(y=mono, sr=samplerate, n_mels=n_mels)
    mel_spec_db = librosa.power_to_db(mel_spec, ref=np.max)

    fig, (ax_wave, ax_mel) = plt.subplots(2, 1, figsize=(7, 5.5), height_ratios=[1, 2])

    ax_wave.plot(np.linspace(0, len(mono) / samplerate, len(mono)), mono, color="#2563EB", linewidth=0.6)
    ax_wave.set_xlim(0, len(mono) / samplerate)
    ax_wave.set_ylabel("Amplitude")
    ax_wave.set_title(f"파형 - {selected_name}")

    img = librosa.display.specshow(mel_spec_db, sr=samplerate, x_axis="time", y_axis="mel", ax=ax_mel, cmap="Blues")
    fig.colorbar(img, ax=ax_mel, format="%+2.0f dB")
    ax_mel.set_title("멜 스펙트로그램")

    fig.tight_layout()
    st.pyplot(fig)
