# Product Recommendation Chat Bot

Chatbot that:

- takes a YouTube link
- extracts transcript (captions first, Whisper fallback)
- lets you ask product questions from that video
- compares product prices across platforms
- shows clickable product links in the UI

The app has two parts:

- FastAPI backend (`http://127.0.0.1:8000`)
- Streamlit frontend (`http://localhost:8502`)

---

## Features

- YouTube ingestion and transcript extraction
- Vector search on transcript chunks using Pinecone
- Context-grounded Q&A over video content
- Smart price intent detection in chat
- Price comparison using:
  - direct scraping (`httpx + BeautifulSoup`)
  - DDGS fallback search (`ddgs`)
  - Playwright rendered-page fallback
- Multi-product comparison support

---

## Tech Stack

- Python 3.10+
- FastAPI + Pydantic v2
- Streamlit
- OpenAI (Embeddings, Chat, Whisper)
- Pinecone (vector database)
- httpx, BeautifulSoup, ddgs, Playwright
- youtube-transcript-api, yt-dlp

---

## Project Structure

```text
app/
  core/        # settings and app wiring
  routers/     # API routes
  schemas/     # request/response models
  services/    # transcript, vector, qa, pricing logic
  utils/       # helpers
streamlit_app.py
WORKFLOW.md
```

---

## Setup

1) Install dependencies:

```bash
python -m pip install -e .
```

2) Install Playwright Chromium (one-time):

```bash
python -m playwright install chromium
```

3) Create `.env` (copy from `.env.example`) and set:

```env
OPENAI_API_KEY=your_openai_key
PINECONE_API_KEY=your_pinecone_key
PINECONE_INDEX_NAME=youtube-product-intel
PINECONE_CLOUD=aws
PINECONE_REGION=us-east-1
APP_NAME=YouTube Product Intelligence API
EMBEDDING_MODEL=text-embedding-3-small
EMBEDDING_DIMENSION=1536
CHAT_MODEL=gpt-4o-mini
WHISPER_MODEL=whisper-1
```

Pinecone index can be pre-created (dimension `1536`, metric `cosine`) or auto-created by app startup.

---

## Run

Terminal 1 (FastAPI):

```bash
python -m uvicorn app.main:app --reload --port 8000
```

Terminal 2 (Streamlit):

```bash
streamlit run streamlit_app.py --server.port 8502
```

Open:

- `http://localhost:8502` (chat app)
- `http://127.0.0.1:8000/docs` (API docs)

---

## How It Works (Simple)

1) You ingest a YouTube URL.  
2) Transcript is extracted and chunked.  
3) Chunks are embedded and stored in Pinecone.  
4) Chat questions retrieve relevant chunks and answer from context.  
5) Price-related questions trigger price comparison service.  
6) Results are shown in table with clickable links.

For full flow details, read `WORKFLOW.md`.

---

## API Endpoints

- `GET /health`
- `POST /videos/ingest`
- `POST /videos/{video_id}/ask`
- `POST /videos/{video_id}/smart-ask`
- `POST /prices/compare`

---

## Notes / Limitations

- E-commerce scraping is best-effort; anti-bot blocks can affect results.
- DuckDuckGo and Playwright fallbacks improve reliability but are not perfect.
- Transcript quality depends on caption availability or Whisper quality.
- Rotate API keys if they were accidentally exposed.
