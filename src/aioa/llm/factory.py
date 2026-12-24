from langchain_core.language_models.chat_models import BaseChatModel
from langchain_openai import ChatOpenAI

from aioa.config.settings import get_settings


def create_llm() -> BaseChatModel:
    settings = get_settings()

    if settings.openai_api_key is None:
        raise ValueError(
            " OpenAI API key is missing.\n Add openai_api_key in settings before LLM initialization"
        )

    return ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
    )
