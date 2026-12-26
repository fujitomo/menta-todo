from constants import BasicResponses, Endpoints, Tags
from constants.other import ERROR_MESSAGE, REGISTRANT, SUCCESS_MESSAGE
from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPBearer
from funcs import AuthFuncs, DbFuncs, ExceptionFuncs, UtilFuncs
from funcs.util_funcs import UtilFuncs
from pydantic import BaseModel


class RequestModel(BaseModel):
    new_password: str
    old_password: str


class Response(BaseModel):
    message: str


router = APIRouter()

ENDPOINT = Endpoints.Auth.update_password
TAGS = [Tags.auth]
RESPONSES = BasicResponses.set_success_model(Response)

bearer_scheme = HTTPBearer()


@router.post(
    ENDPOINT, tags=TAGS, responses=RESPONSES, dependencies=[Depends(bearer_scheme)]
)
async def endpoint(
    request: Request,
    request_model: RequestModel,
    repos=Depends(DbFuncs.get_repos),
):
    token_info: AuthFuncs.TokenPayload = request.state.token_info

    new_password = request_model.new_password
    is_password_format = AuthFuncs.is_password_format(new_password)
    if not is_password_format:
        ExceptionFuncs.raise_bad_request(ERROR_MESSAGE.INVAID_PASSWORD_FORMAT)

    old_password = await repos.registrant.find_password(token_info.user_id)

    if not old_password:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    if not AuthFuncs.verify_password(
        request_model.old_password, old_password[REGISTRANT.PASSWORD]
    ):
        ExceptionFuncs.raise_bad_request(ERROR_MESSAGE.PASSWORD_BEFORE)

    hash_new_password = AuthFuncs.create_hash(request_model.new_password)
    matched_count = await repos.registrant.update_by_user_id(
        token_info.user_id,
        {
            REGISTRANT.PASSWORD: hash_new_password,
            REGISTRANT.UPDATE_DATE: UtilFuncs.get_now_isodatetime(),
        },
    )

    if matched_count == 0:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    return Response(message=SUCCESS_MESSAGE.UPDATE)
