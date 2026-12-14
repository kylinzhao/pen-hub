#!/bin/sh
# Checks pen-ui/Main.qml on a Mac that has no Qt. Nothing is installed system-wide:
# tree-sitter, its QML grammar and the compiled parser go into a scratch directory under /tmp.
#
#   scripts/qml_syntax_check.sh [file ...]
#
# The first file gets every check. Any more files only get the syntax check, to serve as
# controls. Set PEN_UI_UPSTREAM to vibe-coding-wand/pen-ui/Main.qml to add the list of what
# the file uses that the upstream HUD does not.
# Needs Node 22 (nvm is loaded if node is not on the path), a C compiler and, once, GitHub.
# Exit status: 0 all green, 1 a check failed.
#
# On every run the script:
# 1. Parses with tree-sitter and fails on any ERROR or MISSING node.
# 2. Breaks the target in six ways and fails if the parser does not report each break.
# 3. Fails on a character in a string literal that the pen font does not have.
# 4. Fails when a picture named in a Qt.resolvedUrl("assets/...") is not beside the file.
# 5. Fails on let, const, an arrow function or a template literal: the pen's Qt 5.9.4 runs ES5.
# 6. Fails on a timer that runs at rest, other than the socket's retry and the clock.
# 7. Fails when the file is over 60 KB. The pen receives it over Wi-Fi tftp at about 95 KB/s.
# 8. Takes the functions out of Main.qml and runs them against a fake daemon: scripted
#    snapshots for each screen, with no hub, with no answer, with a late answer, and the
#    owl's 8 s flight from its start to its hover.
# 9. With PEN_UI_UPSTREAM set, lists the types, bindings and constants that the upstream
#    HUD does not use.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
scratch=${PEN_UI_TREE_SITTER_DIR:-/tmp/pen-ui-tree-sitter}
if [ ! -x "$scratch/node_modules/tree-sitter-cli/tree-sitter" ] || [ ! -f "$scratch/qmljs.dylib" ]; then
    mkdir -p "$scratch"
    [ -f "$scratch/package.json" ] || printf '{"name":"pen-ui-tree-sitter","private":true}\n' > "$scratch/package.json"
    (
        cd "$scratch"
        [ -d node_modules/tree-sitter-qmljs ] || npm install --no-audit --no-fund --ignore-scripts --legacy-peer-deps tree-sitter-qmljs@0.3.1
        [ -x node_modules/tree-sitter-cli/tree-sitter ] || npm install --no-audit --no-fund --legacy-peer-deps tree-sitter-cli@0.27.2
        [ -f qmljs.dylib ] || node_modules/tree-sitter-cli/tree-sitter build -o "$PWD/qmljs.dylib" "$PWD/node_modules/tree-sitter-qmljs"
    )
fi
if ! command -v node >/dev/null 2>&1 && [ -s "$HOME/.nvm/nvm.sh" ]; then
    . "$HOME/.nvm/nvm.sh"
fi
[ "$#" -gt 0 ] || set -- "$here/../pen-ui/Main.qml"

