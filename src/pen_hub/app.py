"""The Hub: one event loop owning the pen transports, the HTTP door and the voice turn.

State and its single owners:

- the pen connection (writer, peer, battery, mode) — a `PenSession`, held in
  `Hub._pens`, touched only from the loop, so there are no locks;
- whether a turn is in flight — `PenSession.turn_task`, one per session;
- the conversation history — `PenSession.history`, one list per pen, carried
  by the hub because Hermes is stateless;
- the memo file — a `JsonlMemoStore` on `settings.memos_path`, the only
  writer of that file, touched only from the loop;
- the lookup log — a `JsonlLookupStore` on `settings.lookups_path`, its only
  writer, touched only from the loop;
- the read-aloud log — a `JsonlReadAloudStore` on `settings.readaloud_path`,
  its only writer, touched only from the loop;
- the word books the parent imports — a `JsonlWordBookStore` on
  `settings.wordbooks_path`, its only writer, touched only from the loop;
- the marks of every 听写 round — a `JsonlMarkStore` on `settings.dictation_path`,
  its only writer, touched only from the loop;
- the word book drafts between the check page and the book — a
  `wordbooks.Drafts` on the hub, in memory and touched only from the loop, so
  each ends with the run or after thirty minutes without a look;
- the captures waiting for their photo — `Hub._captures`, a `CaptureQueue`,
  touched only from the loop;
- idempotency keys for `POST /api/memos` — `Hub._memo_keys_this_run`, at the HTTP
  boundary;
- `/api/status` — derived on the fly from `Hub._pens`, nothing stored twice;
- the Hermes verdict behind `/healthz` — asked of the agent on each request and
  never stored; a hub built with no agent reads as down;
- the photo recogniser — `Hub._reader`, a `PhotoToText` or None; `Hub.start`
  puts macOS Vision there, and a hub built with none reads every photo as empty;
- the owner's sessions — an `owner.Sessions` on the hub, in memory and touched
  only from the loop, so each ends with the run or after twelve hours idle;
- the failed logins from each address — an `owner.Lockout` on the hub, touched
  only from the loop;
- who may pass the HTTP door — `_owner_gate`, installed on the router, reading
  the bearer token, the passphrase's hash and the sessions.

Inbound pen messages go through `Hub._pen_handlers`, a table keyed by the
contract type; push-to-talk modes go through the route tables in `_route`
(`agent_chat` always asks the agent, `code_input` follows
`settings.code_input_route`). `switch_conversation` is the pen's function
list asking for a page, for one entry to be read, or for the pen's camera to
be read (`launcher.intent_of` reads its id). Anything with no entry is
ignored, which is how the pen daemon behaves too.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import re
import time
import urllib.error
import urllib.request
from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import TypeVar
from urllib.parse import parse_qs, quote

from pen_hub import capture, dictation, launcher, owner, pages, webtext, wordbooks
from pen_hub.camera import FRAME_BYTES
from pen_hub.config import Settings
from pen_hub.contracts import wand
from pen_hub.dictation import JsonlMarkStore, Mark
from pen_hub.discovery import DiscoveryResponder
from pen_hub.exports import (
    LOOKUP_COLUMNS,
    MARK_COLUMNS,
    MEMO_COLUMNS,
    WORD_COLUMNS,
    WORDBOOK_COLUMNS,
    Column,
    csv_file,
    xlsx_file,
)
from pen_hub.http import Gate, HttpServer, Request, Response, Router, bearer_matches
from pen_hub.memos import JsonlMemoStore
from pen_hub.ports import Agent, ChatTurn, Memo, PhotoToText, SpeechToText
from pen_hub.readaloud import JsonlReadAloudStore, ReadAloud
from pen_hub.records import (
    JsonlLookupStore,
    Lookup,
    Word,
    lookups_from_json,
    pen_lookups_from_json,
)
from pen_hub.turns import (
    BRAIN_DOWN,
    MAX_HISTORY_MESSAGES,
    fit_answer,
    run_memo_turn,
    run_voice_turn,
)
from pen_hub.wordbooks import JsonlWordBookStore

log = logging.getLogger(__name__)

WELCOME_FOCUS = "家里的助手已就绪"
BUSY_SPEECH = "我还在想，请稍等。"
# Rows in one page of `GET /api/words` and `GET /api/history` when the caller names no limit.
DEFAULT_LIMIT = 50
# What a browser reaches without a session. It is how one signs in, and how one signs out.
OPEN_PAGES = frozenset({"/", "/login", "/logout"})
# As long as Hermes is given to answer /healthz.
GATEWAY_PROBE_S = 3.0

# main.rs:280-295 — the daemon's own defaults; pushing them keeps the two
# voice slots pinned regardless of what the pen was configured with before.
KEY_BINDINGS = {"vol_up": "ptt_code_input", "vol_down": "ptt_agent_chat", "power": ""}

# The pen's framing allows a 16 MB line, about 22 MB once base64-wrapped
# (transport.rs:67-71). A 60 s recording is only 2.6 MB of it.
MAX_LINE_BYTES = 32 * 1024 * 1024

TurnHandler = Callable[["PenSession", bytes], Awaitable[None]]
_Row = TypeVar("_Row", Lookup, Word, Memo, Mark, wordbooks.WordBook)


class PenSession:
    """Everything the hub knows about one pen connection, including its turn."""

    def __init__(self, writer: asyncio.StreamWriter, peer: tuple[str, int]) -> None:
        self.writer = writer
        self.peer = peer
        self.device = "TR205"
        self.battery: int | None = None
        self.mode: wand.WandMode | None = None
        self.history: list[ChatTurn] = []
        self.turn_task: asyncio.Task[None] | None = None

    @property
    def busy(self) -> bool:
        """A turn is in flight. The pen is half-duplex, so nothing else may speak over it."""
        return self.turn_task is not None and not self.turn_task.done()


class Hub:
    """Composition root: binds the three transports and owns every session."""

    def __init__(
        self,
        settings: Settings,
        *,
        asr: SpeechToText,
        agent: Agent | None,
        reader: PhotoToText | None = None,
    ) -> None:
        self.settings = settings
        self._asr = asr
        self._agent = agent
        self._reader = reader
        self._pens: dict[tuple[str, int], PenSession] = {}
        self._conn_tasks: set[asyncio.Task[None]] = set()
        self._stopped = False
        self._memos = JsonlMemoStore(settings.memos_path)
        self._memo_keys_this_run: dict[str, asyncio.Task[Memo]] = {}
        self._lookups = JsonlLookupStore(settings.lookups_path)
        self._readalouds = JsonlReadAloudStore(settings.readaloud_path)
        self._wordbooks = JsonlWordBookStore(settings.wordbooks_path)
        # A mark of a word book is taken only while the hub has that book, so
        # the mark store reads the word book store.
        self._marks = JsonlMarkStore(settings.dictation_path, books=self._wordbooks)
        self._drafts = wordbooks.Drafts()
        self._captures = capture.CaptureQueue()
        # The conversation of the unified pen pages' /api/pen/ask, as /api/pen/ask left it.
        self._unified_history: list[ChatTurn] = []
        self._pen_handlers: dict[type, Callable[[PenSession, wand.PenMessage], Awaitable[None]]] = {
            wand.Hello: self._on_hello,
            wand.Heartbeat: self._on_heartbeat,
            wand.Ping: self._on_ping,
            wand.PttAudio: self._on_ptt_audio,
            wand.SwitchConversation: self._on_switch_conversation,
        }
        self._code_input_routes: dict[str, TurnHandler] = {
            "agent": self._conversation_turn,
            "memo": self._memo_turn,
        }
        self._sessions = owner.Sessions()
        self._lockout = owner.Lockout()
        if settings.owner_password_hash and not owner.is_a_hash(settings.owner_password_hash):
            log.warning(
                "PEN_HUB_OWNER_PASSWORD_HASH is not what python -m pen_hub.owner_hash "
                "prints, so nobody can sign in. In the environment file it goes in "
                "single quotes, because sh expands the $ signs."
            )
        self._router = Router(
            gate=_owner_gate(settings.api_token, settings.owner_password_hash, self._sessions)
        )
        self._router.add("GET", "/", self._page_root)
        self._router.add("POST", "/login", self._page_login)
        self._router.add("POST", "/logout", self._page_logout)
        self._router.add("GET", "/words", self._page_words)
        self._router.add("GET", "/history", self._page_history)
        self._router.add("GET", "/memos", self._page_memos)
        self._router.add("GET", "/readaloud", self._page_readaloud)
        self._router.add("GET", "/wordbooks", self._page_wordbooks)
        self._router.add("GET", "/dictation", self._page_dictation)
        self._router.add("POST", "/readaloud/text", self._page_speak_text)
        self._router.add("POST", "/readaloud/link", self._page_preview)
        self._router.add("POST", "/readaloud/again", self._page_speak_again)
        self._router.add("POST", "/wordbooks/preview", self._page_wordbooks_preview)
        self._router.add("POST", "/wordbooks/more", self._page_wordbooks_more)
        self._router.add("POST", "/wordbooks/back", self._page_wordbooks_back)
        self._router.add("POST", "/wordbooks/save", self._page_wordbooks_save)
        self._router.add("POST", "/wordbooks/delete", self._page_wordbooks_delete)
        self._router.add("GET", "/status", self._page_status)
        self._router.add("GET", "/healthz", self._api_healthz)
        self._router.add("GET", "/api/status", self._api_status)
        self._router.add("GET", "/api/memos", self._api_memos_get)
        self._router.add("GET", "/api/memos/export.csv", self._api_memos_csv)
        self._router.add("GET", "/api/memos/export.xlsx", self._api_memos_xlsx)
        self._router.add("POST", "/api/memos", self._api_memos_post)
        self._router.add("POST", "/api/speak", self._api_speak)
        self._router.add("POST", "/api/lookups", self._api_lookups_post)
        self._router.add("POST", "/api/pen/lookups", self._api_pen_lookups_post)
        self._router.add("GET", "/api/pen/capture/wait", self._api_capture_wait)
        self._router.add("POST", "/api/pen/capture/*", self._api_capture_photo)
        self._router.add("POST", "/api/pen/read-photo", self._api_read_photo)
        self._router.add("POST", "/api/pen/transcribe", self._api_transcribe)
        self._router.add("POST", "/api/pen/ask", self._api_ask)
        self._router.add("POST", "/api/pen/voice-memo", self._api_voice_memo)
        self._router.add("POST", "/api/pen/voice-ask", self._api_voice_ask)
        self._router.add("POST", "/api/pen/translate", self._api_translate)
        self._router.add("POST", "/api/pen/voice-translate", self._api_voice_translate)
        self._router.add("GET", "/api/pen/wordbooks", self._api_pen_wordbooks)
        self._router.add("GET", "/api/pen/wordbooks/*", self._api_pen_wordbook)
        self._router.add("POST", "/api/pen/dictation/results", self._api_pen_dictation_results)
        self._router.add("GET", "/api/words", self._api_words)
        self._router.add("GET", "/api/history", self._api_history)
        self._router.add("GET", "/api/wordbooks/export.csv", self._api_wordbooks_csv)
        self._router.add("GET", "/api/wordbooks/export.xlsx", self._api_wordbooks_xlsx)
        self._router.add("GET", "/api/dictation", self._api_dictation)
        self._router.add("GET", "/api/dictation/export.csv", self._api_dictation_csv)
        self._router.add("GET", "/api/dictation/export.xlsx", self._api_dictation_xlsx)
        self._router.add("GET", "/api/words/export.csv", self._api_words_csv)
        self._router.add("GET", "/api/words/export.xlsx", self._api_words_xlsx)
        self._router.add("GET", "/api/history/export.csv", self._api_history_csv)
        self._router.add("GET", "/api/history/export.xlsx", self._api_history_xlsx)
        self._router.add("GET", "/api/readaloud", self._api_readaloud)
        self._http = HttpServer(self._router)
        self._tcp_server: asyncio.AbstractServer | None = None
        self._discovery_transport: asyncio.DatagramTransport | None = None

    @classmethod
    async def start(
        cls,
        settings: Settings,
        *,
        asr: SpeechToText | None = None,
        agent: Agent | None = None,
        reader: PhotoToText | None = None,
    ) -> Hub:
        from pen_hub.fallback import build_agent

        if asr is None:
            # Loading the model blocks for seconds, so build it off the loop
            # the same way its decodes run.
            asr = await asyncio.to_thread(_default_asr, settings)
        if reader is None:
            reader = await asyncio.to_thread(_default_reader)
        hub = cls(settings, asr=asr, agent=agent or build_agent(settings), reader=reader)
        loop = asyncio.get_running_loop()
        hub._tcp_server = await asyncio.start_server(
            hub._serve_pen, settings.bind_host, settings.tcp_port, limit=MAX_LINE_BYTES
        )
        hub._discovery_transport, _ = await loop.create_datagram_endpoint(
            lambda: DiscoveryResponder(hub.tcp_port),
            local_addr=(settings.bind_host, settings.discovery_udp_port),
        )
        await hub._memos.load()
        await hub._lookups.load()
        await hub._readalouds.load()
        await hub._wordbooks.load()
        await hub._marks.load()
        await hub._http.start(settings.bind_host, settings.http_port)
        log.info(
            "hub up: tcp=%d discovery=%d http=%s", hub.tcp_port, hub.discovery_port, hub.http_url
        )
        return hub

    @property
    def tcp_port(self) -> int:
        assert self._tcp_server is not None
        return self._tcp_server.sockets[0].getsockname()[1]

    @property
    def discovery_port(self) -> int:
        assert self._discovery_transport is not None
        return self._discovery_transport.get_extra_info("sockname")[1]

    @property
    def http_url(self) -> str:
        host, port = self._http.address
        shown = "127.0.0.1" if host in ("0.0.0.0", "::") else host
        return f"http://{shown}:{port}"

    async def stop(self) -> None:
        if self._stopped:
            return
        self._stopped = True
        for task in self._conn_tasks:
            task.cancel()
        await asyncio.gather(*self._conn_tasks, return_exceptions=True)
        if self._discovery_transport is not None:
            self._discovery_transport.close()
        if self._tcp_server is not None:
            self._tcp_server.close()
            await self._tcp_server.wait_closed()
        await self._http.stop()

    async def _serve_pen(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        assert isinstance(peer, tuple)
        session = PenSession(writer=writer, peer=peer)
        if peer in self._pens:
            log.info("pen %s: connection replaced", peer)
        self._admit(session)
        task = asyncio.current_task()
        assert task is not None
        self._conn_tasks.add(task)
        try:
            while raw := await reader.readline():
                message = wand.parse_pen_line(raw)
                await self._handle_pen_message(session, message)
        except (ConnectionError, OSError, ValueError):
            log.info("pen %s: connection dropped", peer)
        finally:
            self._conn_tasks.discard(task)
            if self._pens.get(peer) is session:
                del self._pens[peer]
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    async def _handle_pen_message(self, session: PenSession, message: wand.PenMessage) -> None:
        handler = self._pen_handlers.get(type(message))
        if handler is None:
            log.debug("pen %s: ignoring %s", session.peer, type(message).__name__)
            return
        await handler(session, message)

    async def _send(self, session: PenSession, message: wand.HostMessage) -> None:
        if session.writer.is_closing():
            return
        session.writer.write(message.to_line().encode("utf-8"))
        await session.writer.drain()

    async def _on_hello(self, session: PenSession, hello: wand.Hello) -> None:
        session.device = hello.device
        session.battery = hello.battery
        session.mode = hello.mode
        await self._send(session, wand.State(status="idle", focus=WELCOME_FOCUS))
        await self._send(session, wand.KeyBindings(default_mode=KEY_BINDINGS))

    async def _on_heartbeat(self, session: PenSession, beat: wand.Heartbeat) -> None:
        session.battery = beat.battery
        session.mode = beat.mode

    async def _on_ping(self, session: PenSession, ping: wand.Ping) -> None:
        await self._send(session, wand.Pong())

    def _route(self, mode: wand.WandMode) -> TurnHandler | None:
        if mode == "agent_chat":
            return self._conversation_turn
        return self._code_input_routes.get(self.settings.code_input_route)

    async def _on_ptt_audio(self, session: PenSession, message: wand.PttAudio) -> None:
        turn = self._route(message.mode)
        if turn is None:
            log.debug("pen %s: no route for %s ptt", session.peer, message.mode)
            return
        if session.busy:
            # Push-to-talk is half-duplex and there is no barge-in: refuse the
            # second recording instead of queueing or preempting the turn.
            await self._send(session, wand.TtsSpeak(text=BUSY_SPEECH))
            return
        session.turn_task = asyncio.create_task(turn(session, message.wav))

    async def _on_switch_conversation(
        self, session: PenSession, message: wand.SwitchConversation
    ) -> None:
        intent = launcher.intent_of(message.id)
        if intent is None:
            log.debug("pen %s: ignoring a switch to %r", session.peer, message.id)
            return
        if isinstance(intent, launcher.TakePhoto):
            if session.busy:
                # The same one voice at a time as an entry: a turn is in flight,
                # so no photo is queued over it.
                await self._send(session, wand.TtsSpeak(text=BUSY_SPEECH))
                return
            look = await self._captures.open()
            session.turn_task = asyncio.create_task(self._capture_turn(session, look))
            return
        stores = {"readalouds": self._readalouds, "lookups": self._lookups}
        if isinstance(intent, launcher.ReadEntry):
            text = await launcher.entry_text(intent, **stores)
            if text is None:
                log.debug("pen %s: no entry %r to read", session.peer, message.id)
                return
            if session.busy:
                # The same one voice at a time as a second push-to-talk: the
                # pen is still thinking, so say so instead of talking over the answer.
                await self._send(session, wand.TtsSpeak(text=BUSY_SPEECH))
                return
            # The daemon wrote "正在切换对话..." on the screen when it forwarded the request
            # (main.rs:1710), and this state replaces it.
            await self._send(
                session,
                wand.State(
                    status="idle", focus=launcher.READING_FOCUS, last_text=launcher.shown(text)
                ),
            )
            await self._speak_to(session, text)
        else:
            await self._send(session, await launcher.page_state(intent, **stores))

    async def _speak_to(self, session: PenSession, text: str) -> int:
        """Have the pen say `text`. Answers how many pieces it took."""
        pieces = wand.split_for_speech(text)
        for piece in pieces:
            await self._send(session, wand.TtsSpeak(text=piece))
        return len(pieces)

    async def _capture_turn(self, session: PenSession, look: capture.Look) -> None:
        try:
            await capture.run_capture_turn(
                lambda message: self._send(session, message),
                look=look,
                reader=self._reader,
                timeout_s=self.settings.capture_timeout_s,
                max_chars=self.settings.capture_max_chars,
            )
        finally:
            self._captures.close(look)

    async def _conversation_turn(self, session: PenSession, wav: bytes) -> None:
        assert self._agent is not None
        await run_voice_turn(
            lambda message: self._send(session, message),
            asr=self._asr,
            agent=self._agent,
            history=session.history,
            wav=wav,
            max_chars=self.settings.answer_max_chars,
            budget_s=self.settings.turn_budget_s,
        )

    async def _memo_turn(self, session: PenSession, wav: bytes) -> None:
        await run_memo_turn(
            lambda message: self._send(session, message),
            asr=self._asr,
            store=self._memos,
            wav=wav,
        )

    def _admit(self, session: PenSession) -> None:
        self._pens.pop(session.peer, None)
        self._pens[session.peer] = session

    def _latest_pen(self) -> PenSession | None:
        return list(self._pens.values())[-1] if self._pens else None

    def _signed_in(self, request: Request) -> bool:
        return self._sessions.holds(_cookie(request, owner.COOKIE), time.monotonic())

    async def _page_root(self, request: Request) -> Response:
        then = _after_login(request.query.get("next", ""))
        if self._signed_in(request):
            return Response.redirect(then)
        return pages.login(then=then)

    async def _page_login(self, request: Request) -> Response:
        form = _form(request.body)
        then = _after_login(form.get("next", ""))
        address = request.peer
        now = time.monotonic()
        if self._lockout.shut_out(address, now):
            return pages.login(
                then=then, refusal="shut_out", retry_after_s=self._lockout.retry_after(address, now)
            )
        # Right and wrong take the same scrypt, so the time a login takes tells a
        # guesser nothing. It runs off the loop, where the pen does not wait for it.
        known = await asyncio.to_thread(
            owner.verifies, self.settings.owner_password_hash, form.get("passphrase", "")
        )
        if known:
            self._lockout.forgiven(address)
            return _let_in(then, self._sessions.open(time.monotonic()))
        self._lockout.failed(address, time.monotonic())
        return pages.login(then=then, refusal="wrong")

    async def _page_logout(self, request: Request) -> Response:
        self._sessions.close(_cookie(request, owner.COOKIE))
        return Response(
            303,
            headers=(
                ("Location", "/"),
                ("Set-Cookie", f"{owner.COOKIE}=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/"),
            ),
        )

    async def _page_words(self, request: Request) -> Response:
        q, offset = _window(request.query)
        return pages.words(await self._lookups.words(q), q=q, offset=offset)

    async def _page_history(self, request: Request) -> Response:
        q, offset = _window(request.query)
        return pages.history(await self._lookups.history(q), q=q, offset=offset)

    async def _page_memos(self, request: Request) -> Response:
        _, offset = _window(request.query)
        return pages.memos(await self._memos.matching(), offset=offset)

    async def _page_readaloud(self, request: Request) -> Response:
        pen = self._latest_pen()
        return pages.read_aloud(
            connected=pen is not None,
            battery=pen.battery if pen else None,
            pushed=await self._readalouds.recent(),
            outcome=request.query.get("result", ""),
        )

    async def _page_speak_text(self, request: Request) -> Response:
        text = _form(request.body).get("text", "").strip()
        if not text:
            return Response.redirect("/readaloud?result=empty")
        return _after_reading(await self._pushed(text))

    async def _page_preview(self, request: Request) -> Response:
        url = _form(request.body).get("url", "").strip()
        try:
            text = await webtext.fetch(url)
        except webtext.Unreadable:
            return Response.redirect("/readaloud?result=bad-link")
        return pages.preview(
            url=url, text=text[: webtext.MAX_CHARS], cut=len(text) > webtext.MAX_CHARS
        )

    async def _page_speak_again(self, request: Request) -> Response:
        wanted = _form(request.body).get("id", "")
        kept = [item for item in await self._readalouds.recent() if item.id == wanted]
        if not kept:
            return Response.redirect("/readaloud?result=gone")
        return _after_reading(await self._speak_on_pen(kept[0].text))

    async def _page_status(self, request: Request) -> Response:
        agent = self._agent
        pen = self._latest_pen()
        return pages.status(
            connected=pen is not None,
            battery=pen.battery if pen else None,
            hermes=agent is not None and await agent.healthy(),
            gateway=await _answered(self.settings.gateway_test_url),
        )

    async def _page_wordbooks(self, request: Request) -> Response:
        return pages.wordbooks(
            await self._wordbooks.list(), outcome=request.query.get("result", "")
        )

    async def _page_wordbooks_preview(self, request: Request) -> Response:
        """The box a parent pasted: parsed into a draft of the session's, with
        the first meanings the brain gives. A box that cannot start a draft comes
        back in the form, with the reason and what was typed."""
        form = _kept_form(request.body)
        name, text = form.get("name", "").strip(), form.get("text", "")
        if len(text.encode("utf-8")) > wordbooks.MAX_BODY_BYTES:
            # Not shown again: what came is more than the box holds.
            return await self._wordbooks_again(
                name, f"词表太长了，最多 {wordbooks.MAX_BODY_BYTES // 1024} KB。"
            )
        parsed = wordbooks.parse_lines(text)
        if problem := wordbooks.check(name, parsed.entries):
            return await self._wordbooks_again(name, problem, text=text, parsed=parsed)
        # From here the box stays on the hub: only the draft's id and the
        # meanings go through the browser.
        draft = self._drafts.open(
            _cookie(request, owner.COOKIE), name, parsed, now=time.monotonic()
        )
        return self._check_page(draft, await self._top_up(draft))

    async def _page_wordbooks_more(self, request: Request) -> Response:
        """再补 50 个释义: the meanings on the page go into the draft, then the
        brain is asked for the next fifty."""
        form = _kept_form(request.body)
        draft = self._draft_of(request, form)
        if draft is None:
            return self._no_draft(request, form)
        _take_meanings(draft, form)
        return self._check_page(draft, await self._top_up(draft))

    async def _page_wordbooks_back(self, request: Request) -> Response:
        """返回修改: the meanings on the page go into the draft, and the box comes
        back with its text rebuilt from it."""
        form = _kept_form(request.body)
        draft = self._draft_of(request, form)
        if draft is None:
            return self._no_draft(request, form)
        _take_meanings(draft, form)
        notice = "核对页上的释义已经带回输入框。"
        if draft.problems:
            notice += "原来没有收进来的行没有带回来，要的话请自己补上。"
        return pages.wordbooks(
            await self._wordbooks.list(),
            name=draft.name,
            text=wordbooks.box_text(draft.entries),
            notice=notice,
            omitted=pages.left_out(draft.problems, draft.duplicates),
        )

    async def _page_wordbooks_save(self, request: Request) -> Response:
        """保存: the meanings on the page go into the draft, the draft is checked
        again, and the book is written. The draft is consumed as it is written,
        so a second POST of it lands on the list and makes no second book."""
        form = _kept_form(request.body)
        draft = self._draft_of(request, form)
        if draft is None:
            return self._no_draft(request, form)
        _take_meanings(draft, form)
        if problem := wordbooks.check(draft.name, draft.entries):
            return self._check_page(draft, None, error=problem)
        book = wordbooks.WordBook(
            id=wordbooks.new_book_id(),
            name=draft.name,
            updated=datetime.now(UTC),
            entries=tuple(draft.entries),
        )
        await self._wordbooks.put(book)
        self._drafts.forget(draft.id, now=time.monotonic())
        return Response.redirect("/wordbooks?result=saved")

    async def _page_wordbooks_delete(self, request: Request) -> Response:
        """删除, in two taps: the first asks, and the page it draws carries the
        second, with `confirm`."""
        form = _kept_form(request.body)
        book = await self._wordbooks.get(form.get("id", "").strip())
        if book is None:
            return Response.redirect("/wordbooks?result=no-book")
        if form.get("confirm", "") != "yes":
            return pages.wordbook_delete(book)
        await self._wordbooks.delete(book.id)
        return Response.redirect("/wordbooks?result=deleted")

    async def _page_dictation(self, request: Request) -> Response:
        _, offset = _window(request.query)
        marks = await self._marks.recent()
        wanted = {mark.source[5:] for mark in marks if mark.source.startswith("book:")}
        names = {book.id: book.name for book in await self._wordbooks.list() if book.id in wanted}
        return pages.dictation(
            sources=dictation.by_source(marks),
            words=await self._marks.by_word(),
            rounds=dictation.rounds_of(marks),
            names=names,
            offset=offset,
        )

    async def _wordbooks_again(
        self,
        name: str,
        notice: str,
        *,
        text: str = "",
        parsed: wordbooks.Parsed | None = None,
    ) -> Response:
        """The 词书 page with the form as the parent left it, and why the box
        could not become a draft."""
        omitted = pages.left_out(parsed.problems, parsed.duplicates) if parsed is not None else ""
        return pages.wordbooks(
            await self._wordbooks.list(), name=name, text=text, notice=notice, omitted=omitted
        )

    async def _top_up(self, draft: wordbooks.Draft) -> wordbooks.Topped:
        return await wordbooks.top_up(draft, self._meanings_brain())

    def _check_page(
        self, draft: wordbooks.Draft, topped: wordbooks.Topped | None, *, error: str = ""
    ) -> Response:
        # 再补 is offered while the brain is configured and has words left to be asked.
        more = self._fallback_set() and any(
            not entry.hint for entry in draft.entries[draft.asked :]
        )
        return pages.wordbook_check(draft, topped, more=more, error=error)

    def _draft_of(self, request: Request, form: Mapping[str, str]) -> wordbooks.Draft | None:
        """The draft the check page named, for the session that posted it."""
        return self._drafts.get(
            _cookie(request, owner.COOKIE), form.get("id", "").strip(), now=time.monotonic()
        )

    def _no_draft(self, request: Request, form: Mapping[str, str]) -> Response:
        """Where a POST about a draft the session no longer holds lands. One that
        became a book says so, so a second tap on 保存 is not read as a save that
        failed; any other is gone."""
        saved = self._drafts.was_saved(
            _cookie(request, owner.COOKIE), form.get("id", "").strip(), now=time.monotonic()
        )
        return Response.redirect(f"/wordbooks?result={'saved' if saved else 'gone'}")

    def _fallback_set(self) -> bool:
        return bool(
            self.settings.fallback_base_url.strip() and self.settings.fallback_api_key.strip()
        )

    def _meanings_brain(self) -> Agent | None:
        """GLM alone, for the meanings of a word book (design 4.2): the fallback's
        address, key and model, with no tool, since no search key is given. None
        when no fallback is configured, and then nobody is asked."""
        from pen_hub.fallback import AnthropicAgent

        if not self._fallback_set():
            return None
        return AnthropicAgent(
            base_url=self.settings.fallback_base_url,
            api_key=self.settings.fallback_api_key,
            model=self.settings.fallback_model,
            system_prompt=wordbooks.MEANINGS_PROMPT,
            timeout_s=wordbooks.BATCH_S,
        )

    async def _api_status(self, request: Request) -> Response:
        pen = self._latest_pen()
        return Response.json(
            200, {"pen_connected": pen is not None, "battery": pen.battery if pen else None}
        )

    async def _api_healthz(self, request: Request) -> Response:
        """200 whenever the hub answers: Hermes being down is a field, not a
        failure, because memos and read-aloud keep working without it."""
        agent = self._agent
        state = "ok" if agent is not None and await agent.healthy() else "down"
        return Response.json(200, {"hermes": state})

    async def _api_memos_get(self, request: Request) -> Response:
        memos = await self._memos.recent()
        return Response.json(200, {"memos": [_memo_json(memo) for memo in memos]})

    async def _api_memos_post(self, request: Request) -> Response:
        text = _usable_text(request.body)
        if text is None:
            return Response.json(422, {"error": 'the body needs a non-empty "text" string'})
        key = request.headers.get("idempotency-key")
        memo = await (self._file_once(key, text) if key else self._memos.add(text, source="api"))
        return Response.json(201, _memo_json(memo))

    async def _api_speak(self, request: Request) -> Response:
        text = _usable_text(request.body)
        if text is None:
            return Response.json(422, {"error": 'the body needs a non-empty "text" string'})
        chunks = await self._pushed(text)
        if chunks is None:
            return Response.json(409, {"error": "no pen is connected"})
        return Response.json(202, {"chunks": chunks})

    async def _speak_on_pen(self, text: str) -> int | None:
        """Have the pen read `text`. Answers how many pieces it took, or None when no
        pen is connected."""
        pen = self._latest_pen()
        if pen is None:
            return None
        # The pen is half-duplex with no barge-in, so a read-aloud joins the
        # same one-voice-at-a-time rule a push-to-talk turn is admitted by.
        if pen.turn_task is not None:
            await pen.turn_task
        return await self._speak_to(pen, text)

    async def _pushed(self, text: str) -> int | None:
        """Have the pen read `text`, and keep it once its last piece is sent, so a push
        that failed on the way is not in the 朗读 page. Reading a kept text again
        is not a push."""
        chunks = await self._speak_on_pen(text)
        if chunks is not None:
            await self._readalouds.add(text)
        return chunks

    async def _api_capture_wait(self, request: Request) -> Response:
        """The helper's long poll: held until a capture is waiting for its photo, or
        answered 204 when none came in `capture_wait_s`."""
        look = await self._captures.next(self.settings.capture_wait_s)
        if look is None:
            return Response(204)
        return Response.json(200, {"id": look.id})

    async def _api_capture_photo(self, request: Request) -> Response:
        look = self._captures.holding(request.rest)
        if look is None:
            return Response.json(410, {"error": "that capture is no longer wanted"})
        if len(request.body) != FRAME_BYTES:
            return Response.json(
                422, {"error": f"a photo is one NV12 frame of 640 by 480, {FRAME_BYTES} bytes"}
            )
        look.arrive(request.body)
        return Response.json(200, {"ok": True, "chars": len(await look.text)})

    async def _api_read_photo(self, request: Request) -> Response:
        """Synchronous photo-to-text endpoint for the unified on-pen CapturePage:
        takes one 640x480 NV12 frame and returns the cleaned reading directly."""
        if len(request.body) != FRAME_BYTES:
            return Response.json(
                422, {"error": f"a photo is one NV12 frame of 640 by 480, {FRAME_BYTES} bytes"}
            )
        text = ""
        if self._reader is not None:
            try:
                text = await self._reader.read(request.body)
            except Exception:
                log.warning("photo could not be read", exc_info=True)
        text = text[: self.settings.capture_max_chars].strip()
        if len(text) < capture.MIN_READ_CHARS:
            return Response.json(200, {"ok": False, "text": "", "error": "empty"})
        return Response.json(200, {"ok": True, "text": text})

    async def _api_transcribe(self, request: Request) -> Response:
        """The unified pen pages' ear: one WAV from the pen's `arecord`, answered
        with what the hub's recogniser heard in it. Empty text when it heard nothing."""
        if not request.body:
            return Response.json(422, {"error": "empty audio"})
        try:
            text = (await self._asr.transcribe(request.body)).strip()
        except ValueError as problem:
            return Response.json(422, {"error": str(problem)})
        return Response.json(200, {"ok": bool(text), "text": text})

    async def _answer_question(self, question: str) -> dict:
        """One question answered the way a push-to-talk turn is: the same brain
        (Hermes first, the fallback after), the same cut to `answer_max_chars`,
        and the answer, not an exception, when the brain is down."""
        history = self._unified_history
        try:
            async with asyncio.timeout(self.settings.turn_budget_s):
                pieces = [piece async for piece in self._agent.ask(list(history), question)]
            answer = fit_answer("".join(pieces), self.settings.answer_max_chars)
            if not answer:
                raise ValueError("the agent returned nothing to say")
        except Exception:
            log.warning("unified ask failed", exc_info=True)
            return {"ok": False, "text": BRAIN_DOWN, "error": "brain_down"}
        history.append(ChatTurn(role="user", content=question))
        history.append(ChatTurn(role="assistant", content=answer))
        del history[:-MAX_HISTORY_MESSAGES]
        return {"ok": True, "text": answer}

    async def _api_ask(self, request: Request) -> Response:
        question = _json_body(request.body).get("text", "")
        if not isinstance(question, str) or not question.strip():
            return Response.json(422, {"error": 'the body is {"text": "the question"}'})
        return Response.json(200, await self._answer_question(question.strip()))

    async def _api_voice_ask(self, request: Request) -> Response:
        """The pen's hold-to-talk: one WAV, heard here, then answered like /api/pen/ask."""
        if not request.body:
            return Response.json(422, {"error": "empty audio"})
        try:
            question = (await self._asr.transcribe(request.body)).strip()
        except ValueError as problem:
            return Response.json(422, {"error": str(problem)})
        if not question:
            return Response.json(200, {"ok": False, "text": "", "error": "no_speech"})
        answered = await self._answer_question(question)
        answered["question"] = question
        return Response.json(200, answered)

    async def _interpret(self, text: str, source: str, target: str) -> dict[str, object]:
        """One sentence interpreted the way the factory translation page has it
        through the gateway (revival.translate_zhiyin_text): the brain first, the
        fallback after, no tools, no session carried; and when it fails, the
        sentence the gateway would speak in the target language. With this hub's
        settings, and for the short codes the pen's page sends."""
        from pen_hub import revival
        from pen_hub.fallback import build_agent

        agent = build_agent(
            self.settings,
            system_prompt=revival.INTERPRETER_PROMPT.format(
                source=revival.named_language(PEN_LANGS[source]),
                target=revival.named_language(PEN_LANGS[target]),
            ),
            timeout_s=self.settings.translate_timeout_s,
            session_id="",
            allow_search=False,
        )
        translated = ""
        try:
            translated = "".join([piece async for piece in agent.ask([], text)]).strip().strip('"')
        except Exception:
            log.warning("translation failed", exc_info=True)
        failed = not translated
        return {
            "ok": not failed,
            "text": self.settings.revival_fail_texts[target] if failed else translated,
            "error": "brain_down" if failed else "",
        }

    async def _api_translate(self, request: Request) -> Response:
        """The pen's 对话翻译 page: one sentence and both ends of the pair by their
        short codes, interpreted and answered as JSON."""
        try:
            body = _json_body(request.body)
        except ValueError:
            body = None
        text = body.get("text") if isinstance(body, dict) else None
        source = body.get("source") if isinstance(body, dict) else None
        target = body.get("target") if isinstance(body, dict) else None
        if (
            not isinstance(text, str)
            or not text.strip()
            or source not in PEN_LANGS
            or target not in PEN_LANGS
        ):
            return Response.json(
                422,
                {
                    "error": 'the body is {"text": "...", "source": "zh", "target": "en"}; '
                    "the codes are zh, en, ja, fr",
                },
            )
        return Response.json(200, await self._interpret(text.strip(), source, target))

    async def _api_voice_translate(self, request: Request) -> Response:
        """The translation page's hold-to-talk: one WAV, heard here, then interpreted
        from ?source= into ?target=."""
        if not request.body:
            return Response.json(422, {"error": "empty audio"})
        source, target = request.query.get("source", "zh"), request.query.get("target", "en")
        if source not in PEN_LANGS or target not in PEN_LANGS:
            return Response.json(422, {"error": "source and target are zh, en, ja or fr"})
        try:
            heard = (await self._asr.transcribe(request.body)).strip()
        except ValueError as problem:
            return Response.json(422, {"error": str(problem)})
        if not heard:
            return Response.json(200, {"ok": False, "text": "", "heard": "", "error": "no_speech"})
        answered = await self._interpret(heard, source, target)
        return Response.json(
            200,
            {
                "ok": answered["ok"],
                "text": answered["text"],
                "heard": heard,
                "error": answered["error"],
            },
        )

    async def _api_voice_memo(self, request: Request) -> Response:
        """Transcribe one pen WAV and file it as a memo. With an Idempotency-Key the
        key is the memo's id: the pen sends a memo it kept on itself by that id, and
        one that reaches the hub twice is filed once."""
        if not request.body:
            return Response.json(422, {"error": "empty audio"})
        try:
            text = (await self._asr.transcribe(request.body)).strip()
        except ValueError as problem:
            return Response.json(422, {"error": str(problem)})
        if not text:
            return Response.json(200, {"ok": False, "text": "", "error": "no_speech"})
        key = request.headers.get("idempotency-key", "").strip()
        memo = await self._memos.add(text, source="pen", key=key or None)
        return Response.json(200, {"ok": True, "id": memo.id, "text": memo.text})

    async def _api_pen_wordbooks(self, request: Request) -> Response:
        """The pen's 听写 list: every book by id, name, when it last changed and
        how many words it holds (design 4.1)."""
        books = await self._wordbooks.list()
        return Response.json(200, {"ok": True, "books": [_book_summary(book) for book in books]})

    async def _api_pen_wordbook(self, request: Request) -> Response:
        """One book, whole, for the pen to dictate. What follows the route must be
        one book id: anything else, and a book the hub does not have, is 404,
        which the pen reads as "not yet" rather than as an error."""
        book = (
            await self._wordbooks.get(request.rest) if wordbooks.is_book_id(request.rest) else None
        )
        if book is None:
            return Response.json(404, {"error": "no such word book"})
        return Response.json(200, {"ok": True, "book": _book_json(book)})

    async def _api_pen_dictation_results(self, request: Request) -> Response:
        """The marks of the rounds heard since the pen's last sync, in batches of
        50. As /api/pen/lookups, one bad line never refuses the batch: the pen
        moves its results cursor only over the lines named in `taken` and
        `rejected`, and would post a refused batch again for good."""
        try:
            lines = dictation.marks_of(_json_body(request.body))
        except ValueError as problem:
            return Response.json(422, {"error": str(problem)})
        batch = await self._marks.add_many(lines)
        return Response.json(
            200,
            {
                "ok": True,
                "taken": batch.taken,
                "rejected": [{"id": one.id, "error": one.error} for one in batch.rejected],
            },
        )

    async def _api_readaloud(self, request: Request) -> Response:
        pushed = await self._readalouds.recent()
        return Response.json(200, {"readalouds": [_readaloud_json(item) for item in pushed]})

    async def _file_once(self, key: str, text: str) -> Memo:
        task = self._memo_keys_this_run.get(key)
        if task is None:
            task = asyncio.create_task(self._memos.add(text, source="api"))
            self._memo_keys_this_run[key] = task
        try:
            return await task
        except Exception:
            if self._memo_keys_this_run.get(key) is task:
                del self._memo_keys_this_run[key]
            raise

    async def _api_lookups_post(self, request: Request) -> Response:
        # The batch is read whole before a line is written, so one bad record
        # leaves the log untouched.
        try:
            lookups = lookups_from_json(_json_body(request.body))
        except ValueError as problem:
            return Response.json(422, {"error": str(problem)})
        added, known = await self._lookups.add_many(lookups)
        return Response.json(200, {"added": added, "known": known})

    async def _api_pen_lookups_post(self, request: Request) -> Response:
        # Unlike /api/lookups, one bad row never refuses the batch: the pen
        # would post it again every minute, for good.
        try:
            lookups, skipped = pen_lookups_from_json(_json_body(request.body))
        except ValueError as problem:
            return Response.json(422, {"error": str(problem)})
        added, known = await self._lookups.add_many(lookups)
        return Response.json(200, {"added": added, "known": known, "skipped": skipped})

    async def _api_words(self, request: Request) -> Response:
        return await self._listed(request, "words", self._lookups.words, _word_json)

    async def _api_history(self, request: Request) -> Response:
        return await self._listed(request, "history", self._lookups.history, _lookup_json)

    async def _api_dictation(self, request: Request) -> Response:
        return await self._listed(request, "dictation", self._marks.matching, _mark_json)

    async def _listed(
        self,
        request: Request,
        name: str,
        rows_of: Callable[[str], Awaitable[Sequence[_Row]]],
        row_json: Callable[[_Row], dict[str, object]],
    ) -> Response:
        try:
            q, limit, offset = _search(request.query)
        except ValueError as problem:
            return Response.json(422, {"error": str(problem)})
        rows = await rows_of(q)
        return Response.json(
            200,
            {
                name: [row_json(row) for row in rows[offset : offset + limit]],
                "total": len(rows),
                "limit": limit,
                "offset": offset,
            },
        )

    async def _api_memos_csv(self, request: Request) -> Response:
        return await self._exported(
            request, self._memos.matching, MEMO_COLUMNS, csv_file, "memos.csv"
        )

    async def _api_memos_xlsx(self, request: Request) -> Response:
        return await self._exported(
            request, self._memos.matching, MEMO_COLUMNS, xlsx_file, "memos.xlsx"
        )

    async def _api_words_csv(self, request: Request) -> Response:
        return await self._exported(
            request, self._lookups.words, WORD_COLUMNS, csv_file, "words.csv"
        )

    async def _api_words_xlsx(self, request: Request) -> Response:
        return await self._exported(
            request, self._lookups.words, WORD_COLUMNS, xlsx_file, "words.xlsx"
        )

    async def _api_history_csv(self, request: Request) -> Response:
        return await self._exported(
            request, self._lookups.history, LOOKUP_COLUMNS, csv_file, "history.csv"
        )

    async def _api_history_xlsx(self, request: Request) -> Response:
        return await self._exported(
            request, self._lookups.history, LOOKUP_COLUMNS, xlsx_file, "history.xlsx"
        )

    async def _api_wordbooks_csv(self, request: Request) -> Response:
        return await self._exported(
            request, self._wordbooks.list, WORDBOOK_COLUMNS, csv_file, "wordbooks.csv"
        )

    async def _api_wordbooks_xlsx(self, request: Request) -> Response:
        return await self._exported(
            request, self._wordbooks.list, WORDBOOK_COLUMNS, xlsx_file, "wordbooks.xlsx"
        )

    async def _api_dictation_csv(self, request: Request) -> Response:
        return await self._exported(
            request, self._marks.matching, MARK_COLUMNS, csv_file, "dictation.csv"
        )

    async def _api_dictation_xlsx(self, request: Request) -> Response:
        return await self._exported(
            request, self._marks.matching, MARK_COLUMNS, xlsx_file, "dictation.xlsx"
        )

    async def _exported(
        self,
        request: Request,
        rows_of: Callable[[str], Awaitable[Sequence[_Row]]],
        columns: Sequence[Column],
        write: Callable[[Sequence[Column], Sequence[_Row]], tuple[bytes, str]],
        filename: str,
    ) -> Response:
        # The whole search and not one page of it: limit and offset are for the screen.
        body, content_type = write(columns, await rows_of(request.query.get("q", "")))
        return Response(
            200,
            body,
            content_type,
            (("Content-Disposition", f'attachment; filename="{filename}"'),),
        )


