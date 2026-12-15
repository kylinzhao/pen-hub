"""The unified system: the castle home screen inside the stock app's own process.

`/oem/bin/dicpen` is started with `pen-unified/libqthook.so` preloaded. The hook
answers the app's one `QQmlApplicationEngine::load(QUrl)` with
`pen-unified/CastleRoot.qml`, the stock `main.qml` whose page stack starts at
`pen-unified/CastleHome.qml`, and it serves `127.0.0.1:18791` for the 识图朗读
page. Nothing on the pen's side can run here, so these checks hold the pieces
to what was measured on the real pen on 2026-12-14: the stock pages open on
`PenSettings.pageStack`, and the photo goes through `capture_once.sh` to
`POST /api/pen/read-photo`.
"""

from __future__ import annotations

import codecs
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UNIFIED = ROOT / "pen-unified"
HOOK = UNIFIED / "libqthook.so"
EAR = UNIFIED / "arkasr.so"

# The stock ids CastleHome may open, from PenSettings.qml of the factory app.
STOCK_PAGES = {
    "page_dictionary_main",
    "page_dialogue_trans",
    "page_ask_wiki",
    "page_new_words_book",
    "page_history",
    "page_sys_settings",
}
TILES = [
    "查词典",
    "对话翻译",
    "识图朗读",
    "AI 聊天",
    "语音速记",
    "朗读",
    "生词本",
    "历史记录",
    "设置",
]
ES6 = re.compile(r"\b(?:let|const)\s+\w|\)\s*=>|\b=>\s*\{|`[^`]*`")


def read(name: str) -> str:
    return (UNIFIED / name).read_text(encoding="utf-8")


def c_string_define(source: str, name: str) -> str:
    """The value of a #define that is made of string literals."""
    match = re.search(rf"^#define {name} (.*?(?<!\\)\n)((?:(?<!\\)\n|^))", source, re.M | re.S)
    assert match, name
    literals = re.findall(r'"((?:[^"\\]|\\.)*)"', match.group(1))
    return "".join(codecs.decode(lit, "unicode_escape") for lit in literals)


@pytest.mark.parametrize(
    "name",
    [
        "CastleRoot.qml",
        "CastleHome.qml",
        "VolumeKeys.qml",
        "CapturePage.qml",
        "ChatPage.qml",
        "MemoPage.qml",
        "ReadaloudPage.qml",
        "RecorderPage.qml",
    ],
)
def test_the_qml_is_javascript_5_for_the_pens_qt_5_9(name):
    assert not ES6.search(read(name)), name


# The tree-sitter QML parser that scripts/qml_syntax_check.sh builds on this Mac
# (a scratch directory; absent elsewhere, and then these checks are skipped).
TREE_SITTER = Path(os.environ.get("PEN_UI_TREE_SITTER_DIR", "/tmp/pen-ui-tree-sitter"))
OUR_QML = [
    "CastleRoot.qml",
    "CastleHome.qml",
    "VolumeKeys.qml",
    "CapturePage.qml",
    "ChatPage.qml",
    "MemoPage.qml",
    "ReadaloudPage.qml",
    "RecorderPage.qml",
]


@pytest.mark.skipif(
    not (TREE_SITTER / "qmljs.dylib").exists(), reason="no tree-sitter QML parser on this Mac"
)
@pytest.mark.parametrize("name", OUR_QML)
def test_the_qml_parses(name):
    # A string check cannot see one brace too many; this one did (ChatPage.qml,
    # 2026-12-15) before the pen would have shown a page that never loads.
    run = subprocess.run(
        [
            str(TREE_SITTER / "node_modules/tree-sitter-cli/tree-sitter"),
            "parse",
            "-l",
            str(TREE_SITTER / "qmljs.dylib"),
            "--lang-name",
            "qmljs",
            str(UNIFIED / name),
        ],
        capture_output=True,
        text=True,
    )
    assert run.stdout.startswith("(program"), run.stderr
    assert not re.search(r"\((ERROR|MISSING|UNEXPECTED)", run.stdout), run.stdout


