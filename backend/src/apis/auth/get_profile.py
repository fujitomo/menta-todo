from typing import Optional

from constants import BasicResponses, Endpoints, Tags
from constants.other import ERROR_MESSAGE, REGISTRANT
from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPBearer
from funcs import AuthFuncs, DbFuncs, ExceptionFuncs
from funcs.util_funcs import UtilFuncs
from pydantic import BaseModel


class Response(BaseModel):
    user_name: Optional[str] = None
    email: Optional[str] = None
    birthday: Optional[str] = None
    avatar_photo: Optional[str] = None
    avatar_name: Optional[str] = None


router = APIRouter()

ENDPOINT = Endpoints.Auth.get_profile
TAGS = [Tags.auth]
RESPONSES = BasicResponses.set_success_model(Response)

bearer_scheme = HTTPBearer()


@router.get(
    ENDPOINT, tags=TAGS, responses=RESPONSES, dependencies=[Depends(bearer_scheme)]
)
async def endpoint(
    request: Request,
    repos=Depends(DbFuncs.get_repos),
):
    token_info: AuthFuncs.TokenPayload = request.state.token_info

    profile = await repos.registrant.find_profile(token_info.user_id)

    if profile is not None and profile.get(REGISTRANT.AVATAR_PHOTO):
        profile[REGISTRANT.AVATAR_PHOTO] = UtilFuncs.create_signed_url(
            profile.get(REGISTRANT.AVATAR_PHOTO)
        )

    if not profile:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    return Response(**profile)
