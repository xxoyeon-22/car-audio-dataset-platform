"""사용자 정의 라벨 카테고리(방향/거리/차종/장소 등)를 관리하는 모듈.

라벨링 중 오타나 표기 불일치를 막기 위해 값은 기본적으로 자유 텍스트 입력을 금지하고,
"라벨 설정" 페이지에서 사용자가 직접 추가/삭제한 프리셋 목록 중에서만 선택하게 합니다.

카테고리 자체도 방향/거리/차종/장소 4개로 고정하지 않고, 사용자가 필요에 따라
(차량 상태/속도/배경 소음/날씨 등) 얼마든지 추가/삭제할 수 있습니다. 각 카테고리는:

- key: 내부 식별자 (예: "directions")
- label: 화면에 보이는 이름 (예: "방향") — CSV 컬럼 헤더로도 사용됨
- numeric: 값이 숫자인지 여부
- open_ended: True면 프리셋 없이 매번 직접 입력만 받음(예: 방위각처럼 연속값인 경우).
  False면 "라벨 설정"에서 등록한 {"value", "code"} 프리셋 중에서만 선택
- items: open_ended=False일 때 등록된 {"value": 표시값, "code": 파일명용 코드} 목록

**파일명에는 open_ended가 아닌 카테고리만 코드로 조합**됩니다 (연속값까지 파일명에 넣으면
파일명이 무한히 길어지고 순번 그룹핑이 무의미해지므로). open_ended 카테고리 값은
metadata.csv에만 정확히 기록됩니다 — 파일명은 대략적인 분류용, metadata.csv가 항상
정답(단일 진실 소스)입니다.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

CONFIG_PATH = Path(__file__).resolve().parent.parent / "label_config.json"

_INVALID_CODE_CHARS = re.compile(r'[\\/:*?"<>|]')

DEFAULT_CONFIG: dict = {
    "categories": [
        {
            "key": "directions",
            "label": "방향",
            "numeric": False,
            "open_ended": False,
            "items": [
                {"value": "정면", "code": "F"},
                {"value": "후면", "code": "B"},
                {"value": "좌측면", "code": "L"},
                {"value": "우측면", "code": "R"},
            ],
        },
        {
            "key": "azimuth_deg",
            "label": "방위각(도)",
            "numeric": True,
            "open_ended": True,
            "items": [],
        },
        {
            "key": "distances",
            "label": "거리(m)",
            "numeric": True,
            "open_ended": False,
            "items": [
                {"value": 3.5, "code": "3.5m"},
                {"value": 5.0, "code": "5m"},
                {"value": 10.0, "code": "10m"},
            ],
        },
        {
            "key": "car_types",
            "label": "차종",
            "numeric": False,
            "open_ended": False,
            "items": [
                {"value": "현대", "code": "H"},
                {"value": "기아", "code": "K"},
            ],
        },
        {
            "key": "places",
            "label": "장소",
            "numeric": False,
            "open_ended": False,
            "items": [
                {"value": "백화점", "code": "D"},
                {"value": "아파트", "code": "A"},
            ],
        },
    ],
    "use_underscore": True,
    "dataset_dir": "dataset",
}


def load_config() -> dict:
    """라벨 설정을 파일에서 불러옵니다. 파일이 없으면 기본값으로 새로 만듭니다."""
    if not CONFIG_PATH.exists():
        save_config(DEFAULT_CONFIG)
        return json.loads(json.dumps(DEFAULT_CONFIG))

    with open(CONFIG_PATH, encoding="utf-8") as f:
        data = json.load(f)

    data.setdefault("categories", json.loads(json.dumps(DEFAULT_CONFIG["categories"])))
    data.setdefault("use_underscore", True)
    data.setdefault("dataset_dir", "dataset")
    return data


def save_config(config: dict) -> None:
    """라벨 설정을 파일에 저장합니다."""
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=2)


def get_category(config: dict, key: str) -> dict:
    """key에 해당하는 카테고리 정의를 찾습니다."""
    for cat in config["categories"]:
        if cat["key"] == key:
            return cat
    raise ValueError(f"❌ 존재하지 않는 카테고리입니다: {key}")


def filename_categories(config: dict) -> list[dict]:
    """파일명 코드 조합에 참여하는(open_ended가 아닌) 카테고리 목록을 순서대로 반환합니다."""
    return [cat for cat in config["categories"] if not cat["open_ended"]]


def _slugify_key(label: str, existing_keys: set[str]) -> str:
    """카테고리 라벨로부터 중복되지 않는 내부 key를 만듭니다."""
    base = re.sub(r"[^a-zA-Z0-9가-힣]+", "_", label.strip()).strip("_") or "category"
    key = base
    i = 2
    while key in existing_keys:
        key = f"{base}_{i}"
        i += 1
    return key


def add_category(label: str, numeric: bool, open_ended: bool) -> dict:
    """새 라벨 카테고리를 추가합니다."""
    label = label.strip()
    if not label:
        raise ValueError("❌ 카테고리 이름을 입력해주세요.")
    config = load_config()
    if any(cat["label"] == label for cat in config["categories"]):
        raise ValueError(f"❌ 이미 존재하는 카테고리 이름입니다: {label}")

    existing_keys = {cat["key"] for cat in config["categories"]}
    new_category = {
        "key": _slugify_key(label, existing_keys),
        "label": label,
        "numeric": numeric,
        "open_ended": open_ended,
        "items": [],
    }
    config["categories"].append(new_category)
    save_config(config)
    return config


def remove_category(key: str) -> dict:
    """라벨 카테고리를 통째로 제거합니다. 최소 1개 카테고리는 남아 있어야 합니다."""
    config = load_config()
    if len(config["categories"]) <= 1:
        raise ValueError("❌ 최소 1개 이상의 카테고리가 남아 있어야 합니다.")
    if not any(cat["key"] == key for cat in config["categories"]):
        raise ValueError(f"❌ 존재하지 않는 카테고리입니다: {key}")
    config["categories"] = [cat for cat in config["categories"] if cat["key"] != key]
    save_config(config)
    return config


def _parse_value(category: dict, raw_value: str):
    """카테고리 타입에 맞게 표시값을 파싱합니다 (숫자 카테고리는 float, 아니면 문자열)."""
    raw_value = raw_value.strip()
    if not raw_value:
        raise ValueError("❌ 빈 값은 추가할 수 없습니다.")
    if not category["numeric"]:
        return raw_value
    try:
        return float(raw_value)
    except ValueError:
        raise ValueError(f"❌ {category['label']}은(는) 숫자만 입력해주세요: {raw_value}") from None


def sanitize_code(code: str) -> str:
    """파일명에 안전하게 쓸 수 있도록 코드 값을 정리합니다."""
    cleaned = _INVALID_CODE_CHARS.sub("-", code.strip())
    if not cleaned:
        raise ValueError("❌ 코드 값이 비어 있거나 사용할 수 없는 문자로만 이루어져 있습니다.")
    return cleaned


def add_value(category_key: str, raw_value: str, raw_code: str) -> dict:
    """카테고리에 새 (표시값, 코드) 쌍을 추가합니다."""
    config = load_config()
    category = get_category(config, category_key)
    if category["open_ended"]:
        raise ValueError("❌ 이 카테고리는 매번 직접 입력하는 값이라 프리셋을 추가할 수 없습니다.")

    value = _parse_value(category, raw_value)
    code = sanitize_code(raw_code)

    items = category["items"]
    if any(item["value"] == value for item in items):
        raise ValueError(f"❌ 이미 등록된 값입니다: {value}")
    if any(item["code"] == code for item in items):
        raise ValueError(f"❌ 이미 사용 중인 코드입니다: {code}")

    items.append({"value": value, "code": code})
    if category["numeric"]:
        items.sort(key=lambda item: item["value"])
    save_config(config)
    return config


def remove_value(category_key: str, value) -> dict:
    """카테고리에서 표시값에 해당하는 항목을 제거합니다. 마지막 남은 값은 삭제할 수 없습니다."""
    config = load_config()
    category = get_category(config, category_key)
    items = category["items"]
    if not any(item["value"] == value for item in items):
        raise ValueError(f"❌ 등록되지 않은 값입니다: {value}")
    if len(items) <= 1:
        raise ValueError("❌ 최소 1개 이상의 값이 남아 있어야 합니다.")
    category["items"] = [item for item in items if item["value"] != value]
    save_config(config)
    return config


def find_code(config: dict, category_key: str, value) -> str:
    """표시값에 해당하는 사용자 지정 코드를 찾습니다."""
    category = get_category(config, category_key)
    for item in category["items"]:
        if item["value"] == value:
            return item["code"]
    raise ValueError(f"❌ 등록되지 않은 값입니다: {value}")


def resolve_code(config: dict, category_key: str, value) -> str:
    """표시값의 코드를 찾되, 프리셋에 없는 값(직접 입력/open_ended)이면 값 자체를 코드로 사용합니다."""
    category = get_category(config, category_key)
    for item in category["items"]:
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


def import_config(data: dict) -> dict:
    """다른 곳에서 내보낸 라벨 설정 JSON을 검증한 뒤 그대로 저장합니다."""
    if not isinstance(data, dict) or not isinstance(data.get("categories"), list) or not data["categories"]:
        raise ValueError("❌ 올바른 라벨 설정 파일이 아닙니다 (categories 필요).")

    config: dict = {"categories": []}
    seen_keys: set[str] = set()
    for cat in data["categories"]:
        if not isinstance(cat, dict) or not cat.get("key") or not cat.get("label"):
            raise ValueError("❌ 카테고리 항목의 형식이 올바르지 않습니다 (key/label 필요).")
        if cat["key"] in seen_keys:
            raise ValueError(f"❌ 카테고리 key가 중복됩니다: {cat['key']}")
        seen_keys.add(cat["key"])

        numeric = bool(cat.get("numeric", False))
        open_ended = bool(cat.get("open_ended", False))
        items = []
        for item in cat.get("items", []):
            if not isinstance(item, dict) or "value" not in item or "code" not in item:
                raise ValueError(f"❌ '{cat['label']}' 항목의 형식이 올바르지 않습니다 (value/code 필요).")
            value = float(item["value"]) if numeric else str(item["value"])
            items.append({"value": value, "code": sanitize_code(str(item["code"]))})
        if not open_ended and not items:
            raise ValueError(f"❌ '{cat['label']}'은(는) 프리셋이 최소 1개 있어야 합니다.")

        config["categories"].append({
            "key": cat["key"], "label": str(cat["label"]), "numeric": numeric,
            "open_ended": open_ended, "items": items,
        })

    config["use_underscore"] = bool(data.get("use_underscore", True))
    config["dataset_dir"] = str(data.get("dataset_dir") or "dataset")
    save_config(config)
    return config