def _default_asr(settings: Settings) -> SpeechToText:
    from pen_hub.sensevoice import SenseVoiceAsr

    return SenseVoiceAsr.from_settings(settings)


def _default_reader() -> PhotoToText | None:
    try:
        from pen_hub.vision import VisionReader
    except ImportError as problem:
        # Without the recogniser the hub still starts and everything else works;
        # a photo of it reads as empty, so 识图朗读 says it was not captured.
        log.warning("识图朗读 cannot read photos on this machine: %s", problem)
        return None
    return VisionReader()


_NO_BEARER = Response.json(401, {"error": "missing or wrong bearer token"})


def _bearer_gate(token: str) -> Gate:
    """The router hook for the LAN door. With no token configured everything
    passes; with one, every /api/ request needs `Authorization: Bearer <token>`."""

    def gate(request: Request) -> Response | None:
        if not token or not request.path.startswith("/api/"):
            return None
        if bearer_matches(request.headers, token):
            return None
        return _NO_BEARER

    return gate


def _owner_gate(token: str, owner_hash: str, sessions: owner.Sessions) -> Gate:
    """The router hook for the HTTP door, which the API and the owner's pages share.
    The door reads each caller by what it carries:

    - a program with the bearer token reaches `/api/` whatever else is configured;
    - the owner's browser, signed in with its `pen_hub_owner` cookie, reaches the
      pages and `/api/`;
    - anybody else is sent to the login page. While no passphrase is configured
      nobody can sign in, so every page is one line saying so, and so is `/api/`
      for a browser. A program without a token keeps the door the hub has when
      no token is set.

    A request is read as a browser's when its User-Agent starts with `Mozilla/`,
    which is how every mainstream browser introduces itself. `/healthz` is open.
    """

    programs = _bearer_gate(token)

    def gate(request: Request) -> Response | None:
        path = request.path
        if path == "/healthz":
            return None
        on_api = path.startswith("/api/")
        browser = _from_browser(request)
        if on_api and token and programs(request) is None:
            return None
        if not owner_hash:
            return programs(request) if on_api and not browser else pages.unconfigured()
        signed_in = sessions.holds(_cookie(request, owner.COOKIE), time.monotonic())
        if on_api:
            if signed_in:
                return None
            return _NO_BEARER if not browser else Response.redirect("/")
        if signed_in or path in OPEN_PAGES:
            return None
        return Response.redirect(_back_to_login(path))

    return gate


