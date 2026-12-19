// PenKit.js: what the pages of the music plays share. A library: no state of
// its own beyond the address of the hook's loopback server.
//
//   Kit.post(verb, body, function(status, data) { ... })
//       POST /<verb>: the hook runs pen_cmd.sh <verb> and answers its stdout
//       as JSON. A verb that starts a sound returns at once; the sound itself
//       reports through a state file.
//   Kit.readState(name, function(frame) { ... }, function() { ... })
//       GET /state/<name>: the state file /tmp/vibewand-pen-cmd/<name>.json as
//       the running helper last wrote it, with no shell in between. The second
//       function is called when there is none yet (before the first frame, or
//       after the sound stopped).
//
// A page polls from its own Timer (QtQuick 2.9), so the Timer's life is the
// page's. JavaScript 5 only: the pen's Qt is 5.9 and tests/test_unified.py
// checks for anything newer.
.pragma library

var HOST = "http://127.0.0.1:18791"

function post(verb, body, onDone) {
    var xhr = new XMLHttpRequest()
    xhr.open("POST", HOST + "/" + verb, true)
    xhr.timeout = 40000
    xhr.onreadystatechange = function() {
        if (xhr.readyState !== XMLHttpRequest.DONE)
            return
        var data = null
        try {
            data = JSON.parse(xhr.responseText)
        } catch (e) {
            data = null
        }
        onDone(xhr.status, data)
    }
    xhr.ontimeout = function() {
        onDone(0, null)
    }
    // No hook to reach (the app is starting, or is gone): the page must hear
    // it, or it waits for an answer that never comes.
    xhr.onerror = function() {
        onDone(0, null)
    }
    if (body === undefined)
        body = ""
    xhr.send(body)
}

function readState(name, onFrame, onMissing) {
    var xhr = new XMLHttpRequest()
    xhr.open("GET", HOST + "/state/" + name, true)
    xhr.timeout = 1500
    xhr.onreadystatechange = function() {
        if (xhr.readyState !== XMLHttpRequest.DONE)
            return
        var data = null
        try {
            data = JSON.parse(xhr.responseText)
        } catch (e) {
            data = null
        }
        if (xhr.status === 200 && data) {
            onFrame(data)
        } else if (onMissing) {
            onMissing()
        }
    }
    xhr.ontimeout = function() {
        if (onMissing)
            onMissing()
    }
    xhr.onerror = function() {
        if (onMissing)
            onMissing()
    }
    xhr.send()
}

// One decimal, with a leading plus when signed; "--" for nothing.
function fmt1(x, signed) {
    if (x === undefined || x === null || isNaN(x))
        return "--"
    var t = (Math.round(x * 10) / 10).toFixed(1)
    if (signed && x > 0)
        return "+" + t
    return t
}

function fmt0(x) {
    if (x === undefined || x === null || isNaN(x))
        return "--"
    return "" + Math.round(x)
}

// The English name of a MIDI note, sharps only: 69 is A4, 60 is C4.
var NOTE_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

function noteName(midi) {
    var n = Math.round(midi)
    return NOTE_NAMES[((n % 12) + 12) % 12] + (Math.floor(n / 12) - 1)
}
