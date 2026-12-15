// OctaveSettingsPage.qml: 设置, the ten rows of design 3.12. 标准音 A4 rings the
// reference as it is changed, at most once in 1.2 s and never over a tone that is
// still sounding. 音量 and 亮度 go through the stock app (devManager and
// configManager), which stays the source of truth for them. 闪烁, 音名写法 (# or b:
// the pen's font is not known to have the sharp and the flat), 乐器, 惯用手 and
// 语言 are the toolbox's own, kept in one record (octave-db, settings) that every
// page reads when it opens. Each change is saved on the spot.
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

    property int a4: 440
    property int volume: 8
    property int brightness: 6
    property string flicker: "normal"
    property string naming: "#"
    property string instrument: "guitar"
    property string hand: "right"
    property string lang: "zh"

    property int lastRing: 0
    property bool ringing: false
    property double playT0: 0

    readonly property int ringGap: 1200

    function save() {
        Kit.post("octave-db", JSON.stringify({set: {settings: {a4: page.a4, volume: page.volume, brightness: page.brightness, flicker: page.flicker, naming: page.naming, instrument: page.instrument, hand: page.hand, lang: page.lang}}}), function() {})
    }

    // The reference tone: midi 69 at the standard the child set
    function ring() {
        if (page.ringing || Date.now() - page.lastRing < page.ringGap) {
            later.start()
            return
        }
        page.lastRing = Date.now()
        Kit.post("octave-play", JSON.stringify({events: [[0, 69, 0.6, 0.9]], wave: "sine", a4: page.a4}), function(status, data) {
            if (!data || !data.ok)
                return
            page.playT0 = data.t0
            page.ringing = true
            done.restart()
        })
    }

    // The tone says done in its state file; a run that was stopped never answers for the next
    function checkDone() {
        Kit.readState("octave-play", function(frame) {
            if (frame.done && frame.t0 === page.playT0) {
                page.ringing = false
                if (pending)
                    later.start()
            } else if (page.ringing) {
                done.restart()
            }
        }, function() { page.ringing = false })
    }
    property bool pending: false

    Timer {
        id: done
        interval: 150
        onTriggered: page.checkDone()
    }

    Timer {
        id: later
        interval: 300
        onTriggered: {
            page.pending = Date.now() - page.lastRing < page.ringGap || page.ringing
            if (page.pending)
                later.start()
            else
                page.ring()
        }
    }

    function setA4(delta) {
        page.a4 = Math.max(415, Math.min(446, page.a4 + delta))
        save()
        ring()
    }

    // The stock app keeps the volume (0 to 100) and the brightness (1 to 8)
    function setVolume(delta) {
        page.volume = Math.max(0, Math.min(10, page.volume + delta))
        devManager.setVolume(page.volume * 10)
        save()
    }

    function setBrightness(delta) {
        page.brightness = Math.max(1, Math.min(8, page.brightness + delta))
        devManager.setScrBrightness(page.brightness)
        save()
    }

    function choose(what, value) {
        if (what === "flicker")
            page.flicker = value
        else if (what === "naming")
            page.naming = value
        else if (what === "instrument")
            page.instrument = value
        else if (what === "hand")
            page.hand = value
        else
            page.lang = value
        save()
    }

    function leave() {
        Kit.post("octave-stop", '{"what":"play"}', function() {})
        PenSettings.pageStack.pop()
    }

    Component.onCompleted: {
        Kit.post("octave-db", JSON.stringify({get: ["settings"]}), function(status, data) {
            var s = data && data.ok ? data.values.settings : null
            if (s) {
                if (s.a4)
                    page.a4 = Math.max(415, Math.min(446, s.a4))
                if (s.volume !== undefined)
                    page.volume = Math.max(0, Math.min(10, s.volume))
                if (s.brightness)
                    page.brightness = Math.max(1, Math.min(8, s.brightness))
                if (s.flicker === "reduced")
                    page.flicker = "reduced"
                if (s.naming === "b" || s.naming === "auto")
                    page.naming = s.naming
                if (s.instrument === "ukulele")
                    page.instrument = "ukulele"
                if (s.hand === "left")
                    page.hand = "left"
                if (s.lang === "en")
                    page.lang = "en"
            }
            // What the stock app has is what the pen does now
            if (!s || s.volume === undefined) {
                if (configManager.volume >= 0)
                    page.volume = Math.round(configManager.volume / 10)
            }
            if (!s || !s.brightness) {
                if (configManager.brightness >= 1)
                    page.brightness = configManager.brightness
            }
        })
    }

    Component.onDestruction: {
        Kit.post("octave-stop", '{"what":"play"}', function() {})
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    // Header: back and the title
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
            text: "设置"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            x: 110
            anchors.verticalCenter: parent.verticalCenter
            text: "标准音 A4"
            font.pixelSize: 12
            color: "#35d6ff"
        }

        Text {
            x: 262
            width: 52
            anchors.verticalCenter: parent.verticalCenter
            horizontalAlignment: Text.AlignHCenter
            text: page.a4 + " Hz"
            font.pixelSize: 14
            font.bold: true
            color: "#ffe9ad"
        }

        Repeater {
            model: [-1, 1]

            Rectangle {
                property int delta: modelData
                x: modelData < 0 ? 238 : 296
                y: 4
                width: 20
                height: 20
                radius: 10
                color: a4Area.pressed ? "#303a72" : "#1a214a"
                border.color: "#35d6ff"
                border.width: 1

                Text {
                    anchors.centerIn: parent
                    text: modelData < 0 ? "-" : "+"
                    font.pixelSize: 13
                    font.bold: true
                    color: "#35d6ff"
                }

                MouseArea {
                    id: a4Area
                    anchors.fill: parent
                    onClicked: page.setA4(delta)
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

    // A setting row: its label, number or choice, the number, the words, the
    // word picked, and the setting it changes
    property var leftRows: [["音量", "number", page.volume, null, 0, "volume"], ["亮度", "number", page.brightness, null, 0, "brightness"], ["闪烁", "choice", 0, ["正常", "减弱"], page.flicker === "reduced" ? 1 : 0, "flicker"], ["音名写法", "choice", 0, ["#", "b", "自动"], page.naming === "b" ? 1 : (page.naming === "auto" ? 2 : 0), "naming"]]
    property var rightRows: [["乐器", "choice", 0, ["吉他", "尤克里里"], page.instrument === "ukulele" ? 1 : 0, "instrument"], ["惯用手", "choice", 0, ["右手", "左手"], page.hand === "left" ? 1 : 0, "hand"], ["语言", "choice", 0, ["中文", "English"], page.lang === "en" ? 1 : 0, "lang"]]
    // What each word of a choice stands for
    property var meanings: {"flicker": ["normal", "reduced"], "naming": ["#", "b", "auto"], "instrument": ["guitar", "ukulele"], "hand": ["right", "left"], "lang": ["zh", "en"]}

    function change(key, delta) {
        if (key === "volume")
            setVolume(delta)
        else if (key === "brightness")
            setBrightness(delta)
    }

    function chooseWord(key, i) {
        choose(key, meanings[key][i])
    }

    // One repeater, two columns: the first four rows on the left, the rest on the right
    Repeater {
        model: page.leftRows.concat(page.rightRows)

        Item {
        property var row: modelData
        x: index < 4 ? 10 : 168
        y: 32 + (index < 4 ? index : index - 4) * 23
        width: 146
        height: 22

        Text {
            x: 0
            width: 48
            height: 22
            verticalAlignment: Text.AlignVCenter
            text: row[0]
            font.pixelSize: 11
            color: "#8b94c8"
        }

        Item {
            visible: row[1] === "number"
            Repeater {
                model: [-1, 1]

                Rectangle {
                    property int delta: modelData
                    x: modelData < 0 ? 50 : 124
                    y: 1
                    width: 20
                    height: 20
                    radius: 10
                    color: stepArea.pressed ? "#303a72" : "#1a214a"
                    border.color: "#35d6ff"
                    border.width: 1

                    Text {
                        anchors.centerIn: parent
                        text: modelData < 0 ? "-" : "+"
                        font.pixelSize: 13
                        font.bold: true
                        color: "#35d6ff"
                    }

                    MouseArea {
                        id: stepArea
                        anchors.fill: parent
                        onClicked: page.change(row[5], delta)
                    }
                }
            }

            Text {
                x: 72
                width: 50
                height: 22
                verticalAlignment: Text.AlignVCenter
                horizontalAlignment: Text.AlignHCenter
                text: row[2]
                font.pixelSize: 14
                font.bold: true
                color: "#ffe9ad"
            }
        }

        Row {
            visible: row[1] === "choice"
            x: 50
            y: 3
            spacing: 3

            Repeater {
                model: row[3]

                Rectangle {
                    property int i: index
                    width: row[0] === "音名写法" ? 28 : (modelData.length > 2 ? 46 : 40)
                    height: 16
                    radius: 8
                    color: wordArea.pressed ? "#1f3a35" : "#111638"
                    border.color: index === row[4] ? "#43d98a" : "#2a5a48"
                    border.width: index === row[4] ? 2 : 1

                    Text {
                        anchors.centerIn: parent
                        text: modelData
                        font.pixelSize: 9
                        font.bold: true
                        color: index === row[4] ? "#43d98a" : "#8b94c8"
                    }

                    MouseArea {
                        id: wordArea
                        anchors.fill: parent
                        onClicked: page.chooseWord(row[5], i)
                    }
                }
            }
        }
    }
    }

    // 说明书: what each tool does, in two lines that fit the box (the pen's Qt
    // 5.9 and font, rendered off screen on 2026-12-15: a third line was cut off)
    Rectangle {
        x: 10
        y: 126
        width: 206
        height: 30
        radius: 6
        color: "#111638"
        border.color: "#3f4882"
        border.width: 1

        Text {
            x: 6
            y: 3
            width: 194
            height: 24
            verticalAlignment: Text.AlignVCenter
            text: "说明书：调音看指针 · 长音唱稳两秒 · 节拍敲定速度 · 练耳先听再点"
            font.pixelSize: 9
            color: "#8b94c8"
            wrapMode: Text.Wrap
        }
    }

    Rectangle {
        x: 222
        y: 132
        width: 88
        height: 24
        radius: 12
        color: homeArea.pressed ? "#e5a92e" : "#ffd35e"
        border.color: "#ffd35e"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "回主页"
            font.pixelSize: 13
            font.bold: true
            color: "#0a0d22"
        }

        MouseArea {
            id: homeArea
            anchors.fill: parent
            onClicked: page.leave()
        }
    }

    Text {
        x: 10
        y: 157
        text: "每改一项就记住了"
        font.pixelSize: 9
        color: "#8b94c8"
    }
}
