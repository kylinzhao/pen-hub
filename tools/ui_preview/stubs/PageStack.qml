import QtQuick 2.9
QtObject {
    function push(page) { console.log("HARNESS push " + page); return null }
    function pushPage(page) { console.log("HARNESS pushPage " + page); return null }
    function pop() { console.log("HARNESS pop") }
}
