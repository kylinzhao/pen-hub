import QtQuick 2.7

// Off-screen harness started by tools/pen_render.sh: loads Page.qml, runs `setup`,
// grabs itself to an image and POSTs the PNG. RAM only.
Item {
    id: shot

    width: 320
    height: 170

    property string setup: ""
    property string postTo: ""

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
        onTriggered: shot.grabToImage(function(result) { shot.send(result) })
    }

    function send(result) {
        var read = new XMLHttpRequest()
        read.responseType = "arraybuffer"
        read.onreadystatechange = function() {
            if (read.readyState !== XMLHttpRequest.DONE)
                return
            shot.post(read.response, 3)
        }
        read.open("GET", result.url)
        read.send()
    }

    // A POST from the pen now and then does not arrive (cause not known), so it is sent again.
    function post(body, triesLeft) {
        if (triesLeft <= 0) {
            console.log("pen-render: the picture could not be sent")
            Qt.quit()
            return
        }
        var out = new XMLHttpRequest()
        out.open("POST", shot.postTo, true)
        out.setRequestHeader("Content-Type", "image/png")
        out.timeout = 4000
        out.onreadystatechange = function() {
            if (out.readyState !== XMLHttpRequest.DONE)
                return
            if (out.status === 200)
                Qt.quit()
            else
                shot.post(body, triesLeft - 1)
        }
        out.ontimeout = function() { shot.post(body, triesLeft - 1) }
        out.send(body)
    }
}
