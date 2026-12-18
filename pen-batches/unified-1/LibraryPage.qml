// LibraryPage.qml: 我的音乐 inside /oem/bin/dicpen. What plays, the four
// controls, the three modes, the way in for the songs, and the list under
// 歌单. Nothing here owns the sound: every tap is a verb of pen_cmd.sh
// (lib_once.sh), and player-state.json, read once a second, says what plays
// (docs/research/music.md, section 7).
//
//   lib-list [first]   the tracks, in the order they were added, whatever the mode
//   lib-state          phase idle | playing | paused | stopped | failed, id, pos, total
//   lib-play <id> [pos], lib-pause, lib-resume, lib-stop, lib-seek <±s>, lib-step <±1>
//   lib-mode <list|one|shuffle>
//   lib-share-on | lib-share-off   the recorder's server, with this library's folder
//
// A song silenced before its end (the pen's own sounds end aplay) is shown
// as 停了 with its place, and the big button goes on from there. Leaving the
// page does not stop the music.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

import "PenKit.js" as Kit

Item {
    id: page

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: !page.shareOn
    property bool hideStockStatusBar: true

    // What radio-state.json's sibling says, as the helper last wrote it.
    property string phase: "idle"
    property string trackId: ""
    property int pos: 0
    property int total: 0
    property int bitrate: 0
    property string note: ""
    property bool shareOn: false
    property string shareUrl: ""
    property string shareError: ""
    property string mode: "list"
    // The track's names: the list is asked for the one that plays.
    property string title: ""
    property string artist: ""
    property int place: 0
    property int count: 0
    property bool polling: false

    // The hit boxes (x, y, width, height) on 320×170: everything a child taps
    // is 44 high or more, though its mark is smaller.
    readonly property var controls: [
        // x, width, what a tap does: 0 the track before, 1 the track after,
        // 2 play or pause (the big one), 3 stop, 4 back ten seconds, 5 on ten
        ["‹",   0,   44, 0],
        ["›",   276, 44, 1],
        ["",    28,  64, 2],
        ["",    108, 44, 3],
        ["",    172, 44, 4],
        ["",    248, 44, 5]
    ]
    readonly property var words: [
        // label, x, what a tap does: 0 the list, 1..3 a mode, 4 the road in
        ["歌单", 8,   0],
        ["顺序", 69,  1],
        ["单曲", 130, 2],
        ["随机", 191, 3],
        ["传歌", 252, 4]
    ]

    function applyState(s) {
        if (!s || !s.phase)
            return
        page.phase = s.phase
        page.trackId = s.id ? s.id : ""
        page.pos = s.pos > 0 ? s.pos : 0
        page.total = s.total > 0 ? s.total : 0
        page.bitrate = s.bitrate > 0 ? s.bitrate : 0
        // the names of the track that plays, once a second at most
        if (page.trackId !== "" && page.title === "" && !page.polling)
            page.names()
    }

    function refresh() {
        Kit.readState("player-state", function(frame) { page.applyState(frame) }, function() {
            page.phase = "idle"
            page.trackId = ""
        })
    }

    function names() {
        // The list is twenty a page; the track that plays is looked for in the
        // first pages until it is found.
        page.polling = true
        var look = function(first) {
            Kit.post("lib-list", "" + first, function(status, data) {
                if (status !== 200 || !data || !data.ok) {
                    page.polling = false
                    return
                }
                page.mode = data.mode ? data.mode : page.mode
                page.count = data.count ? data.count : 0
                var i
                for (i = 0; i < data.tracks.length; i++) {
                    if (data.tracks[i].id === page.trackId) {
                        page.title = data.tracks[i].title
                        page.artist = data.tracks[i].artist
                        page.place = data.tracks[i].n
                        page.polling = false
                        return
                    }
                }
                var last = data.tracks.length ? data.tracks[data.tracks.length - 1].n : 0
                if (last < data.count && first < 200)
                    look(last + 1)
                else
                    page.polling = false
            })
        }
        look(1)
    }

    function act(kind) {
        if (kind === 0 || kind === 1)
            Kit.post("lib-step", kind === 0 ? "-1" : "+1", function(status, data) {
                if (status === 200 && data && data.ok) {
                    page.title = ""
                    page.refresh()
                } else {
                    page.note = "笔里还没有歌"
                    noteTimer.restart()
                }
            })
        else if (kind === 2)
            Kit.post("lib-play", page.trackId, function(status, data) {
                if (status === 200 && data && data.ok)
                    page.refresh()
                else if (status === 200 && data && data.error === "not_playing")
                    page.note = "笔里还没有歌"
                else if (status === 200 && data && data.error)
                    page.note = "播不了这首歌"
                if (page.note !== "")
                    noteTimer.restart()
            })
        else if (kind === 3)
            Kit.post("lib-stop", "", function() { page.title = ""; page.refresh() })
        else if (kind === 4 || kind === 5)
            Kit.post("lib-seek", kind === 4 ? "-10" : "+10", function() { page.refresh() })
    }

    function press() {
        // The big button: play, or pause while a song sounds.
        if (page.phase === "playing")
            Kit.post("lib-pause", "", function() { page.refresh() })
        else
            page.act(2)
    }

    function actWord(kind) {
        if (kind === 0) {
            PenSettings.pageStack.push(Qt.resolvedUrl("TrackListPage.qml"))
        } else if (kind >= 1 && kind <= 3) {
            var m = ["list", "one", "shuffle"][kind - 1]
            Kit.post("lib-mode", m, function() { page.mode = m })
        } else {
            page.toggleShare()
        }
    }

    function toggleShare() {
        page.callShare(page.shareOn ? "lib-share-off" : "lib-share-on")
    }

    function callShare(verb) {
        Kit.post(verb, "", function(status, data) {
            if (status === 200 && data && data.ok && data.share) {
                page.shareOn = data.share.on === true
                page.shareUrl = data.share.url ? data.share.url : ""
                page.shareError = data.share.error ? data.share.error : ""
                if (page.shareOn)
                    page.slidePopEnabled = false
            } else {
                // A refusal is said, in the line under the bar: a tap that does
                // nothing is what the owner met on 2026-12-18.
                page.shareOn = false
                page.shareUrl = ""
                page.shareError = data && data.error ? data.error : "no_server"
                page.note = data && data.error === "no_wifi"
                        ? "笔没有连 Wi-Fi，先连上再传歌"
                        : (data && data.error === "no_server"
                           ? "笔上还没有传输功能" : "传歌没有开始，请再试一次")
                noteTimer.restart()
            }
        })
    }

    function goBack() {
        PenSettings.pageStack.pop()
    }

    function two(n) {
        return (n < 10 ? "0" : "") + n
    }

    // The place in time. The helper counts frames; a second is 38.28 of them at
    // 44.1 kHz, the rate every song uploaded so far has (16 kHz at 24 kbps and
    // 22.05 kHz at 64 kbps give 24 and 38.55: the clock is a little off there).
    property string timeText: {
        var fps = 38.28
        var a = Math.floor(page.pos / fps)
        var b = Math.floor(page.total / fps)
        return two(Math.floor(a / 60)) + ":" + two(a % 60) + " / " + two(Math.floor(b / 60)) + ":" + two(b % 60)
    }

    Component.onCompleted: {
        page.refresh()
    }

    onVisibleChanged: {
        if (page.visible)
            page.refresh()
    }

    Timer {
        // what plays: once a second while the page shows
        id: stateTimer
        interval: 1000
        repeat: true
        running: page.visible
        onTriggered: page.refresh()
    }

    Timer {
        id: noteTimer
        interval: 3000
        onTriggered: page.note = ""
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header bar; the back key's target is 56 by 44, the pill only its picture.
    Item {
        x: 0
        y: 0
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
                font.pixelSize: 14
                font.bold: true
                color: "#ffe9ad"
            }
        }

        MouseArea {
            id: backArea
            x: 0
            y: 0
            width: 56
            height: 44
            onClicked: page.goBack()
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "我的音乐"
            font.pixelSize: 16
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

    // The title row, y 24 to 68: the track before, the names, the track after.
    Text {
        id: titleText
        x: 48
        y: 30
        width: 224
        height: 22
        font.pixelSize: 17
        font.bold: true
        color: "#ffe9ad"
        text: page.trackId === "" ? "还没有歌" : (page.phase === "stopped" ? "停了 · " : "") + (page.title !== "" ? page.title : "…")
        elide: Text.ElideRight
    }

    Text {
        x: 48
        y: 53
        width: 224
        height: 14
        font.pixelSize: 12
        color: "#8b94c8"
        text: page.artist
        elide: Text.ElideRight
    }

    Repeater {
        model: page.controls

        // The before and after marks sit in the title row.
        Item {
            property var c: modelData
            visible: c[3] === 0 || c[3] === 1
            x: c[1]
            y: 24
            width: c[2]
            height: 44

            Text {
                anchors.fill: parent
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: c[0]
                font.pixelSize: 20
                font.bold: true
                color: area.pressed ? "#fff3c4" : "#ffd35e"
            }

            MouseArea {
                id: area
                anchors.fill: parent
                onClicked: page.act(c[3])
            }
        }
    }

    // The controls, one row y 68 to 112, 44 high. Their marks are drawn, not
    // written: the pen's font is not known to have the player's glyphs (the
    // radio draws its pause the same way).
    Repeater {
        model: page.controls

        Rectangle {
            id: button
            property var c: modelData
            // The mark's colour: dark on the gold button, cream elsewhere.
            readonly property color ink: c[3] === 2 && page.phase !== "playing" ? "#0a0d22" : "#ffe9ad"
            visible: c[3] >= 2
            x: c[1]
            y: 68
            width: c[2]
            height: 44
            radius: 10
            color: c[3] === 2 && page.phase !== "playing"
                   ? (cArea.pressed ? "#e5a92e" : "#ffd35e") : (cArea.pressed ? "#303a72" : "#1f2756")
            border.color: c[3] === 2 && page.phase !== "playing" ? "#ffd35e" : "#5b659e"
            border.width: 1

            // A play mark, or two pause bars, as the state is.
            Canvas {
                visible: c[3] === 2
                anchors.centerIn: parent
                width: 24
                height: 24
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.fillStyle = "" + button.ink
                    ctx.strokeStyle = "" + button.ink
                    ctx.lineWidth = 4
                    ctx.lineCap = "square"
                    if (page.phase === "playing") {
                        ctx.beginPath()
                        ctx.moveTo(6, 5); ctx.lineTo(6, 19)
                        ctx.moveTo(18, 5); ctx.lineTo(18, 19)
                        ctx.stroke()
                    } else {
                        ctx.beginPath()
                        ctx.moveTo(8, 5); ctx.lineTo(20, 12); ctx.lineTo(8, 19)
                        ctx.closePath()
                        ctx.fill()
                    }
                }
            }

            // Stop: a small filled square.
            Canvas {
                visible: c[3] === 3
                anchors.centerIn: parent
                width: 24
                height: 24
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.fillStyle = "" + button.ink
                    ctx.fillRect(7, 7, 10, 10)
                }
            }

            // Back ten seconds or on ten: a bar and two triangles.
            Canvas {
                visible: c[3] === 4 || c[3] === 5
                anchors.centerIn: parent
                width: 24
                height: 24
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.fillStyle = "" + button.ink
                    // the way the triangles point: back (left) or on (right)
                    var d = c[3] === 4 ? -1 : 1
                    var x = c[3] === 4 ? 19 : 5
                    ctx.fillRect(c[3] === 4 ? 4 : 17, 6, 3, 12)
                    ctx.beginPath()
                    ctx.moveTo(x, 6); ctx.lineTo(x + 8 * d, 12); ctx.lineTo(x, 18)
                    ctx.closePath()
                    ctx.fill()
                    ctx.beginPath()
                    ctx.moveTo(x + 8 * d, 6); ctx.lineTo(x + 16 * d, 12); ctx.lineTo(x + 8 * d, 18)
                    ctx.closePath()
                    ctx.fill()
                }
            }

            MouseArea {
                id: cArea
                anchors.fill: parent
                onClicked: c[3] === 2 ? page.press() : page.act(c[3])
            }
        }
    }

    // The bar and the time, y 114 to 126: not things to tap.
    Rectangle {
        x: 8
        y: 114
        width: 188
        height: 6
        radius: 3
        color: "#27306a"

        Rectangle {
            width: page.total > 0 ? Math.min(188, Math.round(188 * page.pos / page.total)) : 0
            height: 6
            radius: 3
            color: page.phase === "stopped" ? "#c9a55a" : "#ffd35e"
        }
    }

    Text {
        x: 204
        y: 112
        width: 108
        height: 16
        horizontalAlignment: Text.AlignRight
        verticalAlignment: Text.AlignVCenter
        font.pixelSize: 12
        color: page.note !== "" ? "#ff9f9f" : "#c9cff2"
        text: page.note !== "" ? page.note : (page.phase === "stopped" ? "停了 " : "") + page.timeText
        elide: Text.ElideRight
    }

    // The bottom row, y 126 to 170: five words 58 wide, 3 apart.
    Repeater {
        model: page.words

        Item {
            property var w: modelData
            x: w[1]
            y: 126
            width: 58
            height: 44

            Rectangle {
                anchors.fill: parent
                radius: 10
                color: wArea.pressed ? "#303a72" : "transparent"
                border.width: 0
            }

            Text {
                anchors.fill: parent
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                // the mode that is on is in gold; 传歌 is gold while it shares
                text: w[0]
                font.pixelSize: 14
                font.bold: true
                color: (w[2] >= 1 && w[2] <= 3 && page.mode === ["list", "one", "shuffle"][w[2] - 1])
                       || (w[2] === 4 && page.shareOn) ? "#ffd35e" : "#ffe9ad"
            }

            MouseArea {
                id: wArea
                anchors.fill: parent
                onClicked: page.actWord(w[2])
            }
        }
    }

    ShareQrPanel {
        anchors.fill: parent
        z: 1
        visible: page.shareOn && page.shareUrl !== ""
        address: visible ? page.shareUrl : ""
        onCloseRequested: page.callShare("lib-share-off")
    }

    VolumeKeys {
        page: page
        onTapped: page.act(key === "down" ? 1 : 0)
        onBack: page.goBack()
    }
}
