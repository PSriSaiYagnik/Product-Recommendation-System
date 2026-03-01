# Project Workflow (Simple Explanation)

This project is a chatbot system with two parts:

- FastAPI backend (`http://127.0.0.1:8000`)
- Streamlit frontend (`http://localhost:8502`)

---

## 1) What happens when app starts

1. FastAPI starts.
2. It reads keys from `.env` (`OPENAI_API_KEY`, `PINECONE_API_KEY`, etc.).
3. It ensures Pinecone index is available.
4. Streamlit starts and connects to FastAPI.

---

## 2) Step 1: You paste YouTube link and click **Ingest Video**

Endpoint used: `POST /videos/ingest`

Backend process:

1. Extracts `video_id` from YouTube URL.
2. Tries to get captions/transcript directly.
3. If captions are missing, falls back to audio transcription (Whisper).
4. Splits transcript into small chunks (`chunk_size`, `chunk_overlap`).
5. Creates embedding vectors for each chunk using OpenAI embeddings.
6. Saves vectors + chunk text into Pinecone namespace of that `video_id`.
7. Returns success with `video_id`, `chunk_count`, and source (`captions` or `whisper`).

---

## 3) Step 2: You ask chatbot questions

The chat has 2 paths:

### A) Normal product/content question

Example: "What are the main features?"

Endpoint used: `POST /videos/{video_id}/ask`

Process:

1. Question embedding is generated.
2. Top similar chunks are fetched from Pinecone (`top_k`).
3. LLM answers using only those chunks as context.
4. Response is shown in chat.

### B) Price/comparison question

Example: "Compare prices on Amazon and Flipkart"

Endpoint used: `POST /videos/{video_id}/smart-ask`

Process:

1. Same retrieval step as normal ask.
2. System detects price intent (price/cost/compare/amazon/flipkart/myntra/croma).
3. Infers product query from context.
4. Runs price comparison service.
5. Returns summary + price table.

---

## 4) Price comparison process

Main function: `compare_prices()`

1. Tries direct scraping of:
   - Amazon
   - Flipkart
   - Myntra
   - Croma
2. Parses title, price, URL with BeautifulSoup selectors.
3. If results are too few (because stores block scraping), uses DuckDuckGo HTML fallback:
   - Searches each store using `site:store.com <query> price`
   - Extracts likely prices from title/snippets
4. Deduplicates results and sorts by lowest price.

---

## 5) Why comparisons can be inaccurate sometimes

Because scraping is heuristic:

- E-commerce sites block bots (403 / anti-bot).
- Search results may include accessories/articles, not exact product pages.
- Price text in snippets can be stale or not the final product listing.

So this is a practical best-effort scraper system, not an official store API integration.

---

## 6) Meaning of key controls

- `top_k context_chunks`: how many transcript chunks to retrieve for answer context.
- `max_results_per_store`: max items to collect from each store during comparison.

Recommended defaults:

- `top_k = 5`
- `max_results_per_store = 3`

---

## 7) Quick run checklist

1. Terminal 1:
   - `python -m uvicorn app.main:app --reload --port 8000`
2. Terminal 2:
   - `streamlit run streamlit_app.py --server.port 8502`
3. Open `http://localhost:8502`
4. Ingest video first, then chat.

---

## 8) Current architecture summary

- Transcript/Q&A: reliable (OpenAI + Pinecone)
- Price comparison: best-effort scraping + DuckDuckGo fallback
- Chat UI: single conversational flow (ingest once, ask many)
