// VoiceKit.js: the pure functions of the pen's voice plays (docs/research/plays/games.md
// 9 and 11): what a number, a poem line and an idiom make of what was heard, and the
// words the pen says for a sum. A library, as PenKit.js: no state of its own. The data
// it reads is baked by scripts/bake_poems.py into games/poems.json, games/idioms.json
// and games/pinyin.json (sounds: {pinyin: "characters"}). JavaScript 5 only.
//
//   Kit.number(heard)                      the number in what was heard, or null
//   Kit.sayNumber(n)                       a number as the pen says it (860, "八百六十")
//   Kit.saySum(sum)                        what the pen reads for {"q":"340+520","a":860}
//   Kit.showSum(sum)                       what the page shows: "340 + 520 ="
//   Kit.sounds(table)                      {字: "pinyin"} out of games/pinyin.json
//   Kit.lineMatch(line, heard, sounds)     {ok, right, of}: is "heard" the poem line
//   Kit.idiomSounds(idioms, sounds)        each idiom with the sounds of its characters
//   Kit.idiomMatch(heard, last, idioms, sounds)
//                                          {ok, text, last, known}: the idiom the child
//                                          answered with, or null
//   Kit.chain(last, idioms)                the idioms that begin with a last pinyin
//   Kit.shuffle(list)                      a copy in another order
//   Kit.books(poems)                       the poem menu's books: [{name, ids}]
//   Kit.menu(framed, count)                the three rows a key menu shows, and its place
.pragma library

var DIGITS = {"零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "俩": 2, "三": 3, "仨": 3, "四": 4,
              "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
var UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}
var NAMED = ["零", "一", "二", "三", "四", "五", "六", "七", "八", "九"]

// ---- numbers

// token <character>: a digit, a unit, the point, or a minus; null for any other character
function token(ch) {
    if (DIGITS[ch] !== undefined)
        return {kind: "d", v: DIGITS[ch]}
    if (UNITS[ch] !== undefined)
        return {kind: "u", v: UNITS[ch]}
    if (ch === "点" || ch === ".")
        return {kind: "point", v: 0}
    if (ch === "负" || ch === "-" || ch === "−")
        return {kind: "neg", v: 0}
    if (ch >= "0" && ch <= "9")
        return {kind: "d", v: ch.charCodeAt(0) - 48}
    if (ch >= "０" && ch <= "９")
        return {kind: "d", v: ch.charCodeAt(0) - 65296}
    return null
}

// whole <tokens>: digits and units read the Chinese way (二百四十, 一千零五, 十一),
// and digits alone read one after another (2 4 is 24). Null for what is not a number.
function whole(tokens) {
    if (tokens.length === 0)
        return null
    var only = true
    var i
    for (i = 0; i < tokens.length; i++) {
        if (tokens[i].kind !== "d")
            only = false
    }
    var value = 0
    if (only) {
        for (i = 0; i < tokens.length; i++)
            value = value * 10 + tokens[i].v
        return value
    }
    var section = 0        // what the units have made so far
    var number = 0         // the digits read since the last unit
    var unit = 0           // the last unit met
    var zero = false       // those digits began with 零
    var first = true       // the next digit is the first after a unit
    for (i = 0; i < tokens.length; i++) {
        var t = tokens[i]
        if (t.kind === "d") {
            if (first)
                zero = t.v === 0
            first = false
            number = number * 10 + t.v
        } else {
            if (t.v === 10 && number === 0)
                number = 1     // 十 is ten, and 十一 is eleven
            section += number * t.v
            number = 0
            unit = t.v
            first = true
        }
    }
    // 一百二 is how one says a hundred and twenty; 一百零二 is a hundred and two
    if (number > 0 && !zero && (unit === 100 || unit === 1000))
        number *= 10
    return section + number
}

