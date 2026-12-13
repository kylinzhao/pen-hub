"""Brief section 8 (后台): the backend asks for a passphrase, because it shows the
child's records and can make the pen speak.

Every check goes through HTTP against the real hub, the way a browser does: a
cookie it keeps, forms it posts, and redirects it reads rather than follows.
"""

import asyncio
import base64
import json
import logging
import re

import pytest

from tests.browser import LOCKED, PASSPHRASE, Browser, get, post, sign_in
from tests.http import call

SETTING = "PEN_HUB_OWNER_PASSWORD_HASH"

# The pages of the backend and a page that is nobody's: the door must not need
# to know one from another.
PATHS = ("/words", "/history", "/memos", "/readaloud", "/status", "/nowhere")
PAGES = ("/words", "/history", "/memos", "/readaloud", "/status")


def said_on(page: bytes) -> str:
    """What a page says, one line per run of text, with its markup, its style and
    its title taken out."""
    body = page.partition(b"<body>")[2]
    runs = [found.strip() for found in re.findall(rb">([^<]*)<", body)]
    return "\n".join(run.decode("utf-8") for run in runs if run)


@pytest.fixture
async def locked(hub_factory):
    """The backend behind a passphrase."""
    return await hub_factory(**LOCKED)


@pytest.fixture
async def signed_in(locked):
    """A browser that has given the passphrase."""
    return locked, await sign_in(locked)


async def test_with_no_passphrase_configured_every_page_is_refused_in_one_line(hub):
    browser = Browser(hub.http_url)

    for path in PATHS:
        answer = await get(browser, path)

        assert answer.status == 503, path
        assert SETTING in said_on(answer.body) and "口令" in said_on(answer.body), path
        assert "\n" not in said_on(answer.body), "one line, and no page around it"

    assert (await get(browser, "/")).status == 503
    assert (await post(browser, "/login", passphrase=PASSPHRASE)).status == 503


async def test_with_no_passphrase_configured_a_browser_is_refused_on_the_api(hub):
    browser = Browser(hub.http_url)

    answer = await get(browser, "/api/words")

    assert answer.status == 503
    assert SETTING in answer.text
    assert (await get(browser, "/api/words/export.csv")).status == 503


async def test_with_no_passphrase_and_no_token_a_program_keeps_the_open_door(hub):
    url = f"{hub.http_url}/api/words"

    assert (await asyncio.to_thread(call, url))[0] == 200
    assert (await asyncio.to_thread(call, f"{hub.http_url}/healthz"))[0] == 200


async def test_with_a_token_and_no_passphrase_a_program_with_it_still_gets_through(hub_factory):
    hub = await hub_factory(api_token="s3cret")
    browser = Browser(hub.http_url)
    url = f"{hub.http_url}/api/words"

    assert (await get(browser, "/api/words")).status == 503
    status, _ = await asyncio.to_thread(call, url, headers={"Authorization": "Bearer s3cret"})
    assert status == 200


async def test_the_passphrase_signs_a_browser_in_with_a_cookie(locked):
    browser = Browser(locked.http_url)

    answer = await post(browser, "/login", passphrase=PASSPHRASE)

    assert (answer.status, answer.location) == (303, "/words")
    name, _, rest = answer.cookie.partition("=")
    token, _, attributes = rest.partition(";")
    assert name == "pen_hub_owner"
    assert len(base64.urlsafe_b64decode(token + "=")) == 32, "32 bytes of it"
    assert attributes.replace(" ", "").split(";") == ["HttpOnly", "SameSite=Strict", "Path=/"]
    assert (await get(browser, "/words")).status == 200


async def test_each_login_gets_a_cookie_of_its_own(locked):
    first, second = Browser(locked.http_url), Browser(locked.http_url)

    await post(first, "/login", passphrase=PASSPHRASE)
    await post(second, "/login", passphrase=PASSPHRASE)

    assert first.cookie != second.cookie
    assert (await get(first, "/words")).status == (await get(second, "/words")).status == 200


@pytest.mark.parametrize(
    "typed", ["开门的口令", "", "   ", PASSPHRASE + "。"], ids=["wrong", "empty", "blank", "longer"]
)
async def test_a_wrong_passphrase_signs_nobody_in(locked, typed):
    browser = Browser(locked.http_url)

    answer = await post(browser, "/login", passphrase=typed)

    assert answer.status == 401
    assert answer.cookie == ""
    assert "口令" in said_on(answer.body)
    if typed.strip():
        assert typed.strip() not in answer.text, "the page does not echo what was typed"
    assert (await get(browser, "/words")).status == 303


async def test_spaces_around_the_passphrase_are_not_part_of_it(locked):
    browser = Browser(locked.http_url)

    answer = await post(browser, "/login", passphrase=f"  {PASSPHRASE} ")

    assert (answer.status, browser.cookie is not None) == (303, True)


