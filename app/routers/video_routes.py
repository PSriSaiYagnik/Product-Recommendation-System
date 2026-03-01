from fastapi import APIRouter, HTTPException, status

from app.core.config import get_settings
from app.schemas.video_schemas import (
    AskVideoQuestionRequest,
    AskVideoQuestionResponse,
    IngestVideoRequest,
    IngestVideoResponse,
    SmartAskVideoRequest,
    SmartAskVideoResponse,
)
from app.services.embedding_service import create_embedding, create_embeddings_batch
from app.services.pinecone_service import search_similar_chunks, upsert_video_chunks
from app.services.price_service import compare_prices
from app.services.qa_service import answer_with_context, infer_product_query
from app.services.transcript_service import get_video_transcript_with_fallback
from app.utils.text_chunker import chunk_text


video_router = APIRouter(prefix="/videos", tags=["videos"])
settings = get_settings()
price_keywords = {"price", "cost", "buy", "cheapest", "amazon", "flipkart", "myntra", "croma", "compare"}


@video_router.post("/ingest", response_model=IngestVideoResponse)
async def ingest_video(
    request: IngestVideoRequest,
) -> IngestVideoResponse:
    try:
        video_id, transcript_text, transcript_source = get_video_transcript_with_fallback(
            youtube_url=str(request.youtube_url)
        )
    except Exception as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to extract transcript from video: {error}",
        ) from error

    transcript_chunks = chunk_text(
        text=transcript_text,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
    )
    if not transcript_chunks:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Transcript was empty after extraction.",
        )

    chunk_embeddings = await create_embeddings_batch(texts=transcript_chunks)
    inserted_count = await upsert_video_chunks(
        video_id=video_id,
        source_url=str(request.youtube_url),
        chunks=transcript_chunks,
        embeddings=chunk_embeddings,
    )
    return IngestVideoResponse(
        video_id=video_id,
        source_url=str(request.youtube_url),
        chunk_count=inserted_count,
        transcript_source=transcript_source,
    )


@video_router.post("/{video_id}/ask", response_model=AskVideoQuestionResponse)
async def ask_video_question(
    video_id: str,
    request: AskVideoQuestionRequest,
) -> AskVideoQuestionResponse:
    if request.top_k <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="top_k must be greater than zero.",
        )

    question_embedding = await create_embedding(text=request.question)
    matched_chunks = await search_similar_chunks(
        video_id=video_id,
        query_embedding=question_embedding,
        top_k=min(request.top_k, 15),
    )
    if not matched_chunks:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No transcript chunks found for the video_id. Ingest the video first.",
        )

    answer = await answer_with_context(
        question=request.question,
        context_chunks=matched_chunks,
    )
    return AskVideoQuestionResponse(answer=answer, context_chunks=matched_chunks)


@video_router.post("/{video_id}/smart-ask", response_model=SmartAskVideoResponse)
async def smart_ask_video_question(
    video_id: str,
    request: SmartAskVideoRequest,
) -> SmartAskVideoResponse:
    question_embedding = await create_embedding(text=request.question)
    matched_chunks = await search_similar_chunks(
        video_id=video_id,
        query_embedding=question_embedding,
        top_k=min(max(request.top_k, 1), 15),
    )
    if not matched_chunks:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No transcript chunks found for the video_id. Ingest the video first.",
        )

    answer = await answer_with_context(question=request.question, context_chunks=matched_chunks)
    is_price_intent = any(keyword in request.question.lower() for keyword in price_keywords)
    if not is_price_intent:
        return SmartAskVideoResponse(answer=answer, context_chunks=matched_chunks)

    inferred_query = await infer_product_query(
        question=request.question,
        context_chunks=matched_chunks,
    )
    if not inferred_query:
        return SmartAskVideoResponse(answer=answer, context_chunks=matched_chunks)

    prices = await compare_prices(
        product_query=inferred_query,
        max_results_per_store=max(request.max_results_per_store, 1),
    )
    if prices:
        lowest_price = prices[0]
        answer = (
            f"Compared across platforms for '{inferred_query}'. "
            f"Best live price is {lowest_price['price']} {lowest_price['currency']} on {lowest_price['store']}."
        )
    else:
        answer = (
            f"I could not fetch live prices right now for '{inferred_query}' "
            "because some e-commerce sites block scraping. Please retry in a minute."
        )
    return SmartAskVideoResponse(
        answer=answer,
        context_chunks=matched_chunks,
        inferred_product_query=inferred_query,
        prices=prices,
    )
