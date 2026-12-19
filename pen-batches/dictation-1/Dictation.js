// Dictation.js: what DictationPage.qml hands DictationRunPage.qml. The stock
// page stack takes a page by its URL alone, so the round to show travels this
// way. JavaScript 5, as PenKit.js: the pen's Qt is 5.9.
.pragma library

var sid = ""        // the round the run page is to show; "" once it is closed
var fresh = false   // opened from 开始听写: "frame" is dict-open's answer and its reading has not begun
var frame = null    // that answer
var title = ""      // what the round is: "生词本 当天", "错词" or the name of a book
