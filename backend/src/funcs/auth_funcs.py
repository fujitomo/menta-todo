import datetime
import logging
import random
import re
import string
from enum import Enum
from typing import Any

import bcrypt
import jwt
from constants import env
from constants.other import ERROR_MESSAGE, REGISTRANT
from jwt.exceptions import DecodeError
from pydantic import BaseModel

from .exception_funcs import ExceptionFuncs

# bcrypt は平文を最大 72 バイトまで（passlib は bcrypt 4.1+ と非互換のため公式 bcrypt のみ使用）
_BCRYPT_MAX_PASSWORD_BYTES = 72


def _password_bytes_for_bcrypt(password: str) -> bytes:
    """登録・検証で同一のバイト列を使う（72 バイト超は先頭 72 バイトに切り詰め）。"""
    data = password.encode("utf-8")
    if len(data) <= _BCRYPT_MAX_PASSWORD_BYTES:
        return data
    return data[:_BCRYPT_MAX_PASSWORD_BYTES]

# ロガー設定
logger = logging.getLogger(__name__)


class TokenType(Enum):
    ACCESS = "access_token"
    TMP = "tmp_token"
    REFRESH = "refresh_token"


class TokenPayload(BaseModel):
    user_id: str
    exp: int
    type: str


class AuthFuncs:
    @staticmethod
    def check_token(token, expected_type) -> TokenPayload:
        try:
            payload = jwt.decode(
                token,
                str(env.JWT_SECRET_KEY),
                algorithms=["HS256"],
            )

            # トークンのtypeをチェック
            if payload["type"] != expected_type:
                ExceptionFuncs.raise_unauthorized(ERROR_MESSAGE.TOKEN_AUTHORITY)

            return TokenPayload(**payload)
        except (jwt.ExpiredSignatureError, ValueError, DecodeError):
            return None
        except Exception:
            # 本番環境ではスタックトレースを制限
            if env.DEBUG_MODE:
                logger.exception("Token validation error")
            else:
                logger.error("Token validation failed")
            ExceptionFuncs.raise_unauthorized(ERROR_MESSAGE.TOKEN_AUTHORITY)

    @staticmethod
    def create_token(payload: TokenPayload) -> str:
        return jwt.encode(
            payload.model_dump(),  # Pydantic v2: dict() → model_dump()
            env.JWT_SECRET_KEY,
            algorithm="HS256",
        )

    @staticmethod
    def create_hash(password: str) -> str:
        """パスワードをbcryptでハッシュ化（$2b$ 形式。旧 passlib 生成ハッシュも検証可能）。"""
        raw = _password_bytes_for_bcrypt(password)
        return bcrypt.hashpw(raw, bcrypt.gensalt(rounds=12)).decode("ascii")

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """平文パスワードとハッシュ化されたパスワードを検証"""
        raw = _password_bytes_for_bcrypt(plain_password)
        try:
            return bcrypt.checkpw(raw, hashed_password.encode("utf-8"))
        except ValueError:
            return False

    @staticmethod
    def random_name(num: int) -> str:
        randlst = [
            random.choice(string.ascii_letters + string.digits) for _ in range(num)
        ]
        return "".join(randlst)

    @staticmethod
    async def email_exists(registrant_repo: Any, email: str, is_authnticated: bool):
        return await registrant_repo.find_by_email(email, is_authnticated)

    @staticmethod
    def get_access_token(user_id: str) -> str:
        payload = TokenPayload(
            user_id=user_id,
            type=TokenType.ACCESS.value,
            exp=int(
                (datetime.datetime.utcnow() + datetime.timedelta(hours=+1)).timestamp()
            ),
        )
        return AuthFuncs.create_token(payload)

    @staticmethod
    def get_refresh_token(user_id: str) -> str:
        payload = TokenPayload(
            user_id=user_id,
            type=TokenType.REFRESH.value,
            exp=int(
                (datetime.datetime.utcnow() + datetime.timedelta(days=+90)).timestamp()
            ),
        )
        return AuthFuncs.create_token(payload)

    # complieすると処理が速い
    repatter_email = re.compile(r"(^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$)")

    @staticmethod
    def is_email_format(email: str):
        return AuthFuncs.repatter_email.match(email)

    @staticmethod
    def is_password_format(password: str):
        if len(password) < 8 or len(password) > 25:
            return False
        # bcrypt は 72 バイト超を拒否するため、UTF-8 バイト長も制限
        if len(password.encode("utf-8")) > _BCRYPT_MAX_PASSWORD_BYTES:
            return False
        return True

    @staticmethod
    async def get_avatar_photo_hash(registrant_repo: Any, usrId: str) -> str:
        profile = await registrant_repo.find_by_user_id(usrId)
        result = profile[REGISTRANT.AVATAR_PHOTO_HASH]
        return str(result)

    @staticmethod
    async def get_avatar_photo(registrant_repo: Any, usrId: str) -> str:
        profile = await registrant_repo.find_by_user_id(usrId)
        result = profile[REGISTRANT.AVATAR_PHOTO]
        return str(result)

    @staticmethod
    def get_next_number_genration(number_genration: str) -> str:
        if number_genration[0:8] != AuthFuncs.get_new_number()[0:8]:
            result = AuthFuncs.get_new_number()
        else:
            today = datetime.date.today()
            # 処理日の4桁表示
            today_md = today.strftime("%m%d")

            if (
                int(number_genration[8:9]) + 1 > int(REGISTRANT.MAX_NUMBER_GENRATION)
                and today_md == number_genration[4:8]
            ):
                ExceptionFuncs.raise_unauthorized(ERROR_MESSAGE.ONEPASSWORD_GENERATION)
            num = number_genration[8:9]
            result = number_genration[0:8] + str(int(num) + 1)
        return result

    @staticmethod
    def get_next_number_verification(number_verification: str) -> str:
        if number_verification[0:8] != AuthFuncs.get_new_number()[0:8]:
            return AuthFuncs.get_new_number()

        if int(number_verification[8:9]) + 1 > int(REGISTRANT.MAX_NUMBER_VERIFICATION):
            ExceptionFuncs.raise_unauthorized(ERROR_MESSAGE.ONEPASSWORD_INSPECTION)
        num = number_verification[8:9]
        return number_verification[0:8] + str(int(num) + 1)

    @staticmethod
    def get_new_number():
        now = datetime.datetime.now()
        return f"{now:%Y%m%d}1"
