"""Logging configuration."""

import logging
import sys
from src.config import config


def setup_logging() -> logging.Logger:
    """Configure application logging."""
    
    # Create logger
    logger = logging.getLogger("compliance_validator")
    logger.setLevel(getattr(logging, config.log_level))
    
    # Create console handler
    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(getattr(logging, config.log_level))
    
    # Create formatter
    formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    handler.setFormatter(formatter)
    
    # Add handler
    logger.addHandler(handler)
    
    return logger


# Global logger instance
logger = setup_logging()