node - "$scratch" "$@" <<'JS'
'use strict';
const fs = require('fs');
const os = require('os');
const path = require('path');
const { spawnSync } = require('child_process');
const scratch = process.argv[2];
const files = process.argv.slice(3);
const cli = scratch + '/node_modules/tree-sitter-cli/tree-sitter';
const lib = scratch + '/qmljs.dylib';
const SIZE_BUDGET = 60 * 1024;
let failed = 0;
const check = (ok, line) => { console.log((ok ? 'ok   ' : 'FAIL ') + line); if (!ok) failed++; };
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// tree-sitter can print its tree as XML. The audit against the upstream HUD reads it here.
function toTree(xml) {
    const unescape = (s) => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, '&');
    const stack = [];
    let root = null;
    for (const m of xml.matchAll(/<(\/?)([A-Za-z_][\w!.-]*)((?:\s+[\w:.-]+="[^"]*")*)\s*>|([^<]+)/g)) {
        if (m[4] !== undefined) {
            if (stack.length) stack[stack.length - 1].text += unescape(m[4]);
        } else if (m[1]) {
            stack.pop();
        } else {
            const node = { name: m[2], field: '', children: [], text: '' };
            for (const a of m[3].matchAll(/([\w:.-]+)="([^"]*)"/g)) {
                if (a[1] === 'field') node.field = a[2];
            }
            if (stack.length) stack[stack.length - 1].children.push(node);
            else if (!root) root = node;
            stack.push(node);
        }
    }
    const program = [];
    (function find(n) { if (n.name === 'program') program.push(n); n.children.forEach(find); })(root);
    return program[0];
}
function runCli(file, xml) {
    const run = spawnSync(cli, ['parse', '-l', lib, '--lang-name', 'qmljs'].concat(xml ? ['--xml'] : [], [file]), { encoding: 'utf8', maxBuffer: 1 << 28 });
    if (run.error || (run.status !== 0 && run.status !== 1) || (!xml && !run.stdout.startsWith('(program')) || (xml && !run.stdout.includes('<sources>'))) {
        throw new Error('tree-sitter did not parse ' + file + ': ' + (run.error || run.stderr));
    }
    return run.stdout;
}
function treeOf(file) {
    return toTree(runCli(file, true));
}
// The tree lists ERROR nodes. A token missing at the end of the file shows only in the
// summary line, so that line is read too.
function problemsIn(file) {
    const found = [];
    const re = /\((ERROR|MISSING|UNEXPECTED)(?: "[^"]*"| '[^']*')? \[(\d+), (\d+)\]/g;
    for (const line of runCli(file, false).split('\n')) {
        for (const m of line.matchAll(re)) found.push(m[1].toLowerCase() + ' ' + (Number(m[2]) + 1) + ':' + m[3]);
    }
    return found.filter((at, i) => found.indexOf(at) === i);
}
let serial = 0;
function problems(text) {
    const file = path.join(os.tmpdir(), 'pen-ui-check-' + process.pid + '-' + (serial++) + '.qml');
    fs.writeFileSync(file, text);
    try {
        return problemsIn(file);
    } finally {
        fs.unlinkSync(file);
    }
}
function syntax(file, text) {
    const bad = problemsIn(file);
    console.log((bad.length ? 'FAIL ' : 'ok   ') + 'syntax ' + file + ' (' + text.length + ' code units): ' + bad.length + ' error nodes' + (bad.length ? ' (' + bad.slice(0, 5).join(', ') + ')' : ''));
    return bad.length ? 1 : 0;
}

// A syntax check counts for something only if it fails on broken input, so every run
// breaks the target in six ways and expects each one to be reported.
function selfTest(src) {
    const edit = (from, to) => {
        if (!src.includes(from)) throw new Error('self-test cannot find: ' + from);
        return src.replace(from, to);
    };
    const cases = [
        ['unclosed object', src.replace(/\}\s*$/, '')],
        ['unclosed call', edit('root.goHome()', 'root.goHome(')],
        ['missing colon', edit('visible: root.page !== "home"', 'visible root.page !== "home"')],
        ['malformed number', edit('import QtQuick 2.7', 'import QtQuick 2.7.1')],
        ['stray bracket', edit('id: root', 'id: root )')],
        ['unclosed string', edit('property string page: "home"', 'property string page: "home')],
    ];
    for (const [name, text] of cases) {
        const found = problems(text);
        check(found.length > 0, 'self-test: the ' + name + ' is reported (' + found.length + ': ' + (found.slice(0, 2).join(', ') || 'none') + ')');
    }
}

