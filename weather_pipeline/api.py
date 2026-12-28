"""Small HTTP client with throttling and retries (standard library only)."""
import json
import logging
import random
import time
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger(__name__)

RETRY_STATUSES = {429, 500, 502, 503, 504}


class ApiError(RuntimeError):
    pass


class Client:
    def __init__(self, min_interval=1.0, max_attempts=5, timeout=60,
                 opener=urllib.request.urlopen, sleep=time.sleep,
                 clock=time.monotonic):
        self.min_interval = min_interval
        self.max_attempts = max_attempts
        self.timeout = timeout
        self._open = opener
        self._sleep = sleep
        self._clock = clock
        self._last = None

    def _throttle(self):
        if self._last is not None:
            wait = self.min_interval - (self._clock() - self._last)
            if wait > 0:
                self._sleep(wait)
        self._last = self._clock()

    def get_json(self, url, params):
        full = f"{url}?{urllib.parse.urlencode(params)}"
        for attempt in range(1, self.max_attempts + 1):
            self._throttle()
            retry_after = None
            try:
                with self._open(full, timeout=self.timeout) as response:
                    return json.load(response)
            except urllib.error.HTTPError as error:
                if error.code not in RETRY_STATUSES:
                    detail = error.read().decode("utf-8", "replace")[:300]
                    raise ApiError(f"HTTP {error.code} for {full}: {detail}") from error
                reason = f"HTTP {error.code}"
                retry_after = error.headers.get("Retry-After") if error.headers else None
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
                reason = str(error)

            if attempt == self.max_attempts:
                raise ApiError(f"Gave up after {attempt} attempts ({reason}): {full}")
            if retry_after and retry_after.isdigit():
                delay = int(retry_after)
            else:
                # Open-Meteo's limit is per minute, so back off generously on 429.
                base = 15 if reason == "HTTP 429" else 2
                delay = base * 2 ** (attempt - 1) + random.random()
            log.warning("%s, retry %d in %.1fs", reason, attempt, delay)
            self._sleep(delay)
