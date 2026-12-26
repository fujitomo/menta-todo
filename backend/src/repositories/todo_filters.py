from typing import Any, Dict, List, Optional

from constants.models import TodoListRequestModel
from constants.other import TODO
from funcs.util_funcs import UtilFuncs


def _contains_ignore_case(value: Optional[str], needle: str) -> bool:
    if not value:
        return False
    return needle.casefold() in str(value).casefold()


def filter_todolist(
    items: List[Dict[str, Any]],
    request_model: TodoListRequestModel,
) -> List[Dict[str, Any]]:
    """現行 get_todolist の検索条件を、取得後の一覧へ同じ順序で適用する。"""
    filtered = list(items)

    if request_model.title:
        sanitized_title = UtilFuncs.sanitize_string_input(
            request_model.title, max_length=200
        )
        filtered = [
            item
            for item in filtered
            if _contains_ignore_case(item.get(TODO.TITLE), sanitized_title)
        ]

    if request_model.description:
        sanitized_description = UtilFuncs.sanitize_string_input(
            request_model.description, max_length=500
        )
        filtered = [
            item
            for item in filtered
            if _contains_ignore_case(item.get(TODO.DESCRIPTION), sanitized_description)
        ]

    if request_model.attachments_existence:
        if request_model.attachments_existence:
            filtered = [
                item
                for item in filtered
                if item.get(TODO.ATTACHMENTS)
            ]
        else:
            filtered = [
                item
                for item in filtered
                if not item.get(TODO.ATTACHMENTS)
            ]

    date_start_gte = None
    date_end_lte = None
    if request_model.work_date:
        work_date = UtilFuncs.get_date_isoformat(request_model.work_date)
        date_start_gte = work_date
        date_end_lte = work_date

    if request_model.tags_existence is not None:
        if request_model.tags_existence:
            if request_model.tag:
                sanitized_tags = [
                    UtilFuncs.sanitize_string_input(tag, max_length=50)
                    for tag in request_model.tag
                ]
                required = set(sanitized_tags)
                filtered = [
                    item
                    for item in filtered
                    if required <= set(item.get(TODO.TAGS) or [])
                ]
            else:
                filtered = [
                    item for item in filtered if item.get(TODO.TAGS)
                ]
        else:
            filtered = [
                item for item in filtered if not item.get(TODO.TAGS)
            ]

    if request_model.current_state:
        state = request_model.current_state.value
        filtered = [
            item for item in filtered if item.get(TODO.CURRENT_STATE) == state
        ]

    if request_model.color:
        sanitized_color = UtilFuncs.sanitize_string_input(
            request_model.color, max_length=20
        )
        filtered = [
            item for item in filtered if item.get(TODO.COLOR) == sanitized_color
        ]

    if request_model.create_date_start:
        date_start_gte = UtilFuncs.get_date_isoformat(request_model.create_date_start)

    if request_model.create_date_end:
        date_end_lte = UtilFuncs.get_date_isoformat(request_model.create_date_end)

    if date_start_gte:
        filtered = [
            item
            for item in filtered
            if item.get(TODO.DATE_START) and item.get(TODO.DATE_START) >= date_start_gte
        ]
    if date_end_lte:
        filtered = [
            item
            for item in filtered
            if item.get(TODO.DATE_END) and item.get(TODO.DATE_END) <= date_end_lte
        ]

    if request_model.completed_date_start:
        completed_date_start = UtilFuncs.get_date_isoformat(
            request_model.completed_date_start
        )
        filtered = [
            item
            for item in filtered
            if item.get(TODO.COMPLETED_DATE)
            and item.get(TODO.COMPLETED_DATE) >= completed_date_start
        ]

    if request_model.completed_date_end:
        completed_date_end = UtilFuncs.get_date_isoformat(
            request_model.completed_date_end
        )
        filtered = [
            item
            for item in filtered
            if item.get(TODO.COMPLETED_DATE)
            and item.get(TODO.COMPLETED_DATE) <= completed_date_end
        ]

    return filtered


def drop_todo_private_fields(item: Dict[str, Any]) -> Dict[str, Any]:
    public_item = dict(item)
    public_item.pop(TODO.ATTACHMENTS_HASH, None)
    public_item.pop("_id", None)
    return public_item


# Mongo 経路の regex 組み立てでも使う
def build_mongo_regex(value: str) -> Dict[str, str]:
    escaped = UtilFuncs.escape_regex_pattern(value)
    return {"$regex": f".*{escaped}.*", "$options": "i"}