// Walks the file once and returns its string literals, so a // inside a URL is not
// taken for a comment.
function stringLiterals(src) {
    const out = [];
    let i = 0;
    let line = 1;
    while (i < src.length) {
        const c = src[i], d = src[i + 1];
        if (c === '\n') { line++; i++; }
        else if (c === '/' && d === '/') { while (i < src.length && src[i] !== '\n') i++; }
        else if (c === '/' && d === '*') { while (i < src.length && src[i] + src[i + 1] !== '*/') { if (src[i] === '\n') line++; i++; } i += 2; }
        else if (c === '"') {
            const start = i;
            for (i++; i < src.length && src[i] !== '"' && src[i] !== '\n'; i++) if (src[i] === '\\') i++;
            out.push({ text: src.slice(start, i + 1), line });
            i++;
        } else i++;
    }
    return out;
}

// The pen drops glyphs its font lacks (vibewandd strip_unsupported_glyphs, main.rs:219).
// A string literal in the QML gets no such cleaning, so it must stay inside these ranges.
const RANGES = [[0x20, 0x7e], [0x4e00, 0x9fff], [0x3000, 0x303f], [0xff00, 0xffef], [0xb7, 0xb7]];
function glyphs(src) {
    const bad = [];
    for (const lit of stringLiterals(src)) {
        for (const ch of lit.text) {
            const c = ch.codePointAt(0);
            if (!RANGES.some(([lo, hi]) => c >= lo && c <= hi)) bad.push('U+' + c.toString(16).toUpperCase() + ' on line ' + lit.line);
        }
    }
    check(bad.length === 0, 'glyphs: every character in a string literal is one the pen font has' + (bad.length ? ' (' + bad.join(', ') + ')' : ''));
}

// The QML types, bindings and qualified constants a file uses.
function uses(tree) {
    const types = new Map();
    const constants = new Set();
    const add = (type, prop) => { if (!types.has(type)) types.set(type, new Set()); types.get(type).add(prop); };
    const clean = (n) => n.text.replace(/\s+/g, '');
    (function walk(n, owner) {
        if (n.name === 'ui_object_definition') owner = clean(n.children.find(c => c.field === 'type_name'));
        else if (n.name === 'ui_binding') add(owner, clean(n.children.find(c => c.field === 'name')));
        else if (n.name === 'ui_property') add(owner, 'property <declared ' + clean(n.children.find(c => c.field === 'type')) + '>');
        else if (n.name === 'member_expression') {
            const object = n.children.find(c => c.field === 'object');
            if (/^[A-Z]/.test(object.text)) constants.add(object.text + '.' + n.children.find(c => c.field === 'property').text);
        }
        n.children.forEach(c => walk(c, owner));
    })(tree, null);
    return { types, constants };
}
function againstUpstream(tree, theirsPath) {
    const mine = uses(tree);
    const theirs = uses(treeOf(theirsPath));
    const news = [];
    for (const [type, props] of mine.types) {
        if (!theirs.types.has(type)) { news.push('type ' + type); continue; }
        for (const prop of props) if (!theirs.types.get(type).has(prop)) news.push(type + (prop ? '.' + prop : ''));
    }
    for (const c of mine.constants) if (!theirs.constants.has(c)) news.push('constant ' + c);
    console.log(news.length + ' type(s), binding(s) and constant(s) that ' + theirsPath + ' does not use:');
    news.forEach(n => console.log('NEW  ' + n));
}

