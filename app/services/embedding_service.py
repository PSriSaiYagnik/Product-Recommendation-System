from openai import AsyncOpenAI

from app.core.config import get_settings


settings = get_settings()
async_openai_client = AsyncOpenAI(api_key=settings.openai_api_key)


async def create_embedding(*, text: str) -> list[float]:
    response = await async_openai_client.embeddings.create(
        model=settings.embedding_model,
        input=text,
    )
    return response.data[0].embedding


async def create_embeddings_batch(*, texts: list[str]) -> list[list[float]]:
    if not texts:
        return []
    response = await async_openai_client.embeddings.create(
        model=settings.embedding_model,
        input=texts,
    )
    return [item.embedding for item in response.data]
