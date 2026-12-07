"""Deterministic container checks; do not depend on Telegram availability."""
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def main():
    base = "http://127.0.0.1:4321"
    for attempt in range(30):
        try:
            with urlopen(base + "/robots.txt", timeout=2) as response:
                assert response.status == 200
                assert b"Sitemap: /sitemap.xml" in response.read()
            break
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 29:
                raise
            time.sleep(1)
    with urlopen(base + "/favicon.svg", timeout=5) as response:
        assert response.status == 200
        assert b"<svg" in response.read()
    try:
        urlopen(base + "/static/https://example.invalid/blocked", timeout=5)
    except HTTPError as error:
        assert error.code == 403, error.code
        assert b"Proxy target not allowed" in error.read()
    else:
        raise AssertionError("Static proxy accepted a disallowed target")
    print("Container smoke passed: robots.txt, favicon.svg, proxy denial (403).")


if __name__ == "__main__":
    main()
