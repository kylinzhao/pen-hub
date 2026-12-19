// VolumePage.qml: 设置's own first page, the volume set by a finger or by the
// pen's side keys. The 设置 card opened the stock settings page, where the
// volume is one small row among ten; the owner asked (2026-12-19) for a
// dedicated adjuster inside 设置 for the times they cannot tell how the volume
// is to be set, so the card now opens this page: − and + as wide as the page
// allows, the level as ten blocks and a number, and the stock settings still
// one tap away under 更多设置.
//
// The stock app keeps the volume (docs/research/plays/octave.md, read in the
// carved QML of the stock settings page): the setting is 0 to 10 and
// devManager.setVolume takes ten times that; a build that keeps 0 to 100 is
// stepped ten at a time, as RadioPage's pills do. configManager.volume is the
// factory's own record of it, and CastleRoot puts it back at every app start.
//
// The keys: VolumeKeys with adjusts, so a tap of 音量减 is quieter and of 音量加
// louder — on this page the keys do what their names say. The factory steps
// the volume itself as a short press ends, before the tap is announced; the
// step here sets an absolute value, so whatever the factory stepped to is
// overridden at once. A hold does nothing here. While the page is shown the
// factory volume slider stays away (VolumeKeys keeps it off), and under the
// stock settings page, where 更多设置 pushes, the keys are the factory's again.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: page

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    // The volume as the stock app keeps it: 0 to 10 (page.scaleTop 10), or 0 to 100
    // on a build that keeps the wide scale (page.scaleTop 100, stepped ten at a
    // time). -1 says the stock value was not a number and nothing is known yet.
    property int level: -1
    property int scaleTop: 10

    function goBack() {
        PenSettings.pageStack.pop()
    }

    function readVolume() {
        var v = configManager.volume
        if (typeof v === "number" && !isNaN(v)) {
            page.level = Math.round(v)
            page.scaleTop = page.level > 10 ? 100 : 10
        }
    }

    // Quieter (-1) or louder (1), by one of ten on the native scale and by ten
    // on the wide one. An unknown value starts mid and quiet — the first step
    // lands there, whichever key spoke — and is written to the stock app the
    // moment a finger or a key says otherwise.
    function stepVolume(delta) {
        var step = page.scaleTop === 100 ? 10 : 1
        var at = page.level < 0 ? (page.scaleTop === 100 ? 50 : 3) : page.level + delta * step
        at = Math.max(0, Math.min(page.scaleTop, at))
        page.level = at
        devManager.setVolume(page.scaleTop === 100 ? at : at * 10)
        configManager.volume = at
    }

    // The blocks of the bar that are lit: the level across the whole of it.
    function blocksLit() {
        if (page.level < 0)
            return 0
        return Math.round(page.level * 10 / page.scaleTop)
    }

    Component.onCompleted: page.readVolume()
    // The stock app may have stepped the volume while the page was under
    // another one; read what it keeps on the way back in.
    onVisibleChanged: if (visible) page.readVolume()

    // The ground, as every page of ours: midnight blue, lighter at the top.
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
            text: "音量"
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

    // Quieter: the whole left of the row is the key's target.
    Rectangle {
        x: 10
        y: 34
        width: 88
        height: 68
        radius: 12
        color: lessArea.pressed ? "#303a72" : "#1a214a"
        border.color: page.level === 0 ? "#38417a" : "#cfa85a"
        border.width: 2

        Text {
            anchors.centerIn: parent
            text: "−"
            font.pixelSize: 30
            font.bold: true
            color: page.level === 0 ? "#8a82aa" : "#f9e7b0"
        }

        MouseArea {
            id: lessArea
            anchors.fill: parent
            onClicked: page.stepVolume(-1)
        }
    }

    // Louder: the whole right of the row is the key's target.
    Rectangle {
        x: 222
        y: 34
        width: 88
        height: 68
        radius: 12
        color: moreArea.pressed ? "#303a72" : "#1a214a"
        border.color: page.level >= page.scaleTop ? "#38417a" : "#cfa85a"
        border.width: 2

        Text {
            anchors.centerIn: parent
            text: "+"
            font.pixelSize: 30
            font.bold: true
            color: page.level >= page.scaleTop ? "#8a82aa" : "#f9e7b0"
        }

        MouseArea {
            id: moreArea
            anchors.fill: parent
            onClicked: page.stepVolume(1)
        }
    }

    // The level, as a number and as ten blocks. An unknown level shows -- and
    // an empty bar until a key or a finger speaks.
    Text {
        x: 102
        y: 36
        width: 116
        height: 34
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        text: page.level < 0 ? "--" : page.level
        font.family: "Noto Serif KR"
        font.pixelSize: 28
        color: "#f1e4c0"
    }

    Row {
        x: 103
        y: 78
        spacing: 2

        Repeater {
            model: 10

            Rectangle {
                width: 10
                height: 14
                radius: 2
                color: index < page.blocksLit() ? "#d9b25a" : "#2a3160"
                border.color: "#38417a"
                border.width: 1
            }
        }
    }

    Text {
        x: 0
        y: 104
        width: parent.width
        height: 16
        horizontalAlignment: Text.AlignHCenter
        text: "轻按笔侧的音量键也能调"
        font.pixelSize: 14
        color: "#8a82aa"
    }

    // The stock settings, one tap deeper: the Wi-Fi, the brightness and the
    // rest stay where they were.
    Rectangle {
        x: 86
        y: 122
        width: 148
        height: 44
        radius: 12
        color: stockArea.pressed ? "#303a72" : "#1a214a"
        border.color: "#cfa85a"
        border.width: 1

        Text {
            anchors.centerIn: parent
            text: "更多设置"
            font.pixelSize: 14
            font.bold: true
            color: "#ffe9ad"
        }

        MouseArea {
            id: stockArea
            anchors.fill: parent
            onClicked: PenSettings.pageStack.pushPage(PenSettings.page_sys_settings)
        }
    }

    // The pen's side keys: on this page a tap of 音量减 is quieter and of 音量加
    // louder, and the back key goes back (VolumeKeys.qml).
    VolumeKeys {
        page: page
        adjusts: true
        onTapped: page.stepVolume(key === "down" ? -1 : 1)
        onBack: page.goBack()
    }
}
