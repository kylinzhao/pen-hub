import QtQuick 2.7

// Shot.qml — renders a page of the pen's UI off screen and sends the picture to the Mac.
//
// The pen's screen is composited by Weston on the GPU, so /dev/fb0 reads as
// zeros and no screenshot can be taken from it. This harness loads the page
// with the pen's own Qt (its fonts, its layout), runs `setup` as JavaScript
// once the page has settled, grabs itself to an image and POSTs the PNG.
// Started by tools/pen_render.sh with -platform offscreen, in RAM only.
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

    // The first request after the pen has been idle is often lost, so post again.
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
