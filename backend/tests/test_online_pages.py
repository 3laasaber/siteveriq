"""The online list as people use it: its static pages and the program on a computer, in a real browser, against the real parts of Supabase.

Needs Docker and the built pages (python local/web_static.py DIR), so it runs only when SITEVERIQ_TEST_ONLINE=1 and IRONEYE_PAGES are set (CI job "online")."""

import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(os.environ.get("SITEVERIQ_TEST_ONLINE") != "1" or not os.environ.get("IRONEYE_PAGES"), reason="needs Docker and the built pages")
SHOTS = Path(os.environ.get("SITEVERIQ_SHOTS", "/nowhere"))


def site_builder():
    spec = importlib.util.spec_from_file_location("online_build", ROOT / "online" / "build.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture(scope="module")
def cloud(tmp_path_factory):
    from .online_stack import KEY, Stack
    site = tmp_path_factory.mktemp("site")
    s = Stack(f"iyepages{os.getpid()}", site)
    site_builder().build(site, s.url, KEY)
    yield s
    s.close()


@pytest.fixture(scope="module")
def program(tmp_path_factory):
    """The edition for one computer, as its icon starts it. Gives a function that returns a link that signs in."""
    env = {**os.environ, "IRONEYE_DATA": str(tmp_path_factory.mktemp("computer")), "IRONEYE_NO_BROWSER": "1", "PYTHONPATH": str(ROOT / "backend")}

    def do(what):
        return subprocess.run([sys.executable, "-m", "siteveriq.local", what], env=env, capture_output=True, text=True, timeout=120).stdout.strip().splitlines()
    yield lambda: do("open")[-1]
    do("stop")


def test_builder_refuses_a_key_that_may_do_everything(tmp_path):
    for project, key in (("https://x.supabase.co", "sb_secret_x"), ("http://x.example", "sb_publishable_x"), ("https://x.supabase.co/a", "sb_publishable_x")):
        with pytest.raises(SystemExit):
            site_builder().build(tmp_path / "a", project, key)
    site_builder().build(tmp_path / "b")
    files = [f for f in (tmp_path / "b").rglob("*") if f.is_file()]
    assert json.loads((tmp_path / "b" / "config.js").read_text().split("=", 1)[1].rstrip(";\n"))["project"] == "" and len(files) < 30 and max(f.stat().st_size for f in files) < 25 * 2**20


def test_from_an_account_to_a_summary_and_back_to_nothing(cloud, program):
    from playwright.sync_api import expect, sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        errors = []
        phone = b.new_context(viewport={"width": 390, "height": 844}, locale="ar-EG", device_scale_factor=2).new_page()
        desk = b.new_context(viewport={"width": 1280, "height": 900}, locale="en-GB", device_scale_factor=2).new_page()
        for page in (phone, desk):
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.set_default_timeout(20_000)

        def shot(page, name):
            if SHOTS.is_dir():
                page.screenshot(path=SHOTS / f"{name}.png", full_page=True)

        # A scan on the computer, while nothing is turned on.
        desk.goto(program())
        desk.get_by_test_id("try-practice").wait_for()
        run = desk.evaluate("""async () => {
            const ask = (m, p, b) => fetch(p, {method: m, headers: {'Content-Type': 'application/json', 'X-Requested-With': 'siteveriq'}, body: b && JSON.stringify(b)}).then(r => r.json());
            const {url} = await ask('PUT', '/api/local/practice', {on: true});
            return (await ask('POST', '/api/runs', {target_url: url, planner: 'agent', mode: 'none', lang: 'en', max_steps: 12, max_seconds: 120, max_ai_cost_usd: 0, authorization_confirmed: true})).id; }""")
        end = time.time() + 180
        while (got := desk.evaluate("id => fetch('/api/runs/' + id).then(r => r.json())", run))["status"] not in ("completed", "failed", "cancelled") and time.time() < end:
            time.sleep(1)
        assert got["status"] == "completed", got
        assert cloud.calls == [], "something was sent while it was off"

        # The first page, and an account.
        phone.goto(cloud.url + "/")
        expect(phone.locator("h1")).to_contain_text("اعرف")
        expect(phone.locator("#downloads")).to_contain_text("لم يُنشر بعد")
        shot(phone, "portal-phone-ar")
        phone.locator("nav a").click()
        shot(phone, "signin-phone-ar")
        phone.locator("[name=email]").fill("owner@example.test")
        phone.locator("[name=password]").fill("a long password 1")
        phone.locator("button[value=in]").click()
        expect(phone.locator("#say")).to_contain_text("غير متطابقين")
        errors.clear()  # the browser notes the refused sign-in
        phone.locator("button[value=up]").click()
        expect(phone.locator("#none")).to_be_visible()

        # Connect the computer: see what would go where, agree, and only then is it on.
        phone.locator("#pair").click()
        expect(phone.locator("#line code")).to_contain_text(cloud.url)
        line = phone.locator("#line code").inner_text()
        before = len(cloud.calls)
        desk.goto(program().split("/open")[0] + "/local")
        desk.locator("#onl-line").fill(line)
        desk.get_by_role("button", name="Show me what would be sent").click()
        consent = desk.get_by_test_id("online-consent")
        expect(consent).to_contain_text(cloud.url.split("//")[1])
        shown = consent.locator("dd").all_inner_texts()
        assert len(shown) == 8 and len(cloud.calls) == before
        shot(desk, "consent-en")
        consent.locator("input[name=site]").check()
        consent.locator("input[name^='name:']").fill("My shop")
        consent.get_by_role("checkbox", name="I agree").check()
        consent.get_by_role("button", name="Turn on").click()
        expect(desk.get_by_test_id("online")).to_contain_text("On. It sends to")
        assert not [c for c in cloud.calls if c[0].endswith("/send")]

        # The next scan is told, in one call.
        desk.evaluate("""url => fetch('/api/runs', {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Requested-With': 'siteveriq'},
            body: JSON.stringify({target_url: url, planner: 'agent', mode: 'none', lang: 'en', max_steps: 12, max_seconds: 120, max_ai_cost_usd: 0, authorization_confirmed: true})})""", got["target_url"])
        end = time.time() + 180
        while not [c for c in cloud.calls if c[0].endswith("/send")] and time.time() < end:
            time.sleep(1)
        sent = [c for c in cloud.calls if c[0].endswith("/send")]
        assert len(sent) == 1 and sent[0][1] < 1500, sent
        phone.locator("#again").click()
        expect(phone.locator("#sites tbody tr")).to_have_count(1)
        expect(phone.locator("#sites")).to_contain_text("My shop")
        expect(phone.locator("#pcs li")).to_contain_text("My computer")
        shot(phone, "list-phone-ar")
        phone.locator("#lang").click()
        expect(phone.locator("h1")).to_have_text("Online list")
        shot(phone, "list-phone-en")
        assert phone.evaluate("document.documentElement.scrollWidth <= innerWidth") and phone.evaluate("(w => w.scrollWidth <= w.clientWidth)(document.querySelector('.wide'))")
        expect(phone.locator("#line")).to_be_hidden()
        desk.reload()
        expect(desk.get_by_test_id("online-sent")).to_contain_text("1 summaries sent")
        shot(desk, "on-en")

        # Nothing is asked while nobody does anything.
        before = len(cloud.calls)
        time.sleep(20)
        assert len(cloud.calls) == before

        # An empty quota is told in words, and the scans stay where they are.
        cloud.fail = (402, b'{"message":"exceeded"}')
        phone.locator("#again").click()
        expect(phone.locator("#say")).to_contain_text("used up its free amount")
        cloud.fail = None
        errors.clear()

        # Turned off with everything that it had sent; then the account goes too.
        desk.get_by_test_id("online").get_by_role("button", name="Turn off").click()
        desk.get_by_role("button", name="Turn off and delete online").click()
        expect(desk.get_by_test_id("online")).to_contain_text("Nothing leaves this computer")
        phone.locator("#again").click()
        expect(phone.locator("#none")).to_be_visible()
        phone.locator("#gone").click()
        phone.locator("#sure button[value=yes]").click()
        expect(phone.locator("#door")).to_be_visible()
        assert cloud.sql("select (select count(*) from auth.users) + (select count(*) from public.summaries) + (select count(*) from public.devices)") == "0"
        assert errors == []
        b.close()
