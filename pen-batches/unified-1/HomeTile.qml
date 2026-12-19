// HomeTile.qml: one card of the gilt home screen: dark glass in a double gold
// rule, a medallion with the card's sigil and the card's name baked in gold,
// and nothing else (the owner, 2026-12-15: no line under the names). A tall
// card (96 by 124) stands its medallion over its name; a wide one (148 by 58)
// has the name beside the medallion. A finger resting on the card lights its
// plate and a breath of gold round the medallion. Nothing moves here at rest.
import QtQuick 2.9

import "SpellLook.js" as Look

Item {
    id: tileItem

    // key, name, page, x, y, w, h, kind of sigil, actionKind, target
    property var tile
    property bool lit: false
    // How much of a hold of a side key that opens this card has gone by
    // (0 when none holds one).
    property real hold: 0

    readonly property bool tall: tile[6] > 100
    readonly property string art: "../assets/home/"

    Image {
        source: Qt.resolvedUrl(
                    tileItem.art + (tileItem.tall ? "plate-tall" : "plate-wide")
                    + (tileItem.lit ? "-lit" : "") + ".png")
    }

    Image {
        visible: tileItem.lit
        x: tileItem.tall ? 21 : 4
        y: tileItem.tall ? 19 : 7
        source: Qt.resolvedUrl(tileItem.art + (tileItem.tall ? "halo-54" : "halo-44") + ".png")
    }

    Image {
        x: tileItem.tall ? 25 : 8
        y: tileItem.tall ? 23 : 11
        source: Qt.resolvedUrl(
                    tileItem.art + (tileItem.tall ? "med-46" : "med-36")
                    + (tileItem.lit ? "-lit" : "") + ".png")
    }

    Image {
        x: tileItem.tall ? 28 : 11
        y: tileItem.tall ? 26 : 14
        width: tileItem.tall ? 40 : 30
        height: width
        source: Qt.resolvedUrl(tileItem.art + "glow-" + tileItem.tile[7] + ".png")
    }

    Image {
        x: tileItem.tall ? 31 : 13
        y: tileItem.tall ? 29 : 16
        width: tileItem.tall ? 34 : 26
        height: width
        source: Qt.resolvedUrl(tileItem.art + "sig-" + tileItem.tile[7] + ".png")
    }

    // The name in gold: centred under the medallion of a tall card, beside the
    // medallion of a wide one; a finger resting on the card brightens it.
    Image {
        x: tileItem.tall ? Math.round((tileItem.width - width) / 2) : 50
        y: tileItem.tall ? 81 : 21
        opacity: tileItem.lit ? 1.0 : 0.86
        source: Qt.resolvedUrl(tileItem.art + "label-" + tileItem.tile[7] + ".png")
    }

    // The gold line that runs along the foot of the card while a side key is
    // held to open it: how much of the hold has gone by. It shows only while
    // a hold lasts, so nothing moves here at rest.
    Rectangle {
        visible: tileItem.hold > 0
        x: 6
        y: tileItem.height - 9
        width: Math.round((tileItem.width - 12) * tileItem.hold)
        height: 4
        radius: 2
        color: Look.palette.gold
    }
}
