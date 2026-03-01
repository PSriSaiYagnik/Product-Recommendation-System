import json
import re

import httpx
import streamlit as st


st.set_page_config(page_title="YouTube Product Intelligence", page_icon="🎥", layout="wide")


def api_request(*, method: str, base_url: str, path: str, payload: dict | None = None) -> tuple[bool, dict]:
    request_url = f"{base_url.rstrip('/')}{path}"
    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.request(method=method.upper(), url=request_url, json=payload)
        data = response.json() if response.content else {}
        if response.status_code >= 400:
            return False, {"status_code": response.status_code, "data": data}
        return True, data if isinstance(data, dict) else {"data": data}
    except json.JSONDecodeError:
        return False, {"error": "Failed to parse API response as JSON."}
    except Exception as error:
        return False, {"error": str(error)}


def has_price_intent(*, message: str) -> bool:
    text = message.lower()
    price_keywords = {
        "price",
        "cost",
        "buy",
        "cheapest",
        "deal",
        "amazon",
        "flipkart",
        "myntra",
        "compare",
        "comparison",
    }
    return any(keyword in text for keyword in price_keywords)


def is_generic_price_request(*, message: str) -> bool:
    text = " ".join(message.lower().split())
    generic_phrases = {
        "compare price",
        "compare prices",
        "show price",
        "show prices",
        "price compare",
        "price comparison",
    }
    if text in generic_phrases:
        return True
    return has_price_intent(message=message) and len(split_product_queries(query=message)) <= 1 and len(text) <= 30


def split_product_queries(*, query: str) -> list[str]:
    cleaned_query = re.sub(r"\b(price|prices|compare|comparison|of|on|in|for)\b", " ", query, flags=re.IGNORECASE)
    parts = re.split(r"\s+vs\s+|,|/|\s+and\s+", cleaned_query, flags=re.IGNORECASE)
    normalized_parts = [" ".join(part.split()).strip() for part in parts]
    return [part for part in normalized_parts if len(part) >= 3]


def parse_product_names(*, raw_text: str) -> list[str]:
    lines = raw_text.splitlines()
    parsed: list[str] = []
    for line in lines:
        cleaned = line.strip()
        if not cleaned:
            continue
        cleaned = re.sub(r"^\d+[\).\-\s]+", "", cleaned).strip()
        cleaned = re.sub(r"^[\-\*\u2022]\s*", "", cleaned).strip()
        if "," in cleaned and len(cleaned.split()) > 6:
            parsed.extend([item.strip() for item in cleaned.split(",") if item.strip()])
        else:
            parsed.append(cleaned)

    deduped: list[str] = []
    seen: set[str] = set()
    for item in parsed:
        normalized = " ".join(item.split()).strip(" .")
        key = normalized.lower()
        if not normalized or key in seen:
            continue
        seen.add(key)
        deduped.append(normalized)
    return deduped


def fetch_products_from_video(*, backend_url: str, video_id: str, top_k: int) -> list[str]:
    ok, data = api_request(
        method="POST",
        base_url=backend_url,
        path=f"/videos/{video_id}/ask",
        payload={
            "question": (
                "List up to 8 smartphone product names mentioned in this video transcript. "
                "Return only product names, one per line."
            ),
            "top_k": top_k,
        },
    )
    if not ok:
        return []
    answer = str(data.get("answer", "")).strip()
    return parse_product_names(raw_text=answer)


def build_price_links(*, prices: list[dict]) -> list[str]:
    links: list[str] = []
    for item in prices:
        store = str(item.get("store", "store")).title()
        title = str(item.get("title", "Product"))
        price = item.get("price", "")
        url = str(item.get("product_url", "")).strip()
        if not url:
            continue
        links.append(f"- [{store}: {title} (INR {price})]({url})")
    return links


def render_prices_table(*, prices: list[dict]) -> None:
    st.dataframe(
        prices,
        use_container_width=True,
        hide_index=True,
        column_config={
            "product_url": st.column_config.LinkColumn(
                "Product Link",
                help="Open product page",
                display_text="Open",
            ),
            "price": st.column_config.NumberColumn("price", format="%.2f"),
        },
    )


