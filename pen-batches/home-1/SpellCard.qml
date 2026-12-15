// SpellCard.qml: one card of the spell home screen's second page (the recorder
// and the four music plays): its sigil, its name and, on a wide card, a line
// under the name, in a plate of the look. A narrow card, under 120 wide, has no
// room beside its sigil: the sigil stands over the name. A press lights the
// plate. Nothing moves here at rest.
import QtQuick 2.9

Item {
    id: tileCard

    // page, label, line under the label, x, y, w, h, kind of sigil, size of the label
    property var card
    property var pal
    property string look
    property bool lit: false

    readonly property bool narrow: card[5] < 120
    readonly property string art: "../assets/spells/" + look + "/"

    // A picture is loaded only when it is shown.
    Image {
        source: Qt.resolvedUrl(
                    tileCard.art + (tileCard.narrow ? "card-narrow" : "card")
                    + (tileCard.lit ? "-lit" : "") + ".png")
    }

    // The colour of the glass behind the sigil in the look "glass".
    Image {
        x: tileCard.narrow ? Math.round((tileCard.width - 44) / 2) : 6
        y: 10
        width: 44
        height: 44
        source: tileCard.look === "glass"
                ? Qt.resolvedUrl(tileCard.art + "glow-" + tileCard.card[7] + ".png") : ""
    }

    Image {
        x: tileCard.narrow ? Math.round((tileCard.width - 26) / 2) : 14
        y: tileCard.narrow ? 7 : 18
        width: tileCard.narrow ? 26 : 28
        height: width
        source: Qt.resolvedUrl(tileCard.art + "sigil-" + tileCard.card[7] + ".png")
    }

    Text {
        x: tileCard.narrow ? 0 : 52
        y: tileCard.narrow ? 34 : 12
        width: tileCard.narrow ? tileCard.width : 92
        horizontalAlignment: tileCard.narrow ? Text.AlignHCenter : Text.AlignLeft
        text: tileCard.card[1]
        font.family: tileCard.pal.title
        font.pixelSize: tileCard.card[8]
        font.letterSpacing: 1
        color: tileCard.lit ? tileCard.pal.lit : tileCard.pal.label
    }

    Text {
        visible: !tileCard.narrow && tileCard.card[2] !== ""
        x: 52
        y: 39
        width: 94
        text: tileCard.card[2]
        font.family: tileCard.pal.sans
        font.pixelSize: 12
        color: tileCard.pal.sub
        elide: Text.ElideRight
    }
}
