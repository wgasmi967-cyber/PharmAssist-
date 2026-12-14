from datetime import time
from zoneinfo import ZoneInfo

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")
    database_url: str = "postgresql+psycopg://pharmassist:change-me@localhost:5432/pharmassist"
    database_password: str | None = None
    cookie_secure: bool = True
    session_hours: int = 8
    allowed_origin: str = "http://localhost:5173"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_documents_bucket: str = "hr-documents"
    document_max_bytes: int = 10 * 1024 * 1024
    hf_token: str = ""
    hf_model: str = "meta-llama/Llama-3.3-70B-Instruct"
    llm_provider: str = "huggingface"
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: str = ""
    llm_model: str = ""
    pharmacy_timezone: str = "Europe/Paris"
    weekday_morning: time = time(8)
    weekday_afternoon: time = time(14)
    saturday_morning: time = time(9)
    saturday_afternoon: time = time(14)

    @field_validator("pharmacy_timezone")
    @classmethod
    def valid_pharmacy_timezone(cls, value: str) -> str:
        ZoneInfo(value)
        return value

    @property
    def sqlalchemy_url(self) -> URL:
        url = make_url(self.database_url)
        if self.database_password is None:
            return url
        return url.set(password=self.database_password)


settings = Settings()