// No QML engine runs here. The functions of Main.qml are taken out of the file as they
// are and run against a fake daemon, so the JavaScript that ships is the JavaScript tested.
// What this cannot reach: every binding, every pixel, the WebSocket itself.
function logic(src) {
    const scope = { root: {}, ws: { status: 'Open', sent: [], sendTextMessage(text) { this.sent.push(JSON.parse(text)); } }, WebSocket: { Open: 'Open' }, answerTimer: { restarts: 0, stops: 0, fire: null, restart() { this.restarts++; }, stop() { this.stops++; } } };
    const root = scope.root;
    const compile = (body) => new Function(...Object.keys(scope), body)(...Object.values(scope));
    const functions = [];
    for (const m of src.matchAll(/^    property (?:bool|int|real|string|var) (\w+): (.+)$/gm)) root[m[1]] = eval(m[2]);
    for (const m of src.matchAll(/^    readonly property int (\w+): (\d+)$/gm)) root[m[1]] = Number(m[2]);
    for (const m of src.matchAll(/^    readonly property string (\w+): "(.*)"$/gm)) root[m[1]] = m[2];
    const lines = src.split('\n');
    for (let i = 0; i < lines.length; i++) {
        const m = /^    readonly property var (\w+): (.*)$/.exec(lines[i]);
        if (!m) continue;
        const start = i;
        const close = m[2] === '[' ? '    ]' : m[2] === '({' ? '    })' : null;
        if (close) while (lines[i] !== close) i++;
        root[m[1]] = eval(lines.slice(start, i + 1).join('\n').replace(/^    readonly property var \w+: /, ''));
    }
    for (const m of src.matchAll(/^    function (\w+)\(([^)]*)\) \{\n([\s\S]*?)^    \}$/gm)) {
        functions.push(m);
        scope[m[1]] = (...args) => root[m[1]](...args);
    }
    for (const m of functions) root[m[1]] = compile('return function ' + m[1] + '(' + m[2] + ') {\n' + m[3] + '\n}');
    const timer = /id: answerTimer\n[\s\S]*?onTriggered: \{\n([\s\S]*?)^        \}/m.exec(src);
    if (!timer) throw new Error('logic check cannot find answerTimer');
    scope.answerTimer.fire = compile('return function () {\n' + timer[1] + '\n}');

    const snap = (o) => root.applySnapshot(Object.assign({ type: 'hud_snapshot', connected: true }, o));
    const last = () => scope.ws.sent[scope.ws.sent.length - 1];
    const fresh = () => { scope.ws.sent = []; };
    const P = root.pendingLine, LOOK = root.lookingLine, READ = root.readLine, UNREAD = root.unreadLine;
    const rows = [{ id: 'w1', title: 'apple', sub: '苹果' }, { id: 'w2', title: 'banana', sub: '香蕉' }, { id: 'w3', title: 'cat', sub: '猫' }, { id: 'w4', title: 'dog', sub: '狗' }];
    const overlap = (a, b) => a[0] < b[0] + b[2] && b[0] < a[0] + a[2] && a[1] < b[1] + b[3] && b[1] < a[1] + a[3];
    const box = (t) => [t.x, t.y, t.w, t.h];
    const boxes = root.homeItems.map(box);
    const selectors = [root.listPageOpen, root.listening, root.talkHeadline, root.busyLabel, root.captureLabel, root.listEmptyLine, root.captureBusy, root.talkBusy, root.thinkCaption];
    if (root.owlFlying) selectors.push(root.owlFlying, root.owlX, root.owlBobY, root.owlWingDown, root.wifiColor);
    const answer = () => selectors.every(f => { try { f(); return true; } catch (e) { console.log('     ' + e.message); return false; } });

    console.log('-- home');
    check(same(root.homeItems.map(t => t.label), ['查词典', '对话翻译', '识图朗读', 'AI 聊天', '语音速记', '朗读', '生词本', '历史记录', '设置']), 'the nine items in the required order');
    check(boxes.every(b => b[0] >= 0 && b[1] >= 0 && b[0] + b[2] <= 320 && b[1] + b[3] <= 170), 'every tile is inside 320 by 170');
    check(boxes.every((a, i) => boxes.every((b, j) => i >= j || !overlap(a, b))), 'no two tiles overlap');
    check(boxes[0][2] * boxes[0][3] > Math.max(...boxes.slice(1).map(b => b[2] * b[3])), '查词典 is the largest tile');
    check(new Set(root.homeItems.map(t => t.key)).size === 9 && root.homeItems.every(t => t.key === 'dict' || t.key === 'translate' || root.pages[t.key] !== undefined), 'nine distinct keys, each one a page or the factory app');
    snap({ focus: '启动' });
    check(answer() && !root.listPageOpen() && root.talkHeadline() === '', 'every selector answers on home, with nothing to show');
    root.recording = true;
    check(answer() && !root.listening(), 'every selector answers on home while recording');
    root.recording = false;
    fresh(); root.openPage('dict'); root.openPage('translate');
    check(same(scope.ws.sent, [{ action: 'switch_stock' }, { action: 'switch_stock' }]) && root.page === 'home', '查词典 and 对话翻译 send switch_stock and stay on home');
    for (const [key, id, title] of [['read', 'launcher:read', '朗读'], ['words', 'launcher:words:1', '生词本'], ['history', 'launcher:history:1', '历史记录']]) {
        fresh(); root.openPage(key);
        check(root.page === key && same(last(), { action: 'switch_conversation', id: id, title: title }), key + ' opens and asks for page 1 as ' + id);
    }
    for (const key of ['capture', 'chat', 'memo', 'settings']) {
        fresh(); root.openPage(key);
        check(root.page === key && scope.ws.sent.length === 0, key + ' opens its page and sends nothing');
    }

    console.log('-- list pages');
    root.openPage('read');
    snap({ focus: P });
    check(root.request === 'read' && root.listRows.length === 0 && root.listEmptyLine() === '正在读取...', 'the page waits while the headline is the pending line');
    snap({ focus: '朗读', last_text: '第 1/3 页', conversations: rows });
    check(root.request === '' && same([root.listPage, root.listTotal], [1, 3]) && root.listRows.length === 4, 'the hub answer fills four rows and the pager 1/3');
    fresh(); root.turnPage(-1);
    check(scope.ws.sent.length === 0, 'nothing to send before page 1');
    scope.answerTimer.restarts = 0; root.turnPage(1);
    check(same(last(), { action: 'switch_conversation', id: 'launcher:read:2', title: '朗读' }) && same([root.listPage, root.listTotal, root.listRows.length], [0, 0, 0]) && scope.answerTimer.restarts === 1, '下一页 asks for launcher:read:2 and clears the page until answered');
    snap({ focus: P }); snap({ focus: '朗读', last_text: '第 2/3 页', conversations: rows });
    fresh(); root.turnPage(1);
    check(last().id === 'launcher:read:3', '下一页 again asks for launcher:read:3');
    snap({ focus: '朗读', last_text: '第 3/3 页', conversations: rows });
    fresh(); root.turnPage(1); root.turnPage(2);
    check(scope.ws.sent.length === 0, 'nothing to send past the last page');
    fresh(); root.turnPage(1); root.turnPage(-1);
    check(scope.ws.sent.length === 1, 'a second tap while a page is loading sends nothing');
    snap({ focus: '朗读', last_text: '第 4/9 页', conversations: rows }); root.turnPage(-1);
    check(last().id === 'launcher:read:3', '上一页 asks for launcher:read:3');
    root.speakRow(rows[2]);
    check(same(last(), { action: 'switch_conversation', id: 'w3', title: 'cat' }), 'a row tap sends the id and title of that row');

    root.openPage('words'); snap({ connected: false, focus: P });
    check(root.listEmptyLine() === root.offlineLine, 'no hub: the page says so instead of waiting');
    snap({ focus: P });
    check(root.listEmptyLine() === '正在读取...', 'hub back: the same pending page says it is reading');
    scope.answerTimer.fire();
    check(root.request === '' && root.listEmptyLine() === root.noAnswerLine, 'no answer in time: the page says the server did not answer');
    snap({ focus: '生词本', conversations: [], last_text: '第 1/1 页' });
    check(root.listEmptyLine() === '这里还是空的', 'a late answer with no rows reads as empty, not as failed');

    root.openPage('read'); snap({ focus: '生词本', conversations: [{ id: 'old' }] }); snap({ focus: P }); snap({ focus: '朗读', last_text: '第 1/1 页', conversations: rows });
    check(root.listRows.length === 4 && root.listTotal === 1, 'a snapshot older than the request does not pin the old rows');

    console.log('-- capture');
    root.goHome(); fresh(); root.openPage('capture');
    check(root.captureLabel() !== READ && root.captureLabel() !== UNREAD, 'before any capture the page shows none of the hub lines');
    root.pressCapture();
    check(same(last(), { action: 'switch_conversation', id: 'launcher:capture', title: '识图朗读' }), 'the button sends launcher:capture');
    snap({ status: 'idle', focus: P });
    check(root.captureBusy() && root.busyLabel() === LOOK, 'busy from the press');
    snap({ status: 'running', focus: LOOK }); fresh(); root.pressCapture();
    check(root.captureBusy() && scope.ws.sent.length === 0, 'a second press is ignored while the hub looks');
    snap({ status: 'idle', focus: READ, last_text: '小猫在院子里睡觉。' });
    check(!root.captureBusy() && root.captureLabel() === READ, 'a good picture ends on 我读到的是');
    fresh(); root.pressCapture();
    check(scope.ws.sent.length === 1, 'the button works again after the end state');
    snap({ status: 'running', focus: LOOK }); snap({ status: 'idle', focus: UNREAD });
    check(!root.captureBusy() && root.captureLabel() === UNREAD && root.focusText !== READ, 'a bad picture ends on 没有看清，再拍一次 and shows no old line as read');
    root.pressCapture(); snap({ status: 'running', focus: LOOK }); snap({ connected: false, focus: LOOK });
    check(!root.captureBusy(), 'no hub mid-look: the button is free again');
    snap({ connected: true, focus: LOOK }); fresh(); root.pressCapture();
    check(scope.ws.sent.length === 1, 'hub back while the headline still says looking: the button works');
    snap({ focus: P }); scope.answerTimer.fire();
    check(root.captureLabel() === root.noAnswerLine && !root.captureBusy(), 'no answer in time: the page says the server did not answer');
    snap({ connected: false });
    check(root.captureLabel() === root.offlineLine, 'no hub: the page says so');
    snap({ connected: true });

    console.log('-- talk pages');
    root.openPage('chat'); fresh(); root.talkPress('agent_chat');
    check(same(last(), { action: 'ptt_down', mode: 'agent_chat' }), 'AI 聊天 press sends ptt_down in agent_chat');
    check(root.talkHeadline() === root.pages.chat.prompt, 'before any exchange the page shows its prompt');
    root.talkRelease(); root.talkRelease();
    check(scope.ws.sent.length === 2 && scope.ws.sent[1].action === 'ptt_up', 'a release before any snapshot still sends exactly one ptt_up');
    snap({ recording: true, mode: 'agent_chat', status: 'listening', rec_ms: 1200, rms: 0.5 });
    check(root.listening() && root.talkHeadline() === '正在听 1.2 秒', 'while recording the page says it is listening');
    snap({ connected: false, recording: true, mode: 'agent_chat', rec_ms: 1200 });
    check(root.talkHeadline() === '正在听 1.2 秒', 'it still says so with no hub, until the release');
    snap({ connected: true }); snap({ recording: false, status: 'running', focus: 'Agent对话 1.2s 已发送，等待响应...' });
    const stages = [0, 3, 6, 9].map(s => { root.thinkSec = s; return root.thinkCaption(); });
    check(root.talkBusy() && root.busyLabel() === '思考中' && same(stages, root.thinkCaptions), 'a running answer shows 思考中 and a new caption every three seconds');
    snap({ status: 'idle', focus: '恐龙为什么没有了', last_text: '很久以前有陨石落下，恐龙没有熬过去。' });
    check(!root.talkBusy() && root.thinkSec === 0 && root.talkHeadline() === '恐龙为什么没有了' && root.lastText.indexOf('陨石') > 0, 'the answer shows the hub focus over the hub text');
    snap({ connected: false });
    check(root.talkHeadline() === root.offlineLine, 'no hub: the page says so instead of the headline');
    snap({ connected: true }); root.openPage('memo');
    check(root.talkHeadline() === root.pages.memo.prompt, 'a chat exchange does not show on 语音速记');
    fresh(); root.talkPress('code_input'); snap({ recording: true, mode: 'code_input', status: 'listening' }); snap({ recording: false, status: 'running' });
    check(same(scope.ws.sent[0], { action: 'ptt_down', mode: 'code_input' }) && root.talkBusy() && root.busyLabel() === '正在记下来', '语音速记 press sends ptt_down in code_input and waits under 正在记下来');
    snap({ status: 'idle', focus: '记下了', last_text: '明天带彩笔' });
    check(root.talkHeadline() === '记下了', '语音速记 shows what the hub confirms');
    root.openPage('read');
    check(scope.ws.sent.length > 0 && root.voiceMode === '', 'a list request takes the text away from the talk pages');
    root.applyRms({ type: 'rms', recording: true, rms: 0.25, rec_ms: 300 });
    check(root.rmsLevel === 0.25 && root.recMs === 300, 'an rms frame carries the level and the elapsed time');
    root.goHome();
    check(root.page === 'home', 'back returns home');

    console.log('-- settings');
    snap({ battery: 63, volume: 37, brightness_pct: 80, wifi_ssid: 'Home', wifi_ip: '192.168.50.12' });
    check(root.batteryPct === 63 && root.wifiSsid === 'Home' && root.wifiIp === '192.168.50.12', 'the snapshot fills battery and Wi-Fi');
    fresh(); root.step('brightness', -1);
    check(root.brightnessPct === 65 && same(last(), { action: 'set_brightness', pct: 65 }), '亮度 down sends set_brightness 65');
    root.step('brightness', -1); root.step('brightness', -10); root.step('volume', 11);
    check(same([root.brightnessPct, root.volumePct], [20, 100]) && last().volume === 100, 'two quick taps add up, and the steppers stop at 20 and 100');
    root.step('volume', -1);
    check(root.volumePct === 90 && same(last(), { action: 'set_volume', volume: 90 }), '音量 down sends set_volume 90');

    console.log('-- parser');
    check(same(['第 1/3 页', '第12/40页', '恐龙', '第 1/3 页。'].map(t => root.parsePager(t)), [[1, 3], [12, 40], null, null]), 'the pager text parses to page and total');

    if (root.owlFlying) {
        console.log('-- thinking animation & status');
        root.setDemoState('chat-thinking', 0);
        check(root.owlFlying() && root.owlX() === -34 && !root.owlWingDown(), 'at t=0 owl starts at left edge (-34) with wings up');
        root.setDemoState('chat-thinking', 4000);
        check(root.owlX() === 131 && root.owlBobY() >= -4 && root.owlBobY() <= 0, 'at t=4s owl is mid-flight with bob within [-4, 0]');
        root.setDemoState('chat-thinking', 8000);
        check(root.owlX() === 296, 'at t=8s owl arrives and hovers at x=296');
        root.setDemoState('chat-thinking', 12000);
        check(root.owlX() === 296, 'past t=8s owl holds at x=296');
        check([0, 190, 380, 570].map(t => { root.owlMs = t; return root.owlWingDown(); }).join() === 'false,true,false,true', 'the wings change every 190 ms');
        check([0, 1, 2].every(i => root.dotOpacity(i) >= 0.15 && root.dotOpacity(i) <= 1.0), 'dot opacities stay in [0.15, 1.0]');
        check([0, 1, 2].every(g => root.starOpacity(g) >= 0.2 && root.starOpacity(g) <= 1.0), 'star opacities stay in [0.2, 1.0]');
        check(root.formatClock(new Date(2026, 0, 1, 9, 5)) === '09:05' && root.formatClock(new Date(2026, 0, 1, 21, 8)) === '21:08', 'clock formats zero-padded HH:MM');
        root.setDemoState('home');
        check(!root.owlFlying() && root.page === 'home', 'home demo state leaves thinking idle');
    }
}

