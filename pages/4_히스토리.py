"""히스토리 페이지 - 사용자 이름(ID)으로 태그된, 예전에 저장했던 세그먼트 목록을 다시 보여줍니다.

저장 위치는 모든 사용자가 공유하는 하나의 폴더이며(구간 라벨링 페이지에서 지정), 사용자 이름은
그 폴더의 metadata.csv에서 "누가 저장했는지"를 구분하는 태그로만 쓰입니다.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.auth import require_password
from src.label_config import load_config
from src.segment_store import METADATA_FILENAME, category_columns
from src.ui_theme import apply_theme
from src.user_state import get_username

st.set_page_config(page_title="히스토리", page_icon="🎧", layout="wide")
apply_theme()
require_password()

st.title("히스토리")
st.caption(
    "사용자 이름으로 태그되어 저장된 세그먼트를 다시 확인합니다 (최근 저장 순). "
    "저장 위치는 모든 사용자가 공유하며, 여기서는 그중 내 이름으로 저장한 것만 걸러서 보여줍니다."
)

username = get_username()
if not username:
    st.info(
        "사용자 이름을 입력하지 않으셨습니다. 왼쪽 사이드바에서 '자동차 위치 오디오 데이터셋 구축 플랫폼'(홈)으로 "
        "이동해 이름을 입력하면 그 이름으로 저장했던 히스토리를 여기서 볼 수 있습니다."
    )
    st.stop()

presets = load_config()
DATASET_DIR = Path(presets.get("dataset_dir", "dataset"))
st.caption(f"현재 사용자: **{username}** (저장 위치: `{DATASET_DIR}`, 공유)")

metadata_path = DATASET_DIR / METADATA_FILENAME
if not metadata_path.exists():
    st.info(f"저장 위치 '{DATASET_DIR}'에 아직 저장된 세그먼트가 없습니다. '구간 라벨링' 페이지에서 먼저 저장해보세요.")
    st.stop()

df = pd.read_csv(metadata_path, encoding="utf-8-sig", dtype=str)
if "사용자" not in df.columns:
    st.warning(
        "⚠️ 이 폴더의 metadata.csv에는 아직 '사용자' 정보가 없습니다 (사용자 이름 기능을 추가하기 전에 "
        "저장된 예전 데이터). 앞으로 이 이름으로 저장하는 세그먼트부터 히스토리에 나타납니다."
    )
    st.stop()

my_df = df[df["사용자"] == username]
if my_df.empty:
    st.info(f"'{username}'님이 저장한 히스토리가 아직 없습니다. '구간 라벨링' 페이지에서 이 이름으로 저장해보세요.")
    st.stop()

if "생성일시" in my_df.columns:
    my_df = my_df.sort_values("생성일시", ascending=False)

total_seconds = pd.to_numeric(my_df.get("구간초"), errors="coerce").fillna(0).sum()
m1, m2, m3 = st.columns(3)
m1.metric("총 파일 수", f"{len(my_df)}개")
m2.metric("총 재생 시간", f"{total_seconds:.1f}초")
m3.metric("라벨 조합 수", f"{my_df['라벨코드'].nunique()}개" if "라벨코드" in my_df.columns else "-")

cat_cols = category_columns(list(df.columns))
display_cols = [c for c in ["파일명", "생성일시", *cat_cols, "검수상태", "구간초"] if c in my_df.columns]

st.markdown("#### 저장 기록")
st.dataframe(my_df[display_cols], use_container_width=True, hide_index=True)

st.download_button(
    "내 히스토리 CSV 다운로드",
    data=my_df.to_csv(index=False).encode("utf-8-sig"),
    file_name=f"{username}_history.csv",
    mime="text/csv",
    use_container_width=True,
)