def test_the_root_is_the_stock_main_with_the_castle_first():
    root = read("CastleRoot.qml")

    for directory in [
        "qrc:/sogou/qmls",
        "qrc:/sogou/qmls/AppUI",
        "qrc:/sogou/qmls/components",
        "qrc:/sogou/qmls/translator",
        "qrc:/sogou/qmls/popups",
        "qrc:/sogou/qmls/settings",
        "qrc:/sogou/qmls/helpers",
        "qrc:/sogou/qmls/pages/common",
    ]:
        assert f'import "{directory}"' in root, directory
    assert 'initialItem: Qt.resolvedUrl("CastleHome.qml")' in root
    # What the stock pages need from their root.
    for kept in [
        "PenSettings.pageStack = stack",
        "ConfigHelper {}",
        "DeviceHelper {}",
        "LoginHelper {}",
        "GlobalPopup {",
        "VolumeSlider {",
        "StatusBar {",
        "stack.pushInitPage(PenSettings.page_welcome)",
    ]:
        assert kept in root, kept


def test_the_castle_has_the_nine_tiles_of_the_brief_in_order():
    home = read("CastleHome.qml")

    labels = re.findall(r'\["\w+",\s+"([^"]+)"', home)
    assert labels == TILES
    assert "property bool slidePopEnabled: false" in home
    assert "Timer" not in home, "nothing runs on its own at rest"


def test_each_tile_opens_the_stock_page_or_our_own_page():
    home = read("CastleHome.qml")

    tile = re.compile(
        r'\["(\w+)",\s+"([^"]+)",[^]]*?"(stock|page)",\s*(PenSettings\.\w+|"\w+\.qml")\]'
    )
    actions = {key: (kind, target) for key, _, kind, target in tile.findall(home)}
    assert actions["dict"] == ("stock", "PenSettings.page_dictionary_main")
    assert actions["translate"] == ("stock", "PenSettings.page_dialogue_trans")
    assert actions["words"] == ("stock", "PenSettings.page_new_words_book")
    assert actions["history"] == ("stock", "PenSettings.page_history")
    assert actions["settings"] == ("stock", "PenSettings.page_sys_settings")
    assert actions["capture"] == ("page", '"CapturePage.qml"')
    assert actions["chat"] == ("page", '"ChatPage.qml"')
    assert actions["memo"] == ("page", '"MemoPage.qml"')
    assert actions["read"] == ("page", '"ReadaloudPage.qml"')
    for kind, target in actions.values():
        if kind == "stock":
            assert target.removeprefix("PenSettings.") in STOCK_PAGES, target
    assert "PenSettings.pageStack.pushPage(tile[9])" in home
    assert "PenSettings.pageStack.push(Qt.resolvedUrl(tile[9]))" in home
    assert "soon" not in home, "every tile does something now"


def test_the_capture_page_asks_the_pen_and_never_the_stock_speech():
    page = read("CapturePage.qml")

    assert 'xhr.open("POST", "http://127.0.0.1:18791/capture", true)' in page
    assert '"/replay"' in page and '"/stop-tts"' in page
    assert "ttsManager.play(" not in page, "the pen speaks through capture_once.sh"
    for shown in ["没有连上家里服务器", "没有拍到画面", "没有看清，请再拍一次", "超时了"]:
        assert shown in page, shown
    assert "PenSettings.pageStack.pop()" in page


def test_the_helper_takes_one_frame_and_reads_it_aloud(tmp_path):
    script = UNIFIED / "capture_once.sh"

    subprocess.run(["sh", "-n", str(script)], check=True)
    text = script.read_text(encoding="utf-8")
    for kept in [
        "/dev/video1",
        "/sys/class/leds/camera-led/brightness",
        "--stream-count=4",
        "trap 'lamp_back' EXIT INT TERM HUP",
        "/api/pen/read-photo",
        "$(cfg api_token)",
        # speech is stopped through the one script that knows what to stop
        'sh "$UNIFIED/stop_speech.sh"',
        '"camera_failed"',
        '"offline"',
    ]:
        assert kept in text, kept


