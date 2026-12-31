"""Command-line client for the shared IT support backend."""
def main() -> None:
    import argparse
    from getpass import getpass
    from urllib.parse import urlsplit

    import httpx

    parser = argparse.ArgumentParser(description="Ask your IT support agent a question.")
    parser.add_argument("message")
    parser.add_argument("--server", default="http://127.0.0.1:8001")
    args = parser.parse_args()
    target = urlsplit(args.server)
    local = target.hostname in {"localhost", "127.0.0.1", "::1"}
    if target.username or target.password or target.query or target.fragment or not (
        target.scheme == "https" or (local and target.scheme == "http")
    ):
        parser.error("Use an HTTPS backend URL or a local HTTP backend.")
    headers = {"Authorization": "Bearer " + getpass("Your user token: ").strip()}
    try:
        response = httpx.post(args.server.rstrip("/") + "/chat", headers=headers,
                              json={"message": args.message}, timeout=180, follow_redirects=False)
        response.raise_for_status()
        print(response.json()["reply"])
    except httpx.HTTPStatusError as exc:
        parser.exit(1, f"Backend returned HTTP {exc.response.status_code}.\n")
    except (httpx.RequestError, ValueError, KeyError):
        parser.exit(1, "Could not read a reply from the backend.\n")
