"""The only file that knows which LLM we use. The agent sees just `generate()`."""
import time
from typing import Protocol

from .config import Config


class LLMClient(Protocol):
    def generate(self, system: str, user: str) -> str: ...


class LangChainLLM:
    """Wraps any LangChain chat model (Ollama today, a cloud model later)."""

    def __init__(self, chat_model):
        self.chat_model = chat_model

    def generate(self, system: str, user: str) -> str:
        reply = self.chat_model.invoke([("system", system), ("human", user)])
        return str(reply.content)


class CountingLLM:
    """Wraps any client and counts calls and time (the cost of recovery, for the paper)."""

    def __init__(self, inner: LLMClient):
        self.inner = inner
        self.reset()

    def reset(self):
        self.calls = 0
        self.time_ms = 0.0

    def generate(self, system: str, user: str) -> str:
        start = time.perf_counter()
        try:
            return self.inner.generate(system, user)
        finally:
            self.calls += 1
            self.time_ms += (time.perf_counter() - start) * 1000


def build_llm(config: Config) -> LLMClient:
    if config.provider == "ollama":
        from langchain_ollama import ChatOllama
        return LangChainLLM(ChatOllama(model=config.model, temperature=0, seed=config.seed))
    if config.provider == "openai":  # needs: pip install langchain-openai
        from langchain_openai import ChatOpenAI
        return LangChainLLM(ChatOpenAI(model=config.model, temperature=0, seed=config.seed))
    raise ValueError(f"Unknown provider: {config.provider}")
