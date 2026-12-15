// SpellTile.qml: one tile of the gilt home screen's first page.
//
// A tile of the first row is a medallion, a beaded gold ring round dark glass
// lit in the tile's own colour, with the tile's sigil in gold on it and the
// tile's name under it, baked in gold. The two rows under it carry the sigil in
// its light, without a ring, and the name; a finger resting on one lights a
// ring round the sigil. Nothing moves here at rest.
import QtQuick 2.9

Item {
    id: tileItem

    // key, label, x, y, w, h, fontSize, labelCenterY (relative to the tile), actionKind, stockPageId
    property var tile
    property bool lit: false

    readonly property bool tall: tile[5] > 44
    readonly property string art: "../assets/home/"

    // The first row sits under the header's rule (y 18): the medallion is y 20 to 56.
    Image {
        visible: tileItem.tall && tileItem.lit
        anchors.horizontalCenter: parent.horizontalCenter
        y: 14
        source: Qt.resolvedUrl(tileItem.art + "halo-48.png")
    }

    Image {
        visible: tileItem.tall
        anchors.horizontalCenter: parent.horizontalCenter
        y: 20
        source: Qt.resolvedUrl(tileItem.art + "med-36" + (tileItem.lit ? "-lit" : "") + ".png")
    }

    Image {
        visible: tileItem.tall
        anchors.horizontalCenter: parent.horizontalCenter
        y: 23
        width: 30
        height: 30
        source: Qt.resolvedUrl(tileItem.art + "glow-" + tileItem.tile[0] + ".png")
    }

    Image {
        visible: tileItem.tall
        anchors.horizontalCenter: parent.horizontalCenter
        y: 25
        width: 26
        height: 26
        source: Qt.resolvedUrl(tileItem.art + "sig-" + tileItem.tile[0] + ".png")
    }

    // A finger resting on a small tile lights a ring round its sigil.
    Image {
        visible: !tileItem.tall && tileItem.lit
        anchors.horizontalCenter: parent.horizontalCenter
        y: -13
        source: Qt.resolvedUrl(tileItem.art + "halo-40.png")
    }

    Image {
        visible: !tileItem.tall && tileItem.lit
        anchors.horizontalCenter: parent.horizontalCenter
        y: -6
        source: Qt.resolvedUrl(tileItem.art + "med-26-lit.png")
    }

    Image {
        visible: !tileItem.tall
        anchors.horizontalCenter: parent.horizontalCenter
        y: -7
        width: 30
        height: 30
        source: Qt.resolvedUrl(tileItem.art + "glow-" + tileItem.tile[0] + ".png")
    }

    Image {
        visible: !tileItem.tall
        anchors.horizontalCenter: parent.horizontalCenter
        y: -5
        width: 24
        height: 24
        source: Qt.resolvedUrl(tileItem.art + "sig-" + tileItem.tile[0] + ".png")
    }

    // The name in gold; a finger resting on the tile brightens it.
    Image {
        anchors.horizontalCenter: parent.horizontalCenter
        y: tileItem.tall ? 58 : 21
        opacity: tileItem.lit ? 1.0 : 0.86
        source: Qt.resolvedUrl(tileItem.art + "label-" + tileItem.tile[0] + ".png")
    }
}
