"""
Central app configuration, loaded from environment variables / .env.
No auth-related settings exist here by design.
"""
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional


class Settings(BaseSettings):
    # Groq
    groq_api_key: str = Field(default="", alias="GROQ_API_KEY")
    groq_chat_model: str = Field(default="llama-3.3-70b-versatile", alias="GROQ_CHAT_MODEL")
    groq_vision_model: str = Field(default="llama-3.2-90b-vision-preview", alias="GROQ_VISION_MODEL")
    groq_whisper_model: str = Field(default="whisper-large-v3", alias="GROQ_WHISPER_MODEL")

    # Mongo
    mongodb_uri: str = Field(default="mongodb://localhost:27017", alias="MONGODB_URI")
    mongodb_db_name: str = Field(default="rag_chatbot", alias="MONGODB_DB_NAME")

    # Embeddings
    embedding_model: str = Field(default="sentence-transformers/all-MiniLM-L6-v2", alias="EMBEDDING_MODEL")
    embedding_dim: int = Field(default=384, alias="EMBEDDING_DIM")

    # Object storage (optional fallback for large audio/video)
    object_store_provider: str = Field(default="", alias="OBJECT_STORE_PROVIDER")
    r2_account_id: str = Field(default="", alias="R2_ACCOUNT_ID")
    r2_access_key: str = Field(default="", alias="R2_ACCESS_KEY")
    r2_secret_key: str = Field(default="", alias="R2_SECRET_KEY")
    r2_bucket: str = Field(default="", alias="R2_BUCKET")
    r2_endpoint_url: str = Field(default="", alias="R2_ENDPOINT_URL")

    # Misc
    large_file_threshold_mb: int = Field(default=20, alias="LARGE_FILE_THRESHOLD_MB")
    max_upload_mb: int = Field(default=200, alias="MAX_UPLOAD_MB")
    cors_origins: str = Field(default="http://localhost:5173", alias="CORS_ORIGINS")

    # Local fallback storage dir (used automatically if Mongo/GridFS or object store unavailable
    # e.g. when running fully offline against a local mongod without GridFS space concerns)
    local_data_dir: str = Field(default="./data", alias="LOCAL_DATA_DIR")

    class Config:
        env_file = ".env"
        populate_by_name = True
        extra = "ignore"


settings = Settings()
