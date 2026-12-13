"""Unit checks for the memo voice turn and its place in the route table.

The turn: transcribe, file with source "pen", confirm out loud. Nothing
heard and storage failures become sentences, like the agent route. The busy
refusal lives in the shared push-to-talk dispatch, so it is checked there.
"""

import asyncio

from pen_hub.app import BUSY_SPEECH, Hub, PenSession
from pen_hub.config import Settings
from pen_hub.contracts import wand
from pen_hub.memos import JsonlMemoStore
from pen_hub.turns import MEMO_FAILED, NOT_HEARD, run_memo_turn
from sim.fake_asr import FakeASR, wav_for


class FailingStore:
    async def add(self, text: str, *, source: str):  # noqa: ANN201 - test double
        raise OSError("disk full")

    async def recent(self, limit: int = 20):
        return []


async def spoken_and_filed(store, wav: bytes) -> tuple[list[str], list[wand.HostMessage]]:
    sent: list[wand.HostMessage] = []

    async def send(message: wand.HostMessage) -> None:
        sent.append(message)

    await run_memo_turn(send, asr=FakeASR(), store=store, wav=wav)
    texts = [m.text for m in sent if isinstance(m, wand.TtsSpeak)]
    return texts, sent


async def test_the_confirmation_repeats_the_words(tmp_path):
    store = JsonlMemoStore(tmp_path / "memos.jsonl")

    texts, sent = await spoken_and_filed(store, wav_for("明天买牛奶"))

    assert "明天买牛奶" in "".join(texts)
    memos = await store.recent()
    assert [memo.text for memo in memos] == ["明天买牛奶"]
    assert memos[0].source == "pen"
    assert sent[-1].status == "idle"


async def test_an_empty_transcript_gets_the_not_heard_line_and_keeps_nothing(tmp_path):
    store = JsonlMemoStore(tmp_path / "memos.jsonl")

    texts, sent = await spoken_and_filed(store, bytes(200))

    assert texts == [NOT_HEARD]
    assert await store.recent() == []
    assert sent[-1].status == "idle"


async def test_a_store_failure_becomes_a_sentence(tmp_path):
    texts, sent = await spoken_and_filed(FailingStore(), wav_for("明天买牛奶"))

    assert texts == [MEMO_FAILED]
    assert sent[-1].status == "idle"


async def test_a_second_push_to_talk_during_a_turn_gets_the_busy_refusal(tmp_path):
    settings = Settings(memos_path=str(tmp_path / "memos.jsonl"))
    hub = Hub(settings, asr=FakeASR(), agent=None)
    lines: list[bytes] = []

    class StubWriter:
        def is_closing(self) -> bool:
            return False

        def write(self, data: bytes) -> None:
            lines.append(data)

        async def drain(self) -> None:
            return None

    session = PenSession(writer=StubWriter(), peer=("127.0.0.1", 1))
    in_flight = asyncio.create_task(asyncio.sleep(10))
    session.turn_task = in_flight

    message = wand.PttAudio(mode="code_input", format=wand.PTT_AUDIO_FORMAT, wav=wav_for("你好"))
    await hub._on_ptt_audio(session, message)

    replies = [wand.parse_host_line(line) for line in lines]
    spoken = [m.text for m in replies if isinstance(m, wand.TtsSpeak)]
    assert spoken == [BUSY_SPEECH]
    assert session.turn_task is in_flight  # the running turn was not preempted
    in_flight.cancel()
