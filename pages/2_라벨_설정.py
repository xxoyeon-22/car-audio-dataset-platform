"""라벨 설정 페이지 - 방향/거리/차종/장소 프리셋(표시값+코드)을 한 곳에서 통합 관리합니다."""

from __future__ import annotations

import streamlit as st

from src.app_state import refresh_label_presets
from src.label_config import CATEGORY_LABELS, add_value, remove_value, set_use_underscore
from src.ui_theme import apply_theme

st.set_page_config(page_title="라벨 설정", page_icon="🎧", layout="centered")
apply_theme()

st.title("라벨 설정")
st.caption(
    "여기서 등록한 값들이 '구간 라벨링' 페이지의 방향·거리·차종·장소 드롭다운에 그대로 나타납니다. "
    "각 값에는 파일명에 쓰일 코드를 함께 정합니다 (예: 차종 \"현대\" → 코드 \"H\")."
)

presets = refresh_label_presets()

use_underscore = st.checkbox(
    "코드를 조합할 때 언더바(_)로 구분", value=presets["use_underscore"],
    help="켜면 H_3.5m_F_D_001.wav, 끄면 H3.5mFD001.wav 형태로 저장됩니다.",
)
if use_underscore != presets["use_underscore"]:
    set_use_underscore(use_underscore)
    refresh_label_presets()
    st.rerun()

st.divider()

for category, label in CATEGORY_LABELS.items():
    st.subheader(label)
    items = presets[category]

    cols = st.columns(3)
    for i, item in enumerate(items):
        with cols[i % 3]:
            st.markdown(f"**{item['value']}** → `{item['code']}`")
            if st.button("삭제", key=f"remove_{category}_{item['value']}", use_container_width=True):
                try:
                    remove_value(category, item["value"])
                    refresh_label_presets()
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))

    with st.form(key=f"add_{category}", clear_on_submit=True):
        c1, c2 = st.columns(2)
        with c1:
            new_value = st.text_input(f"새 {label} 값", key=f"input_value_{category}")
        with c2:
            new_code = st.text_input("파일명 코드", key=f"input_code_{category}", placeholder="예: H")
        submitted = st.form_submit_button("추가")
        if submitted:
            try:
                add_value(category, new_value, new_code)
                refresh_label_presets()
                st.rerun()
            except ValueError as e:
                st.error(str(e))

    st.divider()
