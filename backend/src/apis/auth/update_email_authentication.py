from constants import BasicResponses, Endpoints, Tags
from constants.other import (
    ERROR_MESSAGE,
    REGISTRANT,
    SUCCESS_MESSAGE,
)
from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPBearer
from funcs import AuthFuncs, DbFuncs, ExceptionFuncs, UtilFuncs
from pydantic import BaseModel


class RequestModel(BaseModel):
    onetime_password: str


class Response(BaseModel):
    message: str


router = APIRouter()

ENDPOINT = Endpoints.Auth.update_email_authentication
TAGS = [Tags.auth]
RESPONSES = BasicResponses.set_success_model(Response)

bearer_scheme = HTTPBearer()


@router.post(
    ENDPOINT,
    tags=TAGS,
    responses=RESPONSES,
    dependencies=[Depends(bearer_scheme)],
)
async def endpoint(
    request: Request,
    request_model: RequestModel,
    repos=Depends(DbFuncs.get_repos),
):
    token_info: AuthFuncs.TokenPayload = request.state.token_info

    user = await repos.registrant.find_by_user_id(token_info.user_id)

    if not user:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    if user[REGISTRANT.ONETIME_PASSWORD] != request_model.onetime_password:
        number_verification = AuthFuncs.get_next_number_verification(
            user[REGISTRANT.NUMBER_VERIFICATION]
        )
        await repos.registrant.update_by_user_id(
            token_info.user_id,
            {
                REGISTRANT.NUMBER_VERIFICATION: number_verification,
                REGISTRANT.UPDATE_DATE: UtilFuncs.get_now_isodatetime(),
            },
        )
        ExceptionFuncs.raise_unauthorized(ERROR_MESSAGE.TOKEN_PASSWORD)

    matched_count = await repos.registrant.update_by_user_id(
        token_info.user_id,
        {
            REGISTRANT.EMAIL: user[REGISTRANT.EMAIL_UPDATE],
            REGISTRANT.ONETIME_PASSWORD: None,
            REGISTRANT.NUMBER_GENRATION: REGISTRANT.INIT_NUMBER_GENRATION,
            REGISTRANT.NUMBER_VERIFICATION: REGISTRANT.INIT_NUMBER_VERIFICATION,
            REGISTRANT.UPDATE_DATE: UtilFuncs.get_now_isodatetime(),
        },
    )

    if matched_count == 0:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    return Response(message=SUCCESS_MESSAGE.UPDATE)
