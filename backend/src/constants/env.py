import os
from pathlib import Path
from typing import Optional, Tuple

from pydantic import BaseModel, Field, model_validator


def _parse_env_line(line: str) -> Optional[Tuple[str, str]]:
    line = line.strip()
    if not line or line.startswith("#"):
        return None
    if "=" not in line:
        return None
    key, _, value = line.partition("=")
    key = key.strip()
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        value = value[1:-1]
    if not key:
        return None
    return key, value


def _load_env_file(path: Path, *, only_if_missing: bool) -> None:
    """KEY=VALUE 形式の .env 系ファイルを os.environ に取り込む。"""
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        parsed = _parse_env_line(raw)
        if not parsed:
            continue
        key, value = parsed
        if only_if_missing and key in os.environ:
            continue
        os.environ[key] = value


def _load_local_env_files() -> None:
    """backend/.env.sandbox → .env.sandbox.local（後者で上書き）を読み込む。"""
    # backend/src/constants/env.py → parents[2] == backend/
    backend_dir = Path(__file__).resolve().parents[2]
    _load_env_file(backend_dir / ".env.sandbox", only_if_missing=True)
    _load_env_file(backend_dir / ".env.sandbox.local", only_if_missing=False)


_load_local_env_files()


class EnvModel(BaseModel):
    SERVER_LAMBDA: str = "FALSE"
    DB_TYPE: str
    JWT_SECRET_KEY: str
    MONGO_USERNAME: Optional[str] = ""
    MONGO_PASSWORD: Optional[str] = ""
    MONGO_HOSTNAME: Optional[str] = ""
    MONGO_PORT: Optional[int] = 27017
    MONGO_DB: Optional[str] = ""
    DYNAMODB_REGISTRANT_TABLE: str = "registrant"
    DYNAMODB_TODO_TABLE: str = "todo"
    DYNAMODB_ENDPOINT_URL: Optional[str] = ""
    IAM_USERNAME: Optional[str] = ""
    SMTP_USERNAME: str
    SMTP_PASSWORD: str
    USER_NAME: Optional[str] = ""
    PASSWORD: Optional[str] = ""
    ACCESS_KEY_ID: Optional[str] = ""
    SECRET_ACCESS_KEY: Optional[str] = ""
    CONSOLE_LOGIN_LINK: Optional[str] = ""
    FROM_NAME: str
    FROM_EMAIL: str
    S3_BUCKET_NAME: str
    AWS_CLOUDFRONT_URL: str
    AWS_REGION_NAME: str
    AWS_CLOUDFRONT_KEY: str
    AWS_CLOUDFRONT_PEM: str
    SSL_CERT_PATH: Optional[str] = ""
    CLUSTER_ENDPOINT: Optional[str] = ""
    AWSMAIL_HOST: str
    ALLOWED_ORIGINS: Optional[str] = ""
    DEBUG_MODE: bool = False

    @model_validator(mode="after")
    def validate_db_settings(self):
        if self.DB_TYPE in ("MONGO_DB", "DOCUMENT_DB"):
            missing = [
                name
                for name, value in (
                    ("MONGO_USERNAME", self.MONGO_USERNAME),
                    ("MONGO_PASSWORD", self.MONGO_PASSWORD),
                    ("MONGO_HOSTNAME", self.MONGO_HOSTNAME),
                    ("MONGO_DB", self.MONGO_DB),
                )
                if not value
            ]
            if missing:
                raise ValueError(
                    "MongoDB / DocumentDB 利用時は次の環境変数が必要です: "
                    + ", ".join(missing)
                )
        elif self.DB_TYPE == "DYNAMODB":
            if not self.DYNAMODB_REGISTRANT_TABLE or not self.DYNAMODB_TODO_TABLE:
                raise ValueError(
                    "DYNAMODB 利用時は DYNAMODB_REGISTRANT_TABLE と DYNAMODB_TODO_TABLE が必要です"
                )
        else:
            raise ValueError(
                "DB_TYPE は MONGO_DB / DOCUMENT_DB / DYNAMODB のいずれかを指定してください"
            )
        return self


env = EnvModel(**os.environ)