// The code with its comments and its strings blanked out, so a // inside a URL, or a let
// inside a comment, is not taken for code.
function codeOnly(src) {
    let out = '';
    for (let i = 0; i < src.length;) {
        const c = src[i], d = src[i + 1];
        if (c === '/' && d === '/') { while (i < src.length && src[i] !== '\n') { out += ' '; i++; } }
        else if (c === '/' && d === '*') { while (i < src.length && src[i] + src[i + 1] !== '*/') { out += src[i] === '\n' ? '\n' : ' '; i++; } out += '  '; i += 2; }
        else if (c === '"' || c === "'") {
            const q = c; out += ' ';
            for (i++; i < src.length && src[i] !== q && src[i] !== '\n'; i++) { if (src[i] === '\\') { out += '  '; i++; } else out += ' '; }
            if (i < src.length && src[i] === q) { out += ' '; i++; }
        } else { out += c; i++; }
    }
    return out;
}

function es6In(code) {
    const found = [];
    if (/\b(?:let|const)\s+[A-Za-z_$]/.test(code)) found.push('let/const');
    if (/=>/.test(code)) found.push('arrow function');
    if (/`/.test(code)) found.push('template literal');
    return found;
}

function picturesMissing(file, text) {
    const names = [...new Set([...text.matchAll(/Qt\.resolvedUrl\("([^"]+)"\)/g)].map(m => m[1]))];
    return names.filter(rel => !fs.existsSync(path.join(path.dirname(file), rel)));
}

// At rest the screen costs nothing: a timer that is on whatever the state wakes the pen for
// nothing. Two are on at rest on purpose, the socket's retry and the clock.
function timersAtRest(src) {
    const ids = [...src.matchAll(/^    Timer \{\n        id: (\w+)\n[\s\S]*?^    \}$/gm)].filter(m => /^        running: true$/m.test(m[0])).map(m => m[1]);
    check(same(ids, ['reconnectTimer', 'clockTimer']), 'at rest only reconnectTimer and clockTimer run; every other timer waits for its state (' + ids.join(', ') + ')');
}

function assetsAndEs5(file, src) {
    const missing = picturesMissing(file, src);
    check(missing.length === 0, 'assets: every picture Qt.resolvedUrl names is beside the file' + (missing.length ? ' (missing: ' + missing.join(', ') + ')' : ''));
    check(picturesMissing(file, 'Qt.resolvedUrl("assets/absent.png")').length === 1, 'self-test: a picture that is not beside the file is reported');
    const es6 = es6In(codeOnly(src));
    check(es6.length === 0, 'es5: no ES6 for the Qt 5.9.4 engine' + (es6.length ? ' (found: ' + es6.join(', ') + ')' : ''));
    const caught = es6In(codeOnly('var f = (x) => x;\nlet n = 1;\nconst s = "const x";\nvar u = "http://x//y";\n// let a = 1\n'));
    check(same(caught, ['let/const', 'arrow function']), 'self-test: the ES5 check reports an arrow function and a let, and not a string or a comment');
    timersAtRest(src);
}

let status = 0;
const target = files[0];
const src = fs.readFileSync(target, 'utf8');
console.log('== syntax');
for (const f of files) status = Math.max(status, syntax(f, fs.readFileSync(f, 'utf8')));
const tree = treeOf(target);
console.log('== self-test on ' + target);
selfTest(src);
console.log('== glyphs');
glyphs(src);
assetsAndEs5(target, src);
const bytes = fs.statSync(target).size;
check(bytes < SIZE_BUDGET, 'size: ' + target + ' is ' + (bytes / 1024).toFixed(1) + ' KB, under the 60 KB budget; ' + (bytes / 95 / 1024).toFixed(1) + ' s over tftp at 95 KB/s');
console.log('== logic');
logic(src);
if (process.env.PEN_UI_UPSTREAM) {
    console.log('== against upstream');
    againstUpstream(tree, process.env.PEN_UI_UPSTREAM);
}
console.log(failed ? failed + ' check(s) failed' : 'all checks passed');
process.exit(status > 0 ? status : failed ? 1 : 0);
JS
