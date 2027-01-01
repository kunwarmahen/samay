"""The page's API: everything the page can do, and nothing without the token.

The bias these tests encode: LOCALHOST IS NOT A BOUNDARY. Any page the
person visits can send a request to 127.0.0.1, so every /api call
without the exact token is refused -- and the page itself, which holds
no data, is the only thing served without one. Beyond that: a mistake
in a request is a 4xx that says what to fix, and a run started from the
page answers at once rather than holding the request for minutes.

A real server on a free port, driven with urllib, so the tests cover
the bytes a browser would send and get back.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from importlib.resources import files

import pytest

from samay import schedules
from samay.clock import Clock
from samay.http import Api, SamayServer, public_address, serve_token
from samay.runners import RunResult
from samay.store import Store, now_utc

TOKEN = "a-token-long-enough-to-be-real"


class SlowRunner:
    def __init__(self) -> None:
        self.release = threading.Event()

    def run(self, schedule, prompt):
        self.release.wait(5)
        return RunResult(ok=True, text="done")


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setenv("SAMAY_TZ", "UTC")
    store = Store(tmp_path / "samay.sqlite3")
    runner = SlowRunner()
    clock = Clock(store, {"direct": runner})
    server = SamayServer(Api(store, clock, tmp_path), TOKEN, port=0)
    server.start()
    server.store, server.runner = store, runner
    yield server
    runner.release.set()
    server.stop()
    clock.close()


def call(server, method, path, body=None, token=TOKEN):
    request = urllib.request.Request(
        server.url.rstrip("/") + path, method=method,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {token}"} if token else {})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read() or b"{}")


def add(server, **kw):
    status, card = call(server, "POST", "/api/schedules",
                        {"prompt": "check my mail", "when": "every 2h", **kw})
    assert status == 201, card
    return card


class TestTheHousesMenu:
    """house.js: Sarathi says where it is when it opens the page. Only an
    address on this same computer is kept, so a link made elsewhere can't
    leave a menu that leads to somebody's copy of the house."""

    @pytest.mark.parametrize("house,kept", [
        ("http://127.0.0.1:8790", True), ("http://localhost:8790", True),
        ("http://evil.example", False), ("http://127.0.0.1.evil.example", False),
        ("javascript:alert(1)", False)])
    def test_only_this_computers_address_is_kept(self, house, kept):
        node = shutil.which("node", path="/usr/bin:/usr/local/bin:/bin")
        if node is None:
            pytest.skip("node is not installed")
        script = files("samay").joinpath("static/house.js").read_text()
        hash_ = "#" + urllib.parse.urlencode(
            {"token": TOKEN, "house": house, "menu": "samay:Schedules"})
        done = subprocess.run([node, "-e", """
            const box = {}; let left = "";
            const location = { hash: HASH, hostname: "127.0.0.1", pathname: "/", search: "" };
            const localStorage = { setItem: (k, v) => { box[k] = v; }, getItem: (k) => box[k] };
            const history = { replaceState: (a, b, url) => { left = url; } };
            const document = { getElementById: () => null };
            SCRIPT
            console.log(JSON.stringify({ box, left }));
            """.replace("HASH", json.dumps(hash_)).replace("SCRIPT", script)],
            capture_output=True, text=True, timeout=20)
        assert done.returncode == 0, done.stderr
        said = json.loads(done.stdout)
        assert bool(said["box"]) is kept
        # the key stays for the page to take; where the house is does not
        assert TOKEN in said["left"] and "house" not in said["left"]


