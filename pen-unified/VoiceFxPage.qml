// VoiceFxPage.qml: 百变声灵, the voice changer of the music room. One button
// records up to 7 s of the child's voice; voicefx_once.sh renders the take into
// thirteen voices and plays the one selected, so a tap on the strip switches
// the voice. The page keeps the state machine of
// docs/research/plays/voicefx.md 3.2. How loud or long a take is, and which
// voices are rendered, is the pen's to say: the page reads it from vfx.json.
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
    // The room's pages all take one; the voice changer opens the same way every time.
    property string startMode: ""

    // The thirteen characters of the design, 4.1: id, name, accent, the colour
    // of each letter of the grid, the 16 rows of its 16x16 grid ("." shows what
    // is behind), and its one line. 原声 has no grid: the page draws a circle.
    readonly property var cast: [
        { "id": 1, "name": "原声", "accent": "#8b94c8",
          "pal": {},
          "rows": [],
          "line": "先听听自己本来的声音" },
        { "id": 2, "name": "尖尖鼠", "accent": "#ffb347",
          "pal": { "a": "#ffb347", "b": "#7a4314", "c": "#ffe9c9", "d": "#33200c", "e": "#f7a6b4" },
          "rows": [
              "................",
              "..bbb......bbb..",
              ".baeb......beab.",
              ".baaab....baaab.",
              ".baaaaaaaaaaaab.",
              "baaaaaaaaaaaaaab",
              "baaddaaaaaaddaab",
              "baaddaaaaaaddaab",
              "baaaaccddccaaaab",
              "baaaaccccccaaaab",
              "baaaeaaaaaaeaaab",
              ".baaaaaaaaaaaab.",
              "..bbbaaaaabbb...",
              "....bbbbbbbb....",
              "................",
              "................"
          ],
          "line": "“吱吱！听我说话呀”" },
        { "id": 3, "name": "嘎吱鸭", "accent": "#ffd93d",
          "pal": { "a": "#ffd93d", "b": "#8a6a10", "c": "#ff8c3a", "d": "#3a2a10" },
          "rows": [
              "................",
              ".....bbbbbb.....",
              "...bbaaaaaabb...",
              "..baaaaaaaaaab..",
              "..baadaaaadaab..",
              "..baaaaaaaaaab..",
              "..baaccccccaab..",
              ".bbccccccccccbb.",
              ".bbccccccccccbb.",
              "..bbaaaaaaaabb..",
              "...baaaaaaaab...",
              "....bbaaaabb....",
              "......baab......",
              ".......bb.......",
              "................",
              "................"
          ],
          "line": "“嘎嘎嘎，像小鸭子”" },
        // The design draws this one's mouth with a c it gives no colour: here the body's colour, pale.
        { "id": 4, "name": "星尘来客", "accent": "#7cffb2",
          "pal": { "a": "#7cffb2", "b": "#14532e", "c": "#d6ffe8", "d": "#0c1a12", "e": "#ffd35e" },
          "rows": [
              "...e........e...",
              "...b........b...",
              "....b......b....",
              "..bbbbbbbbbbbb..",
              ".baaaaaaaaaaaab.",
              "baaaaaaaaaaaaaab",
              "badddaaaaaadddab",
              "badddaaaaaadddab",
              "baaaaaaaaaaaaaab",
              ".baaaacddcaaaab.",
              "..baaaaaaaaaab..",
              "...baaaaaaaab...",
              "....bbaaaabb....",
              "......baab......",
              ".......bb.......",
              "................"
          ],
          "line": "“滴沥……我来自星星”" },
        { "id": 5, "name": "铜齿傀儡", "accent": "#7fd6ff",
          "pal": { "a": "#d98f4e", "b": "#5a3212", "c": "#2a1a08", "d": "#7fd6ff", "e": "#f2c084" },
          "rows": [
              ".......dd.......",
              ".......bb.......",
              "..bbbbbbbbbbbb..",
              "..baaeaaaaeaab..",
              "..baaaaaaaaaab..",
              "..baaddaaddaab..",
              "..baaddaaddaab..",
              "..baaaaaaaaaab..",
              "..baaccccccaab..",
              "..baaccccccaab..",
              "..baaaaaaaaaab..",
              "..bbbbbbbbbbbb..",
              "......baab......",
              "...baaaaaaaab...",
              "..baaaaaaaaaab..",
              "..bbbbbbbbbbbb.."
          ],
          "line": "“机器人正在读你的话”" },
        { "id": 6, "name": "唱诗精灵", "accent": "#ffd35e",
          "pal": { "a": "#ffd35e", "b": "#7a5210", "c": "#fff7df", "d": "#3a2a10" },
          "rows": [
              "......cccc......",
              "....bbbbbbbb....",
              "...baaaaaaaab...",
              "..baaaaaaaaaab..",
              "..baccccccccab..",
              "..bacdcccdccab..",
              "..bacccddcccab..",
              "..bacccddcccab..",
              "..baccccccccab..",
              "...baaaaaaaab...",
              "..baaaaaaaaaab..",
              "..baaaaaaaaaab..",
              ".baaaaaaaaaaaab.",
              ".baaaaaaaaaaaab.",
              ".bbbbbbbbbbbbbb.",
              "................"
          ],
          "line": "“我们一起唱歌吧”" },
        { "id": 7, "name": "回声仙子", "accent": "#b39ddb",
          "pal": { "a": "#b39ddb", "b": "#3a2c5c", "d": "#241a3e", "e": "#8b94c8" },
          "rows": [
              "..e..........e..",
              ".e............e.",
              "....baaaaaab....",
              "...baaaaaaaab...",
              "..baadaaaadaab..",
              "..baaaaaaaaaab..",
              "eebaaaaaaaaaabbe",
              ".ebaaaaaaaaaabe.",
              "..baaaaaaaaaab..",
              "..baaaaddaaaab..",
              "...baaaaaaaab...",
              "....bbaaaabb....",
              "......baab......",
              ".....b....b.....",
              "................",
              "................"
          ],
          "line": "“山谷把你的话送回来”" },
        { "id": 8, "name": "小雾灵", "accent": "#dfe6ff",
          "pal": { "a": "#dfe6ff", "b": "#6b74a8", "c": "#f7f9ff", "d": "#333c68" },
          "rows": [
              "................",
              "....bbbbbbbb....",
              "..bbaaaaaaaabb..",
              ".bacaaaaaaaaaab.",
              ".baaaaaaaaaaaab.",
              "baaddaaaaaaddaab",
              "baaddaaaaaaddaab",
              "baaaaaaaaaaaaaab",
              "baaaaaaddaaaaaab",
              "baaaaaaaaaaaaaab",
              "baaaaaaaaaaaaaab",
              ".baaaaaaaaaaaab.",
              ".baabbaaaabbaab.",
              ".b..b....b....b.",
              "................",
              "................"
          ],
          "line": "“呼……轻轻地飘”" },
        { "id": 9, "name": "深湖水妖", "accent": "#4fc3f7",
          "pal": { "a": "#4fc3f7", "b": "#123a5c", "c": "#bfeaff", "d": "#0c1a26", "e": "#1b6fa8" },
          "rows": [
              "..c....c........",
              "......eee.......",
              "....bbbebbb.....",
              "..bbaaaaaabb....",
              ".baaaaaaaaaab...",
              ".baadaaaadaab...",
              ".baaaaaaaaaab...",
              ".baaccccccaab...",
              ".baaaddddaaab...",
              ".baaaaaaaaaab...",
              "..bbaaaaaabb....",
              "....bbaabb......",
              ".....baab.......",
              "................",
              "................",
              "................"
          ],
          "line": "“咕噜咕噜，水底在说话”" },
        { "id": 10, "name": "摇摇酒仙", "accent": "#ff9d6b",
          "pal": { "a": "#ff9d6b", "b": "#5c2313", "d": "#2b1208", "e": "#c93a5c" },
          "rows": [
              "................",
              "....bbbbbbbb....",
              "..bbaaaaaaaabb..",
              ".baaaaaaaaaaaab.",
              "baabbdaaaaaabbab",
              "baaaadaaaaaadaab",
              "baaaeeaaaaeeaaab",
              "baaaaaaaaaaaaaab",
              "baaaaabbbaaaaaab",
              ".baaaaaaaaaaaab.",
              "..baaaaaaaaaab..",
              "...baaaaaaaab...",
              "....bbaaaabb....",
              "......baab......",
              ".......bb.......",
              "................"
          ],
          "line": "“晃晃悠悠说不清楚”" },
        { "id": 11, "name": "古董喇叭", "accent": "#c9a56a",
          "pal": { "a": "#c9a56a", "b": "#6e4d20", "c": "#f2e3bd", "d": "#3a2a10", "e": "#9c7c42" },
          "rows": [
              "................",
              "....bbbbbbbb....",
              "...baaaaaaaab...",
              "..baeeeeeeeeab..",
              "..baecccccceab..",
              "..baecddddceab..",
              "..baecddddceab..",
              "..baecccccceab..",
              "..baeeeeeeeeab..",
              "...baaaaaaaab...",
              "....bbbbbbbb....",
              ".......bb.......",
              ".......bb.......",
              "....bbbbbbbb....",
              "................",
              "................"
          ],
          "line": "“喂喂喂，听得见吗”" },
        { "id": 12, "name": "逆音小妖", "accent": "#ff7ab8",
          "pal": { "a": "#ff7ab8", "b": "#6b1438", "c": "#ffd35e", "d": "#33102a" },
          "rows": [
              ".b..........b...",
              ".bb........bb...",
              "..bb......bb....",
              "...bbbbbbbbbb...",
              "..baaaaaaaaaab..",
              "..badbaaaabdab..",
              "..baaaaaaaaaab..",
              "..baaccddccaab..",
              "..baaaaaaaaaab..",
              "...baaaaaaaab...",
              "....bbaaaabb....",
              "......baab......",
              ".......bb.......",
              "................",
              "................",
              "................"
          ],
          "line": "“把你的话倒着说”" },
        { "id": 13, "name": "岩壳魔像", "accent": "#9a86e8",
          "pal": { "a": "#9a94d6", "b": "#2c2547", "c": "#575094", "d": "#ffd35e" },
          "rows": [
              "................",
              "....bbbbbbbb....",
              "...baaaaaaaab...",
              "..baaaaaaaaaab..",
              "..baddaaaaddab..",
              "..baddaaaaddab..",
              "..baaaaaaaaaab..",
              "..bacaaaaaacab..",
              "..baccaaaaacab..",
              "..bacaaaaaaaab..",
              "...bbaaaaaabb...",
              "..bbbbbbbbbbbb..",
              ".baaaaaaaaaaaab.",
              "baaacaaaaacaaaab",
              "baaaaaaaaaaaaaab",
              ".bbbbbbbbbbbbbb."
          ],
          "line": "“……轰隆隆……”" },
    ]

    // intro | idle | recording | render | playing | paused | ended (the design, 3.2)
    property string mode: "intro"
    property int who: 1 // the character picked on the strip, and the voice that plays
    property real level: 0 // the peak of the take's last 200 ms, 0 to 1, while it records
    property real dur: 0 // seconds of the voice that plays
    property real pos: 0 // seconds of it the page's own clock has seen
    property int secsLeft: 7 // seconds of the cap still to record
    property var have: [] // the ids whose voices the pen has rendered
    property bool pending: false // a verb is at the pen and has not answered
    property bool held: false // the hold on the button fired, so its release is no tap
    property bool live: false // something the pen is doing is worth watching
    property bool asking: false // a read of the state is on its way
    property string note: "" // one line for when a verb could not do what was asked

    readonly property var hero: cast[who - 1]
    readonly property int lit: Math.max(0, Math.min(12, Math.round(level * 12)))
    readonly property real fraction: dur > 0 ? Math.min(1, pos / dur) : 0
    readonly property bool hasTake: mode === "playing" || mode === "paused" || mode === "ended"
    // Worth watching: a take playing, held, or over while voices are still being rendered.
    readonly property bool watching: hasTake && (mode !== "ended" || have.length < cast.length)

    Component.onDestruction: Kit.post("vfx-cleanup", "", function() {})

    // One verb through the hook. after() gets its answer, whatever came back.
    function send(verb, body, after) {
        pending = true
        Kit.post(verb, body, function(status, data) {
            pending = false
            if (status !== 200 || !data)
                data = { "ok": false, "error": "no_answer" }
            after(data)
        })
    }

    // A verb could not do it: say why, and ask the pen where things stand.
    function fail(data) {
        var why = {
            "no_answer": "没有连上，请再试一次",
            "no_mic": "麦克风没有打开，请再试一次",
            "no_speech": "没有听清，请再说一遍",
            "not_ready": "这个声音还没变好，等一等再点",
            "no_speaker": "喇叭正忙，请再试一次",
            "not_playing": "声音已经放完了"
        }
        note = why[data.error] || "魔法失败了，请再试一次"
        Kit.readState("vfx", function(frame) { resync(frame) }, function() { toIdle("") })
    }

    function resync(frame) {
        have = frame.have || []
        if (frame.state === "idle") {
            toIdle("")
        } else if (frame.state === "ended") {
            endPlay()
        } else if (frame.state === "playing" || frame.state === "paused") {
            if (dur <= 0 && frame.dur > 0)
                dur = frame.dur
            mode = frame.state
            if (mode === "paused")
                progress.stop()
            else
                progress.restart()
            syncPoll()
        }
    }

    function toIdle(message) {
        cap.stop()
        tick.stop()
        progress.stop()
        level = 0
        pos = 0
        dur = 0
        have = []
        mode = "idle"
        if (message !== "")
            note = message
        syncPoll()
    }

    function enterIdle() {
        // A tap that skipped the title may have started a take before the timer came.
        if (mode === "intro")
            mode = "idle"
    }

    function skipIntro() {
        if (mode !== "intro")
            return
        introFade.stop()
        intro.opacity = 0
        enterIdle()
    }

    // IDLE, a tap on the button: a new take, for the character on the strip.
    function startTake() {
        note = ""
        level = 0
        send("vfx-start", "" + who, function(data) {
            if (!data.ok) {
                fail(data)
            } else {
                secsLeft = 7
                have = []
                mode = "recording"
                cap.restart()
                tick.restart()
                syncPoll()
            }
        })
    }

    // RECORDING, a tap on the button or the cap reached: the pen renders and plays.
    function stopTake() {
        cap.stop()
        tick.stop()
        level = 0
        mode = "render"
        syncPoll()
        send("vfx-stop", "", function(data) {
            if (data.ok)
                startPlaying(data.char, data.dur)
            else
                fail(data)
        })
    }

    // PLAYING, PAUSED or ENDED, a tap on a cell: the same take in that voice.
    function switchVoice(i) {
        note = ""
        progress.stop()
        mode = "render"
        syncPoll()
        send("vfx-play", "" + i, function(data) {
            if (data.ok)
                startPlaying(data.char, data.dur)
            else
                fail(data)
        })
    }

    function startPlaying(i, seconds) {
        if (i >= 1 && i <= cast.length)
            who = i
        if (have.indexOf(who) < 0)
            have = have.concat(who)
        dur = seconds > 0 ? seconds : 0
        pos = 0
        mode = "playing"
        syncPoll()
        progress.restart()
    }

    function endPlay() {
        progress.stop()
        pos = dur
        mode = "ended"
        syncPoll()
    }

    // A tap on the button is whatever its label says there.
    function tapButton() {
        if (pending)
            return
        if (mode === "idle") {
            startTake()
        } else if (mode === "recording") {
            stopTake()
        } else if (mode === "playing") {
            mode = "paused"
            progress.stop()
            send("vfx-pause", "", function(data) {
                if (!data.ok)
                    fail(data)
            })
        } else if (mode === "paused") {
            mode = "playing"
            progress.restart()
            send("vfx-resume", "", function(data) {
                if (!data.ok)
                    fail(data)
            })
        } else if (mode === "ended") {
            switchVoice(who)
        }
    }

    // A tap on the strip picks a character; with a take in hand, it is heard in it.
    function tapCell(i) {
        if (pending)
            return
        note = ""
        if (mode === "idle") {
            who = i
        } else if (hasTake && !(mode === "playing" && i === who)) {
            switchVoice(i)
        }
    }

    // The hold on the button with a take in hand: the take is thrown away.
    function discard() {
        progress.stop()
        send("vfx-discard", "", function(data) {
            toIdle(data.ok ? "已丢弃" : "没有丢掉，请再按一次")
        })
    }

    function buttonLabel() {
        if (mode === "recording")
            return "停下（还剩 " + secsLeft + " 秒）"
        if (mode === "render")
            return "魔法中..."
        if (mode === "playing")
            return "暂停"
        if (mode === "paused")
            return "继续"
        if (mode === "ended")
            return "再放一遍"
        return "按下变声"
    }

    // What the pen says while the page watches: the level of the take, the
    // voices rendered since, the end of the playback (the player has stopped).
    function follow(frame) {
        if (frame.have)
            have = frame.have
        if (mode === "recording" && frame.state === "recording")
            level = frame.level > 0 ? frame.level : 0
        else if ((mode === "playing" || mode === "paused") && frame.state === "ended")
            endPlay()
    }

    function watch() {
        if (pending || asking)
            return
        asking = true
        Kit.readState("vfx", function(frame) {
            asking = false
            follow(frame)
        }, function() {
            asking = false
        })
    }

    // The poll runs only while something moves: eight times a second for the
    // level, slower while a take plays and voices are still being rendered,
    // and never at rest.
    function syncPoll() {
        if (mode === "recording" || watching) {
            poll.interval = mode === "recording" ? 120 : 400
            live = true
            poll.restart()
        } else {
            live = false
        }
    }

    // The button: the character's accent, warm red while it records, and the
    // panel's own colour while the pen works or the voice is held.
    function buttonFill() {
        if (mode === "recording")
            return "#c8362e"
        if (mode === "render" || mode === "paused")
            return "#1f2756"
        return hero.accent
    }

    function buttonInk() {
        if (mode === "recording")
            return "#fff7df"
        if (mode === "render" || mode === "paused")
            return hero.accent
        return "#0a0d22"
    }

    function isReady(i) {
        return have.indexOf(i) >= 0
    }

    // A grid as runs: [x, y, width, letter] for each stretch of one colour in
    // one row. Each is one Rectangle.
    function runs(rows) {
        var out = []
        for (var y = 0; y < rows.length; y++) {
            var row = rows[y]
            var x = 0
            while (x < row.length) {
                var c = row.charAt(x)
                var end = x + 1
                while (end < row.length && row.charAt(end) === c)
                    end++
                if (c !== ".")
                    out.push([x, y, end - x, c])
                x = end
            }
        }
        return out
    }

    Timer {
        id: poll

        interval: 120
        repeat: true
        running: page.visible && page.live
        onTriggered: page.watch()
    }

    // The countdown on the button, once a second of the take.
    Timer {
        id: tick

        interval: 1000
        repeat: true
        onTriggered: page.secsLeft = Math.max(0, page.secsLeft - 1)
    }

    // Seven seconds is all a take can be: then the pen has it, tap or no tap.
    Timer {
        id: cap

        interval: 7000
        onTriggered: page.stopTake()
    }

    // Where the voice is, by the page's own clock: the pen keeps no position.
    // The end is the pen's to say, in a frame that reads "ended". The clock only
    // ends a playback two seconds past its length, on a pen whose state is not read.
    Timer {
        id: progress

        interval: 100
        repeat: true
        onTriggered: {
            page.pos = page.pos + 0.1
            if (page.dur > 0 && page.pos >= page.dur + 2)
                page.endPlay()
        }
    }

    // The hold on the button: started by a press with a take in hand, stopped
    // by the release or a cancel; 600 ms is a discard.
    Timer {
        id: hold

        interval: 600
        onTriggered: {
            page.held = true
            page.discard()
        }
    }

    Timer {
        interval: 1200
        running: true
        onTriggered: page.enterIdle()
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header
    Item {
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
                onClicked: {
                    Kit.post("vfx-cleanup", "", function() {})
                    PenSettings.pageStack.pop()
                }
            }
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "声音魔法屋"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#38417a"
        }
    }

    // The selected character: its sprite at 4 px a cell, its name and line.
    Rectangle {
        x: 6
        y: 29
        width: 308
        height: 68
        radius: 8
        color: "#111638"
        border.width: 1
        border.color: hero.accent

        Repeater {
            model: page.runs(hero.rows)

            Rectangle {
                readonly property var run: modelData

                x: 1 + run[0] * 4
                y: 2 + run[1] * 4
                width: run[2] * 4
                height: 4
                color: hero.pal[run[3]]
            }
        }

        // 原声 has no sprite: a plain circle.
        Rectangle {
            visible: hero.rows.length === 0

            x: 13
            y: 14
            width: 40
            height: 40
            radius: 20
            color: "transparent"
            border.width: 2
            border.color: hero.accent

            Text {
                anchors.centerIn: parent
                text: "自己"
                font.pixelSize: 12
                font.bold: true
                color: hero.accent
            }
        }

        Text {
            x: 72
            y: 5
            text: hero.name
            font.pixelSize: 16
            font.bold: true
            color: hero.accent
        }

        Text {
            x: 72
            y: 30
            width: 226
            height: 32
            text: note !== "" ? note : hero.line
            font.pixelSize: 12
            color: note !== "" ? "#ffd35e" : "#fff7df"
            wrapMode: Text.Wrap
            elide: Text.ElideRight
        }
    }

    // The strip. A run of one colour in one row is one Rectangle, a pixel a
    // cell: Rectangles and not a Canvas, because they draw on every Qt Quick
    // backend, the pen's off-screen renderer included.
    Row {
        x: 11
        y: 100
        spacing: 1

        Repeater {
            model: page.cast

            Item {
                readonly property var face: modelData

                width: 22
                height: 24

                Rectangle {
                    anchors.fill: parent
                    radius: 4
                    color: "#111638"
                    border.width: index + 1 === page.who ? 2 : 1
                    border.color: index + 1 === page.who ? face.accent : "#3f4882"
                }

                Repeater {
                    model: page.runs(face.rows)

                    Rectangle {
                        readonly property var run: modelData

                        x: 3 + run[0]
                        y: 4 + run[1]
                        width: run[2]
                        height: 1
                        color: face.pal[run[3]]
                    }
                }

                Rectangle {
                    visible: face.rows.length === 0

                    x: 6
                    y: 7
                    width: 10
                    height: 10
                    radius: 5
                    color: "transparent"
                    border.width: 2
                    border.color: face.accent
                }

                // Dimmed: the strip while a take records, a cell until its voice is rendered.
                Rectangle {
                    anchors.fill: parent
                    radius: 4
                    color: "#080c24"
                    opacity: 0.6
                    visible: page.mode === "recording" || (page.hasTake && !page.isReady(index + 1))
                }

                MouseArea {
                    anchors.fill: parent
                    enabled: !page.pending && (page.mode === "idle" || page.hasTake)
                    onClicked: page.tapCell(index + 1)
                }
            }
        }
    }

    // The one button: its label says what a tap does there.
    Rectangle {
        x: 6
        y: 127
        width: 216
        height: 38
        radius: 19
        opacity: buttonArea.pressed || page.pending ? 0.8 : 1
        color: page.buttonFill()
        border.width: page.mode === "recording" ? 2 : 1
        border.color: page.mode === "recording" ? "#fff7df" : page.hero.accent

        Text {
            id: label

            anchors.centerIn: parent
            text: page.buttonLabel()
            font.pixelSize: 15
            font.bold: true
            color: page.buttonInk()

            // RENDER: a slow blink of the opacity, and nothing else moves.
            SequentialAnimation on opacity {
                id: blink

                running: page.mode === "render"
                loops: Animation.Infinite

                NumberAnimation {
                    from: 1.0
                    to: 0.3
                    duration: 450
                    easing.type: Easing.InOutQuad
                }
                NumberAnimation {
                    from: 0.3
                    to: 1.0
                    duration: 450
                    easing.type: Easing.InOutQuad
                }
                onRunningChanged: {
                    if (!running)
                        label.opacity = 1
                }
            }
        }

        MouseArea {
            id: buttonArea

            anchors.fill: parent
            enabled: !page.pending && page.mode !== "intro" && page.mode !== "render"

            onPressed: {
                page.held = false
                if (page.hasTake)
                    hold.restart()
            }
            onReleased: {
                hold.stop()
                if (!page.held)
                    page.tapButton()
                page.held = false
            }
            onCanceled: {
                hold.stop()
                page.held = false
            }
        }
    }

    // Beside the button: the level of the take while it records, twelve bars
    // that are grey at rest; the progress of the voice while one plays.
    Item {
        x: 228
        y: 127
        width: 86
        height: 38

        Row {
            id: meter

            anchors.centerIn: parent
            spacing: 2
            visible: page.mode === "intro" || page.mode === "idle" || page.mode === "recording"

            Repeater {
                model: 12

                Rectangle {
                    width: 5
                    height: 22
                    radius: 2
                    color: index < page.lit ? "#ff5a4e"
                           : (page.mode === "recording" ? "#5c1c26" : "#3a4378")
                }
            }
        }

        Item {
            anchors.fill: parent
            visible: !meter.visible

            Rectangle {
                x: 4
                y: 8
                width: 78
                height: 10
                radius: 5
                color: "#1a214a"
                border.width: 1
                border.color: page.hero.accent
            }

            // The fill is the whole track scaled from its left edge: a transform, nothing else.
            Rectangle {
                x: 5
                y: 9
                width: 76
                height: 8
                radius: 4
                color: page.hero.accent
                transform: Scale {
                    origin.x: 0
                    xScale: page.fraction
                }
            }

            Text {
                x: 4
                y: 21
                width: 78
                horizontalAlignment: Text.AlignHCenter
                text: "长按丢弃"
                font.pixelSize: 10
                color: "#8b94c8"
            }
        }
    }

    // The title, for a moment: it fades by opacity alone, and a tap skips it.
    Rectangle {
        id: intro

        anchors.fill: parent
        color: "#080c24"
        visible: opacity > 0

        Text {
            anchors.centerIn: parent
            anchors.verticalCenterOffset: -8
            text: "声音魔法屋"
            font.pixelSize: 26
            font.bold: true
            color: "#ffd35e"
            style: Text.Outline
            styleColor: "#0a0d22"
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.verticalCenter: parent.verticalCenter
            anchors.verticalCenterOffset: 18
            text: "录一句话，让小精灵替你说"
            font.pixelSize: 12
            color: "#ffe9ad"
        }

        SequentialAnimation on opacity {
            id: introFade

            running: true

            PauseAnimation { duration: 400 }
            NumberAnimation {
                from: 1
                to: 0
                duration: 800
                easing.type: Easing.InOutQuad
            }
        }

        MouseArea {
            anchors.fill: parent
            onClicked: page.skipIntro()
        }
    }
}
