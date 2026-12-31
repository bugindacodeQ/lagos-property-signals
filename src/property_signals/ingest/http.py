"""Fetch source bytes over HTTP for immutable capture."""

from urllib.request import Request, urlopen

USER_AGENT = "PropertySignalPipeline/0.2 (+market-data-research)"


def fetch(url: str, timeout: int = 30) -> tuple[int, str | None, bytes]:
    if not url.startswith(("https://", "http://")):
        raise ValueError("URL must start with http:// or https://")
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=timeout) as response:
        return response.status, response.headers.get("Content-Type"), response.read()
