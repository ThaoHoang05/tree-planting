from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Cau hinh he thong doc tu bien moi truong hoac file .env."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "sqlite:///./tuoicay.db"

    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_user: str = "backend"
    mqtt_password: str = ""

    jwt_secret: str = "dev_jwt_secret_change_me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    admin_username: str = "admin"
    admin_password: str = "admin123"
    ai_api_key: str = "dev_ai_api_key_change_me"

    cors_origins: str = "http://localhost:8000"
    command_timeout_sec: int = 10
    offline_threshold_sec: int = 600

    # Toa do mac dinh cho Open-Meteo neu thiet bi chua khai bao (TP.HCM)
    default_lat: float = 10.7769
    default_lon: float = 106.7009

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
