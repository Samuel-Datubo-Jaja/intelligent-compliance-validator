"""Observability setup with Langfuse."""

from langfuse import Langfuse
from langfuse.decorators import observe, langfuse_context
from src.config import config
from src.utils.logging import logger


# Initialize Langfuse client
langfuse_client = Langfuse(
    public_key=config.langfuse_public_key,
    secret_key=config.langfuse_secret_key,
    host=config.langfuse_host,
)

logger.info("Langfuse observability initialized")


# Export decorators for easy import
__all__ = ["observe", "langfuse_context", "langfuse_client"]