// read <tokens>: tokens with a point and a minus as one number; null when they are none
function read(tokens) {
    if (tokens.length === 0)
        return null
    var sign = 1
    if (tokens[0].kind === "neg") {
        sign = -1
        tokens = tokens.slice(1)
    }
    var point = -1
    var i
    for (i = 0; i < tokens.length; i++) {
        if (tokens[i].kind === "point")
            point = i
    }
    var head = point < 0 ? tokens : tokens.slice(0, point)
    var tail = point < 0 ? [] : tokens.slice(point + 1)
    var value = whole(head)
    if (value === null)
        return null
    if (tail.length > 0) {
        var scale = 0.1
        for (i = 0; i < tail.length; i++) {
            if (tail[i].kind !== "d")
                return null
            value += tail[i].v * scale
            scale /= 10
        }
    }
    return sign * value
}

// number <heard>: the number the child said, as the ear wrote it: in Chinese
// characters (二十四), in digits (24), with 点 (三点五) and with 负 (负二); 俩 is two.
// When more than one is heard ("我算了一下，是四十八"), the longest is the answer, and
// of two as long the last. Null when there is none.
function number(heard) {
    var runs = []
    var run = []
    var text = "" + (heard === null || heard === undefined ? "" : heard)
    var i
    for (i = 0; i <= text.length; i++) {
        var t = i < text.length ? token(text.charAt(i)) : null
        if (t !== null && !(t.kind === "neg" && run.length > 0)) {
            run.push(t)
        } else if (run.length > 0) {
            runs.push(run)
            run = []
            if (t !== null)
                run.push(t)
        }
    }
    var best = null
    for (i = 0; i < runs.length; i++) {
        var value = read(runs[i])
        if (value !== null && (best === null || runs[i].length >= best.length))
            best = {length: runs[i].length, value: value}
    }
    return best === null ? null : best.value
}

// tens <n> <lead>: ten to nineteen; after 百 or 千 (lead) ten is 一十, as 一百一十
function tens(n, lead) {
    return (lead ? "一" : "") + "十" + (n % 10 === 0 ? "" : NAMED[n % 10])
}

// under <n> <lead>: what follows 百 (lead false) or 千 (lead true) when n is left: 五 is
// 零五 after both, 一十 and 二十五 keep their 零 after 千 alone (一百一十, 一千零一十);
// "" for nothing
function under(n, lead) {
    if (n === 0)
        return ""
    if (n < 10)
        return "零" + NAMED[n]
    if (n < 20)
        return (lead ? "零" : "") + tens(n, true)
    if (n < 100)
        return (lead ? "零" : "") + NAMED[Math.floor(n / 10)] + "十" + (n % 10 === 0 ? "" : NAMED[n % 10])
    return sayNumber(n)
}

// sayNumber <n>: a number in the characters the pen reads aloud. 0 to 99999 whole,
// a decimal after 点, a negative after 负.
function sayNumber(n) {
    if (n < 0)
        return "负" + sayNumber(-n)
    if (n !== Math.floor(n)) {
        var parts = ("" + n).split(".")
        var out = sayNumber(parseFloat(parts[0])) + "点"
        var i
        for (i = 0; i < parts[1].length; i++)
            out += NAMED[parseInt(parts[1].charAt(i), 10)]
        return out
    }
    if (n < 10)
        return NAMED[n]
    if (n < 20)
        return tens(n, false)
    if (n < 100)
        return NAMED[Math.floor(n / 10)] + "十" + (n % 10 === 0 ? "" : NAMED[n % 10])
    if (n < 1000)
        return NAMED[Math.floor(n / 100)] + "百" + under(n % 100, false)
    if (n < 10000)
        return NAMED[Math.floor(n / 1000)] + "千" + under(n % 1000, true)
    return sayNumber(Math.floor(n / 10000)) + "万" + under(n % 10000, true)
}

var OPS = {"+": "加", "-": "减", "*": "乘以", "/": "除以"}
var SHOWN = {"+": " + ", "-": " - ", "*": " 乘 ", "/": " 除以 "}

