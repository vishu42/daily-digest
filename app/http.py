from __future__ import annotations

import httpx

from app.config import HTTP_TIMEOUT_SECONDS


USER_AGENT = "daily-digest-engine/0.1 (+https://github.com/vishu42/daily-digest)"


def fetch_text(url: str) -> str:
    with httpx.Client(
        follow_redirects=True,
        timeout=HTTP_TIMEOUT_SECONDS,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        response = client.get(url)
        response.raise_for_status()
        return response.text
