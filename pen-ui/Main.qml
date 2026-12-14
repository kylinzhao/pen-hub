import QtQuick 2.7
import QtWebSockets 1.0

Rectangle {
    id: root
    width: 320
    height: 170
    visible: true
    color: root.colBg

    FontLoader { id: fontSansReg; source: "file:///usr/share/fonts/notosanssc_regular.otf" }
    FontLoader { id: fontSansBold; source: "file:///usr/share/fonts/notosanssc_bold.otf" }

    readonly property string familySans: fontSansReg.status === FontLoader.Ready ? fontSansReg.name : "sans-serif"
    readonly property string familyBold: fontSansBold.status === FontLoader.Ready ? fontSansBold.name : familySans

    // Style: colours and sizes. The restyle edits this block and the background only.
    readonly property color colBg: "#0B0B14"
    readonly property color colTile: "#23242E"
    readonly property color colTilePressed: "#3A3C4C"
    readonly property color colAccent: "#14E0FF"
    readonly property color colText: "#FFFFFF"
    readonly property color colMuted: "#8A8FA3"

    readonly property int radiusTile: 8
    readonly property int margin: 6
    readonly property int gap: 4
    readonly property int tileW: 74
    readonly property int tileH: 50
    readonly property int headerH: 24
    readonly property int lineBody: 17
    readonly property int fontBig: 20
    readonly property int fontTitle: 16
    readonly property int fontTile: 15
    readonly property int fontBody: 14
    readonly property int fontSmall: 12

    // The nine home tiles on a 4 by 3 grid. cs and rs are the cell spans.
    readonly property var homeItems: [
        { key: "dict",     label: "查词典",   col: 0, row: 0, cs: 2, rs: 2 },
        { key: "translate", label: "对话翻译", col: 2, row: 0, cs: 1, rs: 1 },
        { key: "capture",  label: "识图朗读", col: 3, row: 0, cs: 1, rs: 1 },
        { key: "chat",     label: "AI 聊天",  col: 2, row: 1, cs: 1, rs: 1 },
        { key: "memo",     label: "语音速记", col: 3, row: 1, cs: 1, rs: 1 },
        { key: "read",     label: "朗读",     col: 0, row: 2, cs: 1, rs: 1 },
        { key: "words",    label: "生词本",   col: 1, row: 2, cs: 1, rs: 1 },
        { key: "history",  label: "历史记录", col: 2, row: 2, cs: 1, rs: 1 },
        { key: "settings", label: "设置",     col: 3, row: 2, cs: 1, rs: 1 }
    ]

    // Every page but home. talk is the ptt_down mode. list is the conversation id the hub pages.
    readonly property var pages: ({
        capture:  { title: "识图朗读" },
        chat:     { title: "AI 聊天",  talk: "agent_chat", prompt: "按住下面的按钮，想问什么就问什么" },
        memo:     { title: "语音速记", talk: "code_input", prompt: "按住下面的按钮，说一句要记的话" },
        read:     { title: "朗读",     list: "launcher:read" },
        words:    { title: "生词本",   list: "launcher:words" },
        history:  { title: "历史记录", list: "launcher:history" },
        settings: { title: "设置" }
    })

    // Lines the other side sends: vibewandd main.rs:1710, then the hub's launcher protocol.
    readonly property string pendingLine: "正在切换对话..."
    readonly property string lookingLine: "正在看，请拿稳"
    readonly property string readLine: "我读到的是"
    readonly property string unreadLine: "没有看清，再拍一次"
    readonly property string offlineLine: "没连上服务器"
    readonly property string noAnswerLine: "服务器没有回应"
    readonly property var thinkCaptions: ["正在认真想", "马上就好", "再等一小会儿", "这个问题要想久一点"]

    // What the daemon's last hud_snapshot said.
    property bool hostConnected: false
    property int batteryPct: 100
    property int volumePct: 80
    property int brightnessPct: 80
    property string wifiSsid: ""
    property string wifiIp: ""
    property string wandMode: "code_input"
    property string agentStatus: "idle"
    property string focusText: ""
    property string lastText: ""
    property bool recording: false
    property real rmsLevel: 0.0
    property int recMs: 0

    // State of this UI.
    property string page: "home"
    property string request: ""
    property string failedRequest: ""
    property bool lookLost: false
    property string voiceMode: ""
    property var listRows: []
    property int listPage: 0
    property int listTotal: 0
    property bool talkHeld: false
    property real animPhase: 0.0
    property int thinkSec: 0

    function sendAction(payload) {
        if (ws.status === WebSocket.Open) {
            ws.sendTextMessage(JSON.stringify(payload));
        }
    }

    function openPage(key) {
        if (key === "dict" || key === "translate") {
            sendAction({ action: "switch_stock" });
            return;
        }
        root.page = key;
        if (root.pages[key].list !== undefined) {
            requestPage(key, 1);
        }
    }

    function goHome() {
        root.page = "home";
    }

    // Page 1 of 朗读 is the bare id. The other pages of 朗读 follow words and history.
    function requestPage(key, pageNo) {
        var base = root.pages[key].list;
        var id = pageNo > 1 || key !== "read" ? base + ":" + pageNo : base;
        root.request = key;
        root.failedRequest = "";
        root.voiceMode = "";
        root.listRows = [];
        root.listPage = 0;
        root.listTotal = 0;
        answerTimer.restart();
        sendAction({ action: "switch_conversation", id: id, title: root.pages[key].title });
    }

    function turnPage(step) {
        var next = root.listPage + step;
        if (root.request !== "" || next < 1 || next > root.listTotal) {
            return;
        }
        requestPage(root.page, next);
    }

    function speakRow(row) {
        root.voiceMode = "";
        sendAction({ action: "switch_conversation", id: row.id, title: row.title });
    }

    function pressCapture() {
        if (root.captureBusy()) {
            return;
        }
        root.request = "capture";
        root.failedRequest = "";
        root.lookLost = false;
        root.voiceMode = "";
        answerTimer.restart();
        sendAction({ action: "switch_conversation", id: "launcher:capture", title: root.pages.capture.title });
    }

    function talkPress(mode) {
        root.talkHeld = true;
        sendAction({ action: "ptt_down", mode: mode });
    }

    // talkHeld, not the snapshot's recording, decides the release: a quick tap can end
    // before the snapshot that says recording has arrived.
    function talkRelease() {
        if (!root.talkHeld) {
            return;
        }
        root.talkHeld = false;
        sendAction({ action: "ptt_up" });
    }

    function step(key, delta) {
        if (key === "brightness") {
            root.brightnessPct = Math.max(20, Math.min(100, root.brightnessPct + 15 * delta));
            sendAction({ action: "set_brightness", pct: root.brightnessPct });
        } else {
            root.volumePct = Math.max(0, Math.min(100, root.volumePct + 10 * delta));
            sendAction({ action: "set_volume", volume: root.volumePct });
        }
    }

    function parsePager(text) {
        var m = /^第\s*(\d+)\s*\/\s*(\d+)\s*页$/.exec(String(text));
        if (!m) {
            return null;
        }
        return [parseInt(m[1], 10), parseInt(m[2], 10)];
    }

    function applySnapshot(msg) {
        root.hostConnected = !!msg.connected;
        if (msg.battery !== undefined) root.batteryPct = Number(msg.battery);
        if (msg.volume !== undefined) root.volumePct = Number(msg.volume);
        if (msg.brightness_pct !== undefined) root.brightnessPct = Number(msg.brightness_pct);
        if (msg.wifi_ssid !== undefined) root.wifiSsid = msg.wifi_ssid ? String(msg.wifi_ssid) : "";
        if (msg.wifi_ip !== undefined) root.wifiIp = msg.wifi_ip ? String(msg.wifi_ip) : "";
        if (msg.mode) root.wandMode = String(msg.mode);
        if (msg.status) root.agentStatus = String(msg.status);
        if (msg.focus) root.focusText = String(msg.focus);
        if (msg.last_text) root.lastText = String(msg.last_text);
        if (root.agentStatus !== "running") {
            root.thinkSec = 0;
        }
        // focus and last_text hold a spoken exchange only from the moment its recording starts.
        if (msg.recording && !root.recording) {
            root.voiceMode = root.wandMode === "agent_chat" ? "chat" : "memo";
        }
        // The daemon writes pendingLine until the hub answers, so its departure is the answer.
        if (root.request !== "" && root.focusText !== root.pendingLine) {
            root.request = "";
            answerTimer.stop();
        }
        if (root.request === "" && root.failedRequest !== "" && root.focusText !== root.pendingLine) {
            root.failedRequest = "";
        }
        // A look that lost its hub is over, though the headline still says it is on.
        root.lookLost = root.focusText === root.lookingLine && (!root.hostConnected || root.lookLost);
        if (root.request === "") {
            root.listRows = msg.conversations && msg.conversations.length !== undefined ? msg.conversations : [];
            var pager = root.parsePager(root.lastText);
            if (pager) {
                root.listPage = pager[0];
                root.listTotal = pager[1];
            }
        }
        root.recording = !!msg.recording;
        root.rmsLevel = msg.rms !== undefined ? Number(msg.rms) : 0.0;
        root.recMs = msg.rec_ms !== undefined ? Number(msg.rec_ms) : 0;
    }

    function applyRms(msg) {
        root.recording = !!msg.recording;
        if (msg.rms !== undefined) root.rmsLevel = Number(msg.rms);
        if (msg.rec_ms !== undefined) root.recMs = Number(msg.rec_ms);
    }

    function talkBusy() {
        return root.agentStatus === "running" && root.voiceMode === root.page;
    }

    // From the press until the hub's end state. A lost hub must not leave the button dead.
    function captureBusy() {
        return root.hostConnected && (root.request === "capture" || (root.focusText === root.lookingLine && !root.lookLost));
    }

    // Every selector answers for any page, home included: the bindings of a hidden page still run.
    function listPageOpen() {
        var spec = root.pages[root.page];
        return spec !== undefined && spec.list !== undefined;
    }

    function listening() {
        var spec = root.pages[root.page];
        return root.recording && spec !== undefined && root.wandMode === spec.talk;
    }

    function talkHeadline() {
        var spec = root.pages[root.page];
        if (root.listening()) return "正在听 " + (root.recMs / 1000).toFixed(1) + " 秒";
        if (!root.hostConnected) return root.offlineLine;
        if (root.voiceMode === root.page) return root.focusText;
        return spec !== undefined && spec.prompt !== undefined ? spec.prompt : "";
    }

    function busyLabel() {
        if (root.captureBusy()) return root.lookingLine;
        return root.page === "chat" ? "思考中" : "正在记下来";
    }

    function thinkCaption() {
        return root.thinkCaptions[Math.min(3, Math.floor(root.thinkSec / 3))];
    }

    function captureLabel() {
        if (!root.hostConnected) return root.offlineLine;
        if (root.failedRequest === "capture") return root.noAnswerLine;
        if (root.focusText === root.readLine) return root.readLine;
        if (root.focusText === root.unreadLine) return root.unreadLine;
        return "拍到的字会显示在这里";
    }

    function listEmptyLine() {
        if (!root.hostConnected) return root.offlineLine;
        if (root.failedRequest === root.page) return root.noAnswerLine;
        if (root.request !== "") return "正在读取...";
        return "这里还是空的";
    }

    function stepValue(key) {
        return key === "brightness" ? root.brightnessPct : root.volumePct;
    }

    WebSocket {
        id: ws
        url: "ws://127.0.0.1:18765"
        active: true

        onTextMessageReceived: {
            try {
                var msg = JSON.parse(message);
                if (!msg || !msg.type) return;
                if (msg.type === "hud_snapshot") {
                    root.applySnapshot(msg);
                } else if (msg.type === "rms") {
                    root.applyRms(msg);
                }
            } catch (e) {
                console.log("WS JSON parse err:", e);
            }
        }
    }

    Timer {
        id: reconnectTimer
        interval: 1200
        running: true
        repeat: true
        onTriggered: {
            if (ws.status === WebSocket.Closed || ws.status === WebSocket.Error) {
                ws.active = false;
                ws.active = true;
            }
        }
    }

    // No answer to a switch_conversation within this time ends the wait.
    Timer {
        id: answerTimer
        interval: 8000
        repeat: false
        onTriggered: {
            if (root.request !== "") {
                root.failedRequest = root.request;
                root.request = "";
            }
        }
    }

    Timer {
        id: animTimer
        interval: 80
        running: root.talkBusy() || root.captureBusy() || root.listening()
        repeat: true
        onTriggered: root.animPhase = (root.animPhase + 0.28) % 6.2832
    }

    Timer {
        id: thinkTimer
        interval: 1000
        running: root.talkBusy() && root.page === "chat"
        repeat: true
        onTriggered: root.thinkSec += 1
    }

    // ---- Home: the function list ----
    Item {
        anchors.fill: parent
        visible: root.page === "home"

        Repeater {
            model: root.homeItems
            Rectangle {
                x: root.margin + modelData.col * (root.tileW + root.gap)
                y: root.margin + modelData.row * (root.tileH + root.gap)
                width: modelData.cs * root.tileW + (modelData.cs - 1) * root.gap
                height: modelData.rs * root.tileH + (modelData.rs - 1) * root.gap
                radius: root.radiusTile
                color: tileTouch.pressed ? root.colTilePressed : root.colTile
                border.width: index === 0 ? 2 : 0
                border.color: root.colAccent

                Text {
                    anchors.centerIn: parent
                    text: modelData.label
                    color: root.colText
                    font.family: root.familyBold
                    font.pixelSize: index === 0 ? root.fontBig : root.fontTile
                }

                MouseArea {
                    id: tileTouch
                    anchors.fill: parent
                    onClicked: root.openPage(modelData.key)
                }
            }
        }
    }

    // ---- AI 聊天 and 语音速记: hold to talk ----
    Item {
        anchors.fill: parent
        visible: root.page === "chat" || root.page === "memo"

        Text {
            x: 10
            y: 28
            width: 300
            height: 22
            visible: !root.talkBusy()
            text: root.talkHeadline()
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
            color: root.colText
            font.family: root.familyBold
            font.pixelSize: root.fontTitle
        }

        Text {
            x: 10
            y: 52
            width: 300
            height: 4 * root.lineBody
            visible: root.voiceMode === root.page && !root.talkBusy() && !root.listening()
            text: root.lastText
            wrapMode: Text.Wrap
            lineHeightMode: Text.FixedHeight
            lineHeight: root.lineBody
            maximumLineCount: 4
            elide: Text.ElideRight
            color: root.colText
            font.family: root.familySans
            font.pixelSize: root.fontBody
        }

        Item {
            x: 60
            y: 52
            width: 200
            height: 64
            visible: root.listening()

            Repeater {
                model: 12
                Rectangle {
                    x: index * 17
                    width: 8
                    radius: 4
                    color: root.colAccent
                    height: 6 + 46 * (0.2 + 0.8 * Math.min(1, root.rmsLevel)) * Math.abs(Math.sin(root.animPhase + index * 0.7))
                    y: (parent.height - height) / 2
                }
            }
        }

        Rectangle {
            id: talkButton
            x: 10
            y: 124
            width: 300
            height: 42
            radius: height / 2
            color: root.talkHeld ? root.colAccent : root.colTile
            border.width: 2
            border.color: root.colAccent

            Text {
                anchors.centerIn: parent
                text: root.talkHeld || root.listening() ? "松开结束" : "按住说话"
                color: root.talkHeld ? root.colBg : root.colText
                font.family: root.familyBold
                font.pixelSize: root.fontTitle
            }

            MouseArea {
                anchors.fill: parent
                onPressed: root.talkPress(root.pages[root.page].talk)
                onReleased: root.talkRelease()
                onCanceled: root.talkRelease()
            }
        }
    }

    // ---- 识图朗读 ----
    Item {
        anchors.fill: parent
        visible: root.page === "capture"

        Text {
            x: 10
            y: 28
            width: 300
            height: 22
            visible: !root.captureBusy()
            text: "把笔尖对准一行字"
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
            color: root.colMuted
            font.family: root.familySans
            font.pixelSize: root.fontBody
        }

        Text {
            x: 10
            y: 52
            width: 300
            height: 18
            visible: !root.captureBusy()
            text: root.captureLabel()
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
            color: root.captureLabel() === root.unreadLine ? root.colAccent : root.colMuted
            font.family: root.familyBold
            font.pixelSize: root.fontTile
        }

        Text {
            x: 10
            y: 70
            width: 300
            height: 3 * root.lineBody
            visible: root.focusText === root.readLine && !root.captureBusy()
            text: root.lastText
            wrapMode: Text.Wrap
            lineHeightMode: Text.FixedHeight
            lineHeight: root.lineBody
            maximumLineCount: 3
            elide: Text.ElideRight
            color: root.colText
            font.family: root.familySans
            font.pixelSize: root.fontBody
        }

        Rectangle {
            x: 10
            y: 124
            width: 300
            height: 42
            radius: height / 2
            color: root.captureBusy() ? root.colTilePressed : root.colAccent

            Text {
                anchors.centerIn: parent
                text: "拍一张，读给我听"
                color: root.colBg
                font.family: root.familyBold
                font.pixelSize: root.fontTitle
            }

            MouseArea {
                anchors.fill: parent
                onClicked: root.pressCapture()
            }
        }
    }

    // ---- 朗读, 生词本 and 历史记录: four rows of a page ----
    Item {
        anchors.fill: parent
        visible: root.listPageOpen()

        Repeater {
            model: 4
            Rectangle {
                property var row: index < root.listRows.length ? root.listRows[index] : null

                x: root.margin
                y: root.headerH + index * 32
                width: 320 - 2 * root.margin
                height: 30
                radius: root.radiusTile
                color: rowTouch.pressed ? root.colTilePressed : root.colTile

                Text {
                    x: 8
                    y: 1
                    width: parent.width - 16
                    height: 17
                    text: row ? row.title : ""
                    elide: Text.ElideRight
                    verticalAlignment: Text.AlignVCenter
                    color: root.colText
                    font.family: root.familyBold
                    font.pixelSize: root.fontTile
                }

                Text {
                    x: 8
                    y: 17
                    width: parent.width - 16
                    height: 14
                    text: row ? row.sub : ""
                    elide: Text.ElideRight
                    verticalAlignment: Text.AlignVCenter
                    color: root.colMuted
                    font.family: root.familySans
                    font.pixelSize: root.fontSmall
                }

                MouseArea {
                    id: rowTouch
                    anchors.fill: parent
                    onClicked: if (row) root.speakRow(row)
                }
            }
        }

        Text {
            x: 10
            y: root.headerH
            width: 300
            height: 132
            visible: root.listRows.length === 0
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: root.listEmptyLine()
            color: root.colMuted
            font.family: root.familySans
            font.pixelSize: root.fontTile
        }

        Text {
            y: 154
            width: 320
            height: 16
            visible: root.listTotal > 0
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: "第 " + root.listPage + "/" + root.listTotal + " 页"
            color: root.colMuted
            font.family: root.familySans
            font.pixelSize: root.fontSmall
        }
    }

    // ---- 设置 ----
    Item {
        anchors.fill: parent
        visible: root.page === "settings"

        Repeater {
            model: [
                { key: "brightness", label: "亮度" },
                { key: "volume",     label: "音量" }
            ]

            Item {
                x: 10
                y: root.headerH + 4 + index * 32
                width: 300
                height: 26

                Text {
                    x: 0
                    width: 90
                    height: parent.height
                    verticalAlignment: Text.AlignVCenter
                    text: modelData.label
                    color: root.colText
                    font.family: root.familySans
                    font.pixelSize: root.fontTile
                }

                Rectangle {
                    x: 100
                    y: 1
                    width: 44
                    height: 24
                    radius: 6
                    color: minusTouch.pressed ? root.colTilePressed : root.colTile

                    Text {
                        anchors.centerIn: parent
                        text: "-"
                        color: root.colText
                        font.family: root.familyBold
                        font.pixelSize: root.fontBig
                    }

                    MouseArea {
                        id: minusTouch
                        anchors.fill: parent
                        onClicked: root.step(modelData.key, -1)
                    }
                }

                Text {
                    x: 150
                    width: 60
                    height: parent.height
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    text: root.stepValue(modelData.key) + "%"
                    color: root.colText
                    font.family: root.familyBold
                    font.pixelSize: root.fontTile
                }

                Rectangle {
                    x: 216
                    y: 1
                    width: 44
                    height: 24
                    radius: 6
                    color: plusTouch.pressed ? root.colTilePressed : root.colTile

                    Text {
                        anchors.centerIn: parent
                        text: "+"
                        color: root.colText
                        font.family: root.familyBold
                        font.pixelSize: root.fontBig
                    }

                    MouseArea {
                        id: plusTouch
                        anchors.fill: parent
                        onClicked: root.step(modelData.key, 1)
                    }
                }
            }
        }

        Text {
            x: 10
            y: root.headerH + 66
            width: 300
            height: 20
            verticalAlignment: Text.AlignVCenter
            text: root.wifiSsid === "" ? "Wi-Fi  没有连接" : "Wi-Fi  " + root.wifiSsid + "  " + root.wifiIp
            elide: Text.ElideRight
            color: root.colText
            font.family: root.familySans
            font.pixelSize: root.fontTile
        }

        Text {
            x: 10
            y: root.headerH + 88
            width: 300
            height: 20
            verticalAlignment: Text.AlignVCenter
            text: "电量  " + root.batteryPct + "%"
            color: root.colText
            font.family: root.familySans
            font.pixelSize: root.fontTile
        }

        Text {
            x: 10
            y: root.headerH + 112
            width: 300
            height: 34
            verticalAlignment: Text.AlignVCenter
            wrapMode: Text.Wrap
            text: "在词典界面长按音量减三秒，回到这里"
            color: root.colMuted
            font.family: root.familySans
            font.pixelSize: root.fontSmall
        }
    }

    // ---- Header of every page but home: back, title, and on list pages the pager buttons ----
    Item {
        y: 0
        width: 320
        height: root.headerH
        visible: root.page !== "home"

        Text {
            x: 62
            y: 2
            width: 130
            height: parent.height - 4
            text: root.pages[root.page] ? root.pages[root.page].title : ""
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
            color: root.colText
            font.family: root.familyBold
            font.pixelSize: root.fontTitle
        }

        Rectangle {
            x: 4
            y: 2
            width: 52
            height: parent.height - 4
            radius: 6
            color: backTouch.pressed ? root.colTilePressed : root.colTile

            Text {
                anchors.centerIn: parent
                text: "返回"
                color: root.colAccent
                font.family: root.familyBold
                font.pixelSize: root.fontTile
            }

            MouseArea {
                id: backTouch
                anchors.fill: parent
                onClicked: root.goHome()
            }
        }

        Repeater {
            model: [
                { step: -1, x: 196, label: "上一页" },
                { step: 1,  x: 258, label: "下一页" }
            ]
            Rectangle {
                x: modelData.x
                y: 2
                width: 58
                height: parent.height - 4
                radius: 6
                visible: modelData.step < 0 ? root.listPage > 1 : root.listPage < root.listTotal
                color: pageTouch.pressed ? root.colTilePressed : root.colTile

                Text {
                    anchors.centerIn: parent
                    text: modelData.label
                    color: root.colAccent
                    font.family: root.familyBold
                    font.pixelSize: root.fontTile
                }

                MouseArea {
                    id: pageTouch
                    anchors.fill: parent
                    onClicked: root.turnPage(modelData.step)
                }
            }
        }
    }

    // ---- The wait: three dots, what is being waited for, and for a question how long ----
    Item {
        y: 28
        width: 320
        height: 94
        visible: root.talkBusy() || root.captureBusy()

        Repeater {
            model: 3
            Rectangle {
                x: 139 + index * 16
                width: 10
                height: 10
                radius: 5
                color: root.colAccent
                y: 26 - 8 * Math.max(0, Math.sin(root.animPhase + index * 0.9))
                opacity: 0.35 + 0.65 * Math.max(0, Math.sin(root.animPhase + index * 0.9))
            }
        }

        Text {
            y: 34
            width: parent.width
            height: 30
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: root.busyLabel()
            color: root.colText
            font.family: root.familyBold
            font.pixelSize: root.fontBig
        }

        Text {
            y: 66
            width: parent.width
            height: 20
            visible: root.talkBusy() && root.page === "chat"
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: root.thinkCaption()
            color: root.colMuted
            font.family: root.familySans
            font.pixelSize: root.fontTile
        }
    }
}
