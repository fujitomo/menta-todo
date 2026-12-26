from typing import Any, Dict, List, Optional

from boto3.dynamodb.conditions import Attr, Key
from botocore.exceptions import ClientError
from constants import env
from constants.models import TodoListRequestModel
from constants.other import REGISTRANT, TODO

from .common import (
    REGISTRANT_OPTIONAL_KEYS,
    TODO_OPTIONAL_KEYS,
    normalize_item,
    omit_none,
)
from .todo_filters import drop_todo_private_fields, filter_todolist

GSI_EMAIL = "gsi_email"
GSI_TODO_ID = "gsi_todo_id"


def _is_conditional_failure(error: ClientError) -> bool:
    return error.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"


def _build_update_args(fields: Dict[str, Any]) -> Dict[str, Any]:
    set_parts: List[str] = []
    remove_parts: List[str] = []
    names: Dict[str, str] = {}
    values: Dict[str, Any] = {}

    for index, (key, value) in enumerate(fields.items()):
        name_token = f"#k{index}"
        names[name_token] = key
        if value is None:
            remove_parts.append(name_token)
        else:
            value_token = f":v{index}"
            values[value_token] = value
            set_parts.append(f"{name_token} = {value_token}")

    expressions: List[str] = []
    if set_parts:
        expressions.append("SET " + ", ".join(set_parts))
    if remove_parts:
        expressions.append("REMOVE " + ", ".join(remove_parts))

    args: Dict[str, Any] = {
        "UpdateExpression": " ".join(expressions),
        "ExpressionAttributeNames": names,
    }
    if values:
        args["ExpressionAttributeValues"] = values
    return args


def _query_all(table, **kwargs) -> List[Dict[str, Any]]:
    items: List[Dict[str, Any]] = []
    response = table.query(**kwargs)
    items.extend(response.get("Items", []))
    while "LastEvaluatedKey" in response:
        response = table.query(
            ExclusiveStartKey=response["LastEvaluatedKey"],
            **kwargs,
        )
        items.extend(response.get("Items", []))
    return items


