"""자동차 위치 오디오 데이터셋 구축 플랫폼 - 홈.

실행:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.label_config import load_config
from src.segment_store import METADATA_FILENAME
from src.stats import compute_summary
from src.ui_theme import apply_theme

st.set_page_config(page_title="자동차 위치 오디오 데이터셋 구축 플랫폼", page_icon="🎧", layout="centered")
apply_theme()

DATASET_DIR = Path(load_config().get("dataset_dir", "dataset"))

st.markdown(
    '<h1 style="white-space:nowrap; font-size:clamp(1.1rem, 4vw, 2.25rem); '
    'margin-bottom:0.2rem;">자동차 위치 오디오 데이터셋 구축 플랫폼</h1>',
    unsafe_allow_html=True,
)
st.markdown(
    '<p style="color:#64748B; font-size:0.8rem; letter-spacing:0.08em; margin-top:0; margin-bottom:0.8rem;">'
    'Built by <span style="color:#2563EB; font-weight:600;">AURA LAB</span></p>',
    unsafe_allow_html=True,
)
st.caption("음원 위치 추정(Sound Source Localization) 모델 학습용 데이터셋을 만듭니다.")

st.markdown("### 사용 방법")
st.markdown(
    """
    왼쪽 사이드바에서 원하는 작업 페이지로 이동하세요.

    - **구간 라벨링** — 방향·거리·차종·장소로 이루어진 "현재 라벨(브러시)"을 먼저 고른 뒤, 그 라벨을
      드래그 / N초 그리드 분할 / 무음 구간 자동 감지(VAD)로 만든 구간에 칠합니다. 저장하면 라벨 코드를
      조합한 파일명(예: `H_3.5m_F_D_001.wav`) + `metadata.csv`로 기록되고, 실수하면 되돌리기(Undo)할 수
      있으며, 작업 결과는 zip으로 내보낼 수 있습니다.
    - **라벨 설정** — 방향·거리·차종·장소 프리셋(표시값 + 파일명 코드)과 언더바 사용 여부를 한 곳에서 관리합니다.
    - **스펙트로그램 분석** — 저장된 세그먼트 하나를 골라 파형과 멜 스펙트로그램을 확인합니다.
    """
)

st.divider()
st.subheader("전체 데이터셋 현황")

summary = compute_summary(DATASET_DIR, new_file_count=0)
m1, m2, m3 = st.columns(3)
m1.metric("전체 파일 수", f"{summary['total_files']}개")
m2.metric("총 재생 시간", summary["total_duration_text"])
m3.metric("라벨 조합 수", f"{len(summary['combo_counts'])}개")

if summary["combo_counts"]:
    combo_df = pd.DataFrame(
        {"라벨 조합": list(summary["combo_counts"].keys()), "파일 수": list(summary["combo_counts"].values())}
    )
    st.dataframe(combo_df, use_container_width=True, hide_index=True)

    metadata_path = DATASET_DIR / METADATA_FILENAME
    if metadata_path.exists():
        st.download_button(
            "전체 metadata.csv 다운로드",
            data=metadata_path.read_bytes(),
            file_name="metadata.csv",
            mime="text/csv",
            use_container_width=True,
        )
else:
    st.info("아직 생성된 데이터가 없습니다. 왼쪽 사이드바에서 작업을 시작해보세요.")