async def _answered(url: str) -> int | None:
    """The status a GET on `url` is answered with, or None when nothing answers in time."""
    try:
        return await asyncio.to_thread(_status_of, url)
    except OSError:
        return None


def _status_of(url: str) -> int:
    try:
        with urllib.request.urlopen(url, timeout=GATEWAY_PROBE_S) as response:
            return response.status
    except urllib.error.HTTPError as failure:
        return failure.code


def _after_reading(sent: int | None) -> Response:
    """Back to the 推送朗读 page, which says how the reading went."""
    return Response.redirect(f"/readaloud?result={'sent' if sent is not None else 'no-pen'}")


def _let_in(then: str, token: str) -> Response:
    # SameSite=Strict keeps the cookie off a request another site's page makes
    # with this browser, which is what stops one from pushing a read-aloud.
    return Response(
        303,
        headers=(
            ("Location", then),
            ("Set-Cookie", f"{owner.COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/"),
        ),
    )


def _after_login(page: str) -> str:
    """Where a login sends the browser. Only one of the backend's own pages, never a
    path somebody put into a link."""
    return page if page in pages.PAGES else pages.FIRST_PAGE


def _back_to_login(path: str) -> str:
    back = f"?next={quote(path)}" if path in pages.PAGES else ""
    return f"/{back}"


