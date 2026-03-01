import asyncio

from pinecone import Pinecone, ServerlessSpec

from app.core.config import get_settings


settings = get_settings()
pinecone_client = Pinecone(api_key=settings.pinecone_api_key)


def _ensure_index_exists() -> None:
    existing_indexes = pinecone_client.list_indexes().names()
    if settings.pinecone_index_name in existing_indexes:
        return
    pinecone_client.create_index(
        name=settings.pinecone_index_name,
        dimension=settings.embedding_dimension,
        metric="cosine",
        spec=ServerlessSpec(cloud=settings.pinecone_cloud, region=settings.pinecone_region),
    )


def _get_index():
    return pinecone_client.Index(settings.pinecone_index_name)


async def initialize_vector_store() -> None:
    await asyncio.to_thread(_ensure_index_exists)


def _upsert_video_chunks(
    *,
    video_id: str,
    source_url: str,
    chunks: list[str],
    embeddings: list[list[float]],
) -> int:
    if not chunks:
        return 0

    pinecone_index = _get_index()
    try:
        pinecone_index.delete(delete_all=True, namespace=video_id)
    except Exception as error:
        # First-time ingest for a video has no namespace yet; ignore this specific case.
        if "Namespace not found" not in str(error):
            raise
    records = [
        {
            "id": f"{video_id}-{chunk_index}",
            "values": embedding_vector,
            "metadata": {
                "video_id": video_id,
                "source_url": source_url,
                "chunk_index": chunk_index,
                "chunk_text": chunk_text,
            },
        }
        for chunk_index, (chunk_text, embedding_vector) in enumerate(
            zip(chunks, embeddings, strict=False)
        )
    ]

    batch_size = 100
    for start_index in range(0, len(records), batch_size):
        pinecone_index.upsert(
            vectors=records[start_index : start_index + batch_size],
            namespace=video_id,
        )
    return len(records)


async def upsert_video_chunks(
    *,
    video_id: str,
    source_url: str,
    chunks: list[str],
    embeddings: list[list[float]],
) -> int:
    return await asyncio.to_thread(
        _upsert_video_chunks,
        video_id=video_id,
        source_url=source_url,
        chunks=chunks,
        embeddings=embeddings,
    )


def _search_similar_chunks(*, video_id: str, query_embedding: list[float], top_k: int) -> list[str]:
    pinecone_index = _get_index()
    query_result = pinecone_index.query(
        namespace=video_id,
        vector=query_embedding,
        top_k=top_k,
        include_values=False,
        include_metadata=True,
    )
    return [
        str(match.get("metadata", {}).get("chunk_text", ""))
        for match in query_result.get("matches", [])
        if match.get("metadata", {}).get("chunk_text")
    ]


async def search_similar_chunks(*, video_id: str, query_embedding: list[float], top_k: int) -> list[str]:
    return await asyncio.to_thread(
        _search_similar_chunks,
        video_id=video_id,
        query_embedding=query_embedding,
        top_k=top_k,
    )
