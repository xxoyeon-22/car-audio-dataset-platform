"""Streamlit 페이지 공통 화이트+블루 테마 스타일."""

from __future__ import annotations

import streamlit as st

_THEME_CSS = """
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
div[data-testid="stExpander"] {
    border: 1px solid #DBEAFE;
    border-radius: 10px;
}
</style>
"""


def apply_theme() -> None:
    """모든 페이지에서 공통으로 쓰는 화이트+블루 테마 CSS를 적용합니다.

    st.markdown(unsafe_allow_html=True) 대신 st.html()을 씀 — 느린 네트워크(터널 경유 접속 등)에서
    페이지가 처음 그려질 때 <style> 태그 텍스트가 CSS로 해석되기 전에 그대로 화면에 잠깐 보이는
    현상이 있었는데, HTML 전용 렌더링 경로인 st.html()이 더 안정적으로 처리함.
    """
    st.html(_THEME_CSS)