def _from_browser(request: Request) -> bool:
    return request.headers.get("user-agent", "").casefold().startswith("mozilla/")


def _cookie(request: Request, name: str) -> str:
    """One cookie a browser sent. Empty when it sent none by that name."""
    for part in request.headers.get("cookie", "").split(";"):
        key, found, value = part.strip().partition("=")
        if found and key == name:
            return value
    return ""


def _form(body: bytes) -> dict[str, str]:
    """The fields of a form a browser posted, each already unescaped."""
    fields = parse_qs(body.decode("utf-8", errors="replace"))
    return {name: values[0] for name, values in fields.items()}


def _kept_form(body: bytes) -> dict[str, str]:
    """The fields of a form the word book pages posted, blanks kept. `_form`
    drops a blank; on the check page a blank is a meaning cleared on purpose."""
    fields = parse_qs(body.decode("utf-8", errors="replace"), keep_blank_values=True)
    return {name: values[0] for name, values in fields.items()}


# The check page's inputs: `m_<n>` is the meaning of the nth word. Seven digits
# is more than any row, and keeps a longer string of them from being read.
_MEANING = re.compile(r"m_(\d{1,7})")


def _take_meanings(draft: wordbooks.Draft, form: Mapping[str, str]) -> None:
    """Put the meanings the check page posted into the draft, a row at a time. A
    row posted empty is a meaning cleared on purpose and stays empty; a row the
    page did not post is left as it is."""
    for name, value in form.items():
        found = _MEANING.fullmatch(name)
        if found is None:
            continue
        number = int(found.group(1))
        if 1 <= number <= len(draft.entries):
            hint = wordbooks.tidy(value, wordbooks.MAX_HINT_CHARS)
            if draft.entries[number - 1].hint and not hint:
                draft.cleared.add(number - 1)
            draft.entries[number - 1] = wordbooks.Entry(
                text=draft.entries[number - 1].text, hint=hint
            )


