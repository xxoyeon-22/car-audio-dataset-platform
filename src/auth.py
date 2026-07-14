"""공유 비밀번호로 외부 접근을 막는 최소한의 게이트.

계정별 로그인 시스템이 아니라, 터널/공개 링크를 통해 인터넷에 노출됐을 때 링크를 모르는
사람의 무분별한 접근만 막기 위한 장치입니다. `.streamlit/secrets.toml`에 `password` 값이
없으면(로컬 개발 등) 게이트를 걸지 않고 그대로 통과시킵니다.
"""

from __future__ import annotations

import streamlit as st


def require_password() -> None:
    """공유 비밀번호를 확인합니다. 맞는 값을 입력할 때까지 이후 페이지 내용을 막습니다."""
    if st.session_state.get("authenticated"):
        return

    correct_password = st.secrets.get("password")
    if not correct_password:
        return

    st.title("🔒 접근 확인")
    st.caption("팀에서 공유한 비밀번호를 입력해주세요.")
    entered = st.text_input("비밀번호", type="password", key="auth_password_input")
    if st.button("입장", type="primary"):
        if entered == correct_password:
            st.session_state.authenticated = True
            st.rerun()
        else:
            st.error("❌ 비밀번호가 올바르지 않습니다.")
    st.stop()
