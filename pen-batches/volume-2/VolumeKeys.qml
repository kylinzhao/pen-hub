// VolumeKeys.qml: the pen's side keys for one of our pages, so that the keys
// come first and the screen's buttons second.
//
// Held down, a volume key talks: press, speak, release. The factory translation
// page works this way, and the factory app's DevManager reads both keys and
// turns them into signals, so no key event comes to QML for them. Measured on
// the pen (2026-12-15, docs/verification.md): a press is a long one after about
// 0.48 s, and "volDown" or "volUp" is announced when a short press ends, never
// for a long one. So a tap is known the moment it is announced, and a long press
// begins talking half a second after the key went down.
//
// Tapped, a key steps to the next thing (the key nearer the tip, "down") or to
// the previous one ("up"). The back key, if the pen has one and it reaches the
// page as a key event, goes back; that is not measured yet.
//
// A page declares one:
//   VolumeKeys {
//       page: chat
//       onTalkPressed: chat.startRecording()
//       onTalkReleased: chat.stopRecording()
//       onTapped: chat.stepBy(key === "down" ? 1 : -1)
//       onBack: chat.goBack()
//   }
// The keys act only while "page" is the page shown. The factory app steps the
// volume as a short press ends, so the level it had is put back at once, and
// the factory volume slider stays away. (DevManager's setVolumeEnabled is not
// used: measured on the pen on 2026-12-15, it does not stop that step: two
// taps moved the volume from 30 to 0 and back with it set to false.)
import QtQuick 2.9

import "qrc:/sogou/qmls/settings"

import "VolumeKeys.js" as Holders

Item {
    id: keys

    width: 0
    height: 0

    // The page these keys belong to; null while the page is not on the stack.
    property Item page: null
    // A page whose taps adjust something of its own (the volume page turns a
    // tap of 音量减 into quieter and of 音量加 into louder) sets adjusts: true:
    // the level the factory stepped as the short press ended is then left to
    // the page, which sets an absolute value of its own, and nothing is put
    // back. The slider stays away while the page is shown, as ever.
    property bool adjusts: false
    // Shown, as the factory page stack shows a page: it keeps the pages under
    // the top one invisible.
    readonly property bool active: page !== null && page.visible

    signal talkPressed(string key)
    signal talkReleased(string key)
    signal tapped(string key)
    signal back()

    property bool _held: false
    property bool _sliderWasShown: true
    property bool _downHeld: false
    property bool _upHeld: false
    property int _level: 0

    function _take() {
        keys._level = configManager.volume
        if (!keys._held) {
            keys._held = true
            keys._sliderWasShown = PenSettings.showVolumeSlider
            Holders.holders += 1
        }
        PenSettings.showVolumeSlider = false
    }

    function _giveBack() {
        keys._downHeld = false
        keys._upHeld = false
        if (keys._held) {
            keys._held = false
            Holders.holders -= 1
            if (Holders.holders <= 0) {
                Holders.holders = 0
                PenSettings.showVolumeSlider = keys._sliderWasShown
            }
        }
    }

    // A short press has just ended: its tap acts at once, now that the long
    // press it might have become is known not to have come.
    function _announced(key) {
        if (!keys.active || keys._downHeld || keys._upHeld)
            return
        if (!keys.adjusts)
            devManager.setVolume(keys._level)
        keys.tapped(key)
    }

    function _hold(key) {
        if (!keys.active)
            return
        if (key === "down")
            keys._downHeld = true
        else
            keys._upHeld = true
        keys.talkPressed(key)
    }

    function _release(key) {
        if (key === "down")
            keys._downHeld = false
        else
            keys._upHeld = false
        if (keys.active)
            keys.talkReleased(key)
    }

    onActiveChanged: {
        if (keys.active) {
            keys._take()
            // After the factory stack has put the page in place, the keys take
            // the focus, so that a key event (the back key) comes here.
            Qt.callLater(keys.forceActiveFocus)
        } else {
            keys._giveBack()
        }
    }
    Component.onCompleted: if (keys.active) keys._take()
    Component.onDestruction: keys._giveBack()

    Keys.onPressed: {
        if (keys.active && event.key === Qt.Key_Escape) {
            event.accepted = true
            keys.back()
        }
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
