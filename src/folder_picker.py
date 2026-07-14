"""서버 로컬 파일 시스템에서 저장 위치 폴더를 고르는 네이티브 폴더 선택 대화상자.

Streamlit이 사용자 자신의 컴퓨터에서 로컬로 실행 중일 때만 의미가 있습니다
(서버와 브라우저가 같은 기기여야 대화상자가 그 화면에 나타남). 디스플레이가 없는
서버 환경 등 사용할 수 없는 경우에는 조용히 None을 반환합니다.
"""

from __future__ import annotations


def pick_folder(initial_dir: str = ".") -> str | None:
    """네이티브 폴더 선택 대화상자를 열어 사용자가 고른 폴더 경로를 반환합니다."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError:
        return None

    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        selected = filedialog.askdirectory(initialdir=initial_dir or ".")
        root.destroy()
    except Exception:
        return None

    return selected or None
