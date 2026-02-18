"""Configuration management."""

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


@dataclass
class Config:
    """Application configuration."""
    
    # OpenAI
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = "gpt-4o"
    openai_model_mini: str = "gpt-4o-mini"
    
    # Langfuse
    langfuse_public_key: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    langfuse_secret_key: str = os.getenv("LANGFUSE_SECRET_KEY", "")
    langfuse_host: str = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")
    
    # Application
    log_level: str = os.getenv("LOG_LEVEL", "INFO")
    environment: str = os.getenv("ENVIRONMENT", "development")
    
    # Performance
    max_parallel_agents: int = int(os.getenv("MAX_PARALLEL_AGENTS", "3"))
    timeout_seconds: int = int(os.getenv("TIMEOUT_SECONDS", "30"))
    circuit_breaker_threshold: int = int(os.getenv("CIRCUIT_BREAKER_THRESHOLD", "5"))
    
    # Risk thresholds
    high_value_threshold: float = 10000.0  # BSA reporting threshold
    critical_risk_score: float = 8.0
    auto_approve_threshold: float = 3.0
    
    def validate(self) -> None:
        """Validate required configuration."""
        if not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY is required")
        
        if not self.langfuse_public_key or not self.langfuse_secret_key:
            raise ValueError("Langfuse credentials are required for observability")


# Global config instance
config = Config()
config.validate()