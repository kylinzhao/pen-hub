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
- the captures waiting for their photo — `Hub._captures`, a `CaptureQueue`,
  touched only from the loop;
- idempotency keys for `POST /api/memos` — `Hub._memo_keys_this_run`, at the HTTP
  boundary;
- `/api/status` — derived on the fly from `Hub._pens`, nothing stored twice;
- the Hermes verdict behind `/healthz` — asked of the agent on each request and
  never stored; a hub built with no agent reads as down;
- the API-token decision — `_bearer_gate(settings.api_token)`, installed on the
  router; with no token configured it passes everything;
- the photo recogniser — `Hub._reader`, a `PhotoToText` or None; `Hub.start`
  puts macOS Vision there, and a hub built with none reads every photo as empty.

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
import hmac
import json
import logging
from collections.abc import Awaitable, Callable, Mapping, Sequence
from typing import TypeVar

from pen_hub import capture, launcher
from pen_hub.camera import FRAME_BYTES
from pen_hub.config import Settings
from pen_hub.contracts import wand
from pen_hub.discovery import DiscoveryResponder
from pen_hub.exports import LOOKUP_COLUMNS, WORD_COLUMNS, Column, csv_file, xlsx_file
from pen_hub.http import Gate, HttpServer, Request, Response, Router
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
from pen_hub.turns import run_memo_turn, run_voice_turn

log = logging.getLogger(__name__)

WELCOME_FOCUS = "家里的助手已就绪"
BUSY_SPEECH = "我还在想，请稍等。"
# Rows in one page of `GET /api/words` and `GET /api/history` when the caller names no limit.
DEFAULT_LIMIT = 50

# main.rs:280-295 — the daemon's own defaults; pushing them keeps the two
# voice slots pinned regardless of what the pen was configured with before.
KEY_BINDINGS = {"vol_up": "ptt_code_input", "vol_down": "ptt_agent_chat", "power": ""}

# The pen's framing allows a 16 MB line, about 22 MB once base64-wrapped
# (transport.rs:67-71). A 60 s recording is only 2.6 MB of it.
MAX_LINE_BYTES = 32 * 1024 * 1024

TurnHandler = Callable[["PenSession", bytes], Awaitable[None]]
_Row = TypeVar("_Row", Lookup, Word)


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
        self._captures = capture.CaptureQueue()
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
        self._router = Router(gate=_bearer_gate(settings.api_token))
        self._router.add("GET", "/healthz", self._api_healthz)
        self._router.add("GET", "/api/status", self._api_status)
        self._router.add("GET", "/api/memos", self._api_memos_get)
        self._router.add("POST", "/api/memos", self._api_memos_post)
        self._router.add("POST", "/api/speak", self._api_speak)
        self._router.add("POST", "/api/lookups", self._api_lookups_post)
        self._router.add("POST", "/api/pen/lookups", self._api_pen_lookups_post)
        self._router.add("GET", "/api/pen/capture/wait", self._api_capture_wait)
        self._router.add("POST", "/api/pen/capture/*", self._api_capture_photo)
        self._router.add("GET", "/api/words", self._api_words)
        self._router.add("GET", "/api/history", self._api_history)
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
        from pen_hub.hermes import HermesAgent

        if asr is None:
            # Loading the model blocks for seconds, so build it off the loop
            # the same way its decodes run.
            asr = await asyncio.to_thread(_default_asr, settings)
        if reader is None:
            reader = await asyncio.to_thread(_default_reader)
        hub = cls(
            settings, asr=asr, agent=agent or HermesAgent.from_settings(settings), reader=reader
        )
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
            # The daemon wrote "正在切换对话..." on the screen before it asked (main.rs:1710).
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
        pen = self._latest_pen()
        if pen is None:
            return Response.json(409, {"error": "no pen is connected"})
        # The pen is half-duplex with no barge-in, so a read-aloud joins the
        # same one-voice-at-a-time rule a push-to-talk turn is admitted by.
        if pen.turn_task is not None:
            await pen.turn_task
        chunks = await self._speak_to(pen, text)
        # Kept once the pen has it, so that the 朗读 page lists what the pen really read.
        await self._readalouds.add(text)
        return Response.json(202, {"chunks": chunks})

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


def _bearer_gate(token: str) -> Gate:
    """The router hook for the LAN door. With no token configured everything
    passes; with one, every /api/ request needs `Authorization: Bearer <token>`."""

    def gate(request: Request) -> Response | None:
        if not token or not request.path.startswith("/api/"):
            return None
        scheme, _, presented = request.headers.get("authorization", "").partition(" ")
        if scheme.casefold() == "bearer" and hmac.compare_digest(
            presented.encode("utf-8"), token.encode("utf-8")
        ):
            return None
        return Response.json(401, {"error": "missing or wrong bearer token"})

    return gate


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
