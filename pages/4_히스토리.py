"""히스토리 페이지 - 사용자 이름으로 태그된 저장 기록을 목록으로 보여줍니다.

저장 위치는 모든 사용자가 공유하는 하나의 폴더이며(홈 화면에서 지정), 사용자 이름은
그 폴더의 metadata.csv에서 "누가 저장했는지"를 구분하는 태그로만 쓰입니다. 계정 시스템이
아니므로 같은 이름을 여러 사람이 쓸 수 있는데, 그런 경우 히스토리가 섞이지 않도록 새 세션마다
겹치지 않는 이름('이름-1', '이름-2'...)이 자동으로 배정됩니다(`src/user_state.get_session_username`).
이 페이지의 히스토리 목록은 사용자 이름을 입력하지 않아도 누구나 볼 수 있습니다.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from src.auth import require_password
from src.label_config import load_config
from src.segment_store import (
    METADATA_FILENAME,
    category_columns,
    delete_user_session,
    list_user_sessions,
)
from src.ui_theme import apply_theme

st.set_page_config(page_title="히스토리", page_icon="🎧", layout="wide")
apply_theme()
require_password()

st.title("히스토리")
st.caption(
    "사용자 이름별로 태그되어 저장된 세그먼트 기록입니다. 이름을 입력하지 않아도 누구나 목록을 "
    "볼 수 있습니다. 같은 이름이 이미 있으면 새 세션은 자동으로 '이름-1', '이름-2'처럼 구분됩니다."
)

presets = load_config()
DATASET_DIR = Path(presets.get("dataset_dir", "dataset"))
st.caption(f"저장 위치: `{DATASET_DIR}` (공유) — 홈 화면에서 바꿀 수 있습니다.")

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

sessions = list_user_sessions(DATASET_DIR)
if not sessions:
    st.info("아직 사용자 이름으로 태그되어 저장된 세그먼트가 없습니다. 홈에서 이름을 입력한 뒤 저장해보세요.")
    st.stop()

st.markdown(f"#### 히스토리 목록 ({len(sessions)}개)")
current_session = st.session_state.get("session_username", "")
default_index = sessions.index(current_session) if current_session in sessions else 0
selected = st.selectbox("확인할 히스토리 선택", sessions, index=default_index)

my_df = df[df["사용자"] == selected]
if "생성일시" in my_df.columns:
    my_df = my_df.sort_values("생성일시", ascending=False)

total_seconds = pd.to_numeric(my_df.get("구간초"), errors="coerce").fillna(0).sum()
m1, m2, m3 = st.columns(3)
m1.metric("총 파일 수", f"{len(my_df)}개")
m2.metric("총 재생 시간", f"{total_seconds:.1f}초")
m3.metric("라벨 조합 수", f"{my_df['라벨코드'].nunique()}개" if "라벨코드" in my_df.columns else "-")

cat_cols = category_columns(list(df.columns))
display_cols = [c for c in ["파일명", "생성일시", *cat_cols, "검수상태", "구간초"] if c in my_df.columns]

st.markdown(f"#### '{selected}' 저장 기록")
st.dataframe(my_df[display_cols], use_container_width=True, hide_index=True)

st.download_button(
    "⬇️ 이 히스토리 CSV 다운로드",
    data=my_df.to_csv(index=False).encode("utf-8-sig"),
    file_name=f"{selected}_history.csv",
    mime="text/csv",
    use_container_width=True,
)

delete_confirm_key = f"confirm_delete_history_{selected}"
if st.session_state.get(delete_confirm_key):
    st.warning(
        f"⚠️ '{selected}' 이름으로 저장된 wav 파일 {len(my_df)}개와 metadata.csv 행이 모두 영구히 삭제됩니다. "
        "되돌릴 수 없습니다."
    )
    yes_col, no_col = st.columns(2)
    with yes_col:
        if st.button("정말 히스토리 삭제", use_container_width=True):
            removed = delete_user_session(DATASET_DIR, selected)
            st.session_state.pop(delete_confirm_key, None)
            st.success(f"✅ '{selected}' 히스토리 {removed}개 세그먼트를 삭제했습니다.")
            st.rerun()
    with no_col:
        if st.button("취소", use_container_width=True):
            st.session_state.pop(delete_confirm_key, None)
            st.rerun()
else:
    if st.button(f"🗑 '{selected}' 히스토리 삭제", use_container_width=True):
        st.session_state[delete_confirm_key] = True
        st.rerun()