async def test_nine_wrong_passphrases_leave_the_door_open(locked):
    browser = Browser(locked.http_url)
    for _ in range(9):
        assert (await post(browser, "/login", passphrase="不对")).status == 401

    assert (await post(browser, "/login", passphrase=PASSPHRASE)).status == 303


async def test_ten_wrong_passphrases_shut_the_address_out(locked):
    browser = Browser(locked.http_url)
    for _ in range(10):
        assert (await post(browser, "/login", passphrase="不对")).status == 401

    answer = await post(browser, "/login", passphrase=PASSPHRASE)

    assert answer.status == 429
    assert answer.cookie == ""
    assert "一分钟" in said_on(answer.body)
    assert answer.retry_after.isdigit() and 0 < int(answer.retry_after) <= 60


async def test_signed_out_every_page_leads_back_to_the_login(locked):
    browser = Browser(locked.http_url)

    for path in PATHS:
        answer = await get(browser, path)
        assert answer.status == 303, path
        assert answer.location == ("/?next=" + path if path in PAGES else "/"), path

    assert (await post(browser, "/words", text="没有人看着")).location == "/?next=/words"
    assert (await get(browser, "/api/words")).location == "/", "an export link too"

    login = await get(browser, "/")
    assert login.status == 200
    assert 'name="passphrase"' in login.text


async def test_a_browser_whose_session_is_gone_can_still_log_out(locked):
    browser = Browser(locked.http_url)
    browser.cookie = "a-session-the-hub-has-forgotten"

    answer = await post(browser, "/logout")

    assert (answer.status, answer.location) == (303, "/")


async def test_the_login_sends_a_browser_back_to_the_page_it_came_from(locked):
    browser = Browser(locked.http_url)
    assert (await get(browser, "/words")).location == "/?next=/words"

    answer = await post(browser, "/login", passphrase=PASSPHRASE, **{"next": "/words"})

    assert answer.location == "/words"


@pytest.mark.parametrize("next", ["//somewhere.example", "/api/words", "/nowhere", ""])
async def test_the_login_never_sends_a_browser_anywhere_but_its_own_pages(locked, next):
    browser = Browser(locked.http_url)

    answer = await post(browser, "/login", passphrase=PASSPHRASE, **{"next": next})

    assert answer.location == "/words"


async def test_a_signed_in_browser_opening_the_root_lands_on_the_first_page(signed_in):
    _, browser = signed_in

    assert (await get(browser, "/")).location == "/words"


async def test_logout_ends_the_session(signed_in):
    _, browser = signed_in
    assert (await get(browser, "/words")).status == 200
    token = browser.cookie

    answer = await post(browser, "/logout")

    assert (answer.status, answer.location) == (303, "/")
    assert answer.cookie.startswith("pen_hub_owner=;") and "Max-Age=0" in answer.cookie
    assert (await get(browser, "/words")).status == 303
    # The hub forgot the session too: the old cookie is worth nothing to anyone who kept it.
    thief = Browser(browser.base_url)
    thief.cookie = token
    assert (await get(thief, "/words")).status == 303


async def test_a_signed_in_browser_reaches_the_api_with_its_cookie(hub_factory):
    hub = await hub_factory(api_token="s3cret", **LOCKED)
    browser = Browser(hub.http_url)
    assert (await get(browser, "/api/words")).location == "/"
    await post(browser, "/login", passphrase=PASSPHRASE)

    answer = await get(browser, "/api/words/export.csv")

    assert answer.status == 200
    assert b"text" in answer.body


async def test_signed_out_a_program_is_refused_and_a_browser_is_sent_to_the_login(hub_factory):
    hub = await hub_factory(api_token="s3cret", **LOCKED)

    status, body = await asyncio.to_thread(call, f"{hub.http_url}/api/words")
    answer = await get(Browser(hub.http_url), "/api/words")

    assert (status, json.loads(body)) == (401, {"error": "missing or wrong bearer token"})
    assert (answer.status, answer.location) == (303, "/")


async def test_a_passphrase_setting_that_sh_expanded_keeps_the_door_shut_and_is_named(
    hub_factory, caplog
):
    # deploy/203/run-service.sh reads the environment file with sh. A hash line
    # without its single quotes loses every $N, $r and $p to sh.
    with caplog.at_level(logging.WARNING, logger="pen_hub.app"):
        hub = await hub_factory(owner_password_hash="scrypt5536234")
    browser = Browser(hub.http_url)

    answer = await post(browser, "/login", passphrase=PASSPHRASE)

    assert (answer.status, answer.cookie) == (401, "")
    assert "PEN_HUB_OWNER_PASSWORD_HASH" in caplog.text and "single quotes" in caplog.text
