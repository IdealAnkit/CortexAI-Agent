from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    llm_api_key: str = Field(default="", min_length=0)
    llm_model: str = "gpt-4.1-mini"
    llm_base_url: str | None = None
    llm_temperature: float = Field(default=0.7, ge=0, le=2)
    llm_timeout_seconds: float = Field(default=60, gt=0)
    memory_max_messages: int = Field(default=20, ge=2)
    database_url: str = ""
    # Vercel accepts request bodies up to 4.5 MB.
    max_upload_size: int = Field(default=4 * 1024 * 1024, gt=0)
    # The free Gemini plan embeds at most 100 chunks per minute.
    max_document_chunks: int = Field(default=80, gt=0)
    # Free-demo limits per day, so strangers cannot use up the AI key.
    daily_messages_per_visitor: int = Field(default=30, ge=0)
    daily_messages_total: int = Field(default=200, ge=0)
    daily_uploads_per_visitor: int = Field(default=5, ge=0)
    daily_uploads_total: int = Field(default=30, ge=0)
    chunk_size: int = Field(default=1000, gt=0)
    chunk_overlap: int = Field(default=200, ge=0)
    embedding_provider: str = "openai"
    embedding_model: str = "text-embedding-3-small"
    embedding_api_key: str = ""
    embedding_base_url: str | None = None
    top_k: int = Field(default=5, ge=1, le=20)
    search_type: str = "similarity"
    min_similarity_score: float = Field(default=0.3, ge=0, le=1)
    enable_rag: bool = True
    enable_langgraph: bool = True
    enable_tools: bool = True
    enable_tavily: bool = True
    enable_duckduckgo: bool = True
    enable_calculator: bool = True
    enable_wikipedia: bool = True
    enable_github: bool = True
    enable_youtube: bool = True
    tavily_api_key: str = ""
    github_token: str = ""
    youtube_api_key: str = ""
    tool_timeout_seconds: float = Field(default=12, gt=0, le=60)
    tool_max_results: int = Field(default=5, ge=1, le=10)
    tool_result_max_characters: int = Field(default=8_000, ge=500, le=30_000)
    agent_max_steps: int = Field(default=4, ge=1, le=8)
    agent_max_tool_calls_per_step: int = Field(default=1, ge=1, le=3)
    agent_planner_model: str = ""
    agent_planner_temperature: float = Field(default=0, ge=0, le=2)
    agent_planner_timeout_seconds: float = Field(default=12, gt=0, le=60)
    agent_planner_max_retries: int = Field(default=0, ge=0, le=2)
    frontend_origins: str = "http://localhost:5173"

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
