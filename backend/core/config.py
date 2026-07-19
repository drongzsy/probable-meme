"""全局配置 - 通过环境变量或.env文件加载"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    """全局配置"""
    # 应用基础
    app_name: str = "IP仿真运维管理工作站"
    app_version: str = "1.0.0"
    debug: bool = False
    api_prefix: str = "/api/v1"

    # 数据库
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_name: str = "sim_workspace"
    db_user: str = "root"
    db_password: str = ""
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_recycle: int = 1800

    # MinIO
    minio_endpoint: str = "127.0.0.1:9000"
    minio_access_key: str = ""
    minio_secret_key: str = ""
    minio_bucket: str = "sim-workstation"
    minio_secure: bool = False

    # JWT
    jwt_secret_key: str = ""
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480

    # 设备凭证
    device_default_username: str = ""
    device_default_password: str = ""
    device_default_enable: str = ""

    # Fernet密钥
    fernet_key: str = ""

    # LLM配置
    llm_provider: str = "ollama"
    llm_base_url: str = "http://127.0.0.1:11434"
    llm_model: str = "qwen2.5:7b"
    llm_api_key: str = ""
    llm_max_tokens: int = 2048
    llm_temperature: float = 0.3

    # Embedding
    embedding_model: str = "BAAI/bge-small-zh-v1.5"
    embedding_device: str = "cpu"

    # 网络执行
    ssh_connect_timeout: int = 10
    ssh_command_timeout: int = 30
    deploy_max_concurrent: int = 5
    deploy_batch_size: int = 5
    deploy_batch_interval: float = 2.0

    # 拓扑发现
    topology_max_depth: int = 10
    topology_discovery_timeout: int = 300
    topology_concurrent_ssh: int = 5

    # 监控
    monitor_collect_interval: int = 60
    monitor_batch_size: int = 5
    monitor_batch_interval: float = 2.0
    monitor_device_timeout: int = 10
    monitor_retention_days: int = 30
    monitor_scheduler_enabled: bool = False

    # eNSP
    ensp_api_endpoint: str = ""
    ensp_health_check_interval: int = 300

    # WebSSH
    webssh_port: int = 7681

    # RAG知识库
    rag_base_url: str = "http://localhost:80"
    rag_username: str = "admin"
    rag_password: str = ""
    rag_jwt_token: str = ""
    rag_default_kb_id: str = "1"

    # KnowledgeProvider / AnythingLLM
    knowledge_provider: str = "anythingllm"
    knowledge_base_url: str = "http://localhost:3001"
    knowledge_api_key: str = ""
    knowledge_workspace_slug: str = "ip-ops-kb"
    knowledge_workspace_id: str = "1"
    knowledge_top_k: int = 4
    knowledge_similarity_threshold: float = 0.25
    knowledge_max_upload_mb: int = 10
    knowledge_max_upload_files: int = 20
    knowledge_request_timeout: int = 60

    # 4D 受控下发
    deploy_simulate_only: bool = True

    # CORS
    cors_origins: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"

    # 日志
    log_level: str = "INFO"
    log_dir: str = "logs"
    log_retention_days: int = 30

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
