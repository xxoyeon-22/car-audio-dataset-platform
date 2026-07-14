"""자동차 위치 오디오 데이터셋 구축 플랫폼 - 홈.

실행:
    streamlit run streamlit_app.py
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from src.auth import require_password
from src.folder_picker import pick_folder
from src.label_config import load_config, set_dataset_dir
from src.segment_store import METADATA_FILENAME, count_user_segments
from src.stats import compute_summary
from src.ui_theme import apply_theme
from src.user_state import get_session_username, get_username, set_username

_FOREIGN_USER_PATH = re.compile(r"[/\\]users[/\\]([^/\\]+)", re.IGNORECASE)


def _looks_like_foreign_machine_path(raw_path: str) -> bool:
    """다른 사람 자신의 컴퓨터 계정 경로(예: 다른 사람의 Mac/Windows 홈 폴더)로 보이는지 확인합니다.

    이 서버(Windows)의 실제 계정 이름과 다른 'Users/<이름>' 패턴이면 남의 컴퓨터 경로를
    이 서버 경로로 착각해 입력한 것으로 보고 경고합니다.
    """
    match = _FOREIGN_USER_PATH.search(raw_path)
    if not match:
        return False
    server_username = os.environ.get("USERNAME", "")
    return match.group(1).lower() != server_username.lower()


st.set_page_config(page_title="자동차 위치 오디오 데이터셋 구축 플랫폼", page_icon="🎧", layout="centered")
apply_theme()
require_password()

presets = load_config()

st.markdown(
    '<h1 style="white-space:nowrap; font-size:clamp(1.1rem, 4vw, 2.25rem); '
    'margin-bottom:0.2rem;">자동차 위치 오디오 데이터셋 구축 플랫폼</h1>',
    unsafe_allow_html=True,
)
st.markdown(
    '<p style="color:#64748B; font-size:0.8rem; letter-spacing:0.08em; margin-top:0; margin-bottom:0.8rem;">'
    'Built by <a href="https://sites.google.com/view/soyul-han/home" target="_blank" '
    'style="color:#2563EB; font-weight:600; text-decoration:none;">AURA LAB</a></p>',
    unsafe_allow_html=True,
)
st.caption("음원 위치 추정(Sound Source Localization) 모델 학습용 데이터셋을 만듭니다.")

st.markdown("### 사용자")
username_input = st.text_input(
    "사용자 이름 (ID)",
    value=get_username(),
    placeholder="예: 홍길동",
    help="비밀번호 없이 이름만 구분합니다. 저장 위치와는 무관하며(저장 위치는 모두가 공유), "
    "저장할 때 '이 세그먼트를 누가 만들었는지' 태그로만 함께 기록됩니다. "
    "같은 이름을 다시 입력하면 '히스토리' 페이지에서 그동안 이 이름으로 저장한 세그먼트를 모아 볼 수 있습니다.",
)
username = set_username(username_input)

st.markdown("### 저장 위치")
if "dataset_dir_pending" in st.session_state:
    # 위젯이 이미 만들어진 뒤에는 그 키의 session_state를 직접 바꿀 수 없으므로,
    # 다음 렌더링 시작 시점(위젯 생성 전)에 대기 중인 값을 반영합니다.
    st.session_state.dataset_dir_field = st.session_state.pop("dataset_dir_pending")
if "dataset_dir_field" not in st.session_state:
    st.session_state.dataset_dir_field = presets.get("dataset_dir", "dataset")

field_col, browse_col = st.columns([5, 1])
with field_col:
    dataset_dir_input = st.text_input(
        "파일 저장 위치 (폴더 경로)", key="dataset_dir_field",
        help="'구간 라벨링'에서 잘라낸 세그먼트 wav 파일과 metadata.csv가 저장될 폴더입니다. "
        "**이 앱이 실행 중인 서버 컴퓨터 기준 경로**입니다 — 지금 이 페이지에 접속한 내 컴퓨터가 아닙니다. "
        "모든 사용자가 공유하는 위치이며, 사용자 이름과는 별개입니다.",
    )
with browse_col:
    st.markdown("<div style='margin-top:1.8rem;'></div>", unsafe_allow_html=True)
    if st.button("📁 찾아보기", use_container_width=True, help="서버 컴퓨터에서 폴더 선택 대화상자를 엽니다."):
        picked = pick_folder(dataset_dir_input.strip() or ".")
        if picked:
            st.session_state.dataset_dir_pending = picked
            st.rerun()
        else:
            st.warning("⚠️ 폴더 선택 대화상자를 열 수 없습니다 (서버에 화면이 없는 환경일 수 있습니다). 경로를 직접 입력해주세요.")

stripped_input = dataset_dir_input.strip()
if stripped_input.startswith(("/home/", "~/")) or _looks_like_foreign_machine_path(stripped_input):
    st.warning(
        "⚠️ 이 경로는 다른 컴퓨터의 사용자 폴더처럼 보입니다. 이 앱은 지금 서버 컴퓨터에서 실행 중이라 "
        "**입력한 내 컴퓨터가 아니라 이 서버 컴퓨터의 폴더**로 해석됩니다(존재하지 않으면 저장 시 오류가 납니다). "
        "대신 이 서버 기준 경로(예: `dataset`)를 입력하거나 옆의 '📁 찾아보기' 버튼을 사용해주세요."
    )

if dataset_dir_input.strip() and dataset_dir_input != presets.get("dataset_dir", "dataset"):
    try:
        presets = set_dataset_dir(dataset_dir_input)
    except ValueError as e:
        st.error(str(e))
DATASET_DIR = Path(dataset_dir_input.strip() or presets.get("dataset_dir", "dataset"))
st.caption(f"'구간 라벨링'에서 저장하는 파일은 모두 여기(`{DATASET_DIR}`)에 저장됩니다.")

if username:
    session_username = get_session_username(DATASET_DIR)
    if session_username != username:
        st.info(
            f"ℹ️ '{username}'라는 이름은 이미 히스토리에 있어서, 겹치지 않도록 이번 세션은 "
            f"**'{session_username}'**으로 기록됩니다."
        )
    user_count = count_user_segments(DATASET_DIR, session_username)
    if user_count:
        st.success(f"👋 '{session_username}'님, 이 이름으로 저장하신 세그먼트 {user_count}개를 확인했습니다.")
    else:
        st.info(f"👋 '{session_username}'님은 아직 저장한 세그먼트가 없습니다. '구간 라벨링'에서 저장하면 여기 기록됩니다.")
    st.page_link("pages/4_히스토리.py", label="🕘 히스토리 보기", icon="🕘")
else:
    st.caption("사용자 이름을 입력하면 저장 시 함께 태그되어, '히스토리' 페이지에 그 이름의 기록이 쌓입니다.")

st.markdown("### 작업 순서")
nav1, nav2, nav3 = st.columns(3)
with nav1:
    st.page_link(
        "pages/1_라벨_설정.py", label="① 라벨 프리셋 설정", icon="🏷️", use_container_width=True,
    )
    st.caption("방향·거리·차종·장소와 파일명 코드를 먼저 정합니다.")
with nav2:
    st.page_link(
        "pages/2_구간_라벨링.py", label="② 오디오 분할 및 라벨링", icon="✂️", use_container_width=True,
    )
    st.caption("파일을 올려 구간을 만들고 라벨을 칠한 뒤 저장합니다.")
with nav3:
    st.page_link(
        "pages/3_스펙트로그램_분석.py", label="③ 데이터 검증 및 분석", icon="📊", use_container_width=True,
    )
    st.caption("저장된 세그먼트를 골라 파형/멜 스펙트로그램을 확인합니다.")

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

    if summary["category_distributions"]:
        st.markdown("#### 카테고리별 분포")
        st.caption("클래스 불균형을 조기에 확인하는 용도입니다.")
        dist_cols = st.columns(2)
        for i, (category_label, counts) in enumerate(summary["category_distributions"].items()):
            with dist_cols[i % 2]:
                st.caption(category_label)
                dist_df = pd.DataFrame(
                    {"값": list(counts.keys()), "파일 수": list(counts.values())}
                ).sort_values("파일 수", ascending=False)
                chart = (
                    alt.Chart(dist_df)
                    .mark_bar(size=16, color="#2563EB")
                    .encode(
                        x=alt.X("값:N", sort="-y", title=None),
                        y=alt.Y("파일 수:Q"),
                        tooltip=["값", "파일 수"],
                    )
                )
                st.altair_chart(chart, use_container_width=True)
else:
    st.info("아직 생성된 데이터가 없습니다. 왼쪽 사이드바에서 작업을 시작해보세요.")
