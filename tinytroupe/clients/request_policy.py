"""Process-wide admission and retry policy for model transports."""

from contextlib import contextmanager
from threading import Condition, local
import time

import openai
import requests

from tinytroupe import config_manager


_admission = Condition()
_active = 0
_thread = local()


@contextmanager
def model_call_slot():
    """Count in-flight calls across all models, providers and modalities."""
    global _active
    # A registered transport may delegate to a built-in on this same thread.
    if getattr(_thread, "admitted", False):
        yield
        return
    with _admission:
        while (limit := config_manager.get("max_concurrent_model_calls")) and _active >= limit:
            _admission.wait()
        _active += 1
        _thread.admitted = True
    try:
        yield
    finally:
        with _admission:
            _active -= 1
            _thread.admitted = False
            _admission.notify_all()


def request_with_retry(call):
    """Apply the bound transport policy to embedding and image requests."""
    attempts = int(config_manager.get("max_attempts"))
    delay = config_manager.get("waiting_time")
    for attempt in range(1, attempts + 1):
        if delay:
            time.sleep(delay)
        try:
            with model_call_slot():
                return call()
        except (openai.APIConnectionError, requests.ConnectionError, requests.Timeout):
            if attempt == attempts:
                raise
        except (openai.APIStatusError, requests.HTTPError) as error:
            status = error.response.status_code
            if attempt == attempts or not (status in {408, 409, 429} or status >= 500):
                raise
        delay *= config_manager.get("exponential_backoff_factor")
    raise ValueError("MAX_ATTEMPTS must be positive.")
