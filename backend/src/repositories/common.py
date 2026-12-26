from decimal import Decimal
from typing import Any, Dict, Iterable, Optional


def omit_none(item: Dict[str, Any]) -> Dict[str, Any]:
    return {key: value for key, value in item.items() if value is not None}


def convert_decimals(value: Any) -> Any:
    if isinstance(value, list):
        return [convert_decimals(item) for item in value]
    if isinstance(value, dict):
        return {key: convert_decimals(item) for key, item in value.items()}
    if isinstance(value, Decimal):
        if value % 1 == 0:
            return int(value)
        return float(value)
    return value


def normalize_item(
    item: Optional[Dict[str, Any]],
    optional_keys: Iterable[str] = (),
) -> Optional[Dict[str, Any]]:
    if item is None:
        return None
    normalized = convert_decimals(dict(item))
    for key in optional_keys:
        normalized.setdefault(key, None)
    return normalized


REGISTRANT_OPTIONAL_KEYS = (
    "password",
    "email",
    "email_update",
    "onetime_password",
    "is_authenticated",
    "user_name",
    "birthday",
    "avatar_photo",
    "avatar_name",
    "avatar_photo_hash",
    "number_verification",
    "number_genration",
    "create_date",
    "update_date",
    "delete_date",
)

TODO_OPTIONAL_KEYS = (
    "title",
    "description",
    "attachments",
    "attachments_hash",
    "date_start",
    "date_end",
    "tags",
    "current_state",
    "color",
    "completed_date",
    "delete_date",
    "create_date",
    "update_date",
)
