// SettingsVoiceRow.qml: the 音色 cell of the factory 设置 page.
//
// The owner asked for the voice choice in 设置 (2026-12-16). That page is the
// factory's (SysSettingsPage.qml, carved from the factory app by
// scripts/extract_official.py): a GridView of cells 160 by 60 over a ListModel
// of 13 rows that its own Component.onCompleted fills, each row {name, pageId,
// iconSource}, and a tap on a row calls PenSettings.pageStack.pushSettingsPage
// (pageId). Nothing of it is changed on disk or in the hook. When the page
// becomes the one shown, its model gets one row more at INDEX in the shape the
// factory's delegate reads, with an id pushSettingsPage does not know (its
// default does nothing), and one transparent MouseArea is put into the grid's
// content item over that row's cell, where it moves with the content. A tap
// there opens VoicesPage.qml. It is done again for each new settings page.
//
// Measured on the pen's own Qt 5.9.4, in RAM (2026-12-16): a function a QML
// file declares cannot be reassigned ("Cannot assign to read-only property"),
// so pushSettingsPage cannot be intercepted; a delegate swapped at run time
// for a wrapper that loads the old one in a Loader loses the model's names
// inside it; there is no itemAtIndex. A row's cell is where the view puts its
// delegates: column times cellWidth and row times cellHeight, the columns
// being the width over the cell width. A view gives every row it makes the
// height 1, and a row made after the area would stand over it and take its
// tap: in the real app the fourteen rows all came after the area (so the area
// is 2 high).
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

Item {
    id: row

    width: 0
    height: 0

    // The factory page stack, PenSettings.pageStack of the home.
    property var stack: null
    // An id no factory page has.
    readonly property int pageId: 9001
    // Where the row stands: in the second row of the grid, where 蓝牙 is on
    // the factory's; the rows after it move down one cell.
    readonly property int index: 2
    // The factory's tile inside its cell: a Rectangle of 156 by 56 at the cell's corner.
    readonly property int tileWidth: 156
    readonly property int tileHeight: 56
    // The rows the factory's page fills its model with.
    readonly property int factoryRows: 13
    // Above the rows of the view, which stand at 1.
    readonly property int aboveRows: 2

    // The grid dressed, and the area over our cell in it; both go when the page does.
    property var grid: null
    property var cell: null

    Component {
        id: cellArea

        MouseArea {
            z: row.aboveRows
            width: row.tileWidth
            height: row.tileHeight
            onClicked: row.open()
        }
    }

    Connections {
        target: row.stack
        onCurrentItemChanged: row.dress(row.stack.currentItem)
    }

    function open() {
        row.stack.push(Qt.resolvedUrl("VoicesPage.qml"))
    }

    // The grid of a page, by its shape: a GridView is the child that has cells.
    // The factory's page may keep its content in a child, so two levels are looked at.
    function gridOf(page, depth) {
        if (page === null || page === undefined)
            return null
        var kids = page.children, i, c
        for (i = 0; i < kids.length; i++) {
            c = kids[i]
            if (c.cellWidth !== undefined && c.model !== undefined && c.count !== undefined)
                return c
        }
        if (depth > 0) {
            for (i = 0; i < kids.length; i++) {
                c = gridOf(kids[i], depth - 1)
                if (c !== null)
                    return c
            }
        }
        return null
    }

    // dress(page): give the factory's settings page its 音色 row, once per page.
    // Any other page is left alone. Says whether a row was put in.
    function dress(page) {
        var g = gridOf(page, 2)
        if (g === null || g === row.grid)
            return false
        var m = g.model
        if (m.count !== row.factoryRows || m.get(0).pageId !== PenSettings.page_user_info
                || m.get(1).pageId !== PenSettings.page_wifi_settings)
            return false
        m.insert(row.index, { "name": "音色", "pageId": row.pageId,
                              "iconSource": AppTheme.currentTheme.icon_auto_play_audio })
        var cols = Math.max(1, Math.floor(g.width / g.cellWidth))
        row.grid = g
        row.cell = cellArea.createObject(g.contentItem, {
            "x": (row.index % cols) * g.cellWidth,
            "y": Math.floor(row.index / cols) * g.cellHeight
        })
        return true
    }
}
