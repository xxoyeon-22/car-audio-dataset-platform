"""사용자 이름(ID) 세션 상태 헬퍼.

로그인/비밀번호 없이 이름만 입력받아 세그먼트 저장 시 "누가 저장했는지" 태그로 남기고,
"히스토리" 페이지에서 그 이름의 기록만 모아 보여주는 데 씁니다.
**저장 위치(폴더 경로)와는 완전히 무관**합니다 — 모든 사용자가 같은 저장 위치를 공유하며,
저장 위치는 "구간 라벨링" 페이지에서 사용자 이름과 별개로 직접 지정합니다.

계정 시스템이 아니므로 같은 이름을 여러 사람(또는 같은 사람이 다른 시점)이 입력할 수 있습니다.
그런 경우 히스토리가 서로 섞이지 않도록, 이미 쓰인 이름이면 이번 세션에는 `-1`, `-2`...를 붙인
이름을 실제로 사용합니다(`get_session_username`). 히스토리 페이지는 이렇게 쌓인 이름들을 목록으로
누구나 볼 수 있게 보여주고, 각 항목을 통째로 삭제하는 것도 가능합니다.
"""

from __future__ import annotations

import re
from pathlib import Path

import streamlit as st

from src.segment_store import resolve_session_username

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


def get_session_username(dataset_dir: Path) -> str:
    """이번 세션에서 실제로 저장 태그에 쓸 이름을 반환합니다 (중복 시 자동으로 -1, -2... 부여).

    사용자가 입력한 원래 이름이 바뀌지 않는 한, 같은 세션 안에서는 한 번 정해진 이름을
    계속 그대로 씁니다(재실행할 때마다 다시 접미사가 늘어나지 않도록 세션에 캐싱).
    """
    raw = get_username()
    if not raw:
        st.session_state.session_username = ""
        st.session_state.session_username_source = ""
        return ""
    if st.session_state.get("session_username_source") != raw:
        st.session_state.session_username = resolve_session_username(dataset_dir, raw)
        st.session_state.session_username_source = raw
    return st.session_state.session_username
