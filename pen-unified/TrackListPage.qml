// TrackListPage.qml: 歌单, the list under 我的音乐 inside /oem/bin/dicpen.
// One track a row, 44 high, in the order the tracks were added (the owner's
// pick, 2026-12-16: one list, no groups). A tap plays; the row of the track
// that plays is in gold. A long press on a row (a second) asks 删掉这首歌吗
// with two wide words. The volume keys step the light; 返回 goes back to the
// player, and the music goes on.
//
//   lib-list [first]   twenty tracks a page; the list asks for the next page
//                      as the finger comes near its end
//   lib-play <id>, lib-delete <id>   through pen_cmd.sh
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

import "PenKit.js" as Kit

Item {
    id: list

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    property var tracks: []
    property int count: 0
    property string status: ""
    property string playingId: ""
    property string lit: ""
    property int asked: 0
    property bool asking: false
    // the row under a finger that has been down a second
    property string held: ""

    function two(n) {
        return (n < 10 ? "0" : "") + n
    }

    function length(sec) {
        return two(Math.floor(sec / 60)) + ":" + two(sec % 60)
    }

    function more() {
        // the next page of twenty, once: not while one is on its way, and not
        // once the count is known and all of it has come (count is 0 before the
        // first answer, and then there is everything to ask for)
        if (list.asking || (list.count > 0 && list.asked >= list.count))
            return
        list.asking = true
        var first = list.asked + 1
        Kit.post("lib-list", "" + first, function(status, data) {
            list.asking = false
            if (status !== 200 || !data || !data.ok) {
                if (list.tracks.length === 0)
                    list.status = data && data.error === "no_hook" ? "笔上的程序没有在运行" : "没有读到歌单，请再进一次"
                return
            }
            list.count = data.count
            list.status = data.tracks.length ? "" : "笔里还没有歌"
            // a new array every time: the same one given back would not be seen as a change
            var all = list.tracks.slice()
            var i
            for (i = 0; i < data.tracks.length; i++)
                all.push(data.tracks[i])
            list.tracks = all
            list.asked = first - 1 + data.tracks.length
        })
    }

    function load() {
        list.tracks = []
        list.asked = 0
        list.asking = false
        list.count = 0
        list.status = "正在读歌单…"
        Kit.readState("player-state", function(frame) {
            list.playingId = frame.id ? frame.id : ""
        }, function() { list.playingId = "" })
        list.more()
    }

    function play(id) {
        Kit.post("lib-play", id, function(status, data) {
            if (status === 200 && data && data.ok) {
                list.playingId = id
                PenSettings.pageStack.pop()
            } else {
                list.status = data && data.error === "playing" ? "这首歌正在播放" : "播不了这首歌"
                noteTimer.restart()
            }
        })
    }

    function askDelete(id) {
        list.held = id
    }

    function remove(id) {
        list.held = ""
        Kit.post("lib-delete", id, function(status, data) {
            if (status === 200 && data && data.ok)
                list.load()
            else
                list.status = "没有删掉"
            noteTimer.restart()
        })
    }

    function goBack() {
        PenSettings.pageStack.pop()
    }

    Component.onCompleted: list.load()
    onVisibleChanged: if (list.visible) list.load()

    Timer {
        id: noteTimer
        interval: 3000
        onTriggered: list.status = ""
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
            onClicked: list.goBack()
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "歌单"
            font.pixelSize: 16
            font.bold: true
            color: "#ffe9ad"
        }

        Text {
            x: 196
            anchors.verticalCenter: parent.verticalCenter
            width: 116
            horizontalAlignment: Text.AlignRight
            text: list.count > 0 ? list.count + " 首" : ""
            font.pixelSize: 13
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
        y: 30
        width: 300
        height: 20
        verticalAlignment: Text.AlignVCenter
        text: list.status
        font.pixelSize: 14
        color: "#8b94c8"
        elide: Text.ElideRight
    }

    // One track a row, 44 high for a finger; the rows scroll when there are many.
    ListView {
        x: 8
        y: 52
        width: parent.width - 16
        height: parent.height - 56
        clip: true
        spacing: 4
        model: list.tracks

        onContentYChanged: {
            // near the end: ask for the next page
            if (list.asked < list.count && contentY + height > contentHeight - 132)
                list.more()
        }

        delegate: Rectangle {
            width: parent.width
            height: 44
            radius: 8
            color: list.playingId === modelData.id ? "#3a2f14" : (rowArea.pressed ? "#303a72" : "#161c44")
            border.color: list.playingId === modelData.id ? "#ffd35e" : "#3f4882"
            border.width: 1

            Text {
                x: 8
                y: 5
                width: parent.width - 72
                height: 20
                verticalAlignment: Text.AlignVCenter
                text: modelData.title
                font.pixelSize: 14
                color: "#fff7df"
                elide: Text.ElideRight
            }

            Text {
                x: 8
                y: 24
                width: parent.width - 72
                height: 14
                verticalAlignment: Text.AlignVCenter
                text: modelData.artist
                font.pixelSize: 12
                color: "#8b94c8"
                elide: Text.ElideRight
            }

            Text {
                x: parent.width - 64
                y: 5
                width: 56
                height: 34
                horizontalAlignment: Text.AlignRight
                verticalAlignment: Text.AlignVCenter
                text: length(modelData.dur)
                font.pixelSize: 13
                color: list.playingId === modelData.id ? "#ffd35e" : "#c9cff2"
            }

            MouseArea {
                id: rowArea
                anchors.fill: parent
                onPressAndHold: list.askDelete(modelData.id)
                onClicked: list.play(modelData.id)
            }
        }
    }

    // 删掉这首歌吗: two wide words over the list, both 44 high.
    Rectangle {
        anchors.fill: parent
        visible: list.held !== ""
        color: "#0a0e24"
        opacity: 0.94

        MouseArea {
            anchors.fill: parent
            onClicked: list.held = ""
        }

        Text {
            y: 50
            width: parent.width
            horizontalAlignment: Text.AlignHCenter
            text: "删掉这首歌吗"
            font.pixelSize: 16
            font.bold: true
            color: "#ffe9ad"
        }

        Row {
            anchors.horizontalCenter: parent.horizontalCenter
            y: 84
            spacing: 12

            Repeater {
                model: [["删掉", "#ffd35e", "#0a0d22"], ["不删", "#1f2756", "#ffe9ad"]]

                Rectangle {
                    property var w: modelData
                    width: 108
                    height: 44
                    radius: 10
                    color: w[1]

                    Text {
                        anchors.centerIn: parent
                        text: w[0]
                        font.pixelSize: 16
                        font.bold: true
                        color: w[2]
                    }

                    MouseArea {
                        anchors.fill: parent
                        onClicked: w[0] === "删掉" ? list.remove(list.held) : list.held = ""
                    }
                }
            }
        }
    }

    VolumeKeys {
        page: list
        onTapped: list.step(key === "down" ? 1 : -1)
        onBack: list.goBack()
    }

    function step(delta) {
        // the volume keys step the light down the list and back
        if (list.tracks.length === 0)
            return
        var at = 0
        var i
        for (i = 0; i < list.tracks.length; i++) {
            if (list.tracks[i].id === list.lit)
                at = i
        }
        at = (at + delta + list.tracks.length) % list.tracks.length
        list.lit = list.tracks[at].id
        list.play(list.lit)
    }
}