def test_the_wrapper_boots_into_the_stock_app_with_the_hook_and_falls_back_without_it():
    wrapper_path = ROOT / "pen-scripts" / "dicpen"
    wrapper = wrapper_path.read_text(encoding="utf-8")

    subprocess.run(["sh", "-n", str(wrapper_path)], check=True)
    both_files = (
        '[ -r "${VW_DIR}/unified/libqthook.so" ] && [ -r "${VW_DIR}/unified/CastleRoot.qml" ]'
    )
    assert f'if {both_files}; then\n    MODE="stock"' in wrapper
    assert wrapper.count("launch_stock_dicpen") == 3, (
        "defined once, for the first start and the restart"
    )
    assert "/oem/bin/dicpen >" not in wrapper and "/oem/bin/dicpen >>" not in wrapper
    for variable in ["LD_PRELOAD=", "PEN_HUB_UNIFIED_QML=", "PEN_HUB_CAPTURE_CMD="]:
        assert f'{variable}"${{VW_DIR}}/unified/' in wrapper, variable


def test_the_return_gesture_watcher_runs_only_when_there_is_no_castle():
    # The owner's word (2026-12-15): the physical keys come first in every
    # feature, and a volume key held down is how the pen is talked to. The
    # upstream watcher reads that very gesture (a volume key held three seconds,
    # or four taps) as "back to the old launcher", so it has no place beside
    # the castle.
    wrapper = (ROOT / "pen-scripts" / "dicpen").read_text(encoding="utf-8")

    launches = [m.start() for m in re.finditer(r'"\$\{DAEMON_BIN\}" --watch-return', wrapper)]
    assert launches, "the wrapper still starts the watcher for the launcher-only pen"
    for at in launches:
        before = wrapper[:at]
        last_if = list(re.finditer(r"\n[ \t]*if ", before))[-1].start()
        assert '[ "${UNIFIED}" = "0" ]; then' in before[last_if : last_if + 60], wrapper[
            last_if : last_if + 120
        ]
    assert 'UNIFIED="1"' in wrapper and 'UNIFIED="0"' in wrapper


def test_every_own_page_puts_the_pen_s_side_keys_first():
    # The keys reach QML as DevManager's signals (its symbols in the factory
    # binary), never as key events; the factory translation page talks this way.
    keys = read("VolumeKeys.qml")
    for kept in [
        "Connections {",
        "target: devManager",
        "onLongVolDownPressed:",
        "onLongVolUpPressed:",
        "onLongVolDownReleased:",
        "onLongVolUpReleased:",
        "onVolDown:",
        "onVolUp:",
        "devManager.setVolumeEnabled(false)",
        "PenSettings.showVolumeSlider = false",
        "devManager.setVolumeEnabled(true)",
        "signal talkPressed(string key)",
        "signal talkReleased(string key)",
        "signal tapped(string key)",
        "signal back()",
        "Keys.onEscapePressed:",
    ]:
        assert kept in keys, kept
    # The keys act only on the page shown, and a tap waits for the long press.
    assert "PenSettings.pageStack.currentItem === page" in keys
    assert "if (!keys.active)" in keys and "property int holdMs:" in keys
    assert ".pragma library" in read("VolumeKeys.js")

    # (page, its id, what the keys do there: "press" acts when a key is held
    # down, "release" when it is let go, "tap" on a tap)
    for name, root, does in [
        ("ChatPage.qml", "chat", {"press", "release", "tap"}),
        ("MemoPage.qml", "memo", {"press", "release"}),
        ("RecorderPage.qml", "recorder", {"press", "tap"}),
        ("CapturePage.qml", "capPage", {"press", "tap"}),
        ("ReadaloudPage.qml", "read", {"release", "tap"}),
    ]:
        page = read(name)
        assert f"VolumeKeys {{\n        page: {root}\n" in page, name
        assert "onBack:" in page, name
        handlers = {"press": "onTalkPressed:", "release": "onTalkReleased:", "tap": "onTapped:"}
        for what, handler in handlers.items():
            assert (handler in page) == (what in does), (name, handler)
        # every page tells the child which key does what
        assert "音量" in page, name


