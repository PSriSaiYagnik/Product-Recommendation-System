from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.vector_models import VideoChunk


async def upsert_video_chunks(
    *,
    session: AsyncSession,
    video_id: str,
    source_url: str,
    chunks: list[str],
    embeddings: list[list[float]],
) -> int:
    if not chunks:
        return 0

    await session.execute(delete(VideoChunk).where(VideoChunk.video_id == video_id))
    chunk_rows = [
        VideoChunk(
            video_id=video_id,
            source_url=source_url,
            chunk_index=chunk_index,
            chunk_text=chunk_text,
            embedding=embedding_vector,
        )
        for chunk_index, (chunk_text, embedding_vector) in enumerate(
            zip(chunks, embeddings, strict=False)
        )
    ]
    session.add_all(chunk_rows)
    await session.commit()
    return len(chunk_rows)


async def search_similar_chunks(
    *,
    session: AsyncSession,
    video_id: str,
    query_embedding: list[float],
    top_k: int,
) -> list[str]:
    similarity_query = (
        select(VideoChunk.chunk_text)
        .where(VideoChunk.video_id == video_id)
        .order_by(VideoChunk.embedding.cosine_distance(query_embedding))
        .limit(top_k)
    )
    query_result = await session.execute(similarity_query)
    return [row[0] for row in query_result.fetchall()]