// parts <q>: a sum as sums_once.sh writes it ("340+520", "7*8", "42/7"), in its pieces:
// the two numbers and the operator between them; null for another shape.
function parts(q) {
    var s = q ? "" + q : ""
    var i
    for (i = 1; i < s.length - 1; i++) {
        if (OPS[s.charAt(i)] !== undefined) {
            var a = parseInt(s.slice(0, i), 10)
            var b = parseInt(s.slice(i + 1), 10)
            if (!isNaN(a) && !isNaN(b))
                return {a: a, op: s.charAt(i), b: b}
        }
    }
    return null
}

// saySum <sum>: what the pen reads for a sum {"q":"340+520","a":860}:
// "三百四十，加，五百二十，等于几？". Empty for a shape it does not know.
function saySum(sum) {
    var p = sum ? parts(sum.q) : null
    return p ? sayNumber(p.a) + "，" + OPS[p.op] + "，" + sayNumber(p.b) + "，等于几？" : ""
}

// showSum <sum>: what the page shows for it: "340 + 520 =", "7 乘 8 =" (the pen's font
// is not known to have × and ÷, and the words are what the child hears)
function showSum(sum) {
    var p = sum ? parts(sum.q) : null
    return p ? p.a + SHOWN[p.op] + p.b + " =" : ""
}

// ---- what was heard, by its sounds

function isHan(ch) {
    var c = ch.charCodeAt(0)
    return c >= 0x3400 && c <= 0x9fff
}

// sounds <table>: {字: "pinyin"} from games/pinyin.json, whose sounds are {pinyin: "字字字"}
function sounds(table) {
    var out = {}
    var groups = table ? table.sounds : {}
    var key
    for (key in groups) {
        var chars = "" + groups[key]
        var i
        for (i = 0; i < chars.length; i++)
            out[chars.charAt(i)] = key
    }
    return out
}

// said <text> <sounds>: the sound of each character of a text, one a character; a
// character the table does not have is a sound of its own, equal to nothing else
function said(text, sounds) {
    var out = []
    var s = "" + (text === null || text === undefined ? "" : text)
    var i
    for (i = 0; i < s.length && i < 80; i++) {
        var ch = s.charAt(i)
        if (!isHan(ch))
            continue
        out.push(sounds[ch] ? sounds[ch] : "?" + ch)
    }
    return out
}

// inOrder <want> <got>: how many of "want" are in "got", in their order (the longest
// common subsequence): a character left out or one added does not count against it
function inOrder(want, got) {
    var prev = []
    var i
    var j
    for (j = 0; j <= got.length; j++)
        prev.push(0)
    for (i = 1; i <= want.length; i++) {
        var cur = [0]
        for (j = 1; j <= got.length; j++) {
            cur.push(want[i - 1] === got[j - 1] ? prev[j - 1] + 1 : Math.max(prev[j], cur[j - 1]))
        }
        prev = cur
    }
    return prev[got.length]
}

// lineMatch <line> <heard> <sounds>: whether what was heard is the poem line (its text
// and its sounds, as games/poems.json has them). A line is matched by its pinyin without
// tones, so that an ear's mistake (碧玉装成 for 碧玉妆成) still counts; four characters
// in five right is 接上了, and a line may miss one character. right is how many of its
// characters were heard in their order, of how many it has.
function lineMatch(line, heard, sounds) {
    var want = line[1].split(" ")
    var right = inOrder(want, said(heard, sounds))
    // four characters in five right: at least four in five, so a line of five or more
    // may miss one, and one of four must be whole
    return {ok: right * 5 >= want.length * 4, right: right, of: want.length}
}

// idiomSounds <idioms> <sounds>: each idiom [text, first, last] with the sounds of its
// four characters, for idiomMatch
function idiomSounds(idioms, sounds) {
    var out = []
    var i
    for (i = 0; i < idioms.length; i++)
        out.push([idioms[i][0], idioms[i][1], idioms[i][2], said(idioms[i][0], sounds)])
    return out
}

