from pydantic import BaseModel, Field, HttpUrl


class IngestVideoRequest(BaseModel):
    youtube_url: HttpUrl


class IngestVideoResponse(BaseModel):
    video_id: str
    source_url: str
    chunk_count: int
    transcript_source: str


class AskVideoQuestionRequest(BaseModel):
    question: str
    top_k: int = 5


class AskVideoQuestionResponse(BaseModel):
    answer: str
    context_chunks: list[str]


class SmartAskVideoRequest(BaseModel):
    question: str
    top_k: int = 5
    max_results_per_store: int = 3


class SmartAskVideoResponse(BaseModel):
    answer: str
    context_chunks: list[str]
    inferred_product_query: str | None = None
    prices: list[dict[str, str | float]] = Field(default_factory=list)
