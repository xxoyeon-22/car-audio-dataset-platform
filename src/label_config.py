"""사용자 정의 라벨 프리셋(방향/거리/차종/장소)을 관리하는 모듈.

라벨링 중 오타나 표기 불일치를 막기 위해 네 항목 모두 자유 텍스트 입력을 금지하고,
"라벨 설정" 페이지에서 사용자가 직접 추가/삭제한 프리셋 목록 중에서만 선택하게 합니다.

각 프리셋 값은 {"value": 화면에 보이는 표시값, "code": 파일명에 쓰이는 사용자 지정 코드}
쌍으로 저장됩니다 (예: 차종 "현대"의 코드는 "H"). 코드를 어떻게 조합할지(언더바 포함 여부)도
`use_underscore` 설정으로 사용자가 정합니다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "label_config.json"

NUMERIC_CATEGORIES = {"distances"}

CATEGORY_LABELS = {
    "directions": "방향",
    "distances": "거리(m)",
    "car_types": "차종",
    "places": "장소",
}

DEFAULT_CONFIG: dict = {
    "directions": [
        {"value": "정면", "code": "F"},
        {"value": "후면", "code": "B"},
        {"value": "좌측면", "code": "L"},
        {"value": "우측면", "code": "R"},
    ],
    "distances": [
        {"value": 3.5, "code": "3.5m"},
        {"value": 5.0, "code": "5m"},
        {"value": 10.0, "code": "10m"},
    ],
    "car_types": [
        {"value": "현대", "code": "H"},
        {"value": "기아", "code": "K"},
    ],
    "places": [
        {"value": "백화점", "code": "D"},
        {"value": "아파트", "code": "A"},
    ],
    "use_underscore": True,
    "dataset_dir": "dataset",
}

_INVALID_CODE_CHARS = re.compile(r'[\\/:*?"<>|]')


def load_config() -> dict:
    """라벨 설정을 파일에서 불러옵니다. 파일이 없으면 기본값으로 새로 만듭니다."""
    if not CONFIG_PATH.exists():
        save_config(DEFAULT_CONFIG)
        return json.loads(json.dumps(DEFAULT_CONFIG))

    with open(CONFIG_PATH, encoding="utf-8") as f:
        data = json.load(f)

    for key, default_value in DEFAULT_CONFIG.items():
        data.setdefault(key, default_value if not isinstance(default_value, list) else list(default_value))
    return data


def save_config(config: dict) -> None:
    """라벨 설정을 파일에 저장합니다."""
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def _parse_value(category: str, raw_value: str):
    """카테고리에 맞는 타입으로 표시값을 파싱합니다 (거리는 숫자, 나머지는 문자열)."""
    raw_value = raw_value.strip()
    if not raw_value:
        raise ValueError("❌ 빈 값은 추가할 수 없습니다.")
    if category not in NUMERIC_CATEGORIES:
        return raw_value
    try:
        return float(raw_value)
    except ValueError:
        raise ValueError(f"❌ {CATEGORY_LABELS[category]}은(는) 숫자만 입력해주세요: {raw_value}") from None


def sanitize_code(code: str) -> str:
    """파일명에 안전하게 쓸 수 있도록 코드 값을 정리합니다."""
    cleaned = _INVALID_CODE_CHARS.sub("-", code.strip())
    if not cleaned:
        raise ValueError("❌ 코드 값이 비어 있거나 사용할 수 없는 문자로만 이루어져 있습니다.")
    return cleaned


def add_value(category: str, raw_value: str, raw_code: str) -> dict:
    """카테고리(directions/distances/car_types/places)에 새 (표시값, 코드) 쌍을 추가합니다."""
    value = _parse_value(category, raw_value)
    code = sanitize_code(raw_code)

    config = load_config()
    items = config[category]
    if any(item["value"] == value for item in items):
        raise ValueError(f"❌ 이미 등록된 값입니다: {value}")
    if any(item["code"] == code for item in items):
        raise ValueError(f"❌ 이미 사용 중인 코드입니다: {code}")

    items.append({"value": value, "code": code})
    if category in NUMERIC_CATEGORIES:
        items.sort(key=lambda item: item["value"])
    save_config(config)
    return config


def remove_value(category: str, value) -> dict:
    """카테고리에서 표시값에 해당하는 항목을 제거합니다. 마지막 남은 값은 삭제할 수 없습니다."""
    config = load_config()
    items = config[category]
    if not any(item["value"] == value for item in items):
        raise ValueError(f"❌ 등록되지 않은 값입니다: {value}")
    if len(items) <= 1:
        raise ValueError("❌ 최소 1개 이상의 값이 남아 있어야 합니다.")
    config[category] = [item for item in items if item["value"] != value]
    save_config(config)
    return config


def find_code(config: dict, category: str, value) -> str:
    """표시값에 해당하는 사용자 지정 코드를 찾습니다."""
    for item in config[category]:
        if item["value"] == value:
            return item["code"]
    raise ValueError(f"❌ 등록되지 않은 값입니다: {value}")


def resolve_code(config: dict, category: str, value) -> str:
    """표시값의 코드를 찾되, 프리셋에 없는 값(직접 입력)이면 값 자체를 코드로 사용합니다."""
    for item in config[category]:
        if item["value"] == value:
            return item["code"]
    return sanitize_code(str(value))


def set_use_underscore(use_underscore: bool) -> dict:
    """코드 조합 시 언더바(`_`) 사용 여부를 저장합니다."""
    config = load_config()
    config["use_underscore"] = use_underscore
    save_config(config)
    return config


def set_dataset_dir(dataset_dir: str) -> dict:
    """세그먼트를 저장할 폴더 경로를 저장합니다."""
    dataset_dir = dataset_dir.strip()
    if not dataset_dir:
        raise ValueError("❌ 저장 위치를 입력해주세요.")
    config = load_config()
    config["dataset_dir"] = dataset_dir
    save_config(config)
    return config
