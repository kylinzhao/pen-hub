// GameKit.js: what the pages of the rhythm games share. A library: no state of
// its own. JavaScript 5 only: the pen's Qt is 5.9 and tests/test_game_pages.py
// checks for anything newer.
//
// A frame is the engine's state (games.md §4): t is what the ear hears at
// wall-clock w, in beats; a note's t in a score counts from the first beat
// after the count-in, and so does a page's own clock once it knows the origin.
//
//   Kit.num(x, otherwise)          a number out of what a page reads ("150", 150, null)
//   Kit.verdict(j)                 the word of a verdict: 1 完美, 2 良好, 3 错过
//   Kit.verdictColor(j)            its colour: gold, green, grey
//   Kit.nowBeats(frame, now)       the beats heard when the clock is now (Date.now())
//   Kit.originAt(frame, countin)   where the song starts on the engine's clock, read
//                                  off the first frame after the count-in
//   Kit.countLeft(frame, countin)  4, 3, 2, 1 while the count-in sounds, 0 after
//   Kit.ahead(notes, now, span)    the notes a page draws now: half a beat past
//                                  at the most, span beats ahead at the most
//   Kit.beatInBar(t, bpb)          where a beat falls in its bar, 0 first
//   Kit.place(at, count)           "3/31"
//   Kit.passed(frame)              echo: seven notes in ten were hit
//   Kit.where(frame)               偏早 / 偏晚 / 很准, from early and late
//   Kit.better(kind, best, frame)  whether a round beats what was kept
//   Kit.record(kind, frame)        what is kept of a round
//   Kit.biasText(mean)             很准 / 偏早 N 毫秒 / 偏晚 N 毫秒
//   Kit.gradeColor(grade)
//   Kit.hintName(hint)             ears 只听, light 亮灯, full 全图
//   Kit.phaseWord(phase)           listen 先听, answer 该你了
.pragma library

var HINTS = [["ears", "只听"], ["light", "亮灯"], ["full", "全图"]]

function num(x, otherwise) {
    var n = typeof x === "number" ? x : parseFloat(x)
    return isNaN(n) ? otherwise : n
}

function verdict(j) {
    if (j === 1)
        return "完美"
    if (j === 2)
        return "良好"
    if (j === 3)
        return "错过"
    return ""
}

function verdictColor(j) {
    if (j === 1)
        return "#ffd35e"
    if (j === 2)
        return "#43d98a"
    if (j === 3)
        return "#8b94c8"
    return "transparent"
}

function nowBeats(frame, now) {
    return frame.t + (now - frame.w) / 1000
}

// Whether a state's t counts the count-in is the engine's to say. The first
// frame after the count-in tells: on one reading its t is just past the
// count-in, on the other just past nothing.
function originAt(frame, countin) {
    if (frame.t < countin * 0.5)
        return 0
    return countin
}

function countLeft(frame, countin) {
    if (frame.phase !== "countin")
        return 0
    if (frame.t < 0)
        return Math.ceil(-frame.t)
    return Math.max(1, countin - Math.floor(frame.t))
}

function ahead(notes, now, span) {
    var out = []
    for (var i = 0; i < notes.length; i++)
        if (notes[i].t >= now - 0.6 && notes[i].t <= now + span)
            out.push(notes[i])
    return out
}

function beatInBar(t, bpb) {
    return t - Math.floor(t / bpb) * bpb
}

function place(at, count) {
    return (at + 1) + "/" + count
}

function passed(frame) {
    return (frame.perfect + frame.good) * 10 >= frame.total * 7
}

function where(frame) {
    var e = frame.early
    var l = frame.late
    if (e + l === 0 || Math.abs(e - l) * 5 < e + l)
        return "很准"
    return e > l ? "偏早" : "偏晚"
}

function better(kind, best, frame) {
    if (!best || typeof best !== "object")
        return true
    if (kind === "line")
        return Math.floor(num(frame.x, 0)) > Math.floor(num(best.x, 0))
    if (kind === "echo" && passed(frame) && !best.passed)
        return true
    return num(frame.score, 0) > num(best.score, 0)
}

function record(kind, frame) {
    if (kind === "line")
        return {x: Math.floor(num(frame.x, 0)), score: frame.score, grade: frame.grade}
    if (kind === "echo")
        return {passed: passed(frame), score: frame.score, grade: frame.grade}
    return {score: frame.score, grade: frame.grade, combo: frame.max_combo}
}

function biasText(mean) {
    if (Math.abs(mean) <= 15)
        return "很准"
    return mean < 0 ? "偏早 " + (-mean) + " 毫秒" : "偏晚 " + mean + " 毫秒"
}

function gradeColor(grade) {
    if (grade === "S")
        return "#ffd35e"
    if (grade === "A")
        return "#43d98a"
    if (grade === "B")
        return "#35d6ff"
    if (grade === "C")
        return "#fff7df"
    return "#8b94c8"
}

function hintName(hint) {
    for (var i = 0; i < HINTS.length; i++)
        if (HINTS[i][0] === hint)
            return HINTS[i][1]
    return ""
}

function phaseWord(phase) {
    if (phase === "listen")
        return "先听"
    if (phase === "answer")
        return "该你了"
    return ""
}
