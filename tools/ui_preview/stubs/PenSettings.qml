pragma Singleton
import QtQuick 2.9
QtObject {
    property PageStack pageStack: PageStack {}
    // The factory volume slider; VolumeKeys keeps it away while a page has the keys.
    property bool showVolumeSlider: true
    readonly property int page_dictionary_main: 101
    readonly property int page_dialogue_trans: 102
    readonly property int page_new_words_book: 103
    readonly property int page_history: 104
    readonly property int page_sys_settings: 105
}