def render_sidebar() -> str:
    st.sidebar.header("Backend Settings")
    backend_url = st.sidebar.text_input("FastAPI URL", value="http://127.0.0.1:8000")
    top_k = st.sidebar.slider("Top-K context chunks", min_value=1, max_value=15, value=5)
    max_results_per_store = st.sidebar.slider("Max results/store for price compare", min_value=1, max_value=10, value=3)
    if st.sidebar.button("Check API Health"):
        ok, data = api_request(method="GET", base_url=backend_url, path="/health")
        if ok:
            st.sidebar.success(f"API is healthy: {data}")
        else:
            st.sidebar.error(f"Health check failed: {data}")
    st.sidebar.divider()
    st.sidebar.caption("Run backend first: python -m uvicorn app.main:app --reload --port 8000")
    st.session_state["top_k"] = top_k
    st.session_state["max_results_per_store"] = max_results_per_store
    return backend_url


def render_video_ingestion(*, backend_url: str) -> None:
    st.subheader("Step 1: Ingest YouTube Link")
    youtube_url = st.text_input("YouTube URL", placeholder="https://www.youtube.com/watch?v=...")
    if st.button("Ingest Video", type="primary"):
        if not youtube_url.strip():
            st.warning("Please enter a YouTube URL.")
            return
        normalized_url = youtube_url.strip()
        if not normalized_url.startswith(("http://", "https://")):
            normalized_url = f"https://{normalized_url}"
        with st.spinner("Extracting transcript and storing embeddings..."):
            ok, data = api_request(
                method="POST",
                base_url=backend_url,
                path="/videos/ingest",
                payload={"youtube_url": normalized_url},
            )
        if ok:
            st.success("Video ingested successfully.")
            st.session_state["video_id"] = data.get("video_id", "")
            st.session_state["chat_messages"] = [
                {
                    "role": "assistant",
                    "content": (
                        f"Video ingested. Video ID: `{st.session_state['video_id']}`. "
                        "You can now ask product questions. "
                        "I will run price comparison only for price-related questions."
                    ),
                }
            ]
        else:
            st.error("Ingestion failed.")
            st.json(data)


