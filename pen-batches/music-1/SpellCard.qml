// SpellCard.qml: one card of the gilt home screen's second page (the recorder
// and the four music plays): dark glass in a double gold rule, a medallion with
// the card's sigil, the name baked in gold and, on a wide card, a line under
// the name. A narrow card, under 120 wide, has no room beside its medallion:
// the medallion stands over the name. A press lights the plate. Nothing moves
// here at rest.
import QtQuick 2.9

Item {
    id: tileCard

    // page, label, line under the label, x, y, w, h, kind of sigil, size of the label
    property var card
    property bool lit: false

    readonly property bool narrow: card[5] < 120
    readonly property string art: "../assets/home/"

    Image {
        source: Qt.resolvedUrl(
                    tileCard.art + (tileCard.narrow ? "plate-narrow" : "plate")
                    + (tileCard.lit ? "-lit" : "") + ".png")
    }

    Image {
        x: tileCard.narrow ? Math.round((tileCard.width - 30) / 2) : 12
        y: tileCard.narrow ? 6 : 10
        source: Qt.resolvedUrl(tileCard.art + "med-30" + (tileCard.lit ? "-lit" : "") + ".png")
    }

    Image {
        x: tileCard.narrow ? Math.round((tileCard.width - 30) / 2) + 2 : 14
        y: tileCard.narrow ? 8 : 12
        width: 26
        height: 26
        source: Qt.resolvedUrl(tileCard.art + "glow-" + tileCard.card[7] + ".png")
    }

    Image {
        x: tileCard.narrow ? Math.round((tileCard.width - 30) / 2) + 4 : 16
        y: tileCard.narrow ? 10 : 14
        width: 22
        height: 22
        source: Qt.resolvedUrl(tileCard.art + "sig-" + tileCard.card[7] + ".png")
    }

    Image {
        x: tileCard.narrow ? Math.round((tileCard.width - width) / 2) : 52
        y: tileCard.narrow ? 38 : 14
        opacity: tileCard.lit ? 1.0 : 0.86
        source: Qt.resolvedUrl(tileCard.art + "label-" + tileCard.card[7] + ".png")
    }

    Image {
        visible: !tileCard.narrow && tileCard.card[2] !== ""
        x: 52
        y: 36
        source: Qt.resolvedUrl(tileCard.art + "line-" + tileCard.card[7] + ".png")
    }
}
