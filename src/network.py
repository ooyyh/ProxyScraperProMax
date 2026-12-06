"""Bounded response reads that wait for all chunks, not just the first packet."""
from __future__ import annotations


async def read_bounded(stream, limit: int) -> tuple[bytes, bool]:
    chunks = []
    size = 0
    # One extra byte distinguishes an exactly-at-limit response from truncation.
    while size <= limit:
        chunk = await stream.read(min(65536, limit + 1 - size))
        if not chunk:
            break
        chunks.append(chunk)
        size += len(chunk)
    data = b"".join(chunks)
    return data[:limit], len(data) > limit