def _window(query: Mapping[str, str]) -> tuple[str, int]:
    """A page's search and offset. A window that makes no sense is the first page."""
    try:
        q, _, offset = _search(query)
    except ValueError:
        return query.get("q", "").strip(), 0
    return q, offset


def _memo_json(memo: Memo) -> dict[str, str]:
    return {
        "id": memo.id,
        "text": memo.text,
        "source": memo.source,
        "created_at": memo.created_at.isoformat(),
    }


def _lookup_json(lookup: Lookup) -> dict[str, object]:
    return {
        "id": lookup.id,
        "kind": lookup.kind,
        "text": lookup.text,
        "detail": lookup.detail,
        "looked_up_at": lookup.looked_up_at.isoformat(),
        "source": lookup.source,
    }


def _readaloud_json(item: ReadAloud) -> dict[str, str]:
    return {
        "id": item.id,
        "text": item.text,
        "created_at": item.created_at.isoformat(),
    }


def _word_json(word: Word) -> dict[str, object]:
    return {
        "id": word.id,
        "text": word.text,
        "detail": word.detail,
        "first_seen": word.first_seen.isoformat(),
        "last_seen": word.last_seen.isoformat(),
        "times": word.times,
    }


def _book_json(book: wordbooks.WordBook) -> dict[str, object]:
    """A word book as the pen takes it (design 3)."""
    return {
        "id": book.id,
        "name": book.name,
        "updated": book.updated.isoformat(),
        "entries": [{"text": entry.text, "hint": entry.hint} for entry in book.entries],
    }