// idiomMatch <heard> <last> <idioms> <sounds>: the idiom a child answered with, after
// the pen said one whose last character sounds "last"; "idioms" is what idiomSounds made. An
// idiom of ours is known by its four sounds, so that an ear's mistake (一名惊人 for
// 一鸣惊人) still finds it, and it 接上了 when its first sound is "last". Four other
// characters that begin with "last" 接上 all the same: a child may know an idiom the
// pen does not. Null when nothing in what was heard begins so.
function idiomMatch(heard, last, idioms, sounds) {
    var got = said(heard, sounds)
    if (got.length < 4)
        return null
    var near = null
    var i
    var at
    for (i = 0; i < idioms.length; i++) {
        var py = idioms[i][3]
        for (at = 0; at + 4 <= got.length; at++) {
            if (got[at] === py[0] && got[at + 1] === py[1] && got[at + 2] === py[2] && got[at + 3] === py[3]) {
                var hit = {ok: idioms[i][1] === last, text: idioms[i][0], last: idioms[i][2], known: true}
                if (hit.ok)
                    return hit
                if (near === null)
                    near = hit
                break
            }
        }
    }
    if (near !== null)
        return near
    for (at = 0; at + 4 <= got.length; at++) {
        if (got[at] === last)
            return {ok: true, text: han(heard).slice(at, at + 4), last: got[at + 3], known: false}
    }
    return null
}

// The characters of a text, in the order "said" gives their sounds
function han(text) {
    var out = ""
    var s = "" + (text === null || text === undefined ? "" : text)
    var i
    for (i = 0; i < s.length && out.length < 80; i++) {
        if (isHan(s.charAt(i)))
            out += s.charAt(i)
    }
    return out
}

// chain <last> <idioms>: the idioms that begin with a last pinyin [text, first, last]
function chain(last, idioms) {
    var out = []
    var i
    for (i = 0; i < idioms.length; i++) {
        if (idioms[i][1] === last)
            out.push(idioms[i])
    }
    return out
}

// shuffle <list>: a copy in another order
function shuffle(list) {
    var out = list.slice()
    var i
    for (i = out.length - 1; i > 0; i--) {
        var j = Math.floor(Math.random() * (i + 1))
        var t = out[i]
        out[i] = out[j]
        out[j] = t
    }
    return out
}

// ---- menus

var GRADES = ["一上", "一下", "二上", "二下", "三上", "三下", "四上", "四下"]

// books <poems>: the poem menu's books in order, each with the places of its poems in
// "poems": the textbook grades, then the 75 of the curriculum standard (a poem that is
// in both is in both books).
function books(poems) {
    var out = []
    var g
    for (g = 0; g < GRADES.length; g++)
        out.push({name: GRADES[g], ids: []})
    out.push({name: "必背 75 首", ids: []})
    var i
    for (i = 0; i < poems.length; i++) {
        var tags = ("" + poems[i].book).split(" ")
        var t
        for (t = 0; t < tags.length; t++) {
            if (tags[t].slice(0, 2) === "kb")
                out[out.length - 1].ids.push(i)
            else
                out[GRADES.indexOf(tags[t])].ids.push(i)
        }
    }
    var kept = []
    for (g = 0; g < out.length; g++) {
        if (out[g].ids.length > 0)
            kept.push(out[g])
    }
    return kept
}

// menu <framed> <count>: what a key menu shows with the row framed: the three rows
// it draws, the framed one in the middle as far as the list allows (-1 where the list has
// none), its place as "3/31", and whether more follow the third.
function menu(framed, count) {
    if (count <= 0)
        return {rows: [-1, -1, -1], place: "0/0", more: false}
    var at = Math.max(1, Math.min(framed, count - 2))
    if (at >= count)
        at = count - 1
    return {
        rows: [at - 1 < 0 ? -1 : at - 1, at, at + 1 < count ? at + 1 : -1],
        place: (framed + 1) + "/" + count,
        more: at + 1 < count - 1
    }
}

// step <framed> <by> <count>: the row a tap of a key moves the frame to; at the end it wraps
function step(framed, by, count) {
    return count === 0 ? 0 : (framed + by + count) % count
}
