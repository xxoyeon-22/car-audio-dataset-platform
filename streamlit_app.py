"""자동차 위치 오디오 데이터셋 구축 플랫폼 - Streamlit UI.

실행:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from src.converter import ensure_wav
from src.labeler import CAR_TYPES, PLACES, Label, append_metadata, next_sequence_number, save_segment
from src.splitter import get_audio_info, split_wav
from src.stats import compute_summary

DATASET_DIR = Path("dataset")
LAST_CHUNK_LABELS = {"버리기": "discard", "무음 패딩": "pad", "그대로 저장": "keep"}

st.set_page_config(page_title="자동차 위치 오디오 데이터셋 구축", page_icon="🚗", layout="centered")

st.markdown(
    """
    <style>
    h1, h2, h3 { color: #1E3A8A; }
    div[data-testid="stMetric"] {
        background-color: #EFF6FF;
        border: 1px solid #DBEAFE;
        border-radius: 12px;
        padding: 1rem;
    }
    section[data-testid="stSidebar"] {
        background-color: #F8FAFC;
        border-right: 1px solid #E2E8F0;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

if "distance_options" not in st.session_state:
    st.session_state.distance_options = []
if "last_new_count" not in st.session_state:
    st.session_state.last_new_count = 0

st.title("🚗 자동차 위치 오디오 데이터셋 구축 플랫폼")
st.caption("WAV/MP3 파일을 지정한 초 단위로 분할하고 방향·거리·차종·장소 라벨을 붙여 데이터셋을 만듭니다.")

with st.sidebar:
    st.header("거리 값 등록")
    st.caption("이번 세션에서 사용할 거리 값(미터)을 쉼표로 구분해 입력하세요.")
    distance_text = st.text_input("거리 목록(m)", placeholder="예: 3.5, 5, 10")
    if st.button("등록", use_container_width=True):
        try:
            values = [float(v.strip()) for v in distance_text.split(",") if v.strip()]
            if not values:
                raise ValueError
            st.session_state.distance_options = values
            st.success(f"거리 값 {len(values)}개 등록됨: {values}")
        except ValueError:
            st.error("❌ 거리 값은 쉼표로 구분된 숫자로 입력해주세요 (예: 3.5, 5, 10)")

st.subheader("1. 입력 파일")
uploaded_file = st.file_uploader("WAV 또는 MP3 파일 업로드", type=["wav", "mp3"])

st.subheader("2. 라벨 설정")
col1, col2 = st.columns(2)
with col1:
    direction = st.text_input("방향", placeholder="예: 정면, 45도")
    car_type = st.selectbox("차종", CAR_TYPES)
with col2:
    has_distances = bool(st.session_state.distance_options)
    distance = st.selectbox(
        "거리(m)",
        st.session_state.distance_options or ["사이드바에서 거리 값을 먼저 등록하세요"],
        disabled=not has_distances,
    )
    place = st.selectbox("장소", PLACES)

seconds = st.number_input("분할 초", min_value=0.1, value=5.0, step=0.5)
last_chunk_label = st.radio("마지막 조각 처리", list(LAST_CHUNK_LABELS.keys()), horizontal=True)

run_clicked = st.button("분할 및 라벨링 실행", type="primary", use_container_width=True)

if run_clicked:
    if uploaded_file is None:
        st.error("❌ 먼저 WAV 또는 MP3 파일을 업로드해주세요.")
    elif not has_distances:
        st.error("❌ 사이드바에서 거리 값을 먼저 등록해주세요.")
    else:
        try:
            with tempfile.TemporaryDirectory() as tmp_dir:
                tmp_path = Path(tmp_dir) / uploaded_file.name
                tmp_path.write_bytes(uploaded_file.getvalue())

                wav_path = ensure_wav(tmp_path)
                label = Label(direction, float(distance), car_type, place)

                samplerate, channels = get_audio_info(wav_path)
                segments = split_wav(wav_path, seconds, last_chunk_mode=LAST_CHUNK_LABELS[last_chunk_label])

                if not segments:
                    st.warning("⚠️ 분할된 조각이 없습니다. 분할 초와 마지막 조각 처리 방식을 확인해주세요.")
                else:
                    DATASET_DIR.mkdir(exist_ok=True)
                    start_sequence = next_sequence_number(DATASET_DIR, label)

                    progress = st.progress(0.0, text="분할 및 저장 중...")
                    for i, segment in enumerate(segments):
                        out_path = save_segment(segment, samplerate, DATASET_DIR, label, start_sequence + i)
                        start = i * seconds
                        end = start + seconds
                        source_range = (
                            f"{int(start // 60)}:{int(start % 60):02d}~{int(end // 60)}:{int(end % 60):02d}"
                        )
                        append_metadata(
                            DATASET_DIR, out_path.name, label, uploaded_file.name, source_range,
                            seconds, samplerate, channels,
                        )
                        progress.progress((i + 1) / len(segments), text=f"분할 및 저장 중... ({i + 1}/{len(segments)})")

                    st.session_state.last_new_count = len(segments)
                    st.success(f"✅ {len(segments)}개 조각을 저장했습니다: {label.combo_name}")
        except (ValueError, RuntimeError, FileNotFoundError) as e:
            st.error(str(e))

st.subheader("3. 데이터셋 현황")
summary = compute_summary(DATASET_DIR, new_file_count=st.session_state.last_new_count)

m1, m2, m3 = st.columns(3)
m1.metric("전체 파일 수", f"{summary['total_files']}개")
m2.metric("총 재생 시간", summary["total_duration_text"])
m3.metric("이번에 생성된 파일", f"{summary['new_file_count']}개")

if summary["combo_counts"]:
    combo_df = pd.DataFrame(
        {"라벨 조합": list(summary["combo_counts"].keys()), "파일 수": list(summary["combo_counts"].values())}
    )
    st.dataframe(combo_df, use_container_width=True, hide_index=True)
else:
    st.info("아직 생성된 데이터가 없습니다.")

csv_path = DATASET_DIR / "dataset_labels.csv"
if csv_path.exists():
    st.download_button(
        "메타데이터 CSV 다운로드",
        data=csv_path.read_bytes(),
        file_name="dataset_labels.csv",
        mime="text/csv",
        use_container_width=True,
    )