def _book_summary(book: wordbooks.WordBook) -> dict[str, object]:
    """A word book as the pen's list names it: its words are one request away."""
    return {
        "id": book.id,
        "name": book.name,
        "updated": book.updated.isoformat(),
        "count": len(book.entries),
    }


def _mark_json(mark: Mark) -> dict[str, object]:
    """A mark as its line reads (design 2.5)."""
    return {
        "id": mark.id,
        "at": mark.at.isoformat(),
        "source": mark.source,
        "scope": mark.scope,
        "mode": mark.mode,
        "gap": mark.gap,
        "round": mark.round,
        "of": mark.of,
        "hint": mark.hint,
        "text": mark.text,
        "ok": mark.ok,
    }


def _search(query: Mapping[str, str]) -> tuple[str, int, int]:
    """`q`, `limit` and `offset` of a list request. Raises ValueError naming a wrong one."""
    try:
        limit = int(query.get("limit") or DEFAULT_LIMIT)
        offset = int(query.get("offset") or 0)
    except ValueError:
        raise ValueError("limit and offset must be whole numbers") from None
    if limit < 0 or offset < 0:
        raise ValueError("limit and offset must be 0 or more")
    return query.get("q", "").strip(), limit, offset


# The pen's 对话翻译 page names a language by its short code; the gateway's
# interpreter and its failure sentences know the factory app's long ones.
PEN_LANGS = {"zh": "zh-cmn-Hans-CN", "en": "en-US", "ja": "ja-JP", "fr": "fr-FR"}


def _json_body(body: bytes) -> object:
    try:
        return json.loads(body)
    except ValueError:
        raise ValueError("the body is not JSON") from None


def _usable_text(body: bytes) -> str | None:
    try:
        payload = json.loads(body)
    except ValueError:
        return None
    if not isinstance(payload, dict) or not isinstance(text := payload.get("text"), str):
        return None
    return text.strip() or None