def test_the_hook_is_an_aarch64_linux_library():
    magic = HOOK.read_bytes()[:20]
    assert magic[:4] == b"\x7fELF" and magic[4] == 2, "64-bit ELF"
    assert int.from_bytes(magic[18:20], "little") == 183, "EM_AARCH64"
    assert int.from_bytes(magic[16:18], "little") == 3, "ET_DYN, a shared object"
    assert b"_ZN21QQmlApplicationEngine4loadERK4QUrl" in HOOK.read_bytes()


@pytest.mark.skipif(
    not (shutil.which("clang") and list((Path.home() / ".rustup").rglob("rust-lld"))),
    reason="needs Apple clang and rust-lld, the toolchain the hook is built with",
)
def test_the_committed_hook_is_what_the_committed_source_builds(tmp_path):
    for name in ["qt_load_hook.c", "build.sh"]:
        shutil.copy(UNIFIED / name, tmp_path / name)
    built = subprocess.run([str(tmp_path / "build.sh")], capture_output=True, text=True, check=True)

    assert "ELF 64-bit LSB shared object, ARM aarch64" in built.stdout
    assert (tmp_path / "libqthook.so").read_bytes() == HOOK.read_bytes()


def test_the_batch_carries_the_same_bytes_as_the_sources():
    batch = ROOT / "pen-batches" / "unified-1"
    for name in [
        "libqthook.so",
        "arkasr.so",
        "stop_speech.sh",
        "pen_cmd.sh",
        "capture_once.sh",
        "ask_once.sh",
        "voice_once.sh",
        "speak_once.sh",
        "readaloud_once.sh",
        "recorder_once.sh",
        "sharehttpd",
        "CastleRoot.qml",
        "VolumeKeys.qml",
        "VolumeKeys.js",
        "CastleHome.qml",
        "CapturePage.qml",
        "ChatPage.qml",
        "MemoPage.qml",
        "ReadaloudPage.qml",
        "RecorderPage.qml",
    ]:
        assert (batch / name).read_bytes() == (UNIFIED / name).read_bytes(), name
    # The page both servers serve comes from the package.
    assert (batch / "share-index.html").read_bytes() == (
        ROOT / "src/pen_hub/share/index.html"
    ).read_bytes()
    assert (batch / "dicpen").read_bytes() == (ROOT / "pen-scripts" / "dicpen").read_bytes()
    subprocess.run(["sh", "-n", str(UNIFIED / "ask_once.sh")], check=True)

    manifest = [
        line.split("|")
        for line in (batch / "manifest").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    targets = {path.strip(): mode.strip() for _, path, mode in manifest}
    assert targets["/userdata/vibewand/unified/libqthook.so"] == "755"
    assert targets["/userdata/vibewand/unified/arkasr.so"] == "755"
    assert targets["/userdata/vibewand/unified/stop_speech.sh"] == "755"
    assert targets["/userdata/vibewand/unified/capture_once.sh"] == "755"
    assert targets["/userdata/vibewand/unified/ask_once.sh"] == "755"
    assert targets["/userdata/vibewand/unified/pen_cmd.sh"] == "755"
    assert targets["/userdata/vibewand/unified/recorder_once.sh"] == "755"
    assert targets["/userdata/vibewand/unified/sharehttpd"] == "755"
    assert targets["/userdata/vibewand/unified/RecorderPage.qml"] == "644"
    assert targets["/userdata/vibewand/unified/ChatPage.qml"] == "644"
    assert targets["/userdata/system/dicpen"] == "755"
    assert targets["/userdata/vibewand/dicpen"] == "755"
    for path in targets:
        assert path.startswith("/userdata/vibewand/unified/") or path.endswith("/dicpen"), path
    assert "rm -rf /userdata/vibewand/unified" in (batch / "after-rollback.sh").read_text()


def test_the_standalone_brain_asks_the_home_hub_first_and_glm_with_search_after():
    script = UNIFIED / "ask_once.sh"

    subprocess.run(["sh", "-n", str(script)], check=True)
    text = script.read_text(encoding="utf-8")
    for kept in [
        "/api/little/timo/qa",
        "${GLM_BASE_URL%/}/v1/messages",
        "x-api-key: $GLM_API_KEY",
        "anthropic-version: 2023-06-01",
        "https://api.wsa.cloud.tencent.com/SearchPro",
        '"web_search"',
        "'tool_result'",
        "glm-4.5-air",
    ]:
        assert kept in text, kept
    # It is plain POSIX for the pen's busybox sh, and every tool it calls is on the pen.
    for tool in ["curl -4", "sqlite3 :memory:", "json_each", "readfile(", "speak_once.sh"]:
        assert tool in text, tool


def test_the_capture_helper_reads_through_the_home_hub_and_alone_through_glm_vision():
    script = UNIFIED / "capture_once.sh"

    subprocess.run(["sh", "-n", str(script)], check=True)
    text = script.read_text(encoding="utf-8")
    for kept in [
        "/api/pen/read-photo",
        "/healthz",
        "v4l2src device=",
        "jpegenc",
        "https://open.bigmodel.cn/api/paas/v4/chat/completions",
        "glm-4.6v",
        "data:$mime;base64,",
        '"camera_failed"',
        '"offline"',
    ]:
        assert kept in text, kept


def test_the_voice_helper_records_with_arecord_and_sends_the_wav_to_the_hub():
    for name in ["voice_once.sh", "pen_cmd.sh", "speak_once.sh", "stop_speech.sh"]:
        subprocess.run(["sh", "-n", str(UNIFIED / name)], check=True)

    voice = read("voice_once.sh")
    for kept in [
        "arecord -q -D default -f S16_LE -r 16000 -c 1 -d 12",
        "api/pen/voice-ask",
        "api/pen/voice-memo",
        "/healthz",
        'LD_PRELOAD="$UNIFIED/arkasr.so"',
        '"asr_unavailable"',
        '"no_speech"',
        '"offline"',
    ]:
        assert kept in voice, kept
    assert "paas/v4/audio/transcriptions" not in voice
    # A stalled connection gets one new one; a spoken question gets a spoken answer.
    assert '[ "$attempt" -lt 2 ]' in voice and 'ASK_SPEAK=1 exec "$UNIFIED/ask_once.sh"' in voice
    # The ear's verdict comes back through a file: inside $(...) it could not.
    assert 'ark_hear "$WAV" >"$WORK/asr.txt"\near=$?' in voice
    # The dispatcher names every verb the QML pages call.
    dispatcher = read("pen_cmd.sh")
    for verb in [
        "health",
        "capture|replay|stop",
        "ask)",
        "voice-start|voice-ask|voice-memo",
        "readaloud)",
        "readaloud-read)",
        "stop-tts",
    ]:
        assert verb in dispatcher, verb
    speak = read("speak_once.sh")
    assert "speak_once.sh" in speak and '--tts-test "$piece"' in speak
    # the offline pieces are cut at 100 characters, by characters
    assert "length(rest) > 100" in speak


def test_the_speech_helper_prefers_the_plans_voice_and_keeps_the_pens_own():
    speak = read("speak_once.sh")
    for kept in [
        "plan/tts/unidirectional",
        "X-Api-Resource-Id: seed-tts-2.0",
        "'format', 'pcm'",
        "aplay -q -D default -t raw -f S16_LE -r 16000 -c 1",
        "ARK_PLAN_API_KEY",
        # what the plan did not deliver is still said by the pen itself
        '--tts-test "$piece"',
    ]:
        assert kept in speak, kept


def test_stopping_speech_is_one_script_every_helper_calls():
    stop = read("stop_speech.sh")
    for kept in [
        "killall -q aplay",
        r"api\/v3\/plan\/tts",
        '$9 == "--tts-test"',
        "speak_once[.]sh$",
    ]:
        assert kept in stop, kept
    for name in [
        "pen_cmd.sh",
        "voice_once.sh",
        "capture_once.sh",
        "readaloud_once.sh",
        "ask_once.sh",
    ]:
        helper = read(name)
        assert '"$UNIFIED/stop_speech.sh"' in helper, name
        # no private copy of the list of processes to stop
        assert "$9 ==" not in helper, name


def test_the_ear_is_a_preloaded_constructor_and_its_request_is_well_formed():
    source = read("arkasr.c")
    request = json.loads(c_string_define(source, "FULL_REQUEST_JSON"))
    assert list(request) == ["user", "audio", "request"]
    assert request["audio"] == {
        "format": "wav",
        "codec": "raw",
        "rate": 16000,
        "bits": 16,
        "channel": 1,
    }
    # The request is the service's own sample, the form verified against it on
    # 2026-12-15 (one brace too many in it made the service reject every request).
    assert request["request"]["model_name"] == "bigmodel"
    assert request["request"]["show_utterances"] is True
    assert request["request"]["enable_nonstream"] is False
    # Entered the way libqthook.so is, with no entry point of its own.
    assert "__attribute__((constructor))" in source and "__asm__" not in source
    assert "LD_PRELOAD=.../arkasr.so /bin/true" in source
    assert '"X509_check_host"' in source and '"SSL_ctrl"' in source
    # Small segments: full-size ones vanished on one of the pen's Wi-Fi networks.
    assert "#define TCP_MSS 1200" in source
    assert '#define PATH "/api/v3/plan/sauc/bigmodel_nostream"' in source
    assert '#define RESOURCE "volc.seedasr.sauc.duration"' in source

    magic = EAR.read_bytes()[:20]
    assert magic[:4] == b"\x7fELF" and magic[4] == 2, "64-bit ELF"
    assert int.from_bytes(magic[18:20], "little") == 183, "EM_AARCH64"
    assert int.from_bytes(magic[16:18], "little") == 3, "ET_DYN, a shared object"


@pytest.mark.skipif(
    not (shutil.which("clang") and list((Path.home() / ".rustup").rglob("rust-lld"))),
    reason="needs Apple clang and rust-lld, the toolchain the ear is built with",
)
def test_the_committed_ear_is_what_the_committed_source_builds(tmp_path):
    for name in ["arkasr.c", "build_arkasr.sh"]:
        shutil.copy(UNIFIED / name, tmp_path / name)
    built = subprocess.run(
        [str(tmp_path / "build_arkasr.sh")], capture_output=True, text=True, check=True
    )

    assert "ELF 64-bit LSB shared object, ARM aarch64" in built.stdout
    assert (tmp_path / "arkasr.so").read_bytes() == EAR.read_bytes()


def test_every_fixed_json_line_the_helpers_print_is_well_formed():
    # The pages JSON.parse whatever the hook answers, so one missing brace in a
    # helper's printf (stop-tts lost its "}" once) shows on the pen as a failure.
    checked = 0
    for name in [
        "pen_cmd.sh",
        "voice_once.sh",
        "ask_once.sh",
        "capture_once.sh",
        "readaloud_once.sh",
    ]:
        helper = read(name)
        for line in re.findall(r"printf '({[^'\n]*?)\\n'", helper):
            if "%" in line:
                continue
            assert json.loads(line)["ok"] in (True, False), (name, line)
            checked += 1
    assert checked >= 8, checked


def test_our_pages_ask_the_pen_only_and_never_the_stock_speech():
    for name in ["ChatPage.qml", "MemoPage.qml", "ReadaloudPage.qml", "RecorderPage.qml"]:
        page = read(name)
        assert "http://127.0.0.1:18791/" in page, name
        assert "ttsManager.play(" not in page, name
        assert "PenSettings.pageStack.pop()" in page, name
        assert "hideStockStatusBar: true" in page, name
    assert '"voice-start"' in read("ChatPage.qml") and '"voice-ask"' in read("ChatPage.qml")
    assert '"voice-start"' in read("MemoPage.qml") and '"voice-memo"' in read("MemoPage.qml")
    assert '"readaloud"' in read("ReadaloudPage.qml") and '"readaloud-read"' in read(
        "ReadaloudPage.qml"
    )


def test_the_home_wifi_icon_lights_up_on_any_connected_ssid_not_just_home_portal():
    home = read("CastleHome.qml")

    assert 'wifiManager.connectSsid !== ""' in home
    assert "home.wifiConnected" in home