def render_chatbot(*, backend_url: str) -> None:
    st.subheader("Step 2: Chat with the Video")
    video_id = st.session_state.get("video_id", "")
    st.caption(f"Current video_id: {video_id if video_id else 'Not ingested yet'}")

    if "chat_messages" not in st.session_state:
        st.session_state["chat_messages"] = [
            {
                "role": "assistant",
                "content": (
                    "Paste a YouTube link and click Ingest Video first. "
                    "Then ask anything about the product. "
                    "Ask about price/compare to trigger live price comparison."
                ),
            }
        ]

    for message in st.session_state["chat_messages"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if "prices" in message and message["prices"]:
                render_prices_table(prices=message["prices"])
            if "price_groups" in message and message["price_groups"]:
                for group in message["price_groups"]:
                    st.markdown(f"**{group['product_query']}**")
                    render_prices_table(prices=group["prices"])

    user_prompt = st.chat_input("Ask a question about the ingested video...")
    if not user_prompt:
        return

    st.session_state["chat_messages"].append({"role": "user", "content": user_prompt})
    with st.chat_message("user"):
        st.markdown(user_prompt)

    if not video_id:
        error_text = "Please ingest a YouTube video first."
        st.session_state["chat_messages"].append({"role": "assistant", "content": error_text})
        with st.chat_message("assistant"):
            st.error(error_text)
        return

    top_k = st.session_state.get("top_k", 5)
    max_results_per_store = st.session_state.get("max_results_per_store", 3)
    use_smart_ask = has_price_intent(message=user_prompt)

    if use_smart_ask and is_generic_price_request(message=user_prompt):
        with st.chat_message("assistant"):
            with st.spinner("Finding products from video and comparing prices..."):
                product_names = fetch_products_from_video(
                    backend_url=backend_url,
                    video_id=video_id,
                    top_k=top_k,
                )
                product_names = product_names[:4]
                price_groups: list[dict] = []
                for product in product_names:
                    group_ok, group_data = api_request(
                        method="POST",
                        base_url=backend_url,
                        path="/prices/compare",
                        payload={
                            "product_query": product,
                            "max_results_per_store": max_results_per_store,
                        },
                    )
                    if not group_ok:
                        continue
                    group_prices = group_data.get("prices", [])
                    if group_prices:
                        price_groups.append({"product_query": product, "prices": group_prices})

            if not price_groups:
                no_result_text = (
                    "I identified products in the video but could not fetch live prices right now. "
                    "Please retry in a minute."
                )
                st.markdown(no_result_text)
                st.session_state["chat_messages"].append(
                    {"role": "assistant", "content": no_result_text}
                )
                return

            response_text = "Compared prices for multiple products mentioned in the video."
            st.markdown(response_text)
            for group in price_groups:
                st.markdown(f"**{group['product_query']}**")
                render_prices_table(prices=group["prices"])
            st.session_state["chat_messages"].append(
                {"role": "assistant", "content": response_text, "price_groups": price_groups}
            )
            return

    with st.chat_message("assistant"):
        with st.spinner("Thinking..."):
            if use_smart_ask:
                ok, data = api_request(
                    method="POST",
                    base_url=backend_url,
                    path=f"/videos/{video_id}/smart-ask",
                    payload={
                        "question": user_prompt,
                        "top_k": top_k,
                        "max_results_per_store": max_results_per_store,
                    },
                )
            else:
                ok, data = api_request(
                    method="POST",
                    base_url=backend_url,
                    path=f"/videos/{video_id}/ask",
                    payload={"question": user_prompt, "top_k": top_k},
                )

        if not ok:
            error_text = f"Request failed: {data}"
            st.error(error_text)
            st.session_state["chat_messages"].append({"role": "assistant", "content": error_text})
            return

        answer_text = data.get("answer", "No answer generated.")
        assistant_message: dict = {"role": "assistant", "content": answer_text}

        prices = data.get("prices", []) if use_smart_ask else []
        inferred_query = data.get("inferred_product_query", "") if use_smart_ask else ""
        product_parts = split_product_queries(query=inferred_query) if inferred_query else []
        price_groups: list[dict] = []

        if use_smart_ask and len(product_parts) >= 2:
            with st.spinner("Running separate price comparison for each product..."):
                for product in product_parts[:3]:
                    group_ok, group_data = api_request(
                        method="POST",
                        base_url=backend_url,
                        path="/prices/compare",
                        payload={
                            "product_query": product,
                            "max_results_per_store": max_results_per_store,
                        },
                    )
                    if not group_ok:
                        continue
                    group_prices = group_data.get("prices", [])
                    if group_prices:
                        price_groups.append(
                            {
                                "product_query": product,
                                "prices": group_prices,
                            }
                        )

        if price_groups:
            answer_text = "Compared prices separately for each product."
            st.markdown(answer_text)
            assistant_message["content"] = answer_text
            assistant_message["price_groups"] = price_groups
            all_links: list[str] = []
            for group in price_groups:
                st.markdown(f"**{group['product_query']}**")
                render_prices_table(prices=group["prices"])
            st.session_state["chat_messages"].append(assistant_message)
            return

        st.markdown(answer_text)

        if prices:
            st.markdown("**Price comparison results:**")
            render_prices_table(prices=prices)
            assistant_message["prices"] = prices

        if inferred_query:
            st.caption(f"Inferred product query: {inferred_query}")

        st.session_state["chat_messages"].append(assistant_message)


def main() -> None:
    st.title("Product Recommendation Chat Bot")
    st.caption("Ingest a YouTube link once, then chat naturally about the product.")
    backend_url = render_sidebar()
    render_video_ingestion(backend_url=backend_url)
    st.divider()
    render_chatbot(backend_url=backend_url)


if __name__ == "__main__":
    main()
