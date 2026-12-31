"""Short, process-local cooldowns for Google services that return HTTP 429."""

from email.utils import parsedate_to_datetime
from threading import Lock
from time import monotonic, time

_lock = Lock()
_paused_until = {}


def paused(service, key):
    with _lock:
        return _paused_until.get((service, key), 0) > monotonic()


def pause(service, key, retry_after):
    seconds = 300
    if retry_after:
        try:
            seconds = int(retry_after)
        except ValueError:
            try:
                seconds = parsedate_to_datetime(retry_after).timestamp() - time()
            except (ValueError, TypeError, OverflowError):
                pass
    now = monotonic()
    with _lock:
        for pair in list(_paused_until):
            if _paused_until[pair] <= now:
                del _paused_until[pair]
        pair = (service, key)
        _paused_until[pair] = max(_paused_until.get(pair, 0), now + max(1, seconds))
