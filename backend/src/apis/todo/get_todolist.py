from typing import List

from constants import BasicResponses, Endpoints, Tags
from constants.models import TodoListRequestModel, TodoResponsModel
from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPBearer
from funcs import AuthFuncs, DbFuncs


router = APIRouter()

ENDPOINT = Endpoints.Todo.get_todolist
TAGS = [Tags.todo]
RESPONSES = BasicResponses.set_success_model(List[TodoResponsModel])

bearer_scheme = HTTPBearer()

@router.post(
    ENDPOINT,
    tags=TAGS,
    responses=RESPONSES,
    dependencies=[Depends(bearer_scheme)]
)
async def endpoint(
    request: Request,
    request_model: TodoListRequestModel,
    repos=Depends(DbFuncs.get_repos),
):
    token_info: AuthFuncs.TokenPayload = request.state.token_info
    todolist_data = await repos.todo.list_todos(token_info.user_id, request_model)
    return [TodoResponsModel(**todo) for todo in todolist_data]
