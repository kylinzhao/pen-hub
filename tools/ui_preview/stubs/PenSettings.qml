pragma Singleton
import QtQuick 2.9
QtObject {
    property PageStack pageStack: PageStack {}
    readonly property int page_dictionary_main: 101
    readonly property int page_dialogue_trans: 102
    readonly property int page_new_words_book: 103
    readonly property int page_history: 104
    readonly property int page_sys_settings: 105
}
