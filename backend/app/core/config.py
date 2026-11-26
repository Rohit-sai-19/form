
from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path


class Settings(BaseSettings):
    app_name: str = "Universal Application Agent"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"

    database_url: str = (
        "postgresql+psycopg://universal_user:change_me_local"
        "@localhost:5433/universal_agent_phase3"
    )

    cors_origins: str = "http://localhost:3000"
    storage_dir: str = "../storage/uploads"
    max_upload_mb: int = 20

    # Provider-independent AI configuration
    ai_provider: str = "ollama"
    ai_model: str = "qwen3:4b"
    ai_base_url: str = "http://localhost:11434"
    ai_temperature: float = 0.2
    ai_timeout_seconds: int = 120

    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
    )

    @property
    def cors_origin_list(self):
        return [
            item.strip()
            for item in self.cors_origins.split(",")
            if item.strip()
        ]

    @property
    def upload_path(self):
        path = Path(self.storage_dir)

        if not path.is_absolute():
            path = (
                Path(__file__).resolve().parents[3] / path
            ).resolve()

        path.mkdir(parents=True, exist_ok=True)
        return path


settings = Settings()
