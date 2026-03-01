from openai import AsyncOpenAI

from app.core.config import get_settings


settings = get_settings()
async_openai_client = AsyncOpenAI(api_key=settings.openai_api_key)


async def answer_with_context(*, question: str, context_chunks: list[str]) -> str:
    if not context_chunks:
        return "No relevant transcript context found for this question."

    context_block = "\n\n".join(context_chunks)
    prompt = (
        "You answer questions strictly from the provided YouTube transcript context. "
        "If context is insufficient, explicitly say so.\n\n"
        f"Context:\n{context_block}\n\n"
        f"Question:\n{question}"
    )

    response = await async_openai_client.responses.create(
        model=settings.chat_model,
        input=prompt,
    )
    return response.output_text.strip()


async def infer_product_query(*, question: str, context_chunks: list[str]) -> str | None:
    context_block = "\n".join(context_chunks[:3])
    prompt = (
        "Extract the most likely product search query from this user question and context. "
        "Return only one short query string, no punctuation, no explanation. "
        "If no product is identifiable, return NONE.\n\n"
        f"Question: {question}\n"
        f"Context: {context_block}"
    )
    response = await async_openai_client.responses.create(
        model=settings.chat_model,
        input=prompt,
    )
    parsed_query = response.output_text.strip()
    if not parsed_query or parsed_query.upper() == "NONE":
        return None
    return parsed_query
