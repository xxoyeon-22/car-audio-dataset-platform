"""라벨 설정 페이지 - 라벨 카테고리(방향/거리/차종/장소 등)와 각 값(표시값+코드)을 통합 관리합니다."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from src.app_state import refresh_label_presets
from src.auth import require_password
from src.label_config import (
    add_category,
    add_value,
    import_config,
    remove_category,
    remove_value,
    set_use_underscore,
)
from src.segment_store import count_value_usage
from src.ui_theme import apply_theme

st.set_page_config(page_title="라벨 설정", page_icon="🎧", layout="centered")
apply_theme()
require_password()

st.title("라벨 설정")
st.caption(
    "여기서 등록한 카테고리와 값들이 '구간 라벨링' 페이지의 드롭다운에 그대로 나타납니다. "
    "각 값에는 파일명에 쓰일 코드를 함께 정합니다 (예: 차종 \"현대\" → 코드 \"H\"). "
    "방향·거리·차종·장소 외에도 차량 상태·속도·날씨 등 원하는 카테고리를 자유롭게 추가할 수 있습니다."
)

presets = refresh_label_presets()
DATASET_DIR = Path(presets.get("dataset_dir", "dataset"))

with st.expander("💾 설정 내보내기 / 가져오기", expanded=False):
    st.caption("라벨 카테고리·프리셋·파일명 규칙을 JSON으로 백업하거나, 다른 곳에서 만든 설정을 그대로 불러올 수 있습니다.")
    exp_col, imp_col = st.columns(2)
    with exp_col:
        st.download_button(
            "⬇️ 내보내기 (JSON)",
            data=json.dumps(presets, ensure_ascii=False, indent=2).encode("utf-8"),
            file_name="label_config.json",
            mime="application/json",
            use_container_width=True,
        )
    with imp_col:
        uploaded_config = st.file_uploader("가져오기 (JSON)", type=["json"], key="config_uploader")
        if uploaded_config is not None and uploaded_config.file_id != st.session_state.get("imported_config_id"):
            try:
                data = json.loads(uploaded_config.getvalue().decode("utf-8"))
                import_config(data)
                st.session_state.imported_config_id = uploaded_config.file_id
                refresh_label_presets()
                st.success("✅ 라벨 설정을 가져왔습니다.")
                st.rerun()
            except json.JSONDecodeError:
                st.error("❌ JSON 형식이 올바르지 않습니다.")
            except ValueError as e:
                st.error(str(e))

st.divider()

use_underscore = st.checkbox(
    "코드를 조합할 때 언더바(_)로 구분", value=presets["use_underscore"],
    help="켜면 H_3.5m_F_D_001.wav, 끄면 H3.5mFD001.wav 형태로 저장됩니다. "
    "방위각처럼 '매번 직접 입력' 카테고리는 파일명에 포함되지 않고 metadata.csv에만 기록됩니다.",
)
if use_underscore != presets["use_underscore"]:
    set_use_underscore(use_underscore)
    refresh_label_presets()
    st.rerun()

st.divider()

for category in presets["categories"]:
    cat_key, cat_label = category["key"], category["label"]
    type_desc = "숫자" if category["numeric"] else "텍스트"
    mode_desc = "매번 직접 입력 (프리셋 없음)" if category["open_ended"] else "프리셋 중 선택"
    st.markdown(
        f'<h3 style="margin-bottom:0.2rem;">{cat_label} '
        f'<span style="font-size:0.6em; font-weight:400; color:#64748B;">({type_desc} · {mode_desc})</span></h3>',
        unsafe_allow_html=True,
    )

    cat_del_key = f"confirm_remove_cat_{cat_key}"
    if st.session_state.get(cat_del_key):
        st.warning(f"⚠️ '{cat_label}' 카테고리를 통째로 삭제합니다. 이미 저장된 데이터에는 영향이 없지만, "
                   "앞으로 이 폴더에 저장할 때는 metadata.csv 컬럼 구성이 달라져 새 저장 위치가 필요할 수 있습니다.")
        yes_col, no_col = st.columns(2)
        with yes_col:
            if st.button("정말 카테고리 삭제", key=f"{cat_del_key}_yes", use_container_width=True):
                try:
                    remove_category(cat_key)
                    refresh_label_presets()
                    st.session_state.pop(cat_del_key, None)
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))
        with no_col:
            if st.button("취소", key=f"{cat_del_key}_no", use_container_width=True):
                st.session_state.pop(cat_del_key, None)
                st.rerun()
    else:
        if st.button(f"🗑 '{cat_label}' 카테고리 삭제", key=f"remove_cat_{cat_key}"):
            st.session_state[cat_del_key] = True
            st.rerun()

    if category["open_ended"]:
        st.caption("이 카테고리는 '구간 라벨링' 페이지에서 매번 숫자를 직접 입력받습니다 (프리셋 관리 대상 아님).")
    else:
        items = category["items"]
        cols = st.columns(3)
        for i, item in enumerate(items):
            usage = count_value_usage(DATASET_DIR, cat_label, item["value"])
            val_del_key = f"confirm_remove_{cat_key}_{item['value']}"
            with cols[i % 3]:
                st.markdown(f"**{item['value']}** → `{item['code']}`")
                if st.session_state.get(val_del_key):
                    st.warning(f"⚠️ 이 값을 쓰는 세그먼트 {usage}개가 있습니다. 삭제해도 저장된 파일/metadata.csv는 남지만, "
                               "앞으로는 이 값을 선택할 수 없습니다.")
                    if st.button("정말 삭제", key=f"{val_del_key}_yes", use_container_width=True):
                        try:
                            remove_value(cat_key, item["value"])
                            refresh_label_presets()
                            st.session_state.pop(val_del_key, None)
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))
                    if st.button("취소", key=f"{val_del_key}_no", use_container_width=True):
                        st.session_state.pop(val_del_key, None)
                        st.rerun()
                elif st.button("삭제", key=f"remove_{cat_key}_{item['value']}", use_container_width=True):
                    if usage > 0:
                        st.session_state[val_del_key] = True
                        st.rerun()
                    else:
                        try:
                            remove_value(cat_key, item["value"])
                            refresh_label_presets()
                            st.rerun()
                        except ValueError as e:
                            st.error(str(e))

        with st.form(key=f"add_{cat_key}", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                new_value = st.text_input(f"새 {cat_label} 값", key=f"input_value_{cat_key}")
            with c2:
                new_code = st.text_input("파일명 코드", key=f"input_code_{cat_key}", placeholder="예: H")
            submitted = st.form_submit_button("추가")
            if submitted:
                try:
                    add_value(cat_key, new_value, new_code)
                    refresh_label_presets()
                    st.rerun()
                except ValueError as e:
                    st.error(str(e))

    st.divider()

st.subheader("새 카테고리 추가")
st.caption("방향·거리·차종·장소 외에 차량 상태·속도·배경 소음·날씨 등 원하는 라벨 축을 자유롭게 만들 수 있습니다.")
with st.form(key="add_category_form", clear_on_submit=True):
    new_cat_label = st.text_input("카테고리 이름", placeholder="예: 차량 상태")
    c1, c2 = st.columns(2)
    with c1:
        new_cat_numeric = st.checkbox("숫자 값", help="속도(km/h)처럼 숫자면 켜세요.")
    with c2:
        new_cat_open_ended = st.checkbox(
            "매번 직접 입력 (프리셋 없음)", help="방위각처럼 연속된 값이라 프리셋 목록이 의미 없으면 켜세요."
        )
    submitted_cat = st.form_submit_button("카테고리 추가")
    if submitted_cat:
        try:
            add_category(new_cat_label, numeric=new_cat_numeric, open_ended=new_cat_open_ended)
            refresh_label_presets()
            st.success(f"✅ '{new_cat_label}' 카테고리를 추가했습니다.")
            st.rerun()
        except ValueError as e:
            st.error(str(e))
