import QtQuick 2.7

// The off-screen harness of the home screen: loads a page, runs `setup` in
// its own scope once the page is up, grabs itself and quits. The same file
// runs on the pen's qmlscene and in render.py on a Mac.
Item {
    id: shot

    width: 320
    height: 170

    property string page: "CastleHome.qml"
    property string setup: ""
    property string saveTo: "/tmp/ui-preview/out.png"

    Loader {
        id: loader
        anchors.fill: parent
        source: shot.page
    }

    Timer {
        interval: 1500
        running: true
        onTriggered: {
            try {
                if (shot.setup !== "")
                    eval(shot.setup)
            } catch (e) {
                console.log("ui_preview: setup failed: " + e)
            }
            settle.restart()
        }
    }

    // One more frame after the setup, so bindings and layout have run.
    Timer {
        id: settle
        interval: 600
        onTriggered: {
            shot.grabToImage(function(result) {
                if (!result.saveToFile(shot.saveTo))
                    console.log("ui_preview: saveToFile failed: " + shot.saveTo)
                Qt.quit()
            })
        }
    }
}
