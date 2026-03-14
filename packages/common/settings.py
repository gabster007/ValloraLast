from functools import lru_cache
from typing import Literal

from pydantic import Field, PostgresDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', env_file_encoding='utf-8', extra='ignore')

    app_env: Literal['local', 'docker', 'staging', 'prod'] = 'local'
    app_name: str = 'Vallora API'
    api_prefix: str = '/api/v1'
    log_level: str = 'INFO'
    data_root: str = 'data'

    postgres_host: str = 'localhost'
    postgres_port: int = 5432
    postgres_db: str = 'vallora'
    postgres_user: str = 'vallora'
    postgres_password: str = 'vallora'

    redis_url: str = 'redis://localhost:6379/0'

    appwrite_endpoint: str = Field(default='https://cloud.appwrite.io/v1')
    appwrite_project_id: str = Field(default='replace_me')
    appwrite_jwks_url: str | None = None

    rate_limit_per_minute: int = 120
    auth_dev_mode: bool = False
    otel_enabled: bool = False
    otel_exporter_otlp_endpoint: str = 'http://otel-collector:4317'
    openai_api_key: str | None = None
    openai_model: str = 'gpt-4.1'

    @property
    def database_url(self) -> PostgresDsn:
        return PostgresDsn(
            f'postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}'
            f'@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}'
        )

    @property
    def alembic_database_url(self) -> str:
        return (
            f'postgresql+psycopg://{self.postgres_user}:{self.postgres_password}'
            f'@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}'
        )

    @property
    def appwrite_jwks_effective_url(self) -> str:
        if self.appwrite_jwks_url:
            return self.appwrite_jwks_url
        return f'{self.appwrite_endpoint.rstrip("/")}/jwks'


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