class TestTheToken:
    def test_the_page_needs_none_and_holds_no_data(self, site):
        add(site, prompt="water the ferns on the balcony")
        with urllib.request.urlopen(site.url, timeout=10) as response:
            page = response.read().decode()
            assert response.headers["Content-Type"].startswith("text/html")
        assert "<title>Samay</title>" in page
        assert "ferns" not in page

    def test_the_icon_needs_none_either(self, site):
        with urllib.request.urlopen(site.url.rstrip("/") + "/favicon.svg", timeout=10) as response:
            assert response.headers["Content-Type"] == "image/svg+xml"
            assert response.read().startswith(b"<svg")

    def test_everything_the_page_names_is_served_from_here(self, site):
        # Its look, its menu and its fonts are this program's own files:
        # nothing is fetched from anywhere else, and nothing else is served.
        def get(name):
            with urllib.request.urlopen(site.url.rstrip("/") + name, timeout=10) as res:
                return res.headers, res.read()
        page = get("/")[1].decode()
        css = get("/house.css")[1].decode()
        named = re.findall(r'(?:href|src)="([^"#]+)"', page) + re.findall(r'url\("([^"]+)"\)', css)
        assert {"house.css", "house.js", "favicon.svg", "fonts/mulish.woff2"} <= set(named)
        assert not [n for n in named if "//" in n]
        for name in named:
            headers, body = get("/" + name)
            assert body
            if name.endswith(".woff2"):
                assert headers["Content-Type"] == "font/woff2" and body[:4] == b"wOF2"
        with pytest.raises(urllib.error.HTTPError) as refused:
            get("/fonts/OFL.txt")
        refused.value.close()

    @pytest.mark.parametrize("token", [None, "wrong-token-of-enough-length"])
    def test_every_api_call_without_it_is_refused(self, site, token):
        add(site)
        for method, path in (("GET", "/api/schedules"), ("GET", "/api/status"),
                             ("POST", "/api/schedules"),
                             ("DELETE", f"/api/schedules/{site.store.schedules()[0].id}")):
            status, _ = call(site, method, path, body={} if method == "POST" else None,
                             token=token)
            assert status == 401
        assert len(site.store.schedules()) == 1

    def test_no_cross_site_reading_is_offered(self, site):
        with urllib.request.urlopen(site.url, timeout=10) as response:
            assert "Access-Control-Allow-Origin" not in response.headers

    def test_a_token_is_made_once_and_kept_private(self, tmp_path, monkeypatch):
        monkeypatch.delenv("SAMAY_TOKEN", raising=False)
        first = serve_token(tmp_path)
        assert serve_token(tmp_path) == first and len(first) >= 16
        assert (tmp_path / "serve.token").stat().st_mode & 0o777 == 0o600

    def test_a_short_configured_token_is_refused(self, tmp_path, monkeypatch):
        monkeypatch.setenv("SAMAY_TOKEN", "short")
        with pytest.raises(ValueError, match="16"):
            serve_token(tmp_path)


class TestWhatThePageDoes:
    def test_preview_says_it_in_words(self, site):
        status, said = call(site, "POST", "/api/preview", {"when": "at 08:00"})
        assert status == 200 and said["sentence"].startswith("every day at 08:00")

    def test_a_mistake_is_a_400_that_says_what_to_fix(self, site):
        status, body = call(site, "POST", "/api/schedules",
                            {"prompt": "x", "when": "every 1m"})
        assert status == 400 and "too often" in body["detail"]
        status, body = call(site, "POST", "/api/schedules", {"prompt": "x"})
        assert status == 400 and body["detail"] == "missing: when"

    def test_add_list_and_the_day_ahead(self, site):
        card = add(site, allow_tools="browser_*, web_fetch")
        assert card["created_via"] == "page"
        assert card["allow_tools"] == ["browser_*", "web_fetch"]
        status, listed = call(site, "GET", "/api/schedules")
        (only,) = listed["schedules"]
        assert only["sentence"].startswith("every 2 hours")
        # Every two hours: twelve times in the next day.
        assert len(only["upcoming"]) == 12

    def test_the_week_ahead_and_the_runs_behind(self, site):
        card = add(site)
        status, listed = call(site, "GET", "/api/schedules?ahead=7")
        # Every two hours for a week: 84 times (85 if one falls on the edge).
        assert len(listed["schedules"][0]["upcoming"]) in (84, 85)
        now = datetime.now(UTC)
        for hours in (50, 20, 2):
            site.store.start_run(card["id"], now - timedelta(hours=hours),
                                 outcome="missed", at=now - timedelta(hours=hours))
        since = (now - timedelta(days=1)).isoformat()
        status, body = call(site, "GET", "/api/runs?since="
                            + urllib.parse.quote(since))
        assert status == 200 and len(body["runs"]) == 2
        assert call(site, "GET", "/api/runs?since=yesterday")[0] == 400

    def test_pause_resume_delete(self, site):
        card = add(site)
        assert call(site, "POST", f"/api/schedules/{card['id']}/pause")[1]["state"] == "paused"
        assert call(site, "GET", f"/api/schedules/{card['id']}")[1]["upcoming"] == []
        assert call(site, "POST", f"/api/schedules/{card['id']}/resume")[1]["state"] == "active"
        assert call(site, "DELETE", f"/api/schedules/{card['id']}")[0] == 200
        assert call(site, "GET", f"/api/schedules/{card['id']}")[0] == 404

    def test_a_delete_from_the_page_may_keep_the_runs(self, site):
        card = add(site)
        status, body = call(site, "DELETE", f"/api/schedules/{card['id']}?keep_runs=1")
        assert status == 200 and body == {"removed": card["id"], "runs_kept": True}
        listed = call(site, "GET", "/api/schedules")[1]["schedules"]
        assert card["id"] not in [s["id"] for s in listed]
        assert call(site, "GET", f"/api/runs?schedule={card['id']}")[0] == 200
        assert call(site, "POST", f"/api/schedules/{card['id']}/pause")[0] == 400

    def test_a_schedule_is_given_more_time_from_the_page(self, site):
        card = add(site)
        path = f"/api/schedules/{card['id']}/limits"
        status, body = call(site, "POST", path, {"time_limit": 1800})
        assert status == 200 and body["time_limit"] == 1800
        assert call(site, "POST", path, {"wait": 5})[1]["wait"] == 5
        status, body = call(site, "POST", path, {"time_limit": 5})
        assert status == 400 and "between" in body["detail"]
        assert call(site, "POST", path, {})[0] == 400

    def test_run_now_answers_at_once_and_twice_is_a_conflict(self, site):
        card = add(site)
        started = time.monotonic()
        status, body = call(site, "POST", f"/api/schedules/{card['id']}/run")
        assert status == 202 and time.monotonic() - started < 2
        status, body = call(site, "POST", f"/api/schedules/{card['id']}/run")
        assert status == 409 and "running already" in body["detail"]
        site.runner.release.set()
        for _ in range(50):
            runs = call(site, "GET", f"/api/runs?schedule={card['id']}")[1]["runs"]
            if runs and runs[0]["outcome"] == "ok":
                break
            time.sleep(0.1)
        assert runs[0]["outcome"] == "ok"

    def test_status_says_whether_the_clock_runs(self, site):
        status, said = call(site, "GET", "/api/status")
        assert status == 200 and said["format"] == "samay.status.v1"
        assert said["serving"] is False        # no serve.json in this test

    def test_an_unknown_endpoint_is_a_404(self, site):
        assert call(site, "GET", "/api/nothing")[0] == 404

    def test_a_body_that_is_not_json_is_a_400(self, site):
        request = urllib.request.Request(
            site.url + "api/schedules", data=b"{not json", method="POST",
            headers={"Authorization": f"Bearer {TOKEN}"})
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(request, timeout=10)
        assert exc.value.code == 400
        exc.value.close()


