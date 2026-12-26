from datetime import date
from typing import Optional
from urllib.parse import urlparse

from constants import BasicResponses, Endpoints, Tags
from constants.models import MultiPartModel
from constants.other import (
    ERROR_MESSAGE,
    REGISTRANT,
    SETTINGS,
    SUCCESS_MESSAGE,
)
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.security import HTTPBearer
from funcs import AuthFuncs, DbFuncs, ExceptionFuncs, UtilFuncs
from funcs.upload_file import FileManager
from funcs.util_funcs import UtilFuncs
from pydantic import BaseModel


class RequestModel(MultiPartModel):
    user_name: Optional[str] = None
    birthday: Optional[date] = None
    avatar_name: Optional[str] = None


class Response(BaseModel):
    message: str


router = APIRouter()

ENDPOINT = Endpoints.Auth.update_profile
TAGS = [Tags.auth]
RESPONSES = BasicResponses.set_success_model(Response)

bearer_scheme = HTTPBearer()


@router.post(
    ENDPOINT, tags=TAGS, responses=RESPONSES, dependencies=[Depends(bearer_scheme)]
)
async def endpoint(
    request: Request,
    request_model: RequestModel = Form(...),
    file: Optional[UploadFile] = File(default=None),
    repos=Depends(DbFuncs.get_repos),
):
    token_info: AuthFuncs.TokenPayload = request.state.token_info

    print("file", file)
    matched_count = await repos.registrant.update_by_user_id(
        token_info.user_id,
        {
            REGISTRANT.USER_NAME: request_model.user_name,
            REGISTRANT.BIRTHDAY: UtilFuncs.get_date_isoformat(
                request_model.birthday
            ),
            REGISTRANT.AVATAR_NAME: request_model.avatar_name,
            REGISTRANT.AVATAR_PHOTO: None,
            REGISTRANT.AVATAR_PHOTO_HASH: None,
            REGISTRANT.UPDATE_DATE: UtilFuncs.get_now_isodatetime(),
        },
        require_not_deleted=False,
        require_birthday=True,
    )

    if matched_count == 0:
        ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    if file:
        file_byte = await file.read()

        if len(file_byte) > SETTINGS.MAX_UPLOADFILE_SIZE:
            ExceptionFuncs.raise_entity_too_large(ERROR_MESSAGE.UPLOAD_FILE_SIZE)

        hs = FileManager.hash_binary_to_md5(file_byte)
        db_hs = await AuthFuncs.get_avatar_photo_hash(repos.registrant, token_info.user_id)

        if not db_hs:
            ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

        if hs != db_hs:
            file_manager = FileManager()
            avatar_photo = await AuthFuncs.get_avatar_photo(
                repos.registrant, token_info.user_id
            )

            parsed_url = urlparse(avatar_photo)

            path_only = parsed_url.path.lstrip("/")
            file_manager.delete(f"{path_only}")
            avatar_image = file_manager.upload(
                file_byte, f"{token_info.user_id}/{SETTINGS.FOLDER_AVATAR_PHOTO}"
            )

            matched_count = await repos.registrant.update_by_user_id(
                token_info.user_id,
                {
                    REGISTRANT.AVATAR_PHOTO: avatar_image,
                    REGISTRANT.AVATAR_PHOTO_HASH: hs,
                    REGISTRANT.UPDATE_DATE: UtilFuncs.get_now_isodatetime(),
                },
                require_not_deleted=True,
                require_birthday=True,
            )

            if matched_count == 0:
                ExceptionFuncs.raise_not_found(ERROR_MESSAGE.NOT_FOUND)

    return Response(message=SUCCESS_MESSAGE.UPDATE)
