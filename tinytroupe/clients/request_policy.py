"""Process-wide admission and retry policy for model transports."""

from contextlib import contextmanager
from threading import Condition, local
import time

import openai
import requests

from tinytroupe import config_manager
from tinytroupe.model_profiles import ModelRequestError


_admission = Condition()
_active = 0
_thread = local()
_limits = None


class ModelLimitExceeded(ModelRequestError):
    """The study cannot authorize another model attempt."""


@contextmanager
def model_limits(*, max_calls=None, max_output_tokens=None, local_only=False):
    """Bound a trusted study in its own process, including its joined worker threads.

    Reserve the requested output ceiling for every attempt, without refund on failure.
    Input tokens, provider-side behavior and charges are not measurable here.
    """
    global _limits
    for name, value in (("max_calls", max_calls), ("max_output_tokens", max_output_tokens)):
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError(f"{name} must be a nonnegative integer.")
    with _admission:
        if _limits is not None or _active:
            raise RuntimeError("Start model limits before the study's first request; overlapping scopes are not supported.")
        _limits = {"calls": max_calls, "output": max_output_tokens, "stopped": None}
        previous = config_manager._require_local
        config_manager._require_local = previous or local_only
    try:
        yield
        # A study helper may have swallowed a worker error. Do not mark the run completed.
        if _limits["stopped"]:
            raise ModelLimitExceeded(_limits["stopped"])
    finally:
        with _admission:
            _limits = None
            config_manager._require_local = previous


@contextmanager
def model_call_slot(*, output_tokens=None, opaque=False, reserve_on_entry=True):
    """Count in-flight calls across all models, providers and modalities."""
    global _active
    # A registered transport may delegate to a built-in on this same thread.
    if getattr(_thread, "admitted", False):
        yield reserve_attempt
        return
    with _admission:
        while (limit := config_manager.get("max_concurrent_model_calls")) and _active >= limit:
            _admission.wait()
        if reserve_on_entry:
            reserve_attempt(output_tokens, opaque=opaque)
        _active += 1
        _thread.admitted = True
    try:
        yield reserve_attempt
    finally:
        with _admission:
            _active -= 1
            _thread.admitted = False
            _admission.notify_all()


def completion_reservation(max_tokens, n):
    """Return a known upper bound for text output, never interpret an absent limit as zero."""
    if type(max_tokens) is int and max_tokens > 0 and type(n) is int and n > 0:
        return max_tokens * n
    return None


def bounded_requests():
    return _limits is not None and (_limits["calls"] is not None or _limits["output"] is not None)


def reserve_attempt(output_tokens=None, *, opaque=False, check_only=False):
    """Debit remaining allowance atomically only for a cache miss, just before dispatch."""
    with _admission:
        if _limits is None:
            return
        reason = _limits["stopped"]
        if not reason and opaque and bounded_requests():
            reason = "Cannot bound internal attempts by Copilot CLI or a registered model transport."
        if not reason and _limits["calls"] == 0:
            reason = "Study model-call allowance exhausted."
        if not reason and _limits["output"] is not None:
            if output_tokens is None:
                reason = "This operation cannot reserve a bounded number of output tokens."
            elif output_tokens > _limits["output"]:
                reason = "Study output-token allowance insufficient for the requested completion limit."
        if reason:
            _limits["stopped"] = reason
            raise ModelLimitExceeded(reason)
        if check_only:
            return
        if _limits["calls"] is not None:
            _limits["calls"] -= 1
        if _limits["output"] is not None:
            _limits["output"] -= output_tokens


def request_with_retry(call, *, attempts=None, delay=None, backoff=None, retry_errors=(), output_tokens=None):
    """Admit each wire attempt, including retries, independently of other workers."""
    attempts = config_manager.get("max_attempts") if attempts is None else attempts
    delay = config_manager.get("waiting_time") if delay is None else delay
    backoff = config_manager.get("exponential_backoff_factor") if backoff is None else backoff
    if type(attempts) is not int or attempts < 1:
        raise ValueError("MAX_ATTEMPTS must be positive.")
    for attempt in range(1, attempts + 1):
        if delay:
            reserve_attempt(output_tokens, check_only=True)
            time.sleep(delay)
        try:
            with model_call_slot(output_tokens=output_tokens):
                return call()
        except (openai.APIConnectionError, requests.ConnectionError, requests.Timeout, *retry_errors):
            if attempt == attempts:
                raise
        except (openai.APIStatusError, requests.HTTPError) as error:
            status = error.response.status_code
            if attempt == attempts or not (status in {408, 409, 429} or status >= 500):
                raise
        delay *= backoff
