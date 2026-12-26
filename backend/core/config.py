from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    DATABASE_URL: str
    SECRET_KEY: str
    SIM_SPEED: int
    MCP_URL: str
    OPENROUTER_API_KEY: SecretStr
    GROQ_API_KEY: SecretStr

    model_config = SettingsConfigDict(
        env_file = ".env",
        env_file_encoding = "utf-8",
        extra = "ignore"
    )

setting = Settings()
