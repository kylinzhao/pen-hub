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

    // Style: V2 castle at night (docs/design/launcher/magic). Colours and named sizes.
    readonly property color colBg: "#0a0d22"
    readonly property color colSkyMid: "#121a48"
    readonly property color colSkyLow: "#2a3568"
    readonly property color colHeader: "#151b3a"
    readonly property color colTile: "#1a1f40"
    readonly property color colTilePressed: "#2c3468"
    readonly property color colBorder: "#474f86"
    readonly property color colAccent: "#ffd35e"
    readonly property color colGold: "#ffe9ad"
    readonly property color colText: "#dfe3ff"
    readonly property color colMuted: "#9aa3d8"
    readonly property color colWarm: "#ff8f1a"
    readonly property color colHubOff: "#5b6395"

    readonly property int radiusTile: 8
    readonly property int margin: 6
    readonly property int headerH: 24
    readonly property int lineBody: 17
    readonly property int fontThink: 26
    readonly property int fontBig: 20
    readonly property int fontHome: 16
    readonly property int fontTitle: 16
    readonly property int fontTile: 15
    readonly property int fontBody: 14
    readonly property int fontSmall: 12
    readonly property int fontStatus: 11

    // The nine home items on the hit boxes of the V2 prototype, which are the lit gate and the
    // eight lit windows of assets/castle-bg.png. x, y, w and h are the hit box. labelY is the
    // centre line of the live label under the window, or over the gate for the hero.
    readonly property var homeItems: [
        { key: "dict",     label: "查词典",   x: 0,   y: 0,   w: 130, h: 82, labelY: 24,  hero: true },
        { key: "translate", label: "对话翻译", x: 130, y: 0,   w: 95,  h: 82, labelY: 73,  hero: false },
        { key: "capture",  label: "识图朗读", x: 225, y: 0,   w: 95,  h: 82, labelY: 73,  hero: false },
        { key: "chat",     label: "AI 聊天",  x: 0,   y: 82,  w: 130, h: 44, labelY: 115, hero: false },
        { key: "memo",     label: "语音速记", x: 130, y: 82,  w: 95,  h: 44, labelY: 115, hero: false },
        { key: "read",     label: "朗读",     x: 225, y: 82,  w: 95,  h: 44, labelY: 115, hero: false },
        { key: "words",    label: "生词本",   x: 0,   y: 126, w: 130, h: 44, labelY: 159, hero: false },
        { key: "history",  label: "历史记录", x: 130, y: 126, w: 95,  h: 44, labelY: 159, hero: false },
        { key: "settings", label: "设置",     x: 225, y: 126, w: 95,  h: 44, labelY: 159, hero: false }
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
    readonly property string owlLine: "猫头鹰送信中"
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
    property int owlMs: 0
    property string clockText: "--:--"
    property bool previewFrozen: false

    Component.onCompleted: root.refreshClock()

    function formatClock(d) {
        var h = d.getHours();
        var m = d.getMinutes();
        return (h < 10 ? "0" : "") + h + ":" + (m < 10 ? "0" : "") + m;
    }

    function refreshClock() {
        if (!root.previewFrozen) {
            root.clockText = root.formatClock(new Date());
        }
    }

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
            root.owlMs = 0;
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

    // AI 聊天 while the hub thinks: the whole screen is the night sky and the owl flies.
    function owlFlying() {
        return root.talkBusy() && root.page === "chat";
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

    // The owl crosses the sky in 8 seconds: from x -34, off the left edge, to x 296, where
    // it hovers until the answer replaces the screen. All of this is a function of owlMs.
    function owlX() {
        return Math.round(-34 + 330 * Math.min(1, Math.max(0, root.owlMs / 8000)));
    }

    function owlBobY() {
        return Math.round(-2 + 2 * Math.cos(root.owlMs * 6.2832 / 3600));
    }

    function owlWingDown() {
        return Math.floor(root.owlMs / 190) % 2 === 1;
    }

    // Three dots after 思考中, each 200 ms behind the one before, and three sheets of stars,
    // each on its own beat: the blink and twinkle of the prototype.
    function dotOpacity(idx) {
        var t = ((root.owlMs - idx * 200) % 1200 + 1200) % 1200;
        return 0.15 + 0.85 * (t < 360 ? t / 360 : 1 - (t - 360) / 840);
    }

    function starOpacity(sheet) {
        return 0.2 + 0.8 * (0.5 - 0.5 * Math.cos((root.owlMs + sheet * 930) * 6.2832 / 5600));
    }

    function wifiColor() {
        return root.hostConnected ? root.colAccent : root.colHubOff;
    }

    // Puts the screen in one named state and stops the clocks, for tools/pen_render.sh:
    // home, chat-idle, chat-answer, chat-listening, chat-thinking (at owlMs ms), memo, capture,
    // capture-busy, read, words, history, settings. Nothing on the pen calls it.
    function setDemoState(name, owlMs) {
        root.previewFrozen = true;
        root.clockText = "21:08";
        root.hostConnected = true;
        root.batteryPct = 72;
        root.volumePct = 70;
        root.brightnessPct = 80;
        root.wifiSsid = "Home";
        root.wifiIp = "192.168.50.12";
        root.wandMode = "code_input";
        root.agentStatus = "idle";
        root.focusText = "";
        root.lastText = "";
        root.recording = false;
        root.rmsLevel = 0.0;
        root.recMs = 0;
        root.talkHeld = false;
        root.request = "";
        root.failedRequest = "";
        root.lookLost = false;
        root.voiceMode = "";
        root.listRows = [];
        root.listPage = 0;
        root.listTotal = 0;
        root.thinkSec = 0;
        root.owlMs = owlMs === undefined ? 4500 : owlMs;
        root.animPhase = 1.1;
        if (name === "chat-idle" || name === "chat-answer" || name === "chat-listening" || name === "chat-thinking") {
            root.page = "chat";
        } else if (name === "memo" || name === "capture" || name === "capture-busy" || name === "read" || name === "words" || name === "history" || name === "settings") {
            root.page = name === "capture-busy" ? "capture" : name;
        } else {
            root.page = "home";
        }
        if (root.page === "chat" && name !== "chat-idle") {
            root.voiceMode = "chat";
        }
        if (name === "chat-answer") {
            root.focusText = "星星为什么会眨眼睛";
            root.lastText = "星光要穿过厚厚的大气层，冷热不同的空气让光轻轻晃动，星星看上去就在眨眼睛。";
        } else if (name === "chat-listening") {
            root.wandMode = "agent_chat";
            root.recording = true;
            root.talkHeld = true;
            root.recMs = 2400;
            root.rmsLevel = 0.65;
        } else if (name === "chat-thinking") {
            root.wandMode = "agent_chat";
            root.agentStatus = "running";
            root.thinkSec = Math.floor(root.owlMs / 1000);
        } else if (name === "memo") {
            root.voiceMode = "memo";
            root.focusText = "记下了";
            root.lastText = "明天自然课要带放大镜和记录本";
        } else if (name === "capture") {
            root.focusText = root.readLine;
            root.lastText = "The owl carries a letter across the night sky.";
        } else if (name === "capture-busy") {
            root.request = "capture";
            root.focusText = root.pendingLine;
        } else if (name === "read" || name === "words" || name === "history") {
            root.listPage = 1;
            root.listTotal = 3;
            root.listRows = [
                { id: "w1", title: "castle", sub: "n. 城堡" },
                { id: "w2", title: "lantern", sub: "n. 灯笼" },
                { id: "w3", title: "owl", sub: "n. 猫头鹰" },
                { id: "w4", title: "parchment", sub: "n. 羊皮纸" }
            ];
        }
    }

    WebSocket {
        id: ws
        url: "ws://127.0.0.1:18765"
        active: true

        onTextMessageReceived: {
            // A preview keeps the state tools/pen_render.sh gave it until the picture is taken.
            if (root.previewFrozen) return;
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

    // The pen's own time. At rest this and the socket's retry are the only timers that run.
    Timer {
        id: clockTimer
        interval: 15000
        running: true
        repeat: true
        onTriggered: root.refreshClock()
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
        running: !root.previewFrozen && ((root.talkBusy() && root.page !== "chat") || root.captureBusy() || root.listening())
        repeat: true
        onTriggered: root.animPhase = (root.animPhase + 0.28) % 6.2832
    }

    // The owl's clock. It runs only while the owl flies, so the screen costs nothing at rest.
    Timer {
        id: owlTimer
        interval: 50
        running: !root.previewFrozen && root.owlFlying()
        repeat: true
        onTriggered: root.owlMs += owlTimer.interval
    }

    Timer {
        id: thinkTimer
        interval: 1000
        running: !root.previewFrozen && root.owlFlying()
        repeat: true
        onTriggered: root.thinkSec += 1
    }

    // ---- The sky behind every page but home, with the header band ----
    Rectangle {
        anchors.fill: parent
        visible: root.page !== "home" && !root.owlFlying()
        gradient: Gradient {
            GradientStop { position: 0.0; color: root.colBg }
            GradientStop { position: 0.55; color: root.colSkyMid }
            GradientStop { position: 1.0; color: root.colSkyLow }
        }

        Rectangle {
            y: 0
            width: 320
            height: root.headerH
            color: root.colHeader
        }

        Rectangle {
            y: root.headerH - 1
            width: 320
            height: 1
            color: root.colBorder
        }
    }

    // ---- Home: the castle, with the nine labels over its gate and windows ----
    Item {
        anchors.fill: parent
        visible: root.page === "home"

        Image {
            anchors.fill: parent
            source: Qt.resolvedUrl("assets/castle-bg.png")
            smooth: false
        }

        Repeater {
            model: root.homeItems
            Item {
                x: modelData.x
                y: modelData.y
                width: modelData.w
                height: modelData.h

                // Pressed: the window's light flares.
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 2
                    radius: 6
                    visible: tileTouch.pressed
                    color: "#66ffd35e"
                    border.width: 2
                    border.color: root.colGold
                }

                Text {
                    x: 0
                    y: modelData.labelY - modelData.y - 12
                    width: parent.width
                    height: 24
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    text: modelData.label
                    color: root.colGold
                    style: Text.Outline
                    styleColor: root.colBg
                    font.family: root.familyBold
                    font.pixelSize: modelData.hero ? root.fontBig : root.fontHome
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
        visible: (root.page === "chat" || root.page === "memo") && !root.owlFlying()

        Text {
            x: 10
            y: 28
            width: 300
            height: 22
            visible: !root.talkBusy()
            text: root.talkHeadline()
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
            color: !root.hostConnected && !root.listening() ? root.colWarm : root.colGold
            font.family: root.familyBold
            font.pixelSize: root.fontTitle
        }

        Rectangle {
            x: 8
            y: 49
            width: 304
            height: 72
            radius: root.radiusTile
            visible: root.voiceMode === root.page && !root.talkBusy() && !root.listening()
            color: root.colTile
            border.width: 1
            border.color: root.colBorder

            Text {
                x: 10
                y: 3
                width: parent.width - 20
                height: 4 * root.lineBody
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
            color: root.talkHeld || root.listening() ? root.colAccent : root.colTile
            border.width: 2
            border.color: root.colAccent

            Text {
                anchors.centerIn: parent
                text: root.talkHeld || root.listening() ? "松开结束" : "按住说话"
                color: root.talkHeld || root.listening() ? root.colBg : root.colGold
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
            y: 26
            width: 300
            height: 18
            visible: !root.captureBusy()
            text: "把笔尖对准一行字"
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
            color: root.colMuted
            font.family: root.familySans
            font.pixelSize: root.fontSmall
        }

        Text {
            x: 10
            y: 44
            width: 300
            height: 20
            visible: !root.captureBusy()
            text: root.captureLabel()
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
            color: root.captureLabel() === root.readLine ? root.colGold : root.colMuted
            font.family: root.familyBold
            font.pixelSize: root.fontTile
        }

        Rectangle {
            x: 8
            y: 66
            width: 304
            height: 54
            radius: root.radiusTile
            visible: root.focusText === root.readLine && !root.captureBusy()
            color: root.colTile
            border.width: 1
            border.color: root.colBorder

            Text {
                x: 10
                y: 2
                width: parent.width - 20
                height: 3 * root.lineBody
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
        }

        Rectangle {
            x: 10
            y: 124
            width: 300
            height: 42
            radius: height / 2
            color: root.captureBusy() ? root.colTilePressed : root.colAccent
            border.width: 2
            border.color: root.colAccent

            Text {
                anchors.centerIn: parent
                text: "拍一张，读给我听"
                color: root.captureBusy() ? root.colMuted : root.colBg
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
                visible: row !== null
                color: rowTouch.pressed ? root.colTilePressed : root.colTile
                border.width: 1
                border.color: rowTouch.pressed ? root.colAccent : root.colBorder

                Rectangle {
                    x: 6
                    y: 5
                    width: 3
                    height: 20
                    radius: 1
                    color: root.colAccent
                }

                Text {
                    x: 14
                    y: 1
                    width: parent.width - 22
                    height: 17
                    text: row ? row.title : ""
                    elide: Text.ElideRight
                    verticalAlignment: Text.AlignVCenter
                    color: root.colGold
                    font.family: root.familyBold
                    font.pixelSize: root.fontTile
                }

                Text {
                    x: 14
                    y: 17
                    width: parent.width - 22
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

            Rectangle {
                x: 8
                y: root.headerH + 4 + index * 32
                width: 304
                height: 28
                radius: root.radiusTile
                color: root.colTile
                border.width: 1
                border.color: root.colBorder

                Text {
                    x: 10
                    width: 80
                    height: parent.height
                    verticalAlignment: Text.AlignVCenter
                    text: modelData.label
                    color: root.colGold
                    font.family: root.familySans
                    font.pixelSize: root.fontTile
                }

                Rectangle {
                    x: 104
                    y: 2
                    width: 44
                    height: 24
                    radius: 6
                    color: minusTouch.pressed ? root.colTilePressed : root.colBg
                    border.width: 1
                    border.color: minusTouch.pressed ? root.colAccent : root.colBorder

                    Text {
                        anchors.centerIn: parent
                        text: "-"
                        color: root.colGold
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
                    x: 154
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
                    x: 220
                    y: 2
                    width: 44
                    height: 24
                    radius: 6
                    color: plusTouch.pressed ? root.colTilePressed : root.colBg
                    border.width: 1
                    border.color: plusTouch.pressed ? root.colAccent : root.colBorder

                    Text {
                        anchors.centerIn: parent
                        text: "+"
                        color: root.colGold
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

        Rectangle {
            x: 8
            y: root.headerH + 66
            width: 304
            height: 42
            radius: root.radiusTile
            color: root.colTile
            border.width: 1
            border.color: root.colBorder

            Text {
                x: 10
                y: 2
                width: parent.width - 20
                height: 19
                verticalAlignment: Text.AlignVCenter
                text: root.wifiSsid === "" ? "Wi-Fi  没有连接" : "Wi-Fi  " + root.wifiSsid + "  " + root.wifiIp
                elide: Text.ElideRight
                color: root.colText
                font.family: root.familySans
                font.pixelSize: root.fontTile
            }

            Text {
                x: 10
                y: 21
                width: parent.width - 20
                height: 19
                verticalAlignment: Text.AlignVCenter
                text: "电量  " + root.batteryPct + "%"
                color: root.colText
                font.family: root.familySans
                font.pixelSize: root.fontTile
            }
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

    // ---- The wait for an answer: the night sky, the owl with the letter, and 思考中 ----
    Item {
        anchors.fill: parent
        visible: root.owlFlying()

        Image {
            anchors.fill: parent
            source: Qt.resolvedUrl("assets/thinking-bg.png")
            smooth: false
        }

        Image {
            anchors.fill: parent
            source: Qt.resolvedUrl("assets/stars-1.png")
            smooth: false
            opacity: root.starOpacity(0)
        }

        Image {
            anchors.fill: parent
            source: Qt.resolvedUrl("assets/stars-2.png")
            smooth: false
            opacity: root.starOpacity(1)
        }

        Image {
            anchors.fill: parent
            source: Qt.resolvedUrl("assets/stars-3.png")
            smooth: false
            opacity: root.starOpacity(2)
        }

        Text {
            x: 96
            y: 30
            width: 108
            height: 28
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: root.busyLabel()
            color: root.colGold
            style: Text.Outline
            styleColor: root.colBg
            font.family: root.familyBold
            font.pixelSize: root.fontThink
        }

        Repeater {
            model: 3
            Rectangle {
                x: 202 + index * 9
                y: 48
                width: 5
                height: 5
                radius: 2
                color: root.colGold
                opacity: root.dotOpacity(index)
            }
        }

        // 猫头鹰送信中 for the first three seconds, then a new line every three seconds.
        Text {
            x: 40
            y: 60
            width: 240
            height: 20
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            text: root.thinkSec < 3 ? root.owlLine : root.thinkCaption()
            color: "#c9cff2"
            font.family: root.familyBold
            font.pixelSize: root.fontBody
        }

        // The glowing trail the owl leaves behind it, along y 99.
        Rectangle {
            x: 0
            y: 98
            width: Math.max(0, root.owlX())
            height: 3
            color: "#fff3c4"
            opacity: 0.16
        }

        Rectangle {
            x: 0
            y: 99
            width: Math.max(0, root.owlX())
            height: 1
            color: "#fff3c4"
            opacity: 0.45
        }

        Item {
            x: root.owlX() - 14
            y: 99 - 12 + root.owlBobY()
            width: 28
            height: 28

            Image {
                anchors.fill: parent
                source: Qt.resolvedUrl("assets/owl-up.png")
                visible: !root.owlWingDown()
                smooth: false
            }

            Image {
                anchors.fill: parent
                source: Qt.resolvedUrl("assets/owl-dn.png")
                visible: root.owlWingDown()
                smooth: false
            }
        }
    }

    // ---- The other waits: three dots and what is being waited for ----
    Item {
        y: 28
        width: 320
        height: 94
        visible: (root.talkBusy() && root.page !== "chat") || root.captureBusy()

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
            color: root.colGold
            font.family: root.familyBold
            font.pixelSize: root.fontBig
        }
    }

    // ---- Header of every page but home: back, title, and on list pages the pager buttons ----
    Item {
        y: 0
        width: 320
        height: root.headerH
        visible: root.page !== "home"

        Rectangle {
            x: 4
            y: 2
            width: 52
            height: parent.height - 4
            radius: 6
            color: backTouch.pressed ? root.colTilePressed : (root.owlFlying() ? "#b3141a37" : root.colTile)
            border.width: 1
            border.color: backTouch.pressed ? root.colAccent : root.colBorder

            Text {
                anchors.centerIn: parent
                text: "返回"
                color: root.colGold
                font.family: root.familyBold
                font.pixelSize: root.fontTile
            }

            MouseArea {
                id: backTouch
                anchors.fill: parent
                onClicked: root.goHome()
            }
        }

        Text {
            x: 62
            y: 2
            width: root.listPageOpen() ? 130 : 150
            height: parent.height - 4
            visible: !root.owlFlying()
            text: root.pages[root.page] ? root.pages[root.page].title : ""
            elide: Text.ElideRight
            verticalAlignment: Text.AlignVCenter
            color: root.colGold
            font.family: root.familyBold
            font.pixelSize: root.fontTitle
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
                visible: root.listPageOpen() && (modelData.step < 0 ? root.listPage > 1 : root.listPage < root.listTotal)
                color: pageTouch.pressed ? root.colTilePressed : root.colTile
                border.width: 1
                border.color: pageTouch.pressed ? root.colAccent : root.colBorder

                Text {
                    anchors.centerIn: parent
                    text: modelData.label
                    color: root.colGold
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

    // ---- Live status, top right: the clock, the Wi-Fi mark with a dot for the hub, the battery ----
    Item {
        x: 220
        y: root.page === "home" || root.owlFlying() ? 2 : 5
        width: 97
        height: 14
        visible: !root.listPageOpen()

        Text {
            x: 0
            y: 0
            width: 28
            height: 14
            horizontalAlignment: Text.AlignRight
            verticalAlignment: Text.AlignVCenter
            text: root.clockText
            color: root.colText
            font.family: root.familyBold
            font.pixelSize: root.fontStatus
        }

        Item {
            x: 31
            y: 1
            width: 15
            height: 13

            Image {
                anchors.fill: parent
                source: Qt.resolvedUrl("assets/wifi.png")
                opacity: root.wifiSsid !== "" ? 1 : 0.35
                smooth: true
            }

            Rectangle {
                x: 12
                y: 10
                width: 3
                height: 3
                radius: 1
                color: root.wifiColor()
            }
        }

        Item {
            x: 49
            y: 3
            width: 14
            height: 9

            Rectangle {
                x: 0
                y: 0
                width: 12
                height: 9
                radius: 2
                color: "#330a0d22"
                border.width: 1
                border.color: root.batteryPct <= 20 ? root.colWarm : root.colText

                Rectangle {
                    x: 2
                    y: 2
                    width: Math.round(8 * Math.max(0, Math.min(100, root.batteryPct)) / 100)
                    height: 5
                    color: root.batteryPct <= 20 ? root.colWarm : root.colText
                }
            }

            Rectangle {
                x: 12
                y: 3
                width: 2
                height: 3
                color: root.batteryPct <= 20 ? root.colWarm : root.colText
            }
        }

        Text {
            x: 67
            y: 0
            width: 30
            height: 14
            horizontalAlignment: Text.AlignRight
            verticalAlignment: Text.AlignVCenter
            text: root.batteryPct + "%"
            color: root.batteryPct <= 20 ? root.colWarm : root.colText
            font.family: root.familyBold
            font.pixelSize: root.fontStatus
        }
    }
}
