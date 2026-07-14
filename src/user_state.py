"""사용자 이름(ID) 세션 상태 헬퍼.

로그인/비밀번호 없이 이름만 입력받아 세그먼트 저장 시 "누가 저장했는지" 태그로 남기고,
"히스토리" 페이지에서 그 이름으로 저장된 기록만 필터링해 보여주는 데 씁니다.
**저장 위치(폴더 경로)와는 완전히 무관**합니다 — 모든 사용자가 같은 저장 위치를 공유하며,
저장 위치는 "구간 라벨링" 페이지에서 사용자 이름과 별개로 직접 지정합니다.
"""

from __future__ import annotations

import re

import streamlit as st

_INVALID_CHARS = re.compile(r'[\\/:*?"<>|]')


def sanitize_username(raw: str) -> str:
    """사용자 이름을 폴더명으로 안전하게 쓸 수 있도록 정리합니다."""
    cleaned = _INVALID_CHARS.sub("", raw.strip())
    return re.sub(r"\s+", "_", cleaned)


def get_username() -> str:
    """현재 세션의 사용자 이름을 반환합니다 (URL 쿼리 파라미터로 새로고침 후에도 유지)."""
    if "username" not in st.session_state:
        st.session_state.username = sanitize_username(st.query_params.get("user", ""))
    return st.session_state.username


def set_username(raw: str) -> str:
    """사용자 이름을 설정합니다 (세션 상태 + URL 쿼리 파라미터에 함께 기록)."""
    username = sanitize_username(raw)
    st.session_state.username = username
    if username:
        st.query_params["user"] = username
    elif "user" in st.query_params:
        del st.query_params["user"]
    return username
