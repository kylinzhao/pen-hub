// SpellCard.qml: one of the four music plays on the spell home screen's second
// page: its sigil, its name and a line under the name, in a plate of the look.
// A press lights the plate. Nothing moves here at rest.
import QtQuick 2.9

Item {
    id: card

    // page, label, line under the label, x, y, kind of sigil
    property var play
    property var pal
    property string look
    property bool lit: false

    readonly property string art: "../assets/spells/" + look + "/"

    // A picture is loaded only when it is shown.
    Image {
        source: Qt.resolvedUrl(card.art + "card" + (card.lit ? "-lit" : "") + ".png")
    }

    // The colour of the glass behind the sigil in the look "glass".
    Image {
        x: 6
        y: 10
        width: 44
        height: 44
        source: card.look === "glass" ? Qt.resolvedUrl(card.art + "glow-" + card.play[5] + ".png") : ""
    }

    Image {
        x: 14
        y: 18
        width: 28
        height: 28
        source: Qt.resolvedUrl(card.art + "sigil-" + card.play[5] + ".png")
    }

    Text {
        x: 52
        y: 12
        width: 92
        text: card.play[1]
        font.family: card.pal.title
        font.pixelSize: 17
        font.letterSpacing: 1
        color: card.lit ? card.pal.lit : card.pal.label
    }

    Text {
        x: 52
        y: 38
        width: 94
        text: card.play[2]
        font.family: card.pal.sans
        font.pixelSize: 10
        color: card.pal.sub
        elide: Text.ElideRight
    }
}
