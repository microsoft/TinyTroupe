"""Offline checks for the Shelf Test app. No simulated responses or provider access."""

import json
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import pytest

from examples.apps.shelf_test import app
from tinytroupe.studio.recordings import recording


@pytest.mark.core
def test_shelf_test_keeps_saved_counts_separate_from_a_new_interview(tmp_path, monkeypatch):
    """Viewing options never dispatches a request. An interrupted submission cannot be replayed."""
    monkeypatch.chdir(tmp_path)
    sent = []

    def stop_before_inference(question, limits):
        sent.append((question, limits))
        raise RuntimeError("Synthetic interruption before inference")

    monkeypatch.setattr(app, "interview", stop_before_inference)
    with app.make_server() as server:
        origin = f"http://127.0.0.1:{server.server_port}"
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            with urlopen(origin + "/", timeout=5) as page:
                assert b"Shelf Test" in page.read()
            with urlopen(origin + "/study", timeout=5) as response:
                preview = json.load(response)
            assert preview["counts"] == recording("market-research")["comparison"]
            assert not sent and preview["result"] is None
            choice = preview["choices"][-1]
            assert choice["label"] in choice["question"] and choice["price"] in choice["question"]
            request = Request(origin + "/interview", data=str(len(preview["choices"]) - 1).encode(),
                              headers={"Origin": origin, "X-Approval": preview["ticket"]})
            for status in (502, 409):
                with pytest.raises(HTTPError) as error:
                    urlopen(request, timeout=5)
                assert error.value.code == status
            assert sent == [(choice["question"], preview["limits"])]
            with urlopen(origin + "/study", timeout=5) as response:
                after = json.load(response)
            assert after["counts"] == preview["counts"] and after["ticket"] is None
            assert "error" in after["result"] and "answers" not in after["result"]
        finally:
            server.shutdown()
            thread.join()
