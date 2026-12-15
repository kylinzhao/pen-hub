// OctaveEarPage.qml: 练耳, five levels. In 音程, 和弦 and 音级 a question sounds
// (octave-play, an octave above the keyboard that shows it) and the child taps
// one card. In 旋律 five slots and in 节奏 four beats are filled a card at a
// time, with no going back, and judged when the last is filled. The page then
// says whether it was right, shows what was played (the keys, the contour of the
// melody, the true onsets of the bar) and plays it again when it was wrong. A
// new card opens when the last eight answers hold seven right and eight answers
// have come since the last card. Nothing is kept but the streak, the best
// streak, the last eight and how many were right (octave-db, a record a level).
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"
import "PenKit.js" as Kit

Item {
    id: page

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    // The 15 chords of design 4.2, as the 和弦 level needs the first nine of them:
    // id, 中文, suffix, the semitones from the root
    property var chords: [
        ["maj", "大三", "", [0, 4, 7]],
        ["m", "小三", "m", [0, 3, 7]],
        ["dim", "减三", "dim", [0, 3, 6]],
        ["aug", "增三", "+", [0, 4, 8]],
        ["sus2", "挂二", "sus2", [0, 2, 7]],
        ["sus4", "挂四", "sus4", [0, 5, 7]],
        ["six", "大六", "6", [0, 4, 7, 9]],
        ["m6", "小六", "m6", [0, 3, 7, 9]],
        ["dom7", "属七", "7", [0, 4, 7, 10]],
        ["maj7", "大七", "maj7", [0, 4, 7, 11]],
        ["m7", "小七", "m7", [0, 3, 7, 10]],
        ["m7b5", "半减七", "m7b5", [0, 3, 6, 10]],
        ["dim7", "减七", "dim7", [0, 3, 6, 9]],
        ["add9", "加九", "add9", [0, 4, 7, 14]],
        ["nine", "属九", "9", [0, 4, 7, 10, 14]]
    ]
    // A level: its id (the memory's key is ear_ and it), 中文, the cards in the
    // order they open (the first start of them are open from the beginning), each a
    // name, what it says, and its semitones from the root (for 节奏: where in the
    // beat its notes fall, nothing for a rest), and how it is asked: one card
    // tapped (melodic, harmonic, degree) or slots filled (slots, beats)
    property var levels: [
        {"id": "interval", "zh": "音程", "start": 4, "style": "melodic", "root": 60,
         "cards": [["P8", "纯八度", 12], ["P5", "纯五度", 7], ["M3", "大三度", 4], ["m3", "小三度", 3],
                   ["P4", "纯四度", 5], ["M2", "大二度", 2], ["m7", "小七度", 10], ["M6", "大六度", 9],
                   ["d5", "减五度", 6], ["M7", "大七度", 11], ["m2", "小二度", 1], ["m6", "小六度", 8]]},
        {"id": "chord", "zh": "和弦", "start": 4, "style": "harmonic", "root": 48,
         "cards": [["maj", "大三", 0], ["m", "小三", 1], ["dim", "减三", 2], ["aug", "增三", 3],
                   ["dom7", "属七", 8], ["maj7", "大七", 9], ["m7", "小七", 10], ["m7b5", "半减七", 11],
                   ["dim7", "减七", 12]]},
        {"id": "degree", "zh": "音级", "start": 3, "style": "degree", "root": 60,
         "cards": [["1", "1", 0], ["3", "3", 4], ["5", "5", 7], ["2", "2", 2], ["6", "6", 9], ["4", "4", 5],
                   ["7", "7", 11], ["b7", "b7", 10], ["b3", "b3", 3], ["b6", "b6", 8], ["#4", "#4", 6], ["b2", "b2", 1]]},
        {"id": "melody", "zh": "旋律", "start": 3, "style": "slots", "root": 48,
         "cards": [["1", "1", 0], ["3", "3", 4], ["5", "5", 7], ["2", "2", 2], ["6", "6", 9], ["4", "4", 5],
                   ["7", "7", 11], ["b7", "b7", 10], ["b3", "b3", 3], ["b6", "b6", 8], ["#4", "#4", 6], ["b2", "b2", 1]]},
        {"id": "rhythm", "zh": "节奏", "start": 3, "style": "beats", "root": 60,
         "cards": [["四分", "四分", [0]], ["八八", "两个八分", [0, 0.5]], ["休", "四分休止", []],
                   ["三连", "三连音", [0, 0.333, 0.667]], ["十六", "四个十六", [0, 0.25, 0.5, 0.75]],
                   ["附点", "附点四分", [0, 0.75]], ["休八", "休止八分", [0.5]], ["切分", "大切分", [0.5, 1]]]}
    ]
    property int level: 0
    property var progress: []
    property string naming: "#"

    // ask: the question sounds and the cards wait. reveal: the answer is in.
    property string phase: "ask"
    property var question: null
    property var lastCard: -1
    property bool wasRight: false
    property double playT0: 0
    property bool playing: false
    property bool unlockedNow: false
    // 旋律 and 节奏: what the child filled the slots with, and where the sound is
    // while the question plays (a slot's number, or the place in the bar)
    property var fills: []
    property real cursorX: -1

    readonly property int latency: 110

    function fresh() {
        return {unlocked: page.levels[page.level].start, hist: [], streak: 0, best: 0, right: 0, total: 0, attempts: 0}
    }

    // The card the question asks, as {name, what it says, semitones or the chord's number}
    function card() {
        var c = page.question ? page.levels[page.level].cards[page.question.card] : null
        return c ? c : ["", "", 0]
    }

    function noteName(midi) {
        var sharp = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
        var flat = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
        var n = Math.round(midi)
        return (page.naming === "b" ? flat : sharp)[((n % 12) + 12) % 12] + (Math.floor(n / 12) - 1)
    }

    // The question sounds an octave above the keyboard (design 3.10)
    function send(events) {
        var up = [], i
        for (i = 0; i < events.length; i++)
            up.push([events[i][0], events[i][1] + 12, events[i][2], events[i][3]])
        page.playing = true
        Kit.post("octave-play", JSON.stringify({events: up, wave: "piano"}), function(status, data) {
            if (!data || !data.ok) {
                page.playing = false
                return
            }
            page.playT0 = data.t0
            check.restart()
        })
    }

    // What a card asks: the events as written, and the keys to light when it is answered
    function make(k) {
        var lv = page.levels[page.level]
        if (lv.style === "slots")
            return melody(k)
        if (lv.style === "beats")
            return rhythm(k)
        var semi = lv.cards[k][2]
        var root = lv.root + Math.floor(Math.random() * 12)
        if (lv.style === "melodic")
            return {events: [[0, root, 0.5, 0.9], [0.5, root + semi, 0.5, 0.9], [1.3, root, 1.2, 0.8], [1.3, root + semi, 1.2, 0.8]],
                    keys: [root, root + semi]}
        if (lv.style === "harmonic") {
            var set = chords[semi][3], ev = [], keys = [], i
            for (i = 0; i < set.length; i++) {
                ev.push([0, root + set[i], 1.4, 0.85])
                keys.push(root + set[i])
            }
            return {events: ev, keys: keys}
        }
        // 音级: I, IV, V, I, then the note; the chords of the key the tonic names
        var triads = [[0, 4, 7], [5, 9, 12], [7, 11, 14], [0, 4, 7]]
        var ev = [], i, j
        for (i = 0; i < 4; i++)
            for (j = 0; j < 3; j++)
                ev.push([i * 0.5, root + triads[i][j], 0.45, 0.8])
        ev.push([2.1, root + semi, 1, 0.95])
        return {events: ev, keys: [root + semi]}
    }

    // 旋律: five notes that start and end on 1, 3 or 5 and walk by step through
    // the notes of the major scale whose cards are open (so every note can be
    // answered), with one leap, a sixth at most, between the first two notes
    // once six cards are open. The card asked has its place. A chromatic that
    // is open sits in the third or fourth note, never the first, each resolves
    // by step into the scale, and the last note stays 1, 3 or 5; a second one
    // enters a quarter of the time, two at most. The notes are written from
    // C3: the sound is an octave above.
    function melody(k) {
        var lv = page.levels[page.level], scale = [0, 2, 4, 5, 7, 9, 11], open = []
        var i
        for (i = 0; i < page.progress[page.level].unlocked; i++)
            if (scale.indexOf(lv.cards[i][2]) >= 0)
                open.push(lv.cards[i][2])
        open.sort(function(a, b) { return a - b })
        var path = walk(open, page.progress[page.level].unlocked >= 6)
        var root = lv.root + Math.floor(Math.random() * 12)
        var notes = [], events = [], hero = lv.cards[k][2], c, extras = []
        for (i = 0; i < 5; i++)
            notes.push(open[path[i] % open.length] + 12 * Math.floor(path[i] / open.length))
        // The card asked has its place: of the ways to put it, the one that
        // leaves the melody with the smallest jump
        var plans = [], trial
        if (classes(notes).indexOf(hero) < 0) {
            if (scale.indexOf(hero) >= 0) {
                for (i = 2; i <= 3; i++) {
                    trial = notes.slice()
                    put(trial, i, hero)
                    plans.push(trial)
                }
            } else {
                if (canResolve(hero, true)) {
                    trial = notes.slice()
                    put(trial, 3, hero)
                    resolve(trial, 4, true)
                    plans.push(trial)
                }
                trial = notes.slice()
                put(trial, 2, hero)
                resolve(trial, 3, false)
                plans.push(trial)
            }
            notes = smoothest(plans)
        }
        // a second chromatic, a quarter of the time, when another one is open:
        // never next to the first, so each resolves into the scale
        var chroma = 0, plain = true
        plans = []
        for (i = 1; i < 4; i++) {
            if (scale.indexOf(cls(notes[i])) < 0)
                chroma++
            plain = plain && scale.indexOf(cls(notes[i])) >= 0
        }
        for (i = 0; i < page.progress[page.level].unlocked; i++)
            if (scale.indexOf(lv.cards[i][2]) < 0 && lv.cards[i][2] !== hero)
                extras.push(lv.cards[i][2])
        if (extras.length > 0 && chroma === 1 && Math.random() < 0.25) {
            c = extras[Math.floor(Math.random() * extras.length)]
            if (scale.indexOf(cls(notes[2])) >= 0 && scale.indexOf(cls(notes[3])) >= 0 && canResolve(c, true)) {
                trial = notes.slice()
                put(trial, 3, c)
                resolve(trial, 4, true)
                plans.push(trial)
            }
            if (plain) {
                trial = notes.slice()
                put(trial, 2, c)
                resolve(trial, 3, false)
                plans.push(trial)
            }
            if (plans.length > 0)
                notes = smoothest(plans)
        }
        for (i = 0; i < 5; i++)
            events.push([i * 0.55, root + notes[i], 0.5, 0.9])
        return {events: events, semis: notes}
    }

    // The pitch class of a note, and of each note of a list
    function cls(x) {
        return ((x % 12) + 12) % 12
    }

    function classes(notes) {
        var out = []
        for (var i = 0; i < notes.length; i++)
            out.push(cls(notes[i]))
        return out
    }

    // Put a pitch class at a place of the melody, in the octave nearest its
    // neighbours, and not on top of one of them when that can be helped
    function put(notes, at, c) {
        var best = notes[at], far = 99, k, x, d
        for (k = -2; k <= 2; k++) {
            x = c + 12 * k
            d = Math.abs(x - notes[at - 1])
            if (at < 4)
                d = Math.max(d, Math.abs(x - notes[at + 1]))
            if (x === notes[at - 1] || (at < 4 && x === notes[at + 1]))
                d += 0.5
            if (d < far) {
                far = d
                best = x
            }
        }
        notes[at] = best
    }

    // The scale tones a chromatic can resolve to by step: the one below, the one above
    function resolveTo(c, mustLand) {
        var scale = [0, 2, 4, 5, 7, 9, 11], options = [], t
        for (t = c - 1; t <= c + 1; t += 2)
            if (scale.indexOf(cls(t)) >= 0 && (!mustLand || cls(t) === 0 || cls(t) === 4 || cls(t) === 7))
                options.push(cls(t))
        return options
    }

    function canResolve(c, mustLand) {
        return resolveTo(c, mustLand).length > 0
    }

    // The note after a chromatic becomes a step from it into the scale, the
    // step that sits best between its neighbours
    function resolve(notes, at, mustLand) {
        var options = resolveTo(cls(notes[at - 1]), mustLand), plans = [], i, trial
        for (i = 0; i < options.length; i++) {
            trial = notes.slice()
            put(trial, at, options[i])
            plans.push(trial)
        }
        var chosen = smoothest(plans)
        for (i = 0; i < 5; i++)
            notes[i] = chosen[i]
    }

    // Of a few versions of a melody, the one with the smallest jump in it
    function smoothest(plans) {
        var best = plans[0], widest = 99, i, w
        for (i = 0; i < plans.length; i++) {
            w = 0
            for (var j = 1; j < 5; j++)
                w = Math.max(w, Math.abs(plans[i][j] - plans[i][j - 1]))
            if (w < widest) {
                widest = w
                best = plans[i]
            }
        }
        return best
    }

    // A way in five notes from one of 1, 3, 5 to another through the open notes
    // of the scale over two octaves, a step being to the next open note, or
    // with one leap, two to six steps that is a sixth at most, right after
    // the first note.
    function walk(open, leap) {
        var n = open.length, landing = [], height = [], i
        for (i = 0; i < 2 * n; i++) {
            height.push(open[i % n] + 12 * Math.floor(i / n))
            if (open[i % n] === 0 || open[i % n] === 4 || open[i % n] === 7)
                landing.push(i)
        }
        for (var tries = 0; tries < 80; tries++) {
            var from = landing[Math.floor(Math.random() * landing.length)]
            var to = landing[Math.floor(Math.random() * landing.length)]
            var need = to - from, steps = [], plus, m, sign
            if (leap) {
                m = 2 + Math.floor(Math.random() * 4)
                sign = Math.random() < 0.5 ? -1 : 1
                if (Math.abs(need - sign * m) > 3)
                    continue
                plus = (3 + need - sign * m) / 2
                for (i = 0; i < 3; i++)
                    steps.push(i < plus ? 1 : -1)
                shuffle(steps)
                // the leap comes first, between the first two notes, where no
                // inserted card can take it away
                steps.unshift(sign * m)
            } else {
                if (Math.abs(need) > 4 || need % 2 !== 0)
                    continue
                plus = (4 + need) / 2
                for (i = 0; i < 4; i++)
                    steps.push(i < plus ? 1 : -1)
                shuffle(steps)
            }
            var path = [from], ok = true
            for (i = 0; i < 4; i++) {
                path.push(path[i] + steps[i])
                if (path[i + 1] < 0 || path[i + 1] >= 2 * n)
                    ok = false
                if (Math.abs(steps[i]) > 1 && Math.abs(height[path[i + 1]] - height[path[i]]) > 9)
                    ok = false
            }
            if (ok && path[4] === to)
                return path
        }
        var back = []
        for (i = 0; i < 5; i++)
            back.push(Math.min(i, 2 * n - 1))
        return back
    }

    function shuffle(list) {
        for (var i = list.length - 1; i > 0; i--) {
            var j = Math.floor(Math.random() * (i + 1))
            var t = list[i]
            list[i] = list[j]
            list[j] = t
        }
    }

    // Whether a pattern is a rest (no note, or none on the beat)
    function isRest(card) {
        return card[2].length === 0 || card[2][0] > 0
    }

    // 节奏: a bar of four beats at 72, 80 or 88, after a bar of four soft clicks,
    // with a soft click on every beat of the bar and a pluck on the tonic at
    // every onset. The first beat is never a rest, at most one beat is, no
    // pattern holds three beats in a row, and the card asked is one of the beats.
    function rhythm(k) {
        var lv = page.levels[page.level], open = page.progress[page.level].unlocked
        var beat = 60 / [72, 80, 88][Math.floor(Math.random() * 3)]
        var picks = null, tries, i, j, c, rests, run, worst, onsets
        // a bar is drawn until it keeps every rule; the last resort is one that does
        for (tries = 0; tries < 80 && picks === null; tries++) {
            c = []
            rests = 0
            run = 1
            worst = 1
            for (i = 0; i < 4; i++) {
                c.push(Math.floor(Math.random() * open))
                if (isRest(lv.cards[c[i]]))
                    rests++
                run = i > 0 && c[i] === c[i - 1] ? run + 1 : 1
                worst = Math.max(worst, run)
            }
            if (!isRest(lv.cards[c[0]]) && rests <= 1 && worst <= 2 && c.indexOf(k) >= 0)
                picks = c
        }
        if (picks === null)
            picks = isRest(lv.cards[k]) ? [0, 1, k, 1] : [0, k, 1, 2]
        var events = []
        var t0 = beat * 4 + 0.4
        for (i = 0; i < 4; i++)
            events.push([i * beat, 96, 0.06, i === 0 ? 0.3 : 0.15])
        for (i = 0; i < 4; i++) {
            events.push([t0 + i * beat, 96, 0.06, 0.15])
            onsets = lv.cards[picks[i]][2]
            for (j = 0; j < onsets.length; j++)
                events.push([t0 + (i + onsets[j]) * beat, lv.root, 0.3, 0.9])
        }
        return {events: events, beats: picks, barAt: t0, beatLen: beat}
    }

    // A card among the open ones, never the one just asked when there is a choice
    function pick() {
        var open = page.levels[page.level].cards.length, n = page.progress[page.level].unlocked
        var k = Math.floor(Math.random() * n)
        if (k === page.lastCard && n > 1)
            k = (k + 1) % n
        page.lastCard = k
        return k
    }

    function ask() {
        stopSound()
        page.question = make(pick())
        page.phase = "ask"
        page.wasRight = false
        page.unlockedNow = false
        page.fills = []
        page.cursorX = -1
        again.stop()
        send(page.question.events)
    }

    // Tapping a card is the answer
    function answer(k) {
        if (page.phase !== "ask" || !page.question)
            return
        if (page.levels[page.level].style === "slots" || page.levels[page.level].style === "beats") {
            fill(k)
            return
        }
        page.phase = "reveal"
        page.wasRight = k === page.question.card
        keep(page.wasRight)
        if (!page.wasRight)
            again.start()
    }

    // 旋律 and 节奏: a card fills the next slot with a soft blip, once the
    // question has sounded; the last fill is judged at once, and nothing is undone
    function fill(k) {
        if (page.playing)
            return
        var lv = page.levels[page.level]
        var slots = lv.style === "slots" ? 5 : 4
        var next = page.fills.slice()
        next.push(k)
        page.fills = next
        Kit.post("octave-play", JSON.stringify({events: [[0, lv.style === "slots" ? lv.root + 12 + lv.cards[k][2] : 108, 0.12, 0.4]], wave: "sine"}), function() {})
        if (next.length < slots)
            return
        var truth = lv.style === "slots" ? page.question.semis : page.question.beats
        var good = true
        for (var i = 0; i < slots; i++)
            good = good && (lv.style === "slots" ? lv.cards[next[i]][2] : next[i]) === truth[i]
        page.phase = "reveal"
        page.wasRight = good
        keep(good)
        revealCanvas.requestPaint()
        if (!good)
            again.start()
    }

    function keep(good) {
        var p = page.progress[page.level]
        var next = []
        for (var i = 0; i < p.hist.length; i++)
            next.push(p.hist[i])
        next.push(good ? 1 : 0)
        if (next.length > 8)
            next.shift()
        p.hist = next
        p.streak = good ? p.streak + 1 : 0
        p.best = Math.max(p.best, p.streak)
        p.right += good ? 1 : 0
        p.total += 1
        p.attempts += 1
        // A new card: seven of the last eight right, and eight answers since the last one
        var seven = 0
        for (i = 0; i < next.length; i++)
            seven += next[i]
        if (next.length === 8 && seven >= 7 && p.attempts >= 8 && p.unlocked < page.levels[page.level].cards.length) {
            p.unlocked += 1
            p.hist = []
            p.attempts = 0
            page.unlockedNow = true
        }
        page.progress = page.progress.slice()
        save()
    }

    function replay() {
        if (page.question && !page.playing) {
            again.stop()
            send(page.question.events)
        }
    }

    function stopSound() {
        again.stop()
        check.stop()
        page.playing = false
        Kit.post("octave-stop", '{"what":"play"}', function() {})
    }

    function useLevel(i) {
        stopSound()
        page.level = i
        page.lastCard = -1
        ask()
    }

    function save() {
        var set = {}, i
        for (i = 0; i < page.levels.length; i++)
            set["ear_" + page.levels[i].id] = page.progress[i]
        Kit.post("octave-db", JSON.stringify({set: set}), function() {})
    }

    function leave() {
        stopSound()
        PenSettings.pageStack.pop()
    }

    function caption() {
        var style = page.question ? page.levels[page.level].style : ""
        if (page.phase === "reveal")
            return style === "melodic" || style === "harmonic" || style === "degree" ? "刚才的音亮着，比一比" : "绿色是对的，红色是你点的"
        if (style === "degree")
            return "定调 I IV V I，然后一个音"
        if (style === "slots")
            return page.playing ? "听这五个音 ..." : "按顺序点卡片，把五个格子填满"
        if (style === "beats")
            return page.playing ? "先四下预备，再听一小节 ..." : "每一拍点一个卡片"
        return page.playing ? "听 ..." : "听好了，再点一个答案"
    }

    // What a card is called on its chip: its name, and what it says where there is room
    function cardLabel(k) {
        var style = page.levels[page.level].style
        var c = page.levels[page.level].cards[k]
        if (!c)
            return ""
        return style === "slots" || style === "beats" ? c[0] : c[0] + " " + c[1]
    }

    function streakNow() {
        return page.progress.length && page.progress[page.level] ? page.progress[page.level].streak : 0
    }

    function accuracy() {
        var p = page.progress[page.level]
        return p && p.total ? Math.round(100 * p.right / p.total) : 0
    }

    Component.onCompleted: {
        var names = [], i
        for (i = 0; i < page.levels.length; i++)
            names.push("ear_" + page.levels[i].id)
        names.push("settings")
        Kit.post("octave-db", JSON.stringify({get: names}), function(status, data) {
            var loaded = [], p
            for (i = 0; i < page.levels.length; i++) {
                p = data && data.ok ? data.values["ear_" + page.levels[i].id] : null
                loaded.push(p && p.unlocked >= page.levels[i].start ? p : page.fresh())
            }
            page.progress = loaded
            if (data && data.ok && data.values.settings && data.values.settings.naming)
                page.naming = data.values.settings.naming
            ask()
        })
    }

    Component.onDestruction: {
        Kit.post("octave-stop", '{"what":"play"}', function() {})
    }

    // The run says done in its state file; a run that was stopped never answers for the next
    Timer {
        id: check
        interval: 150
        onTriggered: {
            Kit.readState("octave-play", function(frame) {
                if (frame.done && frame.t0 === page.playT0)
                    page.playing = false
                else if (page.playing)
                    check.restart()
            }, function() { if (page.playing) check.restart() })
        }
    }

    // A wrong answer hears the question again
    Timer {
        id: again
        interval: 1500
        onTriggered: page.replay()
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header: back, the title, and the levels
    Item {
        id: header
        width: parent.width
        height: 28

        Rectangle {
            x: 6
            y: 3
            width: 52
            height: 22
            radius: 11
            color: backArea.pressed ? "#303a72" : "#1a214a"
            border.color: "#5b659e"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: "返回"
                font.pixelSize: 13
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                id: backArea
                anchors.fill: parent
                onClicked: page.leave()
            }
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "练耳"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Row {
            x: 118
            y: 4
            spacing: 4

            Repeater {
                model: page.levels

                Rectangle {
                    property int i: index
                    width: 36
                    height: 20
                    radius: 10
                    color: levelArea.pressed ? "#1f3a35" : "#111638"
                    border.color: index === page.level ? "#43d98a" : "#2a5a48"
                    border.width: index === page.level ? 2 : 1

                    Text {
                        anchors.centerIn: parent
                        text: modelData.zh
                        font.pixelSize: 11
                        font.bold: true
                        color: index === page.level ? "#43d98a" : "#8b94c8"
                    }

                    MouseArea {
                        id: levelArea
                        anchors.fill: parent
                        onClicked: page.useLevel(i)
                    }
                }
            }
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#38417a"
        }
    }

    // The stage: the keyboard from C4 to C6, a white key 15 px
    Repeater {
        model: page.question && page.levels[page.level].style !== "slots" && page.levels[page.level].style !== "beats" ? page.keyboard() : 0

        Rectangle {
            property var key: modelData
            property bool lit: page.phase === "reveal" && page.question && page.question.keys.indexOf(key[0]) >= 0
            x: 6 + key[2]
            y: 36
            width: key[3]
            height: key[1] === 1 ? 34 : 56
            radius: 2
            color: lit ? (page.wasRight ? "#43d98a" : "#ffd35e") : (key[1] === 1 ? "#1a214a" : "#dfe6ff")
            border.color: "#0a0d22"
            border.width: 1

            Text {
                visible: key[4]
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 1
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: page.noteName(key[0])
                font.pixelSize: 7
                color: "#0a0d22"
            }
        }
    }

    // 旋律 and 节奏: the slots, filled a card at a time. While the question
    // sounds, the slot (or the place in the bar) that is sounding lights up.
    Repeater {
        model: page.question && page.levels[page.level].style === "slots" ? 5 : 0

        Item {
            property int i: index
            // What the child put here, -1 while it is empty
            property int pick: page.fills.length > i ? page.fills[i] : -1
            property var truth: page.question && page.question.semis ? page.question.semis[i] : undefined
            property bool good: pick >= 0 && truth !== undefined && page.levels[page.level].cards[pick][2] === truth
            x: 10 + i * 40
            y: 38
            width: 34
            height: 44

            Rectangle {
                anchors.fill: parent
                radius: 6
                color: page.phase !== "reveal" ? (page.playing && page.cursorX === i ? "#2a3a6a" : "#111638") : (pick < 0 ? "#111638" : (good ? "#1f4a3a" : "#4a1f2a"))
                border.color: page.phase === "reveal" && pick >= 0 ? (good ? "#43d98a" : "#ff6b6b") : (page.playing && page.cursorX === i ? "#ffd35e" : "#3f4882")
                border.width: 1
            }

            Text {
                y: 4
                width: 34
                horizontalAlignment: Text.AlignHCenter
                text: pick >= 0 ? page.levels[page.level].cards[pick][0] : "?"
                font.pixelSize: 15
                font.bold: true
                color: pick >= 0 ? "#fff7df" : "#5b659e"
            }

            Text {
                visible: page.phase === "reveal" && !good
                y: 24
                width: 34
                horizontalAlignment: Text.AlignHCenter
                text: truth === undefined ? "" : degreeName(truth)
                font.pixelSize: 11
                color: "#43d98a"
            }
        }
    }

    // 节奏: four beats, each with the pattern the child picked
    Repeater {
        model: page.question && page.levels[page.level].style === "beats" ? 4 : 0

        Item {
            property int i: index
            property int pick: page.fills.length > i ? page.fills[i] : -1
            property var truth: page.question && page.question.beats ? page.question.beats[i] : -2
            property bool good: pick >= 0 && pick === truth
            property var onsets: pick >= 0 ? page.levels[page.level].cards[pick][2] : []
            x: 10 + i * 49
            y: 38
            width: 46
            height: 44

            Rectangle {
                anchors.fill: parent
                radius: 6
                color: page.phase !== "reveal" ? (page.playing && page.cursorX >= i && page.cursorX < i + 1 ? "#2a3a6a" : "#111638") : (pick < 0 ? "#111638" : (good ? "#1f4a3a" : "#4a1f2a"))
                border.color: page.phase === "reveal" && pick >= 0 ? (good ? "#43d98a" : "#ff6b6b") : "#3f4882"
                border.width: 1
            }

            // A rest shows as a short bar, a note as a dot where it falls in the beat
            Rectangle {
                visible: pick >= 0 && onsets.length > 0 && onsets[0] > 0
                x: 5
                y: 19
                width: 12
                height: 2
                radius: 1
                color: pick >= 0 && onsets.length === 0 ? "#8b94c8" : "#fff7df"
            }

            Text {
                visible: pick >= 0 && onsets.length === 0
                anchors.centerIn: parent
                text: "休"
                font.pixelSize: 14
                font.bold: true
                color: "#fff7df"
            }

            Repeater {
                model: onsets

                Rectangle {
                    x: 5 + modelData * 36 - 3
                    y: 19 - 3
                    width: 6
                    height: 6
                    radius: 3
                    color: "#fff7df"
                }
            }

            Text {
                y: 28
                width: 46
                horizontalAlignment: Text.AlignHCenter
                text: pick >= 0 ? page.levels[page.level].cards[pick][0] : "?"
                font.pixelSize: 9
                color: pick >= 0 ? "#dfe6ff" : "#5b659e"
            }
        }
    }

    // What a melody's true notes are called, so a wrong slot can show the right one
    function degreeName(semi) {
        var names = page.levels[page.level].cards
        for (var i = 0; i < names.length; i++)
            if (names[i][2] === semi % 12)
                return names[i][0]
        return "" + semi
    }

    // 旋律 and 节奏 answer with a picture: the contour of the melody above the
    // slots, or the true onsets of the bar on a line, with what was picked wrong
    Canvas {
        id: revealCanvas
        visible: page.phase === "reveal" && page.question && (page.levels[page.level].style === "slots" || page.levels[page.level].style === "beats")
        x: 6
        y: 32
        width: 204
        height: 64
        onPaint: {
            var ctx = getContext("2d")
            var lv = page.levels[page.level]
            ctx.clearRect(0, 0, width, height)
            if (!page.question)
                return
            if (lv.style === "slots") {
                // the faint tonic line, the contour, then the wrong picks in red
                var heightOf = function(semi) { return 61 - (semi + 5) * 1.9 }
                ctx.strokeStyle = "#3f4882"
                ctx.lineWidth = 1
                ctx.beginPath()
                ctx.moveTo(4, heightOf(0) + 0.5)
                ctx.lineTo(200, heightOf(0) + 0.5)
                ctx.stroke()
                ctx.strokeStyle = "#43d98a"
                ctx.lineWidth = 2
                ctx.beginPath()
                for (var i = 0; i < 5; i++) {
                    if (i === 0)
                        ctx.moveTo(21 + i * 40, heightOf(page.question.semis[i]))
                    else
                        ctx.lineTo(21 + i * 40, heightOf(page.question.semis[i]))
                }
                ctx.stroke()
                ctx.strokeStyle = "#ff6b6b"
                ctx.lineWidth = 1.5
                for (i = 0; i < page.fills.length; i++) {
                    if (lv.cards[page.fills[i]][2] === page.question.semis[i])
                        continue
                    ctx.beginPath()
                    ctx.arc(21 + i * 40, heightOf(lv.cards[page.fills[i]][2]), 5, 0, Math.PI * 2)
                    ctx.stroke()
                }
            } else {
                // 节奏: the true onsets on the line, the picks that were wrong above it
                ctx.strokeStyle = "#3f4882"
                ctx.lineWidth = 1
                ctx.beginPath()
                ctx.moveTo(4, 50.5)
                ctx.lineTo(200, 50.5)
                ctx.stroke()
                for (var b = 0; b < 4; b++) {
                    var truth = lv.cards[page.question.beats[b]][2]
                    for (var k = 0; k < truth.length; k++) {
                        ctx.fillStyle = "#43d98a"
                        ctx.beginPath()
                        ctx.arc(7 + (b + truth[k]) * 49, 50, 4, 0, Math.PI * 2)
                        ctx.fill()
                    }
                    var pick = b < page.fills.length ? page.fills[b] : -1
                    if (pick < 0 || pick === page.question.beats[b])
                        continue
                    var onsets = lv.cards[pick][2]
                    if (onsets.length === 0) {
                        // a rest where there was a note: a short red line over the beat
                        ctx.strokeStyle = "#ff6b6b"
                        ctx.lineWidth = 2
                        ctx.beginPath()
                        ctx.moveTo(9 + b * 49, 36)
                        ctx.lineTo(27 + b * 49, 36)
                        ctx.stroke()
                    }
                    for (k = 0; k < onsets.length; k++) {
                        if (truth.indexOf(onsets[k]) >= 0)
                            continue
                        ctx.strokeStyle = "#ff6b6b"
                        ctx.lineWidth = 1.5
                        ctx.beginPath()
                        ctx.arc(7 + (b + onsets[k]) * 49, 36, 4, 0, Math.PI * 2)
                        ctx.stroke()
                    }
                }
            }
        }
    }

    // While a melody or a bar sounds, a mark shows where the sound is
    Timer {
        id: clock
        interval: 40
        repeat: true
        running: page.playing && page.question !== null && (page.levels[page.level].style === "slots" || page.levels[page.level].style === "beats")
        onTriggered: {
            var t = (Date.now() - page.playT0 - page.latency) / 1000
            if (page.levels[page.level].style === "slots")
                page.cursorX = Math.floor(t / 0.55)
            else
                page.cursorX = (t - page.question.barAt) / page.question.beatLen
        }
    }

    Text {
        x: 6
        y: 100
        width: 200
        height: 14
        horizontalAlignment: Text.AlignHCenter
        elide: Text.ElideRight
        text: page.caption()
        font.pixelSize: 9
        color: "#8b94c8"
    }

    // The record: the last eight, the streak, the best, how many were right
    Row {
        x: 212
        y: 36
        spacing: 4

        Repeater {
            model: 8

            Rectangle {
                property var hist: page.progress.length > page.level && page.progress[page.level] ? page.progress[page.level].hist : []
                width: 8
                height: 8
                radius: 4
                color: index < hist.length ? (hist[index] === 1 ? "#43d98a" : "#ff6b6b") : "transparent"
                border.color: "#5b659e"
                border.width: 1
            }
        }
    }

    Text {
        x: 212
        y: 48
        width: 104
        text: "连对 " + streakNow() + "  最佳 " + (page.progress.length && page.progress[page.level] ? page.progress[page.level].best : 0) + "  " + page.accuracy() + "%"
        font.pixelSize: 10
        color: "#fff7df"
    }

    Text {
        x: 212
        y: 62
        width: 104
        text: !page.question ? "" : (page.unlockedNow ? "新卡片 " + page.card()[0] + " 打开了" : "卡片 " + page.progress[page.level].unlocked + " / " + page.levels[page.level].cards.length)
        font.pixelSize: 10
        color: "#43d98a"
    }

    Text {
        x: 212
        y: 76
        width: 104
        height: 18
        verticalAlignment: Text.AlignVCenter
        text: page.phase !== "reveal" || !page.question ? "" : (page.wasRight ? "答对了" : "是 " + page.cardLabel(page.question.card))
        font.pixelSize: 11
        font.bold: true
        color: page.wasRight ? "#43d98a" : "#ff8f8f"
        elide: Text.ElideRight
    }

    Rectangle {
        x: 212
        y: 98
        width: 50
        height: 20
        radius: 10
        color: replayArea.pressed ? "#1f3a35" : "#111638"
        border.color: "#43d98a"
        border.width: 1
        opacity: page.question && !page.playing ? 1 : 0.4

        Text {
            anchors.centerIn: parent
            text: "重放"
            font.pixelSize: 11
            font.bold: true
            color: "#43d98a"
        }

        MouseArea {
            id: replayArea
            anchors.fill: parent
            enabled: page.question !== null && !page.playing
            onClicked: page.replay()
        }
    }

    Rectangle {
        x: 266
        y: 98
        width: 50
        height: 20
        radius: 10
        color: nextArea.pressed ? "#d9d2b8" : "#fff7df"
        opacity: page.phase === "reveal" ? 1 : 0.4

        Text {
            anchors.centerIn: parent
            text: "下一题"
            font.pixelSize: 11
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: nextArea
            anchors.fill: parent
            enabled: page.phase === "reveal"
            onClicked: page.ask()
        }
    }

    // The keyboard the question is shown on: C4 to C6, and C3 to C5 for the chords.
    // midi, black?, x, width, the name on the white C keys
    function keyboard() {
        var from = page.levels[page.level].style === "harmonic" ? 48 : 60
        var out = [], whites = 0, m, pc, w, x = 0
        for (m = from; m <= from + 24; m++) {
            pc = m % 12
            if (pc !== 1 && pc !== 3 && pc !== 6 && pc !== 8 && pc !== 10)
                whites++
        }
        w = 200 / whites
        for (m = from; m <= from + 24; m++) {
            pc = m % 12
            if (pc === 1 || pc === 3 || pc === 6 || pc === 8 || pc === 10)
                out.push([m, 1, x - w * 0.3, w * 0.6, false])
            else {
                out.push([m, 0, x, w - 1, pc === 0])
                x += w
            }
        }
        return out
    }

    // The cards: the open ones lit, in rows of six
    Grid {
        x: 4
        y: 116
        columns: 6
        spacing: 2

        Repeater {
            model: page.question ? page.levels[page.level].cards.length : 0

            Rectangle {
                property int k: index
                property bool open: k < page.progress[page.level].unlocked
                width: 51
                height: 16
                radius: 8
                color: !open ? "#0d1230" : (cardArea.pressed ? "#1f3a35" : (page.phase === "reveal" && k === page.question.card ? "#2a4a3a" : "#111638"))
                border.color: !open ? "#252b52" : (page.phase === "ask" ? "#43d98a" : (k === page.question.card ? "#43d98a" : "#2a5a48"))
                border.width: page.phase === "reveal" && k === page.question.card ? 2 : 1

                Text {
                    anchors.centerIn: parent
                    text: open ? page.cardLabel(k) : "锁"
                    font.pixelSize: 9
                    font.bold: true
                    color: !open ? "#3f4882" : (page.phase === "reveal" && k === page.question.card ? "#43d98a" : "#fff7df")
                }

                MouseArea {
                    id: cardArea
                    anchors.fill: parent
                    enabled: open && page.phase === "ask" && !page.playing
                    onClicked: page.answer(k)
                }
            }
        }
    }

    // The hint row: a word a role, value cyan, mode green, action white
    Row {
        y: 156
        anchors.horizontalCenter: parent.horizontalCenter
        spacing: 18

        Text {
            text: "听"
            font.pixelSize: 10
            color: "#35d6ff"
        }
        Text {
            text: "级别"
            font.pixelSize: 10
            color: "#43d98a"
        }
        Text {
            text: "点卡片作答"
            font.pixelSize: 10
            color: "#fff7df"
        }
    }
}
