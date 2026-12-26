from typing import Any, Dict, List, Optional

from constants.models import TodoListRequestModel
from constants.other import COLLLECTION, REGISTRANT, TODO
from funcs.util_funcs import UtilFuncs
from motor.motor_asyncio import AsyncIOMotorDatabase

from .todo_filters import build_mongo_regex


class MongoRegistrantRepo:
    def __init__(self, db: AsyncIOMotorDatabase):
        self.collection = db[COLLLECTION.REGISTRANT]

    async def find_by_user_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one({REGISTRANT.USER_ID: user_id})

    async def find_by_email(
        self, email: str, is_authenticated: bool
    ) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one(
            {
                "$and": [
                    {REGISTRANT.EMAIL: email},
                    {REGISTRANT.IS_AUTHENTICATED: is_authenticated},
                ]
            }
        )

    async def find_login(self, email: str) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one(
            {
                "$and": [
                    {REGISTRANT.EMAIL: email},
                    {REGISTRANT.IS_AUTHENTICATED: True},
                    {REGISTRANT.DELETE_DATE: None},
                ]
            }
        )

    async def find_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one(
            {
                "$and": [
                    {REGISTRANT.USER_ID: user_id},
                    {REGISTRANT.BIRTHDAY: {"$exists": True}},
                    {REGISTRANT.DELETE_DATE: None},
                ]
            },
            {
                REGISTRANT.USER_NAME: 1,
                REGISTRANT.EMAIL: 1,
                REGISTRANT.BIRTHDAY: 1,
                REGISTRANT.AVATAR_PHOTO: 1,
                REGISTRANT.AVATAR_NAME: 1,
            },
        )

    async def find_password(self, user_id: str) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one(
            {
                "$and": [
                    {REGISTRANT.USER_ID: user_id},
                    {REGISTRANT.DELETE_DATE: None},
                ]
            },
            {REGISTRANT.PASSWORD: 1},
        )

    async def insert(self, item: Dict[str, Any]) -> bool:
        result = await self.collection.insert_one(item)
        return bool(result.acknowledged)

    async def update_unauthenticated_by_email(
        self, email: str, fields: Dict[str, Any]
    ) -> int:
        result = await self.collection.update_one(
            {
                "$and": [
                    {REGISTRANT.EMAIL: email},
                    {REGISTRANT.DELETE_DATE: None},
                ]
            },
            {"$set": fields},
        )
        return result.matched_count

    async def update_by_user_id(
        self,
        user_id: str,
        fields: Dict[str, Any],
        *,
        require_not_deleted: bool = True,
        require_birthday: bool = False,
    ) -> int:
        conditions: List[Dict[str, Any]] = [{REGISTRANT.USER_ID: user_id}]
        if require_birthday:
            conditions.append({REGISTRANT.BIRTHDAY: {"$exists": True}})
        if require_not_deleted:
            conditions.append({REGISTRANT.DELETE_DATE: None})
        result = await self.collection.update_one(
            {"$and": conditions},
            {"$set": fields},
        )
        return result.matched_count


