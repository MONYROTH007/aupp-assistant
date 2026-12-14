"""The language model that writes answers.

The rest of the app only uses `get_llm()` and the `LLM` interface, so a new
provider can be added here without touching any other file.
"""

from collections.abc import Iterator
from functools import lru_cache
from typing import Protocol

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, BaseMessageChunk

from app.config import get_settings
from app.services.embedder import MissingApiKeyError
from app.services.retry import call_with_retry

# A chat question should fail fast if the free tier is busy (waits 2 s, then 4 s).
RETRY_BASE_SECONDS = 2.0


class LLM(Protocol):
    def generate(self, messages: list[BaseMessage]) -> str: ...

    def stream(self, messages: list[BaseMessage]) -> Iterator[str]: ...


class LangChainLLM:
    """Wraps any LangChain chat model and retries rate-limit errors."""

    def __init__(self, chat_model: BaseChatModel) -> None:
        self._chat_model = chat_model

    def generate(self, messages: list[BaseMessage]) -> str:
        response = call_with_retry(lambda: self._chat_model.invoke(messages), RETRY_BASE_SECONDS)
        # .text joins the text parts (Gemini 3 returns a list of content blocks).
        return response.text.strip()

    def stream(self, messages: list[BaseMessage]) -> Iterator[str]:
        """Yield the answer piece by piece as the model writes it.

        A rate-limit error arrives with the first piece, so only the start is
        retried. Once text has been sent to the user, an error can't be undone
        by retrying, and it is passed on to the caller.
        """

        def start() -> tuple[BaseMessageChunk | None, Iterator[BaseMessageChunk]]:
            pieces = iter(self._chat_model.stream(messages))
            return next(pieces, None), pieces

        first, rest = call_with_retry(start, RETRY_BASE_SECONDS)
        if first is None:
            return
        yield first.text
        for piece in rest:
            if piece.text:
                yield piece.text


def _gemini_chat_model() -> BaseChatModel:
    from langchain_google_genai import ChatGoogleGenerativeAI

    settings = get_settings()
    if not settings.google_api_key:
        raise MissingApiKeyError("GOOGLE_API_KEY is not set in backend/.env")
    # No temperature: current Gemini models use fixed sampling settings.
    # max_retries=0: our own call_with_retry handles rate limits for every provider.
    return ChatGoogleGenerativeAI(
        model=settings.llm_model, google_api_key=settings.google_api_key, max_retries=0
    )


def _openai_chat_model() -> BaseChatModel:
    from langchain_openai import ChatOpenAI

    settings = get_settings()
    if not settings.openai_api_key:
        raise MissingApiKeyError("OPENAI_API_KEY is not set in backend/.env")
    return ChatOpenAI(
        model=settings.llm_model, api_key=settings.openai_api_key, temperature=0.2, max_retries=0
    )


PROVIDERS = {
    "gemini": _gemini_chat_model,
    "openai": _openai_chat_model,
}


@lru_cache
def get_llm() -> LLM:
    return LangChainLLM(PROVIDERS[get_settings().llm_provider]())
