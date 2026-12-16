import json

import pytest

from pen_hub.memos import JsonlMemoStore


async def test_add_appends_one_json_line_and_creates_the_parent(tmp_path):
    path = tmp_path / "nested" / "memos.jsonl"
    store = JsonlMemoStore(path)

    memo = await store.add("明天买牛奶", source="pen")

    lines = path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == {
        "id": memo.id,
        "text": "明天买牛奶",
        "source": "pen",
        "created_at": memo.created_at.isoformat(),
    }


async def test_recent_returns_newest_first(tmp_path):
    store = JsonlMemoStore(tmp_path / "memos.jsonl")
    first = await store.add("一", source="pen")
    second = await store.add("二", source="pen")

    assert [memo.id for memo in await store.recent()] == [second.id, first.id]
    assert [memo.id for memo in await store.recent(limit=1)] == [second.id]


async def test_a_new_store_reloads_the_file_written_by_an_old_one(tmp_path):
    path = tmp_path / "memos.jsonl"
    first = await JsonlMemoStore(path).add("交电费", source="api")

    reloaded = JsonlMemoStore(path)
    assert list(await reloaded.recent()) == [first]


async def test_an_absent_or_empty_file_gives_no_memos(tmp_path):
    assert list(await JsonlMemoStore(tmp_path / "absent.jsonl").recent()) == []

    empty = tmp_path / "empty.jsonl"
    empty.touch()
    assert list(await JsonlMemoStore(empty).recent()) == []


async def test_a_line_that_does_not_decode_is_skipped(tmp_path):
    path = tmp_path / "memos.jsonl"
    good = '{"id": "x", "text": "好的", "source": "pen", "created_at": "2026-12-13T08:00:00+00:00"}'
    path.write_text("{not json\n\n" + good + "\n", encoding="utf-8")

    memos = await JsonlMemoStore(path).recent()

    assert [memo.id for memo in memos] == ["x"]
    assert memos[0].created_at.isoformat() == "2026-12-13T08:00:00+00:00"


async def test_a_key_that_was_filed_before_is_answered_with_that_memo_and_not_filed_again(tmp_path):
    """A memo the pen kept while it was away is sent again once it is home; the
    key is the recording's own id, and it must hold over a restart of the hub."""
    path = tmp_path / "memos.jsonl"
    first = await JsonlMemoStore(path).add("交电费", source="pen", key="memo-20261216T090000")

    again = JsonlMemoStore(path)
    second = await again.add("交电费", source="pen", key="memo-20261216T090000")

    assert second.id == first.id == "memo-20261216T090000"
    assert len(path.read_text(encoding="utf-8").splitlines()) == 1
    # A different key is another memo, even with the same words.
    third = await again.add("交电费", source="pen", key="memo-20261216T090500")
    assert third.id == "memo-20261216T090500"
    assert [memo.id for memo in await again.recent()] == [third.id, first.id]


async def test_a_failed_write_keeps_the_memo_out_of_the_list(tmp_path):
    blocker = tmp_path / "blocker"
    blocker.write_text("a file where the store needs a directory", encoding="utf-8")
    store = JsonlMemoStore(blocker / "memos.jsonl")

    with pytest.raises(OSError):
        await store.add("写不进去的一条", source="api")

    assert list(await store.recent()) == []
