from sqlalchemy import Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class VideoChunk(Base):
    __tablename__ = "video_chunks"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    video_id: Mapped[str] = mapped_column(String(64), index=True)
    source_url: Mapped[str] = mapped_column(Text)
    chunk_index: Mapped[int] = mapped_column()
    chunk_text: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]]

    __table_args__ = (
        Index("ix_video_chunks_video_id_chunk_index", "video_id", "chunk_index"),
    )
