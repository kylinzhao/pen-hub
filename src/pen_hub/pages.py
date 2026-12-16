"""The owner's backend as HTML pages, drawn by the hub with the standard library only.

One inline style sheet and one inline owl, and nothing from outside: no build
step, no script, and no asset a phone at home has to fetch. The owl is this
project's own drawing. A form posts back to the hub. Every string that reaches
a page from a store or from a form goes through `esc`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from html import escape
from typing import Any
from urllib.parse import urlencode

from pen_hub.dictation import Round, Source, Tally
from pen_hub.http import Response
from pen_hub.ports import Memo
from pen_hub.readaloud import ReadAloud
from pen_hub.records import Lookup, Word
from pen_hub.wordbooks import (
    MAX_BODY_BYTES,
    MAX_ENTRIES,
    MAX_HINT_CHARS,
    MAX_NAME_CHARS,
    NO_LETTERS,
    NOT_UNDERSTOOD,
    TOO_LONG,
    TOO_MANY,
    Draft,
    Folded,
    Problem,
    Topped,
    WordBook,
)

esc = escape

TITLE = "词典笔后台"
FIRST_PAGE = "/words"
# Every page of the backend behind the door, by path and name, in the order the nav shows them.
PAGES = {
    "/words": "生词本",
    "/wordbooks": "词书",
    "/dictation": "听写",
    "/history": "历史记录",
    "/memos": "速记",
    "/readaloud": "推送朗读",
    "/status": "状态",
}
ROWS_PER_PAGE = 50

# How a source of a round, a scope and what was read are named (design 2.1 to 2.3).
SOURCES = {"words": "生词本", "wrong": "错词"}
SCOPES = {
    "today": "当天",
    "3d": "三天",
    "7d": "七天",
    "r50": "随机 50",
    "r100": "随机 100",
    "all": "全部",
    "": "全部",
}
MODES = {"en": "听英文", "zh": "听中文"}
# The words marked wrong most that the 听写 page lists.
WRONG_SHOWN = 20

# What the 词书 page says after it was sent back with `result`, by what sent it.
WORDBOOK_OUTCOMES = {
    "saved": "词书已经保存，笔下一次同步时会拿到它。",
    "deleted": "词书已经删除。",
    "gone": "这份草稿已经不在了：三十分钟没有动它，或者不是在这台浏览器上开的。请重新粘贴词表。",
    "no-book": "这本词书已经不在了。",
}

# Why a line of the box was left out of a draft, as the parent reads it.
LEFT_OUT = {
    NOT_UNDERSTOOD: "没有看懂",
    NO_LETTERS: "里面没有字母",
    TOO_LONG: "单词太长了",
    TOO_MANY: f"超出了 {MAX_ENTRIES} 个词",
}
LEFT_OUT_SHOWN = 10

# A cell of a table is the class that lays it out, then its markup, already escaped.
Cell = tuple[str, str]

UNCONFIGURED = (
    "还没有设置口令，这个后台不开放。在服务器上设置好 PEN_HUB_OWNER_PASSWORD_HASH 之后再打开。"
)

# What a refused login says, by what refused it. Each is the status, then the line.
REFUSALS = {
    "wrong": (401, "口令不对，请再输一次。"),
    "shut_out": (429, "错的次数太多，请过一分钟再试。"),
}

# How a reading went, by what the page was sent back with.
OUTCOMES = {
    "sent": "已经发给笔，正在读。",
    "no-pen": "笔没有连接，这一段没有读。",
    "empty": "没有可以读的文字。",
    "gone": "这一条内容已经不在了。",
    "bad-link": "这个链接打不开，或者里面没有可以读的文字。",
}
EXCERPT_CHARS = 60
# The status the revival gateway answers its test address with
# (docs/research/sogou-revival.md).
GATEWAY_IS_UP = 204

INK = "#4b3b27"
OWL = (
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48" width="38" height="38" '
    'role="img" aria-label="猫头鹰">'
    f'<path d="M13 12.5 8.5 4l9.5 4M35 12.5 39.5 4 30 8" fill="#f8efd9" stroke="{INK}" '
    'stroke-width="1.7" stroke-linejoin="round"/>'
    f'<path d="M24 6.5C14.5 6.5 9 15 9 26.5 9 37.5 15.5 43 24 43s15-5.5 15-16.5'
    f'C39 15 33.5 6.5 24 6.5Z" fill="#f8efd9" stroke="{INK}" stroke-width="1.7"/>'
    f'<circle cx="17" cy="20.5" r="7" fill="#fdf7e7" stroke="{INK}" stroke-width="1.3"/>'
    f'<circle cx="31" cy="20.5" r="7" fill="#fdf7e7" stroke="{INK}" stroke-width="1.3"/>'
    f'<circle cx="17" cy="20.5" r="3.3" fill="{INK}"/>'
    f'<circle cx="31" cy="20.5" r="3.3" fill="{INK}"/>'
    '<circle cx="18.2" cy="19.3" r="1" fill="#fff"/>'
    '<circle cx="32.2" cy="19.3" r="1" fill="#fff"/>'
    f'<path d="M24 25 21.2 28.5 24 32.5l2.8-4Z" fill="#d49a3a" stroke="{INK}" '
    'stroke-width="1.2" stroke-linejoin="round"/>'
    f'<path d="M12 26c-2 5.5.5 10.5 4.5 12.5M36 26c2 5.5-.5 10.5-4.5 12.5" fill="none" '
    f'stroke="{INK}" stroke-width="1.3" stroke-linecap="round"/>'
    f'<path d="M20.5 43.5v3M23 43.5v3M25 43.5v3M27.5 43.5v3" stroke="{INK}" '
    'stroke-width="1.5" stroke-linecap="round"/>'
    "</svg>"
)

STYLE = """
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:#fcf9f2;color:#3c3223;
font:16px/1.65 system-ui,-apple-system,"PingFang SC","Microsoft YaHei",sans-serif}
.top{display:flex;align-items:center;gap:.65rem;padding:.55rem 1rem;background:#ecddb8;
border-bottom:1px solid #d0bd90}
.top h1{flex:1;margin:0;font-size:1.05rem;font-weight:600;letter-spacing:.06em}
main{max-width:46rem;margin:0 auto;padding:0 1rem 2.5rem}
.narrow{max-width:22rem}
nav{display:flex;flex-wrap:wrap;gap:.1rem 1.2rem;padding:.6rem 0;border-bottom:1px solid #e8ddc2}
nav a{color:inherit;text-decoration:none;padding:.05rem 0}
nav a[aria-current=page]{font-weight:700;box-shadow:inset 0 -2px 0 #b08f52}
h2{margin:1.2rem 0 .6rem;font-size:1.1rem}
p{margin:.6rem 0}
a{color:inherit;text-underline-offset:.15em}
table{width:100%;border-collapse:collapse}
th,td{text-align:left;vertical-align:top;padding:.4rem .45rem;border-bottom:1px solid #eee5cf;
overflow-wrap:anywhere}
td.word{white-space:nowrap;overflow-wrap:normal}
th{font-size:.85rem;font-weight:600;color:#77684e;white-space:nowrap}
.num{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.time{font-variant-numeric:tabular-nums;font-size:.9rem;color:#5d4f39}
@media (min-width:22.5rem){.oneline{white-space:nowrap}}
.nowrap{white-space:nowrap}
.row{display:flex;gap:.5rem;margin:.8rem 0}
.row input{flex:1;min-width:0}
.stack{max-width:22rem}
.wide{max-width:none}
label{display:block;margin-bottom:.3rem;font-size:.9rem;color:#5d4f39}
textarea,input[type=search],input[type=url],input[type=password]{width:100%;padding:.55rem .7rem;
font:inherit;color:inherit;background:#fff;border:1px solid #cdbc95;border-radius:.35rem}
button{padding:.45rem 1.1rem;font:inherit;color:#fff;background:#5a4a31;border:0;
border-radius:.35rem;white-space:nowrap}
.row button{padding:.55rem .9rem}
.stack button{margin-top:.7rem}
.ghost{padding:0;font:inherit;font-size:.9rem;color:#3c3223;background:none;border:0;
text-decoration:underline}
.under{display:block;font-size:.85rem;font-weight:400;color:#77684e}
.facts th{white-space:normal;vertical-align:top;width:11rem}
button.small{padding:.2rem .75rem;font-size:.9rem}
.stack textarea{resize:vertical;min-height:7rem}
.tools{font-size:.9rem;color:#5d4f39;overflow-wrap:anywhere}
.notice{padding:.5rem .8rem;background:#f3e3ba;border-radius:.35rem}
.empty{color:#6c5d44}
.alone{margin:2.5rem 1rem;font-size:1.05rem}
.stack .after{margin-top:.9rem}
.meanings input{width:100%;min-width:7rem;padding:.3rem .5rem;font:inherit;color:inherit;
background:#fff;border:1px solid #cdbc95;border-radius:.35rem}
.meanings td.num{color:#77684e}
.mark{font-size:.85rem;color:#77684e;white-space:nowrap}
.acts{display:flex;flex-wrap:wrap;gap:.6rem;margin:1rem 0}
.acts button{padding:.55rem .9rem}
"""


def unconfigured() -> Response:
    """The whole backend while no passphrase is set, on every path: one line."""
    return _page(f'<p class="alone">{UNCONFIGURED}</p>', status=503)


def login(*, then: str = FIRST_PAGE, refusal: str = "", retry_after_s: int = 0) -> Response:
    """The login page, asked for again after a `refusal` from REFUSALS."""
    status, notice = REFUSALS.get(refusal, (200, ""))
    form = (
        '<form method="post" action="/login" class="stack">\n'
        f'<input type="hidden" name="next" value="{esc(then)}">\n'
        '<label for="passphrase">请输入口令</label>\n'
        '<input id="passphrase" type="password" name="passphrase" autocomplete="current-password"'
        ' autocapitalize="none" spellcheck="false" required>\n'
        '<button type="submit">进入</button>\n'
        "</form>"
    )
    if notice:
        form += f'\n<p class="notice" role="alert">{notice}</p>'
    headers = (("Retry-After", str(retry_after_s)),) if retry_after_s else ()
    return _page(
        f'{_header()}\n<main class="narrow">{form}</main>',
        title="请输入口令",
        status=status,
        headers=headers,
    )


def words(rows: Sequence[Word], *, q: str, offset: int) -> Response:
    return _list(
        "/words",
        rows,
        q=q,
        offset=offset,
        search="搜索单词或释义",
        empty="还没有查过的词。",
        headings=(("", "单词"), ("", "释义"), ("time", "最近查询"), ("num", "次数")),
        cells=lambda word: [
            ("word", esc(word.text)),
            ("", esc(word.detail)),
            ("time", _clock(word.last_seen)),
            ("num", str(word.times)),
        ],
    )


def history(rows: Sequence[Lookup], *, q: str, offset: int) -> Response:
    return _list(
        "/history",
        rows,
        q=q,
        offset=offset,
        search="搜索扫过的字或释义",
        empty="还没有查过的记录。",
        headings=(("time", "时间"), ("", "内容"), ("", "释义")),
        cells=lambda lookup: [
            ("time", _clock(lookup.looked_up_at)),
            ("", esc(lookup.text)),
            ("", esc(lookup.detail)),
        ],
    )


def memos(rows: Sequence[Memo], *, offset: int) -> Response:
    return _list(
        "/memos",
        rows,
        offset=offset,
        empty="还没有速记。",
        headings=(("time", "时间"), ("", "速记")),
        cells=lambda memo: [("time", _clock(memo.created_at)), ("", esc(memo.text))],
    )


def read_aloud(
    *, connected: bool, battery: int | None, pushed: Sequence[ReadAloud], outcome: str = ""
) -> Response:
    """The page that has the pen read. `pushed` is every text it was given, newest first."""
    if connected:
        charge = f"，电量 {battery}%" if battery is not None else ""
        pen = f"笔已连接{charge}。贴一段文字，笔会直接读出来。"
    else:
        pen = "笔没有连接，连上之后才能朗读。"
    form = (
        '<form method="post" action="/readaloud/text" class="stack">\n'
        '<label for="text">一段文字</label>\n'
        '<textarea id="text" name="text" rows="6" required></textarea>\n'
        '<button type="submit">让笔朗读</button>\n</form>\n'
        '<form method="post" action="/readaloud/link" class="stack">\n'
        '<label for="url">或者一个链接，先预览，确认之后笔才读</label>\n'
        '<input id="url" type="url" name="url" placeholder="https://" required>\n'
        '<button type="submit">取来预览</button>\n</form>'
    )
    body = [f'<p class="pen">{pen}</p>', form, "<h2>已推送的内容</h2>"]
    if outcome in OUTCOMES:
        body.insert(1, f'<p class="notice">{OUTCOMES[outcome]}</p>')
    if pushed:
        body.append(
            '<table>\n<thead><tr><th class="time">时间</th><th>内容</th><th></th></tr></thead>\n'
            "<tbody>\n"
            + "".join(
                "<tr>"
                f'<td class="time">{_clock(item.created_at)}</td>'
                f"<td>{esc(_excerpt(item.text))}</td>"
                '<td class="act"><form method="post" action="/readaloud/again">'
                f'<input type="hidden" name="id" value="{esc(item.id)}">'
                '<button class="small">再读一遍</button></form></td>'
                "</tr>\n"
                for item in pushed
            )
            + "</tbody>\n</table>"
        )
    else:
        body.append('<p class="empty">还没有推送过内容。</p>')
    return _page(_frame("/readaloud", "\n".join(body)), title=PAGES["/readaloud"])


def status(*, connected: bool, battery: int | None, hermes: bool, gateway: int | None) -> Response:
    """What is working right now. `gateway` is the status the revival gateway answered
    with, or None when nothing answered."""
    if not connected:
        pen = "没有连接"
    else:
        pen = f"已连接，电量 {battery}%" if battery is not None else "已连接"
    if gateway is None:
        gateway_state = "未运行"
    else:
        gateway_state = "运行中" if gateway == GATEWAY_IS_UP else f"回答 HTTP {gateway}"
    facts = (
        ("笔", "孩子手里的这支", pen),
        ("Hermes", "回答孩子提问", "正常" if hermes else "没有回应"),
        ("复活网关", "笔上的问百科和对话翻译", gateway_state),
    )
    rows = "".join(
        f'<tr><th scope="row">{name}<span class="under">{what}</span></th><td>{state}</td></tr>\n'
        for name, what, state in facts
    )
    body = (
        '<table class="facts">\n<tbody>\n' + rows + "</tbody>\n</table>\n"
        '<p class="tools">这是打开这一页时的结果。<a href="/status">再查一次</a></p>'
    )
    return _page(_frame("/status", body), title=PAGES["/status"])


def preview(*, url: str, text: str, cut: bool) -> Response:
    """The text taken from a link, to be confirmed, cut or corrected before the pen reads it."""
    length = f"内容较长，只取了前 {len(text)} 字。" if cut else f"一共 {len(text)} 字。"
    body = (
        "<h2>预览</h2>\n"
        f'<p class="tools">来自 {esc(url)}。{length}可以先改一改，确认之后笔才开始读。</p>\n'
        '<form method="post" action="/readaloud/text" class="stack wide">\n'
        f'<textarea name="text" rows="14">{esc(text)}</textarea>\n'
        '<button type="submit">确认，让笔朗读</button>\n</form>\n'
        '<p><a href="/readaloud">不读了，回去</a></p>'
    )
    return _page(_frame("/readaloud", body), title=PAGES["/readaloud"])


def wordbooks(
    books: Sequence[WordBook],
    *,
    outcome: str = "",
    name: str = "",
    text: str = "",
    notice: str = "",
    omitted: str = "",
) -> Response:
    """The 词书 page: the books, each with its 删除, and the box a new one is pasted
    into. A preview that could not start sends the form back with what was typed
    and `notice` saying why; `outcome` is what WORDBOOK_OUTCOMES names. `omitted`
    is what `left_out` drew of a box."""
    body = []
    if outcome in WORDBOOK_OUTCOMES:
        body.append(f'<p class="notice">{WORDBOOK_OUTCOMES[outcome]}</p>')
    if notice:
        body.append(f'<p class="notice" role="alert">{notice}</p>')
    if omitted:
        body.append(omitted)
    body.append(_exports("wordbooks", ""))
    if books:
        rows = "".join(
            "<tr>"
            f'<td class="word">{esc(book.name)}</td>'
            f'<td class="num">{len(book.entries)}</td>'
            f'<td class="time">{_clock(book.updated)}</td>'
            '<td class="act"><form method="post" action="/wordbooks/delete">'
            f'<input type="hidden" name="id" value="{esc(book.id)}">'
            '<button class="small">删除</button></form></td>'
            "</tr>\n"
            for book in books
        )
        body.append(
            '<table>\n<thead><tr><th>词书</th><th class="num">词数</th>'
            '<th class="time">更新</th><th></th></tr></thead>\n<tbody>\n'
            + rows
            + "</tbody>\n</table>"
        )
    else:
        body.append('<p class="empty">还没有词书。在下面粘贴一份词表。</p>')
    body.append(
        "<h2>新建词书</h2>\n"
        '<form method="post" action="/wordbooks/preview" class="stack wide">\n'
        '<label for="name">词书名</label>\n'
        f'<input id="name" name="name" maxlength="{MAX_NAME_CHARS}" required value="{esc(name)}">\n'
        '<label for="text" class="after">词表</label>\n'
        f'<textarea id="text" name="text" rows="12" required>{esc(text)}</textarea>\n'
        '<button type="submit">下一步，核对释义</button>\n</form>\n'
        '<p class="tools">一行一个英文单词，后面可以写上中文：apple 苹果、ice cream 冰淇淋。'
        f"最多 {MAX_ENTRIES} 个词，{MAX_BODY_BYTES // 1024} KB。</p>"
    )
    return _page(_frame("/wordbooks", "\n".join(body)), title=PAGES["/wordbooks"])


def wordbook_check(draft: Draft, topped: Topped | None, *, more: bool, error: str = "") -> Response:
    """The page every meaning of a draft is checked on. One form holds them all:
    保存 writes the book, 返回修改 brings the box back, and 再补 50 个释义, shown
    when `more`, asks the brain for the next fifty. A meaning cleared here is
    posted empty on purpose and stays empty."""
    missing = draft.missing
    body = [
        "<h2>核对释义</h2>",
        f"<p>《{esc(draft.name)}》一共 {len(draft.entries)} 个词，"
        + (f"还有 {missing} 个没有释义。</p>" if missing else "每个词都有释义了。</p>"),
    ]
    if error:
        body.append(f'<p class="notice" role="alert">{error}</p>')
    if topped is not None and (note := _brain_note(draft, topped)):
        body.append(f'<p class="notice">{note}</p>')
    body.append(left_out(draft.problems, draft.duplicates))
    rows = "".join(
        f'<tr><td class="num">{number}</td><td class="word">{esc(entry.text)}</td>'
        f'<td><input name="m_{number}" value="{esc(entry.hint)}" maxlength="{MAX_HINT_CHARS}" '
        f'aria-label="{esc(entry.text)} 的释义"></td>'
        f'<td class="mark">{"" if entry.hint else "还没有释义"}</td></tr>\n'
        for number, entry in enumerate(draft.entries, start=1)
    )
    buttons = [
        '<button type="submit">保存</button>',
        '<button type="submit" formaction="/wordbooks/back">返回修改</button>',
    ]
    if more:
        buttons.append('<button type="submit" formaction="/wordbooks/more">再补 50 个释义</button>')
    body.append(
        '<form method="post" action="/wordbooks/save" class="wide">\n'
        f'<input type="hidden" name="id" value="{esc(draft.id)}">\n'
        '<table class="meanings">\n<thead><tr><th class="num">#</th><th>单词</th><th>中文释义</th>'
        "<th>备注</th></tr></thead>\n<tbody>\n" + rows + "</tbody>\n</table>\n"
        f'<p class="acts">{"".join(buttons)}</p>\n</form>'
    )
    return _page(_frame("/wordbooks", "\n".join(body)), title="核对释义")


def wordbook_delete(book: WordBook) -> Response:
    """The second tap of 删除: what will go, and the one button that does it."""
    body = (
        "<h2>删除词书</h2>\n"
        f"<p>要删除《{esc(book.name)}》吗？里面有 {len(book.entries)} 个词，"
        "删掉就找不回来了。</p>\n"
        '<form method="post" action="/wordbooks/delete" class="row">\n'
        f'<input type="hidden" name="id" value="{esc(book.id)}">\n'
        '<input type="hidden" name="confirm" value="yes">\n'
        '<button type="submit">确认删除</button></form>\n'
        '<p><a href="/wordbooks">不删了，回去</a></p>'
    )
    return _page(_frame("/wordbooks", body), title="删除词书")


def dictation(
    *,
    sources: Sequence[Source],
    words: Sequence[Tally],
    rounds: Sequence[Round],
    names: Mapping[str, str],
    offset: int,
) -> Response:
    """The 听写 page: what was marked from each source, the words marked wrong
    most, and the latest rounds. `names` is each word book's name by id."""
    above = ['<p class="tools">对错是孩子自己标的，不是批改出来的分数。</p>']
    if sources:
        rows = "".join(
            f'<tr><td class="word">{esc(_source_name(source.source, names))}</td>'
            f'<td class="num">{source.rounds}</td><td class="num">{source.marked}</td>'
            f'<td class="num">{source.right}</td>'
            f'<td class="num">{source.marked - source.right}</td></tr>\n'
            for source in sources
        )
        above.append(
            "<table>\n<thead><tr><th>来源</th>"
            '<th class="num">听写轮数</th><th class="num">标过的词</th>'
            '<th class="num">对</th><th class="num">错</th></tr></thead>\n<tbody>\n'
            + rows
            + "</tbody>\n</table>"
        )
    above.append("<h2>错得最多的词</h2>")
    wrong = sorted((tally for tally in words if tally.wrong), key=lambda t: t.wrong, reverse=True)
    if wrong:
        rows = "".join(
            f'<tr><td class="word">{esc(tally.text)}</td><td class="num">{tally.right}</td>'
            f'<td class="num">{tally.wrong}</td></tr>\n'
            for tally in wrong[:WRONG_SHOWN]
        )
        above.append(
            '<table>\n<thead><tr><th>单词</th><th class="num">对</th>'
            '<th class="num">错</th></tr></thead>\n<tbody>\n' + rows + "</tbody>\n</table>"
        )
    else:
        above.append('<p class="empty">还没有标错的词。</p>')
    above.append("<h2>最近的听写</h2>")
    return _list(
        "/dictation",
        rounds,
        offset=offset,
        headings=(("time", "时间"), ("", "来源"), ("", "范围"), ("", "读的是"), ("", "结果")),
        cells=lambda round_: [
            ("time", _clock(round_.at)),
            ("", esc(_source_name(round_.source, names))),
            ("", esc(SCOPES.get(round_.scope, round_.scope))),
            ("", MODES.get(round_.mode, round_.mode)),
            (
                "",
                f'<span class="nowrap">对了 {round_.right}，标了 {round_.marked}</span> · '
                f'<span class="under">这一轮共 {round_.of} 个词</span>',
            ),
        ],
        empty="还没有听写记录。",
        above="\n".join(above),
    )


def _brain_note(draft: Draft, topped: Topped) -> str:
    """What one click of 「再补 50 个释义」 came to, so the parent knows what is
    left to do: fill the rest by hand, or ask again."""
    if not topped.configured:
        return "没有配置 GLM，释义要自己填。留空的词，笔会去查原厂词典。"
    if not topped.asked:
        return "要补的词都问过 GLM 了。" if draft.missing else ""
    if not topped.found and not topped.silent:
        return "GLM 这次没有给出释义，可以自己填。"
    said = f"GLM 补上了 {topped.found} 个释义。"
    if topped.silent:
        said += f"有 {topped.silent} 个词它没有回答，可以点「再补 50 个释义」再试，或者自己填。"
    return said


def left_out(problems: Sequence[Problem], duplicates: Sequence[Folded]) -> str:
    """What the box had that is not in a draft: the lines left out, and the words
    folded into one before them. 返回修改 does not bring the lines back, so they
    are named wherever the draft is shown."""
    said = []
    if problems:
        shown = "、".join(
            f"第 {problem.line} 行「{esc(problem.text)}」{LEFT_OUT[problem.reason]}"
            for problem in problems[:LEFT_OUT_SHOWN]
        )
        more = f" 等 {len(problems)} 行" if len(problems) > LEFT_OUT_SHOWN else ""
        said.append(f"没有收进来：{shown}{more}。")
    if duplicates:
        said.append(f"有 {len(duplicates)} 行的词和前面重复，只留了第一条。")
    return f'<p class="tools">{"".join(said)}</p>' if said else ""


def _source_name(source: str, names: Mapping[str, str]) -> str:
    if source in SOURCES:
        return SOURCES[source]
    if source.startswith("book:"):
        name = names.get(source.removeprefix("book:"))
        return f"词书《{name}》" if name is not None else "一本已经删除的词书"
    return source


def _list(
    path: str,
    rows: Sequence[Any],
    *,
    offset: int,
    headings: Sequence[Cell],
    cells: Callable[[Any], Sequence[Cell]],
    empty: str,
    q: str = "",
    search: str = "",
    above: str = "",
) -> Response:
    """One page of a list, `rows` being the whole of it newest first. A window past
    the end shows the last rows there are. The page links to the export of the same
    list under /api/. `above` is markup that goes before everything else, for a
    page that sums its list up first."""
    if offset >= len(rows):
        offset = max(0, len(rows) - ROWS_PER_PAGE)
    shown = rows[offset : offset + ROWS_PER_PAGE]
    body = [above] if above else []
    if search:
        body.append(_search(path, q, search))
    body.append(_exports(path.lstrip("/"), q))
    if shown:
        top = "".join(_cell(kind, name, "th") for kind, name in headings)
        body.append(
            f"<table>\n<thead><tr>{top}</tr></thead>\n<tbody>\n"
            + "".join(
                f"<tr>{''.join(_cell(kind, markup, 'td') for kind, markup in cells(row))}</tr>\n"
                for row in shown
            )
            + "</tbody>\n</table>"
        )
    else:
        body.append(
            f'<p class="empty">没有找到含“{esc(q)}”的内容。</p>'
            if q
            else f'<p class="empty">{empty}</p>'
        )
    body.append(_pager(path, q, offset, len(shown), len(rows)))
    return _page(_frame(path, "\n".join(body)), title=PAGES[path])


def _cell(kind: str, markup: str, tag: str) -> str:
    return f'<{tag} class="{kind}">{markup}</{tag}>' if kind else f"<{tag}>{markup}</{tag}>"


def _frame(page: str, body: str) -> str:
    links = []
    for path, name in PAGES.items():
        current = ' aria-current="page"' if path == page else ""
        links.append(f'<a href="{path}"{current}>{name}</a>')
    return f"{_header(leaving=True)}\n<main>\n<nav>{''.join(links)}</nav>\n{body}\n</main>"


def _header(*, leaving: bool = False) -> str:
    leave = '<form method="post" action="/logout"><button class="ghost">退出</button></form>'
    return f'<header class="top">{OWL}<h1>{TITLE}</h1>{leave if leaving else ""}</header>'


def _search(path: str, q: str, placeholder: str) -> str:
    return (
        f'<form method="get" action="{path}" class="row">\n'
        f'<input type="search" name="q" value="{esc(q)}" placeholder="{placeholder}"'
        ' aria-label="搜索">\n'
        '<button type="submit">搜索</button>\n</form>'
    )


def _exports(api: str, q: str) -> str:
    query = f"?{esc(urlencode({'q': q}))}" if q else ""
    links = "、".join(
        f'<a href="/api/{api}/export.{kind}{query}">{name}</a>'
        for kind, name in (("csv", "CSV"), ("xlsx", "Excel"))
    )
    return f'<p class="tools">导出：{links}</p>'


def _pager(path: str, q: str, offset: int, shown: int, total: int) -> str:
    def link(to: int, name: str) -> str:
        query = esc(urlencode({key: value for key, value in (("q", q), ("offset", to)) if value}))
        return f'<a href="{path}{"?" if query else ""}{query}">{name}</a>'

    links = []
    if offset > 0:
        links.append(link(max(0, offset - ROWS_PER_PAGE), "较新的"))
    if offset + shown < total:
        links.append(link(offset + ROWS_PER_PAGE, "更早的"))
    where = f"第 {offset + 1} 到 {offset + shown} 条，" if links else ""
    return f'<p class="tools">{where}共 {total} 条。{" ".join(links)}</p>'


def _excerpt(text: str) -> str:
    """The opening of a text, on one line, for the list of what was pushed."""
    line = " ".join(text.split())
    return line if len(line) <= EXCERPT_CHARS else line[: EXCERPT_CHARS - 1] + "…"


def _clock(moment: datetime) -> str:
    """A time as the clock on the wall shows it, in the hub's own zone, and with its
    year when the year is not this one. A short one holds one line wherever there is
    room for it. A long one may break between the date and the time, so that a narrow
    screen puts one under the other instead of cutting a column off."""
    local = moment.astimezone()
    this_year = local.year == datetime.now().year
    date = f"{local:%m-%d}" if this_year else f"{local:%Y-%m-%d}"
    pieces = f'<span class="nowrap">{date}</span> <span class="nowrap">{local:%H:%M}</span>'
    return f'<span class="oneline">{pieces}</span>' if this_year else pieces


def _page(body: str, *, title: str = TITLE, status: int = 200, headers: tuple = ()) -> Response:
    document = (
        "<!doctype html>\n"
        '<html lang="zh-CN">\n<head>\n'
        '<meta charset="utf-8">\n'
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{esc(title)}</title>\n"
        f"<style>{STYLE}</style>\n"
        "</head>\n"
        f"<body>\n{body}\n</body>\n</html>\n"
    )
    return Response(
        status,
        document.encode("utf-8"),
        "text/html; charset=utf-8",
        (*headers, ("Cache-Control", "no-store")),
    )
