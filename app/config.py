from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", 
        env_file_encoding="utf-8",
        extra="ignore"
    )

    APP_NAME: str = "Syllab234"
    APP_ENV: str = "development"
    DEBUG: bool = False

    DATABASE_URL: str
    DATABASE_URL_POOLED: str
    AWS_ACCESS_KEY_ID: str
    AWS_SECRET_ACCESS_KEY: str
    AWS_REGION: str
    AWS_ENDPOINT_URL_S3: str
    S3_BUCKET: str

    SECRET_KEY: str 
    NEON_AUTH_BASE_URL: str = ""

settings = Settings()