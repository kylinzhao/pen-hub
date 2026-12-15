import QtMultimedia 5.9
import QtQuick 2.7

// The off-screen probe of the home's melody: loads the page and, twice a
// second, prints the state of the Audio element it finds in it, until the
// melody ends or thirteen seconds have passed. tools/ui_preview/chime_pen.sh
// reads the lines. It says nothing about loudness: at volume zero the pen's
// speaker stays closed while all of this happens.
Item {
    id: probe

    width: 320
    height: 170

    Loader {
        id: loader
        anchors.fill: parent
        source: "unified/CastleHome.qml"
    }

    // An Audio element is no Item: the home keeps it in its data, not its children.
    function audioOf(item) {
        var i, child
        for (i = 0; i < item.data.length; i++) {
            child = item.data[i]
            if (child.playbackState !== undefined)
                return child
        }
        return null
    }

    Timer {
        interval: 500
        running: true
        repeat: true
        property int ticks: 0

        onTriggered: {
            var audio = probe.audioOf(loader.item)
            ticks++
            if (!audio) {
                console.log("chime-probe " + Date.now() + " no Audio element in the home")
                return
            }
            console.log("chime-probe " + Date.now() + " playbackState " + audio.playbackState
                        + " status " + audio.status + " error " + audio.error)
            if (audio.status === Audio.EndOfMedia || ticks > 26)
                Qt.quit()
        }
    }
}
