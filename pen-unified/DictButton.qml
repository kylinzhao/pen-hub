// DictButton.qml: one button of the 听写 pages. Its words are 16 pixels (14 in
// a narrow one), with a smaller line under them when it has one. Picked, it is
// gold like a card the home shows in use; gold, it is the start, a gold ground
// with dark words; dim, it takes no tap. The page places it: 44 pixels high or
// more, as a finger needs.
import QtQuick 2.9

Rectangle {
    id: button

    property string label: ""
    property string note: ""
    // The size of its words: 16, or 14 where the button is narrow.
    property int size: 16
    property bool picked: false
    property bool gold: false
    property bool dim: false
    signal clicked()

    radius: 8
    color: gold ? (area.pressed ? "#ffe08a" : "#ffd35e")
         : area.pressed ? "#303a72"
         : picked ? "#3a2f14" : "#161c44"
    border.width: 1
    border.color: gold ? "#fff3c9" : picked ? "#ffd35e" : "#3f4882"

    Text {
        x: 4
        y: button.note === "" ? 0 : 4
        width: parent.width - 8
        height: button.note === "" ? parent.height : 22
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        text: button.label
        font.pixelSize: button.gold ? 20 : button.size
        font.bold: true
        color: button.gold ? "#1a1405" : button.dim ? "#777ea8" : "#fff7df"
        elide: Text.ElideRight
    }

    Text {
        visible: button.note !== ""
        x: 4
        y: 26
        width: parent.width - 8
        height: 16
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        text: button.note
        font.pixelSize: 12
        color: button.gold ? "#1a1405" : button.dim ? "#777ea8" : "#8b94c8"
        elide: Text.ElideRight
    }

    MouseArea {
        id: area

        anchors.fill: parent
        enabled: !button.dim
        onClicked: button.clicked()
    }
}
