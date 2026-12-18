pragma Singleton
import QtQuick 2.9

// The stock app's keys: the signals its DevManager sends, and the volume it steps.
QtObject {
    signal volDown()
    signal volUp()
    signal longVolDownPressed()
    signal longVolDownReleased()
    signal longVolUpPressed()
    signal longVolUpReleased()

    function setVolume(level) { console.log("stub: volume " + level) }
    // The pages keep the screen lit for a round with it, as the stock app's does.
    function setScrBrightTimeTimerEnabled(on) {}
}
