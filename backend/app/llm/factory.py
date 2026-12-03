"""Factory for creating LLM providers with fallback support"""
from typing import Optional, List, Tuple
import logging
from app.core.config import settings
from .base import BaseLLMProvider, LLMProvider, LLMResponse, LLMMessage
from .claude_provider import ClaudeProvider
from .openai_provider import OpenAIProvider
from .gemini_provider import GeminiProvider

logger = logging.getLogger(__name__)


# Default models per provider
DEFAULT_MODELS = {
    # LLMProvider.CLAUDE: "claude-3-5-sonnet-20241022",
    LLMProvider.CLAUDE: "claude-sonnet-4-5-20250929",
    LLMProvider.OPENAI: "gpt-4-turbo-preview",
    LLMProvider.GEMINI: "gemini-3-flash-preview",
}

# Available models per provider
AVAILABLE_MODELS = {
    LLMProvider.CLAUDE: [
        {"id": "claude-sonnet-4-5-20250929", "name": "Claude 4.5 Sonnet", "description": "The latest and most advanced model from Anthropic"},
        {"id": "claude-3-opus-20240229", "name": "Claude 3 Opus", "description": "Most powerful, best for complex tasks"},
        {"id": "claude-3-haiku-20240307", "name": "Claude 3 Haiku", "description": "Fastest, most cost-effective"},
    ],
    LLMProvider.OPENAI: [
        {"id": "gpt-4-turbo-preview", "name": "GPT-4 Turbo", "description": "Latest GPT-4 with improved performance"},
        {"id": "gpt-4", "name": "GPT-4", "description": "Most capable OpenAI model"},
        {"id": "gpt-3.5-turbo", "name": "GPT-3.5 Turbo", "description": "Fast and cost-effective"},
    ],
    LLMProvider.GEMINI: [
        {"id": "gemini-3-flash-preview", "name": "Gemini 3 Flash", "description": "Latest Gemini 3 Flash model, fastest and highly capable"},
        {"id": "gemini-1.5-flash", "name": "Gemini 1.5 Flash", "description": "Fastest, best for simple queries"},
        {"id": "gemini-1.5-pro", "name": "Gemini 1.5 Pro", "description": "Most capable Gemini model"},
        {"id": "gemini-pro", "name": "Gemini Pro", "description": "Balanced performance"},
    ],
}


class LLMFactory:
    """
    Factory for creating LLM providers with fallback support.
    
    Makes it trivial to switch between Claude, OpenAI, Gemini or add new providers.
    Supports automatic fallback when primary provider fails.
    
    Usage:
        # Use Claude (default)
        llm = LLMFactory.create(api_key="sk-...")
        
        # Use Gemini (cost-effective)
        llm = LLMFactory.create(
            provider=LLMProvider.GEMINI,
            api_key="...",
            model="gemini-1.5-flash"
        )
        
        # With fallback
        llm = LLMFactory.create_with_fallback(config)
    """
    
    @staticmethod
    def create(
        provider: LLMProvider = LLMProvider.CLAUDE,
        api_key: str = None,
        model: Optional[str] = None
    ) -> BaseLLMProvider:
        """
        Create an LLM provider instance.
        
        Args:
            provider: Which LLM provider to use
            api_key: API key for the provider
            model: Model name (uses provider default if not specified)
            
        Returns:
            Configured LLM provider instance
            
        Raises:
            ValueError: If provider is not supported or API key is missing
        """
        if not api_key:
            raise ValueError(f"API key is required for {provider}")
        
        # Convert string to enum if needed
        if isinstance(provider, str):
            provider = LLMProvider(provider)
        
        if provider == LLMProvider.CLAUDE:
            model = model or DEFAULT_MODELS[LLMProvider.CLAUDE]
            return ClaudeProvider(api_key=api_key, model=model)
        
        elif provider == LLMProvider.OPENAI:
            model = model or DEFAULT_MODELS[LLMProvider.OPENAI]
            return OpenAIProvider(api_key=api_key, model=model)
        
        elif provider == LLMProvider.GEMINI:
            model = model or DEFAULT_MODELS[LLMProvider.GEMINI]
            return GeminiProvider(api_key=api_key, model=model)
        
        else:
            raise ValueError(f"Unsupported LLM provider: {provider}")
    
    @staticmethod
    def create_from_config(config) -> BaseLLMProvider:
        """
        Create LLM provider from app config/settings.
        
        Args:
            config: App settings object with LLM configuration
            
        Returns:
            Configured LLM provider instance
        """
        provider_str = getattr(config, "LLM_PROVIDER", "claude")
        provider = LLMProvider(provider_str) if isinstance(provider_str, str) else provider_str
        
        # Get API key based on provider
        api_key = LLMFactory._get_api_key_for_provider(provider, config)
        model = getattr(config, "LLM_MODEL", None)
        
        return LLMFactory.create(
            provider=provider,
            api_key=api_key,
            model=model
        )
    
    @staticmethod
    def _get_api_key_for_provider(provider: LLMProvider, config) -> Optional[str]:
        """Get API key for a specific provider from config."""
        key_map = {
            LLMProvider.CLAUDE: "ANTHROPIC_API_KEY",
            LLMProvider.OPENAI: "OPENAI_API_KEY",
            LLMProvider.GEMINI: "GOOGLE_API_KEY",
        }
        attr_name = key_map.get(provider)
        return getattr(config, attr_name, None) if attr_name else None
    
    @staticmethod
    def get_available_providers(config) -> List[dict]:
        """
        Get list of available providers based on configured API keys.
        
        Returns list of providers with their available models.
        """
        available = []
        
        for provider in LLMProvider:
            api_key = LLMFactory._get_api_key_for_provider(provider, config)
            if api_key:
                available.append({
                    "id": provider.value,
                    "name": provider.name.title(),
                    "models": AVAILABLE_MODELS.get(provider, []),
                    "default_model": DEFAULT_MODELS.get(provider),
                })
        
        return available
    
    @staticmethod
    def get_fallback_order(config) -> List[Tuple[LLMProvider, str]]:
        """
        Get ordered list of providers for fallback, based on available API keys.
        
        Returns list of (provider, api_key) tuples in fallback priority order.
        """
        # Priority: Primary configured provider, then Gemini (cheap), then others
        primary = getattr(config, "LLM_PROVIDER", "claude")
        if isinstance(primary, str):
            primary = LLMProvider(primary)
        
        # Order: primary -> gemini (cheap fallback) -> others
        order = [primary]
        if LLMProvider.GEMINI not in order:
            order.append(LLMProvider.GEMINI)
        for p in LLMProvider:
            if p not in order:
                order.append(p)
        
        # Filter to only available providers
        available = []
        for provider in order:
            api_key = LLMFactory._get_api_key_for_provider(provider, config)
            if api_key:
                available.append((provider, api_key))
        
        return available


