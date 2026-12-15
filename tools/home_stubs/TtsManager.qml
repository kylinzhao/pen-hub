pragma Singleton
import QtQuick 2.9

// The stock speech, which here only writes down what was asked of it.
QtObject {
    function stop() { console.log("stub: tts stop") }
}
