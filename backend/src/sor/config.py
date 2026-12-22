from pydantic_settings import BaseSettings


DEFAULT_MODEL = "claude-sonnet-5-6"


class Settings(BaseSettings):
    anthropic_api_key: str = ""
    database_path: str = "./data/sor.db"
    default_model: str = DEFAULT_MODEL

    # Demo / quality dials applied to per-agent runs only.
    # Leave agent_model unset to honor each agent's own model field
    # (production quality). Set it to claude-haiku-5-5 for fast demos.
    # agent_max_tokens caps answer length per agent run (thinking is extra).
    # Critics get twice as much.
    # agent_max_concurrency caps how many agent calls hit Anthropic at once
    # (Anthropic enforces a per-tier "concurrent connections" limit; exceeding
    # it returns 429 and trips the entire stage).
    agent_model: str | None = None
    agent_max_tokens: int = 5500
    agent_max_concurrency: int = 3

    # Most web searches one Stage 2 agent may run. Searches are billed per use.
    web_search_max_uses: int = 5

    # Shared password for the whole API. Leave unset to run without a login.
    app_password: str = ""

    # How long to let in-flight stage runs finish when the server is stopping.
    shutdown_grace_seconds: float = 5

    cors_origins: list[str] = ["*"]

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
