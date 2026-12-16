"""Separate real-browser gate: run explicitly with pytest tests/browser/studio.py."""

import os
from threading import Thread

from playwright.sync_api import expect, sync_playwright
import pytest

from tinytroupe.studio import kit, runner, workspace
from tinytroupe.studio.server import server


@pytest.fixture
def browser():
    """Use an isolated, temporary browser profile, never the researcher's session."""
    with sync_playwright() as playwright:
        instance = playwright.chromium.launch(channel=os.environ.get("PLAYWRIGHT_CHANNEL"))
        try:
            yield instance
        finally:
            instance.close()


@pytest.fixture
def studio(tmp_path):
    """Serve a disposable study, including a real local request store."""
    kit.initialize(tmp_path, "focus-group", None, False, example="focus-group")
    runner.replay(tmp_path)
    with server(tmp_path) as http:
        worker = Thread(target=http.serve_forever)
        worker.start()
        try:
            yield f"http://127.0.0.1:{http.server_port}/"
        finally:
            http.shutdown()
            worker.join()


@pytest.mark.parametrize("width,theme", [(1100, "light"), (400, "dark")])
def test_citation_to_saved_request(browser, studio, tmp_path, width, theme):
    """Verify navigation, a refresh while drafting, and a persistent unsent request."""
    page = browser.new_page(viewport={"width": width, "height": 850}, color_scheme=theme)
    errors = []
    page.on("pageerror", lambda err: errors.append(str(err)))
    page.goto(studio)
    expect(page.get_by_role("button", name="New chat")).to_have_count(0)
    expect(page.get_by_text("Recorded participants are read-only", exact=False)).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.locator("#participant-files > summary").click()
    drawer = page.locator("#participant-files aside")
    expect(drawer).to_be_visible()
    rect = drawer.bounding_box()
    assert rect["x"] >= 0 and rect["x"] + rect["width"] <= width
    page.keyboard.press("Escape")
    page.get_by_role("tab", name="Insights").click()
    page.locator('a[href="#t8"]:visible').first.click()
    page.locator("#t8 summary").first.click()
    page.locator('[data-turn="t8"]').click()
    question = page.locator("#question")
    question.fill("What supports this interpretation?")
    ctx = workspace.context(tmp_path)
    workspace.request(tmp_path, key="other", run_id=ctx["active"], turn_id=None,
                      revision=ctx["revision"], question="Separate offline note")
    expect(page.get_by_text("Separate offline note", exact=True)).to_be_visible()
    expect(question).to_be_focused()
    expect(question).to_have_value("What supports this interpretation?")
    page.get_by_role("button", name="Save request").click()
    expect(page.locator("#receipt")).to_contain_text("Saved")
    page.reload()
    expect(page.get_by_text("What supports this interpretation?", exact=True)).to_be_visible()
    saved, = [v for k, v in workspace.context(tmp_path)["requests"].items() if k != "other"]
    assert saved["turn_id"] == "t8" and saved["status"] == "pending" and "delivery" not in saved
    assert not errors


def test_live_progress_survives_a_refresh_and_a_stopped_worker(browser, studio, tmp_path):
    """Watch an offline infrastructure task stop without manufacturing participant evidence."""
    from tinytroupe.studio.progress import initial_steps

    started = workspace.now()
    with workspace.run_owner(tmp_path) as owner:
        record = workspace.start(tmp_path, {
            "kind": "live", "template": "custom", "question": "Process local inputs", "status": "running",
            "steps": initial_steps(started), "population": [], "turns": [], "findings": [],
            "limitations": "Infrastructure fixture only.",
        }, worker=owner, started=started)
        page = browser.new_page(viewport={"width": 400, "height": 800})
        page.goto(studio)
        expect(page.locator("#execution-toggle")).to_be_visible()
        if not page.locator("#execution-toggle").evaluate("el => el.parentElement.open"):
            page.locator("#execution-toggle").click()
        record["steps"][0].update(done=1, total=3)
        workspace.publish(tmp_path, record)
        expect(page.get_by_role("progressbar", name="Run study")).to_have_attribute("aria-valuenow", "1")
    expect(page.get_by_text("Run stopped.", exact=True)).to_be_visible()
    assert workspace.context(tmp_path)["run"]["status"] == "failed"
    page.reload()
    expect(page.locator(".run-note")).to_contain_text("recovery time")
    expect(page.locator('.exec-stage[data-status="interrupted"] [data-ended]')).to_have_count(0)
    expect(page.locator('.exec-stage[data-status="interrupted"] [data-done]')).to_have_count(0)
