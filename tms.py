"""One process, one sliding window per tenant, including retries."""

import collections
import hashlib
import http.client
import json
import random
import threading
import time
import urllib.error
import urllib.request

BASE = "https://d2fx6o52qv8n2b.cloudfront.net/v1/"
windows = collections.defaultdict(collections.deque)
mutex = threading.Lock()


class TmsError(Exception):
    pass


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def throttle(key):
    with mutex:
        history = windows[digest(key)]
    while True:
        with mutex:
            now = time.monotonic()
            while history and now - history[0] >= 60.1:
                history.popleft()
            if len(history) < 30:
                history.append(now)
                return
            delay = 60.1 - (now - history[0])
        time.sleep(delay)


def call(key, path, body=None, token=None):
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json"}
    if body is not None:
        assert token
        headers["Idempotency-Key"] = token
    req = urllib.request.Request(
        BASE + path, None if body is None else json.dumps(body).encode(), headers
    )
    for attempt in range(5):
        throttle(key)
        delay = 0.4 * 2**attempt + random.random() * 0.25
        try:
            with urllib.request.urlopen(req, timeout=12) as res:
                return json.loads(res.read() or b"{}")
        except urllib.error.HTTPError as e:
            if e.code == 429:
                delay = max(delay, float(e.headers.get("Retry-After") or 5))
            elif e.code < 500 and e.code != 408:
                raise TmsError(e.code) from None
        except (OSError, ValueError, http.client.HTTPException):
            pass
        if attempt < 4:
            time.sleep(delay)
    raise TmsError(503)


def feed(key, awb=None):
    page = 1
    while page:
        result = call(
            key,
            "ndr?"
            + ("awb=" + awb if awb else "status=open")
            + f"&page={page}&per_page=50",
        )
        yield from result["data"]
        page = result.get("next_page")
