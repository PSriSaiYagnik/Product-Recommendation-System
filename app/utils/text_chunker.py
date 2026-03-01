def chunk_text(
    *,
    text: str,
    chunk_size: int,
    chunk_overlap: int,
) -> list[str]:
    cleaned_text = " ".join(text.split())
    if not cleaned_text:
        return []

    if chunk_overlap >= chunk_size:
        chunk_overlap = max(chunk_size // 4, 1)

    chunks: list[str] = []
    start_index = 0
    text_length = len(cleaned_text)

    while start_index < text_length:
        end_index = min(start_index + chunk_size, text_length)
        chunks.append(cleaned_text[start_index:end_index].strip())
        if end_index == text_length:
            break
        start_index = max(end_index - chunk_overlap, start_index + 1)

    return [chunk for chunk in chunks if chunk]
