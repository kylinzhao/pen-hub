// RadioCityPage.qml: 选城市, the radio's picker inside /oem/bin/dicpen.
// One row of cities, the stations of the city picked, and the ten stations
// heard last. A tap on a station starts it (radio-start) and goes back to the
// listening page, which reads what plays from radio-state.json.
//
//   radio-cities            the cities of the directory
//   radio-list <city>       the stations of a city
//   radio-prefs             the city to open on, and the stations heard last
//   radio-save <json>       the city tapped becomes the one to open on
//   radio-geoip             自动定位: the city of the pen's public address
//   radio-start <station>
//
// The six stations of a city fit the page: a directory with more per city
// (a later refresh) shows the first six until this grows a list that scrolls.
import QtQuick 2.9

import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/settings"

import "PenKit.js" as Kit

Item {
    id: picker

    width: AppTheme.currentTheme.var_screen_width
    height: AppTheme.currentTheme.var_screen_height
    property bool slidePopEnabled: true
    property bool hideStockStatusBar: true

    property var cities: []
    property string city: ""
    property string cityName: ""
    property var stations: []
    property var recent: []
    property string onAir: ""
    property string remembered: ""
    property string note: "点一个电台，就开始播放"

    function showCity(cityId) {
        picker.city = cityId
        Kit.post("radio-list", cityId, function(status, data) {
            if (status !== 200 || !data || !data.ok)
                return
            if (data.city !== picker.city)
                return
            picker.cityName = data.name
            picker.stations = data.stations
        })
    }

    function tapCity(cityId) {
        picker.showCity(cityId)
        Kit.post("radio-save", '{"city":"' + cityId + '"}', function() {})
    }

    function play(stationId) {
        picker.note = "正在连接..."
        Kit.post("radio-start", stationId, function(status, data) {
            if (status === 200 && data && data.ok)
                PenSettings.pageStack.pop()
            else
                picker.note = "电台没有开始，请再试一次"
        })
    }

    function locate() {
        picker.note = "正在找你在哪座城市..."
        Kit.post("radio-geoip", "", function(status, data) {
            if (status === 200 && data && data.ok) {
                picker.showCity(data.city)
                picker.note = data.city === "nat" ? "你的城市还没有电台，先听全国的"
                                                  : "你好像在" + data.name + "，点一个电台"
            } else {
                picker.note = "没有找到你在哪座城市"
            }
        })
    }

    // The row to light: the station on the air, or else the one remembered.
    function current() {
        return picker.onAir !== "" ? picker.onAir : picker.remembered
    }

    Component.onCompleted: {
        Kit.post("radio-cities", "", function(status, data) {
            if (status === 200 && data && data.ok)
                picker.cities = data.cities
        })
        Kit.post("radio-prefs", "", function(status, data) {
            if (status !== 200 || !data || !data.ok)
                return
            picker.recent = data.recent
            picker.remembered = data.station
            if (picker.city === "")
                picker.showCity(data.city)
        })
        Kit.readState("radio-state", function(frame) {
            if (frame && (frame.phase === "playing" || frame.phase === "buffering" || frame.phase === "paused"))
                picker.onAir = frame.station
        }, function() {})
    }

    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: "#080c24" }
            GradientStop { position: 1.0; color: "#151b42" }
        }
    }

    Item {
        width: parent.width
        height: 28

        Rectangle {
            x: 6
            y: 3
            width: 52
            height: 22
            radius: 11
            color: backArea.pressed ? "#303a72" : "#1a214a"
            border.color: "#5b659e"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: "返回"
                font.pixelSize: 13
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                id: backArea
                anchors.fill: parent
                onClicked: PenSettings.pageStack.pop()
            }
        }

        Text {
            x: 66
            anchors.verticalCenter: parent.verticalCenter
            text: "选城市"
            font.pixelSize: 15
            font.bold: true
            color: "#ffe9ad"
        }

        Rectangle {
            x: 246
            y: 5
            width: 68
            height: 18
            radius: 9
            color: locateArea.pressed ? "#303a72" : "#1f2756"
            border.color: "#35d6ff"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: "自动定位"
                font.pixelSize: 11
                font.bold: true
                color: "#ffe9ad"
            }

            MouseArea {
                id: locateArea
                anchors.fill: parent
                onClicked: picker.locate()
            }
        }

        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: "#38417a"
        }
    }

    Text {
        x: 10
        y: 30
        width: 300
        font.pixelSize: 10
        color: "#8b94c8"
        text: picker.note
        elide: Text.ElideRight
    }

    Text {
        x: 8
        y: 45
        text: "最近"
        font.pixelSize: 10
        font.bold: true
        color: "#8b94c8"
    }

    Text {
        x: 42
        y: 45
        width: 268
        visible: picker.recent.length === 0
        font.pixelSize: 10
        color: "#5f68a0"
        text: "最近听过的十个电台会出现在这里"
        elide: Text.ElideRight
    }

    // The ten heard last, newest first: two rows of five.
    Repeater {
        model: picker.recent.length > 10 ? 10 : picker.recent.length

        Rectangle {
            property var heard: picker.recent[index]
            property int k: index
            x: 42 + (k % 5) * 55
            y: 42 + Math.floor(k / 5) * 18
            width: 53
            height: 16
            radius: 8
            color: heardArea.pressed ? "#303a72" : "#1f2756"
            border.color: heard.id === picker.current() ? "#ffd35e" : "#5b659e"
            border.width: 1

            Text {
                anchors.fill: parent
                anchors.leftMargin: 4
                anchors.rightMargin: 4
                verticalAlignment: Text.AlignVCenter
                text: heard.name
                font.pixelSize: 9
                color: "#ffe9ad"
                elide: Text.ElideRight
            }

            MouseArea {
                id: heardArea
                anchors.fill: parent
                onClicked: picker.play(heard.id)
            }
        }
    }

    // The cities of the directory, each one jump.
    Repeater {
        model: picker.cities

        Rectangle {
            property var town: modelData
            property int k: index
            x: 8 + k * 61
            y: 80
            width: 58
            height: 18
            radius: 9
            color: town.id === picker.city ? "#3a2f14" : (townArea.pressed ? "#303a72" : "#161c44")
            border.color: town.id === picker.city ? "#ffd35e" : "#3f4882"
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: town.name
                font.pixelSize: 11
                font.bold: town.id === picker.city
                color: town.id === picker.city ? "#ffe9ad" : "#c9cff2"
            }

            MouseArea {
                id: townArea
                anchors.fill: parent
                onClicked: picker.tapCity(town.id)
            }
        }
    }

    Grid {
        x: 8
        y: 102
        width: 304
        columns: 2
        spacing: 2

        Repeater {
            model: picker.stations.length > 6 ? 6 : picker.stations.length

            Rectangle {
                property var one: picker.stations[index]
                property int k: index
                width: 150
                height: 21
                radius: 6
                color: one.id === picker.current() ? "#3a2f14" : (oneArea.pressed ? "#303a72" : "#161c44")
                border.color: one.id === picker.current() ? "#ffd35e" : "#3f4882"
                border.width: 1

                Text {
                    x: 6
                    y: 3
                    width: 86
                    text: one.name
                    font.pixelSize: 12
                    font.bold: true
                    color: "#fff7df"
                    elide: Text.ElideRight
                }

                Text {
                    x: 94
                    y: 6
                    width: 50
                    horizontalAlignment: Text.AlignRight
                    text: one.tag
                    font.pixelSize: 9
                    color: "#8b94c8"
                    elide: Text.ElideRight
                }

                MouseArea {
                    id: oneArea
                    anchors.fill: parent
                    onClicked: picker.play(one.id)
                }
            }
        }
    }
}
