from constants import BasicResponses, Endpoints, Tags
from constants.other import ERROR_MESSAGE, SUCCESS_MESSAGE
from fastapi import APIRouter, Depends, Query, Request
from fastapi.security import HTTPBearer
from funcs import AuthFuncs, DbFuncs, ExceptionFuncs, UtilFuncs
from funcs.todo_funcs import TodoFuncs
from pydantic import BaseModel


class RequestModel(BaseModel):
    todo_id: str


class Response(BaseModel):
    message: str


router = APIRouter()

ENDPOINT = Endpoints.Todo.delete_todo
TAGS = [Tags.todo]
RESPONSES = BasicResponses.set_success_model(Response)

bearer_scheme = HTTPBearer()

@router.delete(ENDPOINT,
               tags=TAGS,
               responses=RESPONSES,
               dependencies=[Depends(bearer_scheme)])
async def endpoint(
    request: Request,
    todo_id: str = Query(...),  # DELETEメソッドはリクエストボディを受け取ろうとするとミドルウェア処理で403エラーになるため、クエリパラメータで受け取る
    repos=Depends(DbFuncs.get_repos),
):
    token_info: AuthFuncs.TokenPayload = request.state.token_info

    exists = await repos.todo.exists_active(token_info.user_id, todo_id)

    if not exists:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    matched_count = await repos.todo.soft_delete_by_todo_id(
        todo_id,
        UtilFuncs.get_now_isodatetime(),
    )

    if matched_count == 0:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    is_delete = TodoFuncs.delete_attachments(token_info.user_id,
                                             todo_id)

    if not is_delete:
        ExceptionFuncs.raise_internal_server_error(ERROR_MESSAGE.DELETE_FAILED)

    return Response(message=SUCCESS_MESSAGE.DELETE)
