import QtQuick 2.7

// Off-screen harness started by tools/pen_render.sh: loads Page.qml, runs `setup`,
// grabs itself to a PNG file in RAM and quits.
Item {
    id: shot

    width: 320
    height: 170

    property string setup: ""
    property string saveTo: "/tmp/pen-render/out.png"

    Loader {
        id: loader
        anchors.fill: parent
        source: "Page.qml"
    }

    Timer {
        interval: 2500
        running: true
        onTriggered: {
            try {
                if (shot.setup !== "")
                    eval(shot.setup)
            } catch (e) {
                console.log("pen-render: setup failed: " + e)
            }
            settle.restart()
        }
    }

    // One more frame after the setup, so bindings and layout have run.
    Timer {
        id: settle
        interval: 400
        onTriggered: {
            shot.grabToImage(function(result) {
                if (!result.saveToFile(shot.saveTo))
                    console.log("pen-render: saveToFile failed: " + shot.saveTo)
                Qt.quit()
            })
        }
    }
}
