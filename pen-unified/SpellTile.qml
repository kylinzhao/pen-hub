// SpellTile.qml: one tile of the spell home screen's first page.
//
// A tall tile (the first row) is a plate or a window with a sigil above its
// name; a flat one (the two rows under it) is a small sigil above its name,
// and only a press gives it a frame. The sigil is the tile's spell: an object
// and a star, in the art of the look. Nothing moves here at rest.
import QtQuick 2.9

Item {
    id: tileItem

    // key, label, x, y, w, h, fontSize, labelCenterY (relative to the tile), actionKind, stockPageId
    property var tile
    property var pal
    property string look
    property bool lit: false

    readonly property bool tall: tile[5] > 44
    readonly property bool wide: tile[4] > 100
    readonly property string art: "../assets/spells/" + look + "/"
    readonly property string plate: wide ? "frame-wide" : "frame-tall"
    readonly property string cell: wide ? "cell-wide" : "cell-tall"
    readonly property int iconSize: tall ? 30 : 22

    // A picture is loaded only when it is shown: the looks do not all have every
    // plate, and an Image reads its source whether or not it is visible.

    // The first row sits under the header's rule (y 18): its plate is y 20 to 80.
    Image {
        x: 3
        y: 20
        source: tileItem.tall && tileItem.look !== "glass"
                ? Qt.resolvedUrl(tileItem.art + tileItem.plate + (tileItem.lit ? "-lit" : "") + ".png") : ""
    }

    // The look "glass": a lancet window whose glass is lit in the tile's colour.
    Image {
        x: 3
        y: 20
        source: tileItem.tall && tileItem.look === "glass"
                ? Qt.resolvedUrl(tileItem.art + "arch-" + tileItem.tile[0] + (tileItem.lit ? "-lit" : "") + ".png") : ""
    }

    // Only a press gives a flat tile its frame.
    Image {
        visible: !tileItem.tall
        x: 3
        y: 2
        source: tileItem.lit ? Qt.resolvedUrl(tileItem.art + tileItem.cell + "-lit.png") : ""
    }

    // The colour of the glass behind a sigil in the look "glass".
    Image {
        visible: tileItem.look === "glass"
        width: tileItem.tall ? 44 : 30
        height: width
        anchors.horizontalCenter: parent.horizontalCenter
        y: tileItem.tall ? 22 : 0
        source: tileItem.look === "glass"
                ? Qt.resolvedUrl(tileItem.art + (tileItem.tall ? "glow-" : "haze-") + tileItem.tile[0] + ".png") : ""
    }

    Image {
        anchors.horizontalCenter: parent.horizontalCenter
        y: tileItem.tall ? 25 : 3
        width: tileItem.iconSize
        height: tileItem.iconSize
        source: Qt.resolvedUrl(tileItem.art + "sigil-" + tileItem.tile[0] + ".png")
    }

    Text {
        anchors.horizontalCenter: parent.horizontalCenter
        y: Math.round(tile[7] - height / 2)
        text: tile[1]
        font.family: tileItem.tall ? tileItem.pal.title : tileItem.pal.sans
        font.pixelSize: tile[6]
        font.letterSpacing: 1
        color: tileItem.lit ? tileItem.pal.lit : tileItem.pal.label
    }
}
