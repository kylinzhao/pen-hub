// KeyMenu.qml: the list of the games, driven by the side keys (games.md §2 and
// §11). Rows 44 px high, three of them shown: the framed one gold, the third
// cut off by the foot of the screen to say there is more. The page that holds
// it owns the keys and calls step() on a tap of 音量加 or 音量减 and choose() on
// a hold of either; the place is place(), "3/31". A finger frames a row with a
// tap and chooses it with a second one. Nothing here runs on its own.
//
//   KeyMenu {
//       id: menu
//       y: 44
//       width: parent.width
//       rows: [{name: "小星星", sub: "A · 12345"}, ...]
//       onChosen: page.play(index)
//   }
import QtQuick 2.9

Item {
    id: menu

    // What a row says: its name at 16 px and, under it, its line at 12 px.
    property var rows: []
    // The framed row.
    property int at: 0
    readonly property int rowH: 44
    readonly property int shown: 3

    signal chosen(int index)
    signal stepped(int index)

    height: rowH * shown
    clip: true

    function step(by) {
        if (rows.length < 1)
            return
        at = (at + by + rows.length) % rows.length
        stepped(at)
    }

    function choose() {
        if (rows.length > 0)
            chosen(at)
    }

    // The first row on show: the framed one is the middle one whenever it can be.
    function first() {
        return Math.max(0, Math.min(at - 1, rows.length - shown))
    }

    function place() {
        return (at + 1) + "/" + rows.length
    }

    function tap(row) {
        if (row === at)
            choose()
        else
            at = row
    }

    Repeater {
        model: menu.shown

        Rectangle {
            property int row: menu.first() + index
            property bool framed: row === menu.at
            readonly property var line: row < menu.rows.length ? menu.rows[row] : {name: "", sub: ""}

            y: index * menu.rowH
            width: menu.width
            height: menu.rowH
            radius: 10
            color: framed ? "#2a2410" : "#111638"
            border.color: framed ? "#ffd35e" : "#3f4882"
            border.width: framed ? 2 : 1
            visible: row < menu.rows.length

            Text {
                x: 12
                y: 3
                width: parent.width - 24
                text: parent.line.name
                font.pixelSize: 16
                font.bold: true
                color: parent.framed ? "#ffd35e" : "#fff7df"
                elide: Text.ElideRight
            }

            Text {
                x: 12
                y: 24
                width: parent.width - 24
                text: parent.line.sub
                font.pixelSize: 12
                color: parent.framed ? "#ffe9ad" : "#8b94c8"
                elide: Text.ElideRight
            }

            MouseArea {
                anchors.fill: parent
                enabled: parent.visible
                onClicked: menu.tap(parent.row)
            }
        }
    }
}
