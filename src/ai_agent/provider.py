"""Only backend model and embedding clients import this module."""
import os
from urllib.parse import urlsplit
from ai_agent.settings import CHAT_TIMEOUT


def provider_options():
    url = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    key = os.getenv("PROVIDER_API_KEY", "")
    target = urlsplit(url)
    if target.username or target.password or target.query or target.fragment:
        raise ValueError("Use a plain provider endpoint")
    if key and target.scheme != "https":
        raise ValueError("A keyed provider endpoint requires HTTPS")
    if os.getenv("OLLAMA_API_KEY"):
        raise ValueError("Configure provider authentication with PROVIDER_API_KEY only")
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    return {"base_url": url, "client_kwargs": {"headers": headers, "follow_redirects": False, "timeout": CHAT_TIMEOUT}}
