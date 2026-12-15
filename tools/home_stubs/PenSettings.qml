pragma Singleton
import QtQuick 2.9

// The stock page stack, which here only writes down what was asked of it.
QtObject {
    // The factory volume slider's switch, which our pages turn off.
    property bool showVolumeSlider: true
    property QtObject pageStack: QtObject {
        function push(page) { console.log("stub: push " + page) }
        function pushPage(page) { console.log("stub: pushPage " + page) }
        function pop() { console.log("stub: pop") }
    }
    readonly property int page_dictionary_main: 1
    readonly property int page_dialogue_trans: 2
    readonly property int page_new_words_book: 3
    readonly property int page_history: 4
    readonly property int page_sys_settings: 5
}
