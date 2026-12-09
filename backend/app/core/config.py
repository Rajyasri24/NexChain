from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "NexChain API"
    database_url: str = "sqlite:///./runtime/nexchain.db"
    secret_key: str = "change-me"
    access_token_expire_minutes: int = 480
    frontend_origin: str = "http://localhost:5173"
    cookie_secure: bool = False
    model_path: str = "./model_artifacts/delay_model.txt"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


settings = Settings()