class DynamoRegistrantRepo:
    def __init__(self, table):
        self.table = table

    def _normalize(self, item: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        return normalize_item(item, REGISTRANT_OPTIONAL_KEYS)

    async def find_by_user_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        response = self.table.get_item(
            Key={REGISTRANT.USER_ID: user_id},
            ConsistentRead=True,
        )
        return self._normalize(response.get("Item"))

    async def find_by_email(
        self, email: str, is_authenticated: bool
    ) -> Optional[Dict[str, Any]]:
        items = _query_all(
            self.table,
            IndexName=GSI_EMAIL,
            KeyConditionExpression=Key(REGISTRANT.EMAIL).eq(email),
            FilterExpression=Attr(REGISTRANT.IS_AUTHENTICATED).eq(is_authenticated),
        )
        if not items:
            return None
        return self._normalize(items[0])

    async def find_login(self, email: str) -> Optional[Dict[str, Any]]:
        items = _query_all(
            self.table,
            IndexName=GSI_EMAIL,
            KeyConditionExpression=Key(REGISTRANT.EMAIL).eq(email),
            FilterExpression=Attr(REGISTRANT.IS_AUTHENTICATED).eq(True)
            & Attr(REGISTRANT.DELETE_DATE).not_exists(),
        )
        if not items:
            return None
        return self._normalize(items[0])

    async def find_profile(self, user_id: str) -> Optional[Dict[str, Any]]:
        item = await self.find_by_user_id(user_id)
        if not item:
            return None
        if item.get(REGISTRANT.BIRTHDAY) is None or item.get(REGISTRANT.DELETE_DATE):
            return None
        return {
            REGISTRANT.USER_NAME: item.get(REGISTRANT.USER_NAME),
            REGISTRANT.EMAIL: item.get(REGISTRANT.EMAIL),
            REGISTRANT.BIRTHDAY: item.get(REGISTRANT.BIRTHDAY),
            REGISTRANT.AVATAR_PHOTO: item.get(REGISTRANT.AVATAR_PHOTO),
            REGISTRANT.AVATAR_NAME: item.get(REGISTRANT.AVATAR_NAME),
        }

    async def find_password(self, user_id: str) -> Optional[Dict[str, Any]]:
        item = await self.find_by_user_id(user_id)
        if not item or item.get(REGISTRANT.DELETE_DATE):
            return None
        return {REGISTRANT.PASSWORD: item.get(REGISTRANT.PASSWORD)}

    async def insert(self, item: Dict[str, Any]) -> bool:
        self.table.put_item(Item=omit_none(item))
        return True

    async def update_unauthenticated_by_email(
        self, email: str, fields: Dict[str, Any]
    ) -> int:
        items = _query_all(
            self.table,
            IndexName=GSI_EMAIL,
            KeyConditionExpression=Key(REGISTRANT.EMAIL).eq(email),
            FilterExpression=Attr(REGISTRANT.DELETE_DATE).not_exists(),
        )
        if not items:
            return 0
        user_id = items[0][REGISTRANT.USER_ID]
        return await self.update_by_user_id(user_id, fields, require_not_deleted=True)

    async def update_by_user_id(
        self,
        user_id: str,
        fields: Dict[str, Any],
        *,
        require_not_deleted: bool = True,
        require_birthday: bool = False,
    ) -> int:
        args = _build_update_args(fields)
        conditions = []
        if require_not_deleted:
            conditions.append(Attr(REGISTRANT.DELETE_DATE).not_exists())
        if require_birthday:
            conditions.append(Attr(REGISTRANT.BIRTHDAY).exists())
        if conditions:
            condition = conditions[0]
            for extra in conditions[1:]:
                condition = condition & extra
            args["ConditionExpression"] = condition
        try:
            self.table.update_item(
                Key={REGISTRANT.USER_ID: user_id},
                **args,
            )
            return 1
        except ClientError as error:
            if _is_conditional_failure(error):
                return 0
            raise


class DynamoTodoRepo:
    def __init__(self, table):
        self.table = table

    def _normalize(self, item: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        return normalize_item(item, TODO_OPTIONAL_KEYS)

    async def insert(self, item: Dict[str, Any]) -> bool:
        self.table.put_item(Item=omit_none(item))
        return True

    async def get_by_user_and_todo(
        self, user_id: str, todo_id: str
    ) -> Optional[Dict[str, Any]]:
        response = self.table.get_item(
            Key={TODO.USER_ID: user_id, TODO.TODO_ID: todo_id},
            ConsistentRead=True,
        )
        item = self._normalize(response.get("Item"))
        if not item or item.get(TODO.DELETE_DATE):
            return None
        return drop_todo_private_fields(item)

    async def get_by_todo_id(self, todo_id: str) -> Optional[Dict[str, Any]]:
        items = _query_all(
            self.table,
            IndexName=GSI_TODO_ID,
            KeyConditionExpression=Key(TODO.TODO_ID).eq(todo_id),
            FilterExpression=Attr(TODO.DELETE_DATE).not_exists(),
        )
        if not items:
            return None
        item = self._normalize(items[0])
        return {
            TODO.ATTACHMENTS: item.get(TODO.ATTACHMENTS),
            TODO.ATTACHMENTS_HASH: item.get(TODO.ATTACHMENTS_HASH),
            TODO.CURRENT_STATE: item.get(TODO.CURRENT_STATE),
            TODO.USER_ID: item.get(TODO.USER_ID),
            TODO.TODO_ID: item.get(TODO.TODO_ID),
        }

    async def list_todos(
        self, user_id: str, request_model: TodoListRequestModel
    ) -> List[Dict[str, Any]]:
        items = _query_all(
            self.table,
            KeyConditionExpression=Key(TODO.USER_ID).eq(user_id),
            FilterExpression=Attr(TODO.DELETE_DATE).not_exists(),
        )
        normalized = [
            drop_todo_private_fields(self._normalize(item))
            for item in items
        ]
        return filter_todolist(normalized, request_model)

    async def exists_active(self, user_id: str, todo_id: str) -> bool:
        item = await self.get_by_user_and_todo(user_id, todo_id)
        return item is not None

    async def update_by_user_and_todo(
        self, user_id: str, todo_id: str, fields: Dict[str, Any]
    ) -> int:
        args = _build_update_args(fields)
        args["ConditionExpression"] = Attr(TODO.DELETE_DATE).not_exists()
        try:
            self.table.update_item(
                Key={TODO.USER_ID: user_id, TODO.TODO_ID: todo_id},
                **args,
            )
            return 1
        except ClientError as error:
            if _is_conditional_failure(error):
                return 0
            raise

    async def soft_delete_by_todo_id(self, todo_id: str, delete_date: str) -> int:
        items = _query_all(
            self.table,
            IndexName=GSI_TODO_ID,
            KeyConditionExpression=Key(TODO.TODO_ID).eq(todo_id),
            FilterExpression=Attr(TODO.DELETE_DATE).not_exists(),
        )
        if not items:
            return 0
        item = items[0]
        return await self.update_by_user_and_todo(
            item[TODO.USER_ID],
            item[TODO.TODO_ID],
            {TODO.DELETE_DATE: delete_date},
        )


def create_dynamodb_resource():
    import boto3

    kwargs: Dict[str, Any] = {"region_name": env.AWS_REGION_NAME}
    if env.DYNAMODB_ENDPOINT_URL:
        kwargs["endpoint_url"] = env.DYNAMODB_ENDPOINT_URL
        kwargs["aws_access_key_id"] = env.ACCESS_KEY_ID or "local"
        kwargs["aws_secret_access_key"] = env.SECRET_ACCESS_KEY or "local"
    elif env.ACCESS_KEY_ID and env.SECRET_ACCESS_KEY:
        kwargs["aws_access_key_id"] = env.ACCESS_KEY_ID
        kwargs["aws_secret_access_key"] = env.SECRET_ACCESS_KEY
    return boto3.resource("dynamodb", **kwargs)


def ensure_local_tables(resource) -> None:
    if not env.DYNAMODB_ENDPOINT_URL:
        return

    existing = {table.name for table in resource.tables.all()}
    client = resource.meta.client

    if env.DYNAMODB_REGISTRANT_TABLE not in existing:
        client.create_table(
            TableName=env.DYNAMODB_REGISTRANT_TABLE,
            KeySchema=[{"AttributeName": REGISTRANT.USER_ID, "KeyType": "HASH"}],
            AttributeDefinitions=[
                {"AttributeName": REGISTRANT.USER_ID, "AttributeType": "S"},
                {"AttributeName": REGISTRANT.EMAIL, "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": GSI_EMAIL,
                    "KeySchema": [
                        {"AttributeName": REGISTRANT.EMAIL, "KeyType": "HASH"}
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                    "ProvisionedThroughput": {
                        "ReadCapacityUnits": 5,
                        "WriteCapacityUnits": 5,
                    },
                }
            ],
            ProvisionedThroughput={"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
        )
        client.get_waiter("table_exists").wait(
            TableName=env.DYNAMODB_REGISTRANT_TABLE
        )

    if env.DYNAMODB_TODO_TABLE not in existing:
        client.create_table(
            TableName=env.DYNAMODB_TODO_TABLE,
            KeySchema=[
                {"AttributeName": TODO.USER_ID, "KeyType": "HASH"},
                {"AttributeName": TODO.TODO_ID, "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": TODO.USER_ID, "AttributeType": "S"},
                {"AttributeName": TODO.TODO_ID, "AttributeType": "S"},
            ],
            GlobalSecondaryIndexes=[
                {
                    "IndexName": GSI_TODO_ID,
                    "KeySchema": [
                        {"AttributeName": TODO.TODO_ID, "KeyType": "HASH"}
                    ],
                    "Projection": {"ProjectionType": "ALL"},
                    "ProvisionedThroughput": {
                        "ReadCapacityUnits": 5,
                        "WriteCapacityUnits": 5,
                    },
                }
            ],
            ProvisionedThroughput={"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
        )
        client.get_waiter("table_exists").wait(TableName=env.DYNAMODB_TODO_TABLE)
