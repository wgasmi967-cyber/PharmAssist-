from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")
    database_url: str = "postgresql+psycopg://pharmassist:change-me@localhost:5432/pharmassist"
    database_password: str | None = None
    cookie_secure: bool = True
    session_hours: int = 8
    allowed_origin: str = "http://localhost:5173"
    hf_token: str = ""
    hf_model: str = "meta-llama/Llama-3.3-70B-Instruct"
    llm_provider: str = "huggingface"
    llm_base_url: str = "https://openrouter.ai/api/v1"
    llm_api_key: str = ""
    llm_model: str = ""

    @property
    def sqlalchemy_url(self) -> URL:
        url = make_url(self.database_url)
        if self.database_password is None:
            return url
        return url.set(password=self.database_password)


settings = Settings()