class MongoTodoRepo:
    def __init__(self, db: AsyncIOMotorDatabase):
        self.collection = db[COLLLECTION.TODO]

    async def insert(self, item: Dict[str, Any]) -> bool:
        result = await self.collection.insert_one(item)
        return bool(result.acknowledged)

    async def get_by_user_and_todo(
        self, user_id: str, todo_id: str
    ) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one(
            {
                "$and": [
                    {TODO.USER_ID: user_id},
                    {TODO.TODO_ID: todo_id},
                    {TODO.DELETE_DATE: {"$eq": None}},
                ]
            },
            {TODO.ATTACHMENTS_HASH: 0, "_id": 0},
        )

    async def get_by_todo_id(self, todo_id: str) -> Optional[Dict[str, Any]]:
        return await self.collection.find_one(
            {
                "$and": [
                    {TODO.TODO_ID: todo_id},
                    {TODO.DELETE_DATE: {"$eq": None}},
                ]
            },
            {
                TODO.ATTACHMENTS: 1,
                TODO.ATTACHMENTS_HASH: 1,
                TODO.CURRENT_STATE: 1,
            },
        )

    async def list_todos(
        self, user_id: str, request_model: TodoListRequestModel
    ) -> List[Dict[str, Any]]:
        search: Dict[str, Any] = {TODO.USER_ID: user_id}

        if request_model.title:
            sanitized_title = UtilFuncs.sanitize_string_input(
                request_model.title, max_length=200
            )
            search[TODO.TITLE] = build_mongo_regex(sanitized_title)

        if request_model.description:
            sanitized_description = UtilFuncs.sanitize_string_input(
                request_model.description, max_length=500
            )
            search[TODO.DESCRIPTION] = build_mongo_regex(sanitized_description)

        if request_model.attachments_existence:
            if request_model.attachments_existence:
                search["attachments.0"] = {"$exists": True}
            else:
                search["attachments.0"] = {"$exists": False}

        if request_model.work_date:
            work_date = UtilFuncs.get_date_isoformat(request_model.work_date)
            search[TODO.DATE_START] = {"$gte": work_date}
            search[TODO.DATE_END] = {"$lte": work_date}

        if request_model.tags_existence is not None:
            if request_model.tags_existence:
                if request_model.tag:
                    sanitized_tags = [
                        UtilFuncs.sanitize_string_input(tag, max_length=50)
                        for tag in request_model.tag
                    ]
                    search[TODO.TAGS] = {"$all": sanitized_tags}
                else:
                    search["tags.0"] = {"$exists": True}
            else:
                search["tags.0"] = {"$exists": False}

        if request_model.current_state:
            search[TODO.CURRENT_STATE] = request_model.current_state.value

        if request_model.color:
            sanitized_color = UtilFuncs.sanitize_string_input(
                request_model.color, max_length=20
            )
            search[TODO.COLOR] = sanitized_color

        if request_model.create_date_start:
            search[TODO.DATE_START] = {
                "$gte": UtilFuncs.get_date_isoformat(request_model.create_date_start)
            }

        if request_model.create_date_end:
            search[TODO.DATE_END] = {
                "$lte": UtilFuncs.get_date_isoformat(request_model.create_date_end)
            }

        if request_model.completed_date_start:
            search[TODO.COMPLETED_DATE] = {
                "$gte": UtilFuncs.get_date_isoformat(request_model.completed_date_start)
            }

        if request_model.completed_date_end:
            search[TODO.COMPLETED_DATE] = {
                "$lte": UtilFuncs.get_date_isoformat(request_model.completed_date_end)
            }

        search[TODO.DELETE_DATE] = {"$eq": None}

        return await self.collection.find(
            search,
            {TODO.ATTACHMENTS_HASH: 0, "_id": 0},
        ).to_list(length=None)

    async def exists_active(self, user_id: str, todo_id: str) -> bool:
        count = await self.collection.count_documents(
            {
                "$and": [
                    {TODO.USER_ID: user_id},
                    {TODO.TODO_ID: todo_id},
                    {TODO.DELETE_DATE: None},
                ]
            }
        )
        return count > 0

    async def update_by_user_and_todo(
        self, user_id: str, todo_id: str, fields: Dict[str, Any]
    ) -> int:
        result = await self.collection.update_one(
            {
                "$and": [
                    {TODO.USER_ID: user_id},
                    {TODO.TODO_ID: todo_id},
                    {TODO.DELETE_DATE: None},
                ]
            },
            {"$set": fields},
        )
        return result.matched_count

    async def soft_delete_by_todo_id(self, todo_id: str, delete_date: str) -> int:
        result = await self.collection.update_one(
            {
                "$and": [
                    {TODO.TODO_ID: todo_id},
                    {TODO.DELETE_DATE: {"$eq": None}},
                ]
            },
            {"$set": {TODO.DELETE_DATE: delete_date}},
        )
        return result.matched_count
