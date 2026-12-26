from constants import BasicResponses, Endpoints, Tags
from constants.other import EMAIL_MESSAGE, ERROR_MESSAGE, REGISTRANT, SUCCESS_MESSAGE
from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPBearer
from funcs import AuthFuncs, DbFuncs, ExceptionFuncs, UtilFuncs, send_mail
from funcs.util_funcs import UtilFuncs
from pydantic import BaseModel, EmailStr


class RequestModel(BaseModel):
    email: EmailStr  # NoSQLインジェクション対策: 厳密なメールアドレス検証


class Response(BaseModel):
    message: str


router = APIRouter()

ENDPOINT = Endpoints.Auth.update_email
TAGS = [Tags.auth]
RESPONSES = BasicResponses.set_success_model(Response)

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

    email = request_model.email
    res = AuthFuncs.is_email_format(email)
    if not res:
        ExceptionFuncs.raise_bad_request(ERROR_MESSAGE.INVALID_MAIL_FORMAT)

    is_email_exists = await AuthFuncs.email_exists(repos.registrant, request_model.email, True)

    if is_email_exists:
        ExceptionFuncs.raise_conflict(ERROR_MESSAGE.DUPLICATED)

    user = await repos.registrant.find_by_user_id(token_info.user_id)

    if not user:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    onePassword = AuthFuncs.random_name(6)
    matched_count = await repos.registrant.update_by_user_id(
        token_info.user_id,
        {
            REGISTRANT.EMAIL_UPDATE: email,
            REGISTRANT.ONETIME_PASSWORD: onePassword,
            REGISTRANT.NUMBER_GENRATION: AuthFuncs.get_next_number_genration(
                user.get(REGISTRANT.NUMBER_GENRATION) or REGISTRANT.INIT_NUMBER_GENRATION
            ),
            REGISTRANT.UPDATE_DATE: UtilFuncs.get_now_isodatetime(),
        },
    )

    if matched_count == 0:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    try:
        await send_mail.send_mail_aws(
            EMAIL_MESSAGE.AWS_EMAIL_SUBJECT,
            email,
            EMAIL_MESSAGE.AWS_EMAIL_BODY.format(onePassword=onePassword),
        )
    except send_mail.SesEmailRejectedError as e:
        ExceptionFuncs.raise_bad_request(str(e))
    return Response(message=SUCCESS_MESSAGE.UPDATE)
