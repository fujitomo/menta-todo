from constants import BasicResponses, Endpoints, Tags
from constants.other import ERROR_MESSAGE, REGISTRANT
from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPBearer
from funcs import AuthFuncs, DbFuncs, ExceptionFuncs, UtilFuncs
from pydantic import BaseModel


class RequestModel(BaseModel):
    onetimepassword: str


class Response(BaseModel):
    accesstoken: str
    refreshtoken: str


router = APIRouter()

ENDPOINT = Endpoints.Auth.email_authentication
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
    token_info = request.state.token_info
    user = await repos.registrant.find_by_user_id(token_info.user_id)

    if not user:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    if user[REGISTRANT.IS_AUTHENTICATED]:
        ExceptionFuncs.raise_conflict(ERROR_MESSAGE.DUPLICATED)

    if user[REGISTRANT.ONETIME_PASSWORD] != request_model.onetimepassword:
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
            REGISTRANT.IS_AUTHENTICATED: True,
            REGISTRANT.ONETIME_PASSWORD: None,
            REGISTRANT.NUMBER_GENRATION: REGISTRANT.INIT_NUMBER_GENRATION,
            REGISTRANT.NUMBER_VERIFICATION: REGISTRANT.INIT_NUMBER_VERIFICATION,
            REGISTRANT.UPDATE_DATE: UtilFuncs.get_now_isodatetime(),
        },
    )

    if matched_count == 0:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    access_token = AuthFuncs.get_access_token(token_info.user_id)
    refresh_token = AuthFuncs.get_refresh_token(token_info.user_id)

    return Response(accesstoken=access_token, refreshtoken=refresh_token)
