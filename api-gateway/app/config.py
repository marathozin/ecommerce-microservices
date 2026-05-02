from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env")

    AUTH_SERVICE_URL: str
    CATALOG_SERVICE_URL: str
    ORDER_SERVICE_URL: str


settings = Settings()