class TestTheDayAhead:
    def test_only_the_next_day_and_only_when_active(self, tmp_path):
        store = Store(tmp_path / "s.sqlite3")
        made = schedules.create(store, prompt="p", when="every 5h", tz="UTC",
                                now=now_utc() - timedelta(minutes=1))
        times = schedules.card(made)["upcoming"]
        assert 4 <= len(times) <= 5


class TestTheAddressABrowserOpens:
    """Bound is not reached. From a container Samay binds 0.0.0.0, and the
    link it printed -- and that Yantra's Schedules panel opened -- went
    to an address no browser can use."""

    def server(self, tmp_path, monkeypatch, **kw):
        monkeypatch.delenv("SAMAY_PUBLIC_URL", raising=False)
        store = Store(tmp_path / "s.sqlite3")
        clock = Clock(store, {})
        server = SamayServer(Api(store, clock, tmp_path), TOKEN, port=0, **kw)
        return server, clock

    def test_every_address_is_reached_here_at_localhost(self, tmp_path, monkeypatch):
        server, clock = self.server(tmp_path, monkeypatch, host="0.0.0.0")
        try:
            assert server.url.startswith("http://127.0.0.1:")
        finally:
            server.httpd.server_close()
            clock.close()

    def test_a_public_address_is_what_it_says(self, tmp_path, monkeypatch):
        server, clock = self.server(tmp_path, monkeypatch, host="0.0.0.0",
                                    public_url="http://127.0.0.1:18780")
        try:
            assert server.url == "http://127.0.0.1:18780/"
            assert server.page_url == f"http://127.0.0.1:18780/#token={TOKEN}"
        finally:
            server.httpd.server_close()
            clock.close()

    def test_the_environment_can_say_it(self, tmp_path, monkeypatch):
        store = Store(tmp_path / "s.sqlite3")
        clock = Clock(store, {})
        monkeypatch.setenv("SAMAY_PUBLIC_URL", "https://samay.example/")
        server = SamayServer(Api(store, clock, tmp_path), TOKEN, port=0)
        try:
            assert server.url == "https://samay.example/"
        finally:
            server.httpd.server_close()
            clock.close()

    @pytest.mark.parametrize("bad", ["samay.example", "ftp://x/", "http://"])
    def test_an_address_a_browser_cannot_open_is_refused(self, bad):
        with pytest.raises(ValueError):
            public_address(bad)
