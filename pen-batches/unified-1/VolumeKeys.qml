// VolumeKeys.qml: the pen's side keys for one of our pages, so that the keys
// come first and the screen's buttons second.
//
// Held down, a volume key talks: press, speak, release. The factory translation
// page works this way, and the factory app's DevManager reads both keys and
// turns them into signals, so no key event comes to QML for them. Tapped, a key
// steps to the next thing (the key nearer the tip, "down") or to the previous
// one ("up"). The back key, when it reaches the page as a key event, goes back.
//
// A page declares one:
//   VolumeKeys {
//       page: chat
//       onTalkPressed: chat.startRecording()
//       onTalkReleased: chat.stopRecording()
//       onTapped: chat.stepBy(key === "down" ? 1 : -1)
//       onBack: chat.goBack()
//   }
// The keys act only while "page" is the page shown, and while it is, the
// volume itself does not change and the factory volume slider stays away.
//
// The factory app announces a key as "volDown" too, and whether that is at the
// press or at the end of a short one is measured on the pen (docs/verification.md).
// So a tap is not announced at once: it waits "holdMs", and a long press inside
// that time cancels it; what comes while a key is held, or just after a talk
// ended, is never a tap.
import QtQuick 2.9

import "VolumeKeys.js" as Holders

Item {
    id: keys

    width: 0
    height: 0

    // The page these keys belong to; null while the page is not on the stack.
    property Item page: null
    readonly property bool active: page !== null && PenSettings.pageStack !== null
                                    && PenSettings.pageStack.currentItem === page
    // A little longer than the factory app takes to call a press a long one.
    property int holdMs: 800

    signal talkPressed(string key)
    signal talkReleased(string key)
    signal tapped(string key)
    signal back()

    property bool _held: false
    property bool _sliderWasShown: true
    property bool _downHeld: false
    property bool _upHeld: false
    property double _talkEndedAt: -10000

    function _take() {
        if (!keys._held) {
            keys._held = true
            keys._sliderWasShown = PenSettings.showVolumeSlider
            Holders.holders += 1
        }
        devManager.setVolumeEnabled(false)
        PenSettings.showVolumeSlider = false
        keys.forceActiveFocus()
    }

    function _giveBack() {
        tapDown.stop()
        tapUp.stop()
        keys._downHeld = false
        keys._upHeld = false
        if (keys._held) {
            keys._held = false
            Holders.holders -= 1
            if (Holders.holders <= 0) {
                Holders.holders = 0
                devManager.setVolumeEnabled(true)
                PenSettings.showVolumeSlider = keys._sliderWasShown
            }
        }
    }

    function _announced(key) {
        if (!keys.active)
            return
        if (keys._downHeld || keys._upHeld || Date.now() - keys._talkEndedAt < 700)
            return
        if (key === "down")
            tapDown.restart()
        else
            tapUp.restart()
    }

    function _hold(key) {
        if (!keys.active)
            return
        if (key === "down") {
            tapDown.stop()
            keys._downHeld = true
        } else {
            tapUp.stop()
            keys._upHeld = true
        }
        keys.talkPressed(key)
    }

    function _release(key) {
        if (key === "down")
            keys._downHeld = false
        else
            keys._upHeld = false
        if (keys.active)
            keys.talkReleased(key)
        keys._talkEndedAt = Date.now()
    }

    onActiveChanged: {
        if (keys.active)
            keys._take()
        else
            keys._giveBack()
    }
    Component.onCompleted: if (keys.active) keys._take()
    Component.onDestruction: keys._giveBack()

    Keys.onEscapePressed: {
        if (keys.active) {
            keys.back()
            event.accepted = true
        }
    }

    property Timer tapDown: Timer {
        interval: keys.holdMs
        onTriggered: if (keys.active) keys.tapped("down")
    }
    property Timer tapUp: Timer {
        interval: keys.holdMs
        onTriggered: if (keys.active) keys.tapped("up")
    }

    Connections {
        target: devManager
        ignoreUnknownSignals: true

        onVolDown: keys._announced("down")
        onVolUp: keys._announced("up")
        onLongVolDownPressed: keys._hold("down")
        onLongVolUpPressed: keys._hold("up")
        onLongVolDownReleased: keys._release("down")
        onLongVolUpReleased: keys._release("up")
    }
}
