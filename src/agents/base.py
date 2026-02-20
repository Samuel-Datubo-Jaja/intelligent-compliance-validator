"""Base agent class with common functionality."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional
import time

from openai import OpenAI, AzureOpenAI

from src.config import config
from src.utils.observability import observe, langfuse_context
from src.utils.logging import logger


@dataclass
class AgentResult:
    """Standardized agent response."""
    agent_name: str
    success: bool
    output: Any
    reasoning: str
    confidence: float  # 0-1
    flags: list[str]
    processing_time_ms: int
    cost_usd: float
    error: Optional[str] = None


class BaseAgent(ABC):
    """Base class for all compliance agents."""
    
    def __init__(self, name: str, model: str = None):
        """
        Initialize agent.
        
        Args:
            name: Agent identifier
            model: OpenAI model to use (defaults to config)
        """
        self.name = name

        if config.llm_provider == "azure":
            self.model = config.azure_openai_deployment if (model is None or model == config.openai_model) else config.azure_openai_deployment_mini
            self.client = AzureOpenAI(
                api_key=config.azure_openai_api_key,
                azure_endpoint=config.azure_openai_endpoint,
                api_version=config.azure_openai_api_version,
            )
        else:
            self.model = model or config.openai_model
            self.client = OpenAI(api_key=config.openai_api_key)

        logger.info(f"Initialized {self.name} with model {self.model} via {config.llm_provider}")
    
    @abstractmethod
    def get_system_prompt(self) -> str:
        """
        Return agent's system prompt.
        
        Each agent defines its expertise and role.
        """
        pass
    
    @abstractmethod
    def process(self, **kwargs) -> AgentResult:
        """
        Process agent-specific logic.
        
        Each agent implements its own processing logic.
        """
        pass
    
    @observe()
    def execute(self, **kwargs) -> AgentResult:
        """
        Execute agent with observability and error handling.
        
        This wraps the agent's process() method with:
        - Timing
        - Error handling
        - Langfuse tracing
        - Logging
        """
        start_time = time.time()
        
        try:
            logger.info(f"🤖 {self.name} starting execution")
            
            # Call agent-specific processing
            result = self.process(**kwargs)
            
            # Calculate metrics
            processing_time = int((time.time() - start_time) * 1000)
            result.processing_time_ms = processing_time
            
            # Update Langfuse context
            langfuse_context.update_current_trace(
                name=self.name,
                output=result.output,
                metadata={
                    "confidence": result.confidence,
                    "flags": result.flags,
                    "processing_time_ms": processing_time,
                }
            )
            
            logger.info(
                f"✅ {self.name} completed in {processing_time}ms "
                f"(confidence: {result.confidence:.2f})"
            )
            
            return result
            
        except Exception as e:
            processing_time = int((time.time() - start_time) * 1000)
            
            logger.error(f"❌ {self.name} failed: {str(e)}")
            
            # Return error result
            return AgentResult(
                agent_name=self.name,
                success=False,
                output=None,
                reasoning=f"Agent execution failed: {str(e)}",
                confidence=0.0,
                flags=["agent_error"],
                processing_time_ms=processing_time,
                cost_usd=0.0,
                error=str(e)
            )
    
    def _call_llm(
        self,
        messages: list[dict],
        tools: Optional[list[dict]] = None,
        temperature: float = 0.3
    ) -> dict:
        """
        Call OpenAI LLM with standard error handling.
        
        Args:
            messages: Conversation messages
            tools: Function calling tools (optional)
            temperature: Model temperature (default: 0.3 for deterministic)
        
        Returns:
            LLM response
        """
        try:
            kwargs = {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
            }
            
            if tools:
                kwargs["tools"] = tools
                kwargs["tool_choice"] = "auto"
            
            response = self.client.chat.completions.create(**kwargs)
            
            # Calculate cost (rough estimate)
            # GPT-4o: $2.50/1M input tokens, $10/1M output tokens
            input_tokens = response.usage.prompt_tokens
            output_tokens = response.usage.completion_tokens
            cost = (input_tokens * 0.0000025) + (output_tokens * 0.00001)
            
            return {
                "response": response,
                "cost": cost,
                "tokens": {
                    "input": input_tokens,
                    "output": output_tokens,
                    "total": response.usage.total_tokens
                }
            }
            
        except Exception as e:
            logger.error(f"LLM call failed in {self.name}: {str(e)}")
            raise