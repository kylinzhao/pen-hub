// RadioPage.qml: 城市之声 · 城市电台 inside /oem/bin/dicpen. The listening
// page of the radio. Nothing here owns the sound: every tap is a verb of
// pen_cmd.sh (radio_once.sh), and radio-state.json, read once a second, says
// what plays. So the radio goes on when this page is popped, and a page
// pushed again binds to what already plays: radio-start with the station
// that is on changes nothing.
//
//   radio-start <station>   what played is stopped and this one starts
//   radio-pause, radio-resume
//   radio-list <city>       the stations of the city on the air, for 上一台 and 下一台
//   radio-roam <minutes|next>
//   radio-prefs             the station to offer when nothing plays, and the roaming
//   radio-vis (GET /state)  the scope's frame, ten times a second: b is 32 bands
//                           0..99, taken four at a time for the eight bars; w is
//                           64 points -127..127 of the wave, drawn when the page dozes
//
// startMode "play" starts startStation (or the saved station) as the page opens.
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

    property string startMode: ""
    property string startStation: ""

    // What radio-state.json last said.
    property string phase: "idle"
    property string station: ""
    property string city: ""
    property string stationName: ""
    property string tag: ""
    property string dial: ""
    property real fm: 0
    property int idx: 0
    property int total: 0
    property string cityName: ""
    property string listedCity: ""
    property var cityStations: []
    property string savedStation: ""
    property int roam: 0

    property var bars: [0, 0, 0, 0, 0, 0, 0, 0]
    property var wave: []
    property int quiet: 0
    property bool weak: quiet > 30
    property bool visBusy: false
    property string note: ""
    property bool dozing: false

    // label, x, width, and what a tap does: 0 the station before, 1 the main
    // action, 2 the station after, 3 softer, none, 4 louder
    readonly property var controls: [
        ["上一台", 8,   56, 0],
        ["",       68,  56, 1],
        ["下一台", 128, 56, 2],
        ["-",      192, 30, 3],
        ["音量",   226, 32, -1],
        ["+",      260, 30, 4]
    ]
    // label, x; and what a tap does: 0 another city, 1 roaming, 2 the next one now
    readonly property var smallPills: [
        ["换城市", 172, 0],
        ["",       220, 1],
        ["换一个", 268, 2]
    ]

    function wake() {
        if (page.dozing)
            page.dozing = false
        idleTimer.restart()
    }

    function applyState(s) {
        if (!s || !s.phase)
            return
        if (s.phase !== "buffering" && s.phase !== "playing" && s.phase !== "paused"
                && s.phase !== "failed" && s.phase !== "idle")
            return
        page.phase = s.phase
        page.station = s.station
        page.city = s.city
        page.stationName = s.name
        page.tag = s.tag
        page.dial = s.dial
        // a number the file does not have is 0, never undefined
        page.fm = s.fm > 0 ? s.fm : 0
        page.idx = s.idx > 0 ? s.idx : 0
        page.total = s.total > 0 ? s.total : 0
        if (page.city !== "" && page.city !== page.listedCity)
            page.listCity(page.city)
    }

    function refresh() {
        Kit.readState("radio-state", function(frame) { page.applyState(frame) }, function() {})
    }

    function listCity(cityId) {
        Kit.post("radio-list", cityId, function(status, data) {
            if (status !== 200 || !data || !data.ok)
                return
            page.cityStations = data.stations
            page.cityName = data.name
            page.listedCity = data.city
        })
    }

    // Nothing is on the air: show the station radio-prefs remembers, to offer it.
    function offer(cityId, stationId) {
        Kit.post("radio-list", cityId, function(status, data) {
            if (status !== 200 || !data || !data.ok)
                return
            page.cityStations = data.stations
            page.cityName = data.name
            page.listedCity = data.city
            for (var i = 0; i < data.stations.length; i++) {
                if (data.stations[i].id === stationId) {
                    page.station = stationId
                    page.city = data.city
                    page.stationName = data.stations[i].name
                    page.tag = data.stations[i].tag
                    page.idx = i + 1
                    page.total = data.stations.length
                }
            }
        })
    }

    function loadPrefs() {
        Kit.post("radio-prefs", "", function(status, data) {
            if (status !== 200 || !data || !data.ok)
                return
            page.roam = data.roam
            page.savedStation = data.station
            if (page.startMode === "play" && page.startStation === "" && data.station !== "") {
                page.start(data.station)
                return
            }
            if (page.phase === "idle" && page.station === "" && data.station !== "")
                page.offer(data.city, data.station)
        })
    }

    function start(stationId) {
        Kit.post("radio-start", stationId, function(status, data) {
            if (status === 200 && data && data.ok) {
                page.refresh()
            } else {
                page.note = "电台没有开始，请再试一次"
                noteTimer.restart()
            }
        })
    }

    function neighbour(step) {
        var list = page.cityStations
        if (list.length < 2)
            return ""
        var at = -1
        for (var i = 0; i < list.length; i++) {
            if (list[i].id === page.station)
                at = i
        }
        if (at < 0)
            return ""
        return list[(at + step + list.length) % list.length].id
    }

    function stepStation(step) {
        var next = page.neighbour(step)
        if (next !== "")
            page.start(next)
    }

    property string mainLabel: {
        if (page.phase === "playing" || page.phase === "buffering")
            return "暂停"
        if (page.phase === "paused")
            return "继续"
        if (page.phase === "failed")
            return "重试"
        if (page.station !== "")
            return "播放"
        return "选电台"
    }

    function mainAction() {
        if (page.phase === "playing" || page.phase === "buffering")
            Kit.post("radio-pause", "", function() {})
        else if (page.phase === "paused")
            Kit.post("radio-resume", "", function() {})
        else if (page.station !== "")
            page.start(page.station)
        else
            PenSettings.pageStack.push(Qt.resolvedUrl("RadioCityPage.qml"))
    }

    function cycleRoam() {
        var next = 5
        if (page.roam === 5)
            next = 10
        else if (page.roam === 10)
            next = 30
        else if (page.roam === 30)
            next = 0
        page.roam = next
        Kit.post("radio-roam", "" + next, function() {})
    }

    // The pen's volume keys work on their own; these pills are for the finger.
    // The stock setting is 0 to 10 and setVolume takes ten times that (what
    // docs/research/plays/octave.md read in the carved QML of the stock
    // settings page). A build that keeps the setting 0 to 100 is stepped ten
    // at a time, so neither ends up at the wrong loudness.
    function stepVolume(step) {
        var v = configManager.volume
        if (typeof v !== "number" || isNaN(v))
            return
        var wide = v > 10
        v = Math.max(0, Math.min(wide ? 100 : 10, v + step * (wide ? 10 : 1)))
        devManager.setVolume(wide ? v : v * 10)
        configManager.volume = v
    }

    function act(kind) {
        page.wake()
        if (kind === 0)
            page.stepStation(-1)
        else if (kind === 1)
            page.mainAction()
        else if (kind === 2)
            page.stepStation(1)
        else if (kind === 3)
            page.stepVolume(-1)
        else if (kind === 4)
            page.stepVolume(1)
        else if (kind === 5)
            PenSettings.pageStack.push(Qt.resolvedUrl("RadioCityPage.qml"))
        else if (kind === 6)
            page.cycleRoam()
        else if (kind === 7)
            Kit.post("radio-roam", "next", function() {})
    }

    // The scope's frame: every bar is the loudest of four bands, quick up and
    // slow down; quiet counts the frames without a band, for 信号弱.
    function draw(f) {
        if (!f || !f.b)
            return
        var b = f.b
        var next = []
        var sum = 0
        for (var k = 0; k < 8; k++) {
            var top = 0
            for (var j = 0; j < 4; j++) {
                if (k * 4 + j < b.length && b[k * 4 + j] > top)
                    top = b[k * 4 + j]
            }
            var was = page.bars.length > k ? page.bars[k] : 0
            next.push(top > was ? top : Math.max(top, was - 14))
            sum += top
        }
        page.bars = next
        if (f.w && f.w.length === 64) {
            var pts = []
            for (var i = 0; i < 32; i++)
                pts.push(f.w[i * 2])
            page.wave = pts
        }
        page.quiet = sum < 8 ? page.quiet + 1 : 0
    }

    property string statusText: {
        if (page.note !== "")
            return page.note
        if (page.phase === "buffering")
            return "正在缓冲电台"
        if (page.phase === "playing")
            return page.weak ? "信号弱" : "正在播放"
        if (page.phase === "paused")
            return "已暂停"
        if (page.phase === "failed")
            return "连接失败，试试下一个电台"
        return page.station !== "" ? "还没开始，点播放" : "先挑一个城市的电台"
    }

    property string tagText: {
        if (page.phase === "idle" && page.station === "")
            return "挑一座城市，听它的电台"
        var text = page.tag + " · 网络直播"
        if (page.roam > 0)
            text = page.tag + " · 每" + page.roam + "分钟换一座城市"
        return text
    }

    Component.onCompleted: {
        page.loadPrefs()
        page.refresh()
        if (page.startMode === "play" && page.startStation !== "")
            page.start(page.startStation)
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
        onTriggered: Kit.readState(
                         "radio-state",
                         function(frame) { page.applyState(frame) },
                         function() {})
    }

    Timer {
        // the scope's frame: ten times a second, only while there is sound
        id: visTimer
        interval: 100
        repeat: true
        running: page.visible && page.phase === "playing"
        onTriggered: {
            // one request at a time: a slow answer is not piled on
            if (page.visBusy)
                return
            page.visBusy = true
            Kit.readState("radio-vis", function(frame) {
                page.visBusy = false
                page.draw(frame)
            }, function() {
                page.visBusy = false
            })
        }
    }

    Timer {
        id: idleTimer
        interval: 120000
        repeat: false
        running: page.visible && !page.dozing
        onTriggered: page.dozing = true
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

    // The night sky: fixed stars, nothing of theirs moves.
    Repeater {
        model: 36

        Rectangle {
            property int k: index
            x: 6 + (k * 83 + 29) % 308
            y: 30 + (k * 47 + (k * k) % 23 + 13) % 138
            width: k % 3 === 0 ? 2 : 1
            height: width
            radius: 1
            color: "#ffe9ad"
            opacity: 0.16 + (k % 5) * 0.07
        }
    }

    // Everything but the clock fades when the page dozes.
    Item {
        id: content
        anchors.fill: parent
        opacity: page.dozing ? 0.15 : 1

        Behavior on opacity {
            NumberAnimation { duration: 600 }
        }

        // A tap anywhere on the page keeps it awake.
        MouseArea {
            anchors.fill: parent
            onPressed: page.wake()
        }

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

                // Back leaves the radio playing: nothing is stopped here.
                MouseArea {
                    id: backArea
                    anchors.fill: parent
                    onClicked: PenSettings.pageStack.pop()
                }
            }

            Text {
                x: 66
                anchors.verticalCenter: parent.verticalCenter
                text: "城市电台"
                font.pixelSize: 15
                font.bold: true
                color: "#ffe9ad"
            }

            Text {
                x: 216
                y: 7
                width: 44
                horizontalAlignment: Text.AlignRight
                text: globalManager.curTime
                font.pixelSize: 11
                font.bold: true
                color: "#c9cff2"
            }

            // The signal: three bars, lit while the sound is there.
            Item {
                x: 266
                y: 9
                width: 12
                height: 11

                Repeater {
                    model: 3

                    Rectangle {
                        property int k: index
                        x: k * 5
                        y: 11 - (k + 1) * 4
                        width: 3
                        height: (k + 1) * 4
                        radius: 1
                        color: "#43d98a"
                        opacity: page.phase === "playing" && !page.weak ? 1 : 0.25
                    }
                }
            }

            Text {
                x: 282
                y: 7
                width: 32
                horizontalAlignment: Text.AlignRight
                text: globalManager.batPercent + "%"
                font.pixelSize: 11
                font.bold: true
                color: "#c9cff2"
            }

            Rectangle {
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.bottom: parent.bottom
                height: 1
                color: "#38417a"
            }
        }

        Text {
            x: 10
            y: 31
            font.pixelSize: 10
            color: "#8b94c8"
            text: page.total > 0 ? "第 " + (page.idx < 10 ? "0" : "") + page.idx + " / "
                                 + (page.total < 10 ? "0" : "") + page.total + " 台" : ""
        }

        Text {
            x: 170
            y: 31
            width: 140
            horizontalAlignment: Text.AlignRight
            font.pixelSize: 10
            color: "#35d6ff"
            text: page.cityName
            elide: Text.ElideRight
        }

        Text {
            id: stationLabel
            x: 10
            y: 43
            width: 300
            height: 22
            font.pixelSize: 17
            font.bold: true
            color: "#ffe9ad"
            text: page.stationName !== "" ? page.stationName : "城市之声"
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
        }

        Text {
            x: 10
            y: 65
            width: 158
            font.pixelSize: 10
            color: "#8b94c8"
            text: page.tagText
            elide: Text.ElideRight
        }

        Repeater {
            model: page.smallPills

            Rectangle {
                property var pill: modelData
                x: pill[1]
                y: 61
                width: 44
                height: 17
                radius: 8
                color: pillArea.pressed ? "#303a72" : "#1f2756"
                border.color: (pill[2] === 1 && page.roam > 0) ? "#ffd35e" : "#5b659e"
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: pill[2] === 1 ? (page.roam > 0 ? "漫游中" : "漫游") : pill[0]
                    font.pixelSize: 10
                    font.bold: true
                    color: "#ffe9ad"
                }

                MouseArea {
                    id: pillArea
                    anchors.fill: parent
                    onClicked: page.act(pill[2] === 0 ? 5 : (pill[2] === 1 ? 6 : 7))
                }
            }
        }

        // The dial is a picture: a web stream has no frequency. Every city has
        // its own four of the scale, the pointer (gold) stands on the station.
        Item {
            y: 84
            width: parent.width
            height: 18

            Rectangle {
                x: 12
                y: 8
                width: 296
                height: 1
                color: "#3f4882"
            }

            Repeater {
                model: 6

                Item {
                    property int k: index
                    x: 12 + k * 59.2 - 12
                    y: 3
                    width: 24
                    height: 15

                    Rectangle {
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 5
                        width: 1
                        height: 4
                        color: "#8b94c8"
                    }

                    Text {
                        width: parent.width
                        horizontalAlignment: Text.AlignHCenter
                        y: 9
                        text: "" + (88 + k * 4)
                        font.pixelSize: 8
                        color: "#8b94c8"
                    }
                }
            }

            Rectangle {
                id: pointer
                x: 11 + (page.fm > 0 ? (page.fm - 88) / 20 * 296 : 0)
                y: 1
                width: 3
                height: 7
                radius: 1
                color: "#ffd35e"

                Behavior on x {
                    NumberAnimation { duration: 300; easing.type: Easing.InOutQuad }
                }
            }

            Text {
                x: Math.max(0, Math.min(236, pointer.x - 40))
                y: 9
                width: 80
                horizontalAlignment: Text.AlignHCenter
                font.pixelSize: 8
                color: "#35d6ff"
                text: page.dial !== "" ? page.dial : page.cityName
            }
        }

        // Eight bars out of the scope's thirty-two bands.
        Item {
            y: 104
            width: parent.width
            height: 27

            Repeater {
                model: 8

                Rectangle {
                    property int k: index
                    x: 37 + k * 31
                    width: 21
                    height: 3 + (page.bars.length > k ? page.bars[k] : 0) / 99 * 23
                    y: 27 - height
                    radius: 2
                    color: k % 2 === 0 ? "#ffd35e" : "#35d6ff"
                    opacity: page.phase === "playing" ? 1 : 0.35

                    Behavior on height {
                        NumberAnimation { duration: 100 }
                    }
                }
            }
        }

        // The pause mark, drawn: two bars. No glyph of the pen's font is needed.
        Item {
            id: pauseBars
            x: 10
            y: 135
            width: 10
            height: 10
            opacity: page.phase === "paused" ? 1 : (page.phase === "playing" ? 0.9 : 0.3)

            Rectangle {
                x: 1
                width: 3
                height: 10
                radius: 1
                color: "#ffe9ad"
            }

            Rectangle {
                x: 6
                width: 3
                height: 10
                radius: 1
                color: "#ffe9ad"
            }
        }

        Text {
            x: 25
            y: 133
            width: 285
            font.pixelSize: 11
            font.bold: page.note !== ""
            color: page.note !== "" ? "#ff9f9f" : (page.weak && page.phase === "playing" ? "#ffd35e" : "#c9cff2")
            text: page.statusText
            elide: Text.ElideRight
        }

        Repeater {
            model: page.controls

            Rectangle {
                property var c: modelData
                x: c[1]
                y: 146
                width: c[2]
                height: 21
                radius: 10
                // The main action invites in gold when it starts something.
                color: c[3] === 1 && page.phase !== "playing" && page.phase !== "buffering"
                       ? (mainArea.pressed ? "#e5a92e" : "#ffd35e")
                       : (mainArea.pressed ? "#303a72" : "#1f2756")
                border.color: c[3] === 1 && page.phase !== "playing" && page.phase !== "buffering"
                             ? "#ffd35e" : "#5b659e"
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: c[3] === 1 ? page.mainLabel : (c[3] === -1 ? c[0] + " " + (typeof configManager.volume === "number" ? configManager.volume : "--") : c[0])
                    font.pixelSize: c[3] === 3 || c[3] === 4 ? 14 : 12
                    font.bold: true
                    color: c[3] === 1 && page.phase !== "playing" && page.phase !== "buffering"
                           ? "#0a0d22" : "#ffe9ad"
                }

                MouseArea {
                    id: mainArea
                    anchors.fill: parent
                    enabled: c[3] >= 0
                    onClicked: page.act(c[3])
                }
            }
        }
    }

    // Two minutes without a touch: the page becomes a clock. The radio goes on.
    Item {
        id: clock
        anchors.fill: parent
        opacity: page.dozing ? 1 : 0

        Behavior on opacity {
            NumberAnimation { duration: 600 }
        }

        Text {
            id: clockText
            y: 34
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: globalManager.curTime
            font.pixelSize: 52
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            y: 96
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: 12
            color: "#c9cff2"
            text: page.stationName !== "" ? page.stationName : "城市之声"
        }

        // The sound's own wave, passing slowly: the stardust of the clock.
        Repeater {
            model: 32

            Rectangle {
                property int k: index
                x: 18 + k * 9
                y: 128 - (page.wave.length > k ? page.wave[k] : 0) / 127 * 9
                width: 3
                height: 3
                radius: 1.5
                color: "#35d6ff"
                opacity: 0.25 + (page.bars.length > k % 8 ? page.bars[k % 8] / 140 : 0)

                Behavior on y {
                    NumberAnimation { duration: 500; easing.type: Easing.InOutQuad }
                }
            }
        }

        Text {
            y: 148
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            font.pixelSize: 9
            color: "#8b94c8"
            text: "点一下就回来"
        }

        MouseArea {
            anchors.fill: parent
            enabled: page.dozing
            onClicked: page.wake()
        }
    }
}
