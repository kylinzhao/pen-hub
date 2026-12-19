// HomeKeys.qml: the pen's side keys on the castle home. Held, a key opens a
// page with no tap on the small screen (the owner, 2026-12-19: on the home,
// 音量加 held three seconds opens 语音速记, 音量减 held five the 录音 — the
// first ten the owner shortened the same evening).
//
// The keys reach QML as DevManager's signals, never as key events, and it
// calls a press long after about 0.48 s (VolumeKeys.qml has the measurement).
// The hold is counted from there, so the goal is the rest of the hold, in
// hundreds of a second: 25 more make about three seconds in the hand, 50 more
// about five. While a key is down, the home turns to the page of the card the
// hold opens, lights the card and runs a gold line along its foot (HomeTile's
// hold): what will open, and how much is left.
//
// A tap stays the factory's: it steps the volume, as it does on the home
// today. Only a hold is taken, and only while the home is the page shown —
// the pages the cards open talk with the same keys through their own
// VolumeKeys, and the home must not hear them there.
import QtQuick 2.9

import "qrc:/sogou/qmls/settings"

import "VolumeKeys.js" as Holders

Item {
    id: homeKeys

    width: 0
    height: 0

    // The home these keys belong to; the keys act only while it is the page
    // shown, which the factory stack shows as the page's own visibility.
    property Item page: null
    readonly property bool active: page !== null && page.visible

    signal memoRequested()
    signal recordRequested()
    signal holdStarted(string key)
    signal holdMoved(real part)
    signal holdEnded()

    // The key now held ("" when none is), how many hundredths of its hold
    // have gone by, and where the factory slider was.
    property string holding: ""
    property int held: 0
    property real part: 0
    property bool _sliderWasShown: true

    // The rest of the hold, in hundreds of a second, counted from the moment
    // DevManager calls the press long.
    function goalOf(key) {
        return key === "up" ? 25 : 50
    }

    // The card a hold of a key opens.
    function targetOf(key) {
        return key === "up" ? "memo" : "record"
    }

    function _begin(key) {
        if (!homeKeys.active || homeKeys.holding !== "")
            return
        homeKeys.holding = key
        homeKeys.held = 0
        homeKeys.part = 0
        homeKeys._sliderWasShown = PenSettings.showVolumeSlider
        PenSettings.showVolumeSlider = false
        Holders.holders += 1
        homeKeys.holdStarted(key)
    }

    // A hundredth more of the hold; the goal's own opens the page.
    function _tick() {
        if (homeKeys.holding === "")
            return
        homeKeys.held += 1
        homeKeys.part = Math.min(1, homeKeys.held / homeKeys.goalOf(homeKeys.holding))
        homeKeys.holdMoved(homeKeys.part)
        if (homeKeys.held >= homeKeys.goalOf(homeKeys.holding))
            homeKeys._fire()
    }

    function _fire() {
        var key = homeKeys.holding
        homeKeys._end()
        if (homeKeys.targetOf(key) === "memo")
            homeKeys.memoRequested()
        else
            homeKeys.recordRequested()
    }

    function _end() {
        if (homeKeys.holding === "")
            return
        homeKeys.holding = ""
        homeKeys.held = 0
        homeKeys.part = 0
        Holders.holders -= 1
        if (Holders.holders <= 0) {
            Holders.holders = 0
            PenSettings.showVolumeSlider = homeKeys._sliderWasShown
        }
        homeKeys.holdEnded()
    }

    function _released(key) {
        if (homeKeys.holding === key)
            homeKeys._end()
    }

    // The hold ticks while a key is down and the home is the page shown; the
    // binding restarts it when a hold begins.
    Timer {
        interval: 100
        repeat: true
        running: homeKeys.active && homeKeys.holding !== ""
        onTriggered: homeKeys._tick()
    }

    // The home covered by a page ends a hold at once, whatever became of the
    // key: the page that opened talks to the keys itself now.
    onActiveChanged: if (!homeKeys.active) homeKeys._end()
    Component.onDestruction: homeKeys._end()

    Connections {
        target: devManager
        ignoreUnknownSignals: true

        onLongVolUpPressed: homeKeys._begin("up")
        onLongVolDownPressed: homeKeys._begin("down")
        onLongVolUpReleased: homeKeys._released("up")
        onLongVolDownReleased: homeKeys._released("down")
    }
}
