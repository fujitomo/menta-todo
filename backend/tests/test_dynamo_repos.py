import asyncio
import os
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_DEFAULT_REGION", "ap-northeast-1")

from constants.models import TodoListRequestModel  # noqa: E402
from constants.other import REGISTRANT, TODO  # noqa: E402
from repositories.dynamo_repos import (  # noqa: E402
    GSI_EMAIL,
    GSI_TODO_ID,
    DynamoRegistrantRepo,
    DynamoTodoRepo,
)


def _create_tables(resource):
    client = resource.meta.client
    client.create_table(
        TableName="registrant",
        KeySchema=[{"AttributeName": REGISTRANT.USER_ID, "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": REGISTRANT.USER_ID, "AttributeType": "S"},
            {"AttributeName": REGISTRANT.EMAIL, "AttributeType": "S"},
        ],
        GlobalSecondaryIndexes=[
            {
                "IndexName": GSI_EMAIL,
                "KeySchema": [{"AttributeName": REGISTRANT.EMAIL, "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
                "ProvisionedThroughput": {
                    "ReadCapacityUnits": 5,
                    "WriteCapacityUnits": 5,
                },
            }
        ],
        ProvisionedThroughput={"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
    )
    client.create_table(
        TableName="todo",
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
                "KeySchema": [{"AttributeName": TODO.TODO_ID, "KeyType": "HASH"}],
                "Projection": {"ProjectionType": "ALL"},
                "ProvisionedThroughput": {
                    "ReadCapacityUnits": 5,
                    "WriteCapacityUnits": 5,
                },
            }
        ],
        ProvisionedThroughput={"ReadCapacityUnits": 5, "WriteCapacityUnits": 5},
    )


@pytest.fixture
def dynamo_repos():
    with mock_aws():
        resource = boto3.resource("dynamodb", region_name="ap-northeast-1")
        _create_tables(resource)
        yield (
            DynamoRegistrantRepo(resource.Table("registrant")),
            DynamoTodoRepo(resource.Table("todo")),
        )


def test_registrant_login_and_profile(dynamo_repos):
    registrant, _ = dynamo_repos

    async def run():
        await registrant.insert(
            {
                REGISTRANT.USER_ID: "user-1",
                REGISTRANT.EMAIL: "user@example.com",
                REGISTRANT.PASSWORD: "hashed",
                REGISTRANT.IS_AUTHENTICATED: True,
                REGISTRANT.DELETE_DATE: None,
            }
        )
        login_user = await registrant.find_login("user@example.com")
        assert login_user[REGISTRANT.USER_ID] == "user-1"

        matched = await registrant.update_by_user_id(
            "user-1",
            {
                REGISTRANT.USER_NAME: "Taro",
                REGISTRANT.BIRTHDAY: "1990-01-01",
            },
        )
        assert matched == 1
        profile = await registrant.find_profile("user-1")
        assert profile[REGISTRANT.USER_NAME] == "Taro"

        cleared = await registrant.update_by_user_id(
            "user-1",
            {REGISTRANT.ONETIME_PASSWORD: None},
        )
        assert cleared == 1
        stored = await registrant.find_by_user_id("user-1")
        assert stored[REGISTRANT.ONETIME_PASSWORD] is None

    asyncio.run(run())


def test_todo_crud_and_list_filter(dynamo_repos):
    _, todo = dynamo_repos

    async def run():
        await todo.insert(
            {
                TODO.USER_ID: "user-1",
                TODO.TODO_ID: "todo-1",
                TODO.TITLE: "Buy milk",
                TODO.DESCRIPTION: "from store",
                TODO.TAGS: ["home"],
                TODO.ATTACHMENTS: [],
                TODO.CURRENT_STATE: "作業中",
                TODO.DELETE_DATE: None,
            }
        )
        await todo.insert(
            {
                TODO.USER_ID: "user-1",
                TODO.TODO_ID: "todo-2",
                TODO.TITLE: "Write report",
                TODO.TAGS: ["work"],
                TODO.DELETE_DATE: None,
            }
        )

        fetched = await todo.get_by_user_and_todo("user-1", "todo-1")
        assert fetched[TODO.TITLE] == "Buy milk"
        assert TODO.ATTACHMENTS_HASH not in fetched

        listed = await todo.list_todos(
            "user-1",
            TodoListRequestModel(title="milk"),
        )
        assert len(listed) == 1
        assert listed[0][TODO.TODO_ID] == "todo-1"

        updated = await todo.update_by_user_and_todo(
            "user-1",
            "todo-1",
            {TODO.TITLE: "Buy oat milk"},
        )
        assert updated == 1

        deleted = await todo.soft_delete_by_todo_id("todo-1", "2026-12-26T00:00:00+09:00")
        assert deleted == 1
        assert await todo.get_by_user_and_todo("user-1", "todo-1") is None
        remaining = await todo.list_todos("user-1", TodoListRequestModel())
        assert [item[TODO.TODO_ID] for item in remaining] == ["todo-2"]

    asyncio.run(run())
