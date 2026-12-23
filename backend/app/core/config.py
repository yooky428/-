from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用配置，统一从环境变量 / .env 读取。"""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "知航知识库工单助手 API"
    app_env: str = "development"
    app_version: str = "0.1.0"
    api_v1_prefix: str = "/api/v1"

    # 日志
    log_level: str = "INFO"
    log_json: bool | None = None  # 未显式配置时，生产环境使用 JSON

    # 数据库与缓存
    database_url: str = "mysql+pymysql://zhihang:zhihang@localhost:3306/zhihang?charset=utf8mb4"
    redis_url: str = "redis://localhost:6379/0"
    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "zhihang_chunks"

    # 认证
    jwt_secret_key: str = "change-me-to-a-long-random-string"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 14
    refresh_cookie_name: str = "zhihang_refresh"
    refresh_cookie_path: str = "/api/v1/auth"
    refresh_cookie_secure: bool = False
    refresh_cookie_samesite: str = "lax"
    remember_token_days: int = 30

    # HTTP
    cors_origins: str = "http://localhost:5173,http://localhost:8080,http://localhost:8081"
    request_id_header: str = "X-Request-ID"

    # 文件
    upload_dir: str = "/data/uploads"
    max_upload_bytes: int = 50 * 1024 * 1024
    max_pdf_pages: int = 300

    # RAG：切片与检索
    chunk_size_chars: int = 600
    chunk_overlap_chars: int = 80
    retrieval_dense_top_k: int = 20
    retrieval_sparse_top_k: int = 20
    retrieval_final_top_k: int = 3
    retrieval_rrf_k: int = 60
    retrieval_dense_min_score: float = 0.45
    retrieval_min_confidence: float = 0.22
    rag_weak_threshold: float = 0.32

    # Embedding：auto 在未配置本地 BGE-M3 权重时降级为确定性特征哈希向量
    embedding_provider: str = "auto"
    embedding_model: str = "BAAI/bge-m3"
    embedding_model_path: str = ""
    embedding_dimension: int = 1024
    embedding_batch_size: int = 16

    # 重排（默认关闭；启用时可配置本地 bge-reranker 模型路径）
    rerank_enabled: bool = False
    rerank_model_path: str = ""

    # 模型网关（OpenAI-compatible）
    llm_base_url: str = ""
    llm_model: str = ""
    llm_api_key: str = ""
    llm_timeout_seconds: int = 60
    llm_temperature: float = 0.1
    llm_max_tokens: int = 800

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"production", "prod"}

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def access_token_seconds(self) -> int:
        return self.access_token_minutes * 60

    @property
    def use_json_logs(self) -> bool:
        if self.log_json is not None:
            return self.log_json
        return self.is_production


@lru_cache
def get_settings() -> Settings:
    return Settings()