class LLMWithFallback:
    """
    LLM wrapper with automatic fallback between providers.
    
    Tries the primary provider first, then falls back to alternatives if it fails.
    """
    
    def __init__(self, config):
        self.config = config
        self.fallback_order = LLMFactory.get_fallback_order(config)
        self.providers: List[BaseLLMProvider] = []
        self._current_provider: Optional[BaseLLMProvider] = None
        
        # Initialize all available providers
        for provider, api_key in self.fallback_order:
            try:
                llm = LLMFactory.create(provider=provider, api_key=api_key)
                self.providers.append(llm)
            except Exception as e:
                logger.warning(f"Failed to initialize {provider}: {e}")
    
    @property
    def provider_name(self) -> str:
        """Return the current/primary provider name"""
        if self._current_provider:
            return self._current_provider.provider_name
        if self.providers:
            return self.providers[0].provider_name
        return "unknown"
    
    @property
    def model(self) -> str:
        """Return the current/primary model"""
        if self._current_provider:
            return self._current_provider.model
        if self.providers:
            return self.providers[0].model
        return "unknown"
    
    def format_tool_result(self, tool_call_id: str, result: any) -> any:
        """Format tool result using current provider's format"""
        if self._current_provider:
            return self._current_provider.format_tool_result(tool_call_id, result)
        if self.providers:
            return self.providers[0].format_tool_result(tool_call_id, result)
        raise RuntimeError("No LLM providers available")
    
    async def generate(
        self,
        messages: List[LLMMessage],
        tools: Optional[List[dict]] = None,
        temperature: Optional[float] = None,
        max_tokens: int = 2000,
        thinking_budget: Optional[int] = None,
    ) -> LLMResponse:
        """
        Generate response with automatic fallback.

        Tries each provider in order until one succeeds.
        """
        temp = temperature if temperature is not None else settings.DEFAULT_LLM_TEMPERATURE
        last_error = None

        for provider in self.providers:
            try:
                logger.info(f"Trying {provider.provider_name}...")
                response = await provider.generate(
                    messages=messages,
                    tools=tools,
                    temperature=temp,
                    max_tokens=max_tokens,
                    thinking_budget=thinking_budget,
                )
                
                # Track current successful provider
                self._current_provider = provider
                
                # Add provider info to response
                response.provider = provider.provider_name
                response.model = provider.model
                
                # Calculate cost if usage is available
                if response.usage:
                    from .pricing import calculate_cost
                    response.cost_usd = calculate_cost(
                        provider.model,
                        response.usage.get("input_tokens", 0),
                        response.usage.get("output_tokens", 0)
                    )
                
                logger.info(f"Success with {provider.provider_name}")
                return response
                
            except Exception as e:
                logger.warning(f"Provider {provider.provider_name} failed: {e}")
                last_error = e
                continue
        
        # All providers failed
        raise RuntimeError(f"All LLM providers failed. Last error: {last_error}")
