from funcs.util_funcs import UtilFuncs
from constants import BasicResponses, Endpoints, Tags
from constants.models import TodoResponsModel
from constants.other import ERROR_MESSAGE, TODO
from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPBearer
from funcs import AuthFuncs, DbFuncs, ExceptionFuncs
from pydantic import BaseModel


class RequestModel(BaseModel):
    todo_id: str


router = APIRouter()

ENDPOINT = Endpoints.Todo.get_todo
TAGS = [Tags.todo]
RESPONSES = BasicResponses.set_success_model(TodoResponsModel)

bearer_scheme = HTTPBearer()

@router.post(
    ENDPOINT,
    tags=TAGS,
    responses=RESPONSES,
    dependencies=[Depends(bearer_scheme)]
)
async def endpoint(
    request: Request,
    request_model: RequestModel,
    repos=Depends(DbFuncs.get_repos),
):
    token_info: AuthFuncs.TokenPayload = request.state.token_info

    todo_data = await repos.todo.get_by_user_and_todo(
        token_info.user_id, request_model.todo_id
    )

    if not todo_data:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    processed_attachments = []
    attachments = todo_data.get(TODO.ATTACHMENTS) or []
    if attachments:
        for attachment in attachments:
            if attachment:
                processed_attachments.append(UtilFuncs.create_signed_url(attachment))
            else:
                processed_attachments.append("")

        todo_data[TODO.ATTACHMENTS] = processed_attachments

    return TodoResponsModel(**todo_data)
