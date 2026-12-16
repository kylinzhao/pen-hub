// CastleRoot.qml: the stock app's main.qml with CastleHome as initialItem
// and the stock black StatusBar hidden on the Castle home screen (depth === 1).
// One more thing stands beside the page stack: SettingsVoiceRow, which gives
// the factory 设置 page its 音色 cell when that page is shown.
import QtQuick 2.9
import QtQuick.Controls 2.2
import QtMultimedia 5.9

import "qrc:/sogou/qmls"
import "qrc:/sogou/qmls/AppUI"
import "qrc:/sogou/qmls/components"
import "qrc:/sogou/qmls/translator"
import "qrc:/sogou/qmls/popups"
import "qrc:/sogou/qmls/settings"
import "qrc:/sogou/qmls/helpers"
import "qrc:/sogou/qmls/pages/common"

App {
    id: mainWindow

    property alias pageStack: stack

    MainView {
        id: stack
        rotation: configManager.isLeftHand ? 180 : 0
        anchors.centerIn: parent
        initialItem: Qt.resolvedUrl("CastleHome.qml")

        StatusBar {
            id: statusBar
            // Hide the opaque stock bar on our Castle home and custom pages
            // (depth === 1 or any page that sets hideStockStatusBar: true).
            visible: !AppTheme.isPortrait
                     && stack.depth > 1
                     && !(stack.currentItem && stack.currentItem.hideStockStatusBar === true)
            anchors.top: stack.top
            anchors.right: stack.right
            z: stack.z + 1
        }

        Component.onCompleted: {
            PenSettings.pageStack = stack
        }
    }

    // Watches the stack for the factory 设置 page (SettingsVoiceRow.qml).
    SettingsVoiceRow {
        stack: stack
    }

    VolumeSlider {
        id: volumeSlider
        z: stack.z + 50

        Component.onCompleted: {
            PenSettings.volumeSlider = volumeSlider
        }
    }

    ConfigHelper {}
    DeviceHelper {}
    LoginHelper {}

    Component {
        id: noSnComp
        NoSnComp {}
    }

    GlobalPopup {
        id: globalPopup
        z: stack.z + 100

        Component.onCompleted: {
            PenSettings.globalPopup = globalPopup
        }
    }

    function asyncPreloadPages() {
        var urls = [
            "qrc:/sogou/qmls/pages/dictionary/DictionaryMainPage.qml",
            "qrc:/sogou/qmls/pages/translation/DialogueTransPage.qml",
            "qrc:/sogou/qmls/pages/wiki/AskWikiPage.qml",
            "qrc:/sogou/qmls/pages/dictionary/DicEnWordPage.qml",
            "qrc:/sogou/qmls/pages/dictionary/DicEnWordGroup.qml"
        ]
        for (var i = 0; i < urls.length; i++) {
            var component = Qt.createComponent(Qt.resolvedUrl(urls[i]), Component.Asynchronous)
            component.destroy()
        }
    }

    Component.onCompleted: {
        asyncPreloadPages()

        if (configManager.isWifiOn) {
            wifiManager.openWifi()
        }

        if (globalManager.sn === "") {
            globalPopup.loader.sourceComponent = noSnComp
            globalPopup.open()
            return
        }

        devManager.setVolume(configManager.volume)
        if (configManager.activeParam > 0) {
            return
        }

        stack.pushInitPage(PenSettings.page_welcome)
    }
}
