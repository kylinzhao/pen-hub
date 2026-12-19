"""The analyzer of a key watch: what it makes of the lines tools/keyprobe W writes."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "analyze_keywatch.py"

WALL = 1_797_515_800_000_000  # the pen's wall clock, in microseconds


def line_adc(value: int, mono_ms: int, wall_ms: int | None = None) -> str:
    at = wall_ms if wall_ms is not None else mono_ms
    return f"adc {value} {mono_ms * 1000} {WALL + at * 1000}"


def line_ev(code: int, value: int, event_ms: int) -> str:
    return f"ev {code} {value} {WALL + event_ms * 1000} {WALL + event_ms * 1000 + 300}"


def run(tmp_path: Path, text: str, *flags: str) -> dict:
    log = tmp_path / "watch.log"
    log.write_text(text, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(SCRIPT), str(log), *flags], capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout) if "--json" in flags else {"text": done.stdout}


def test_a_press_of_each_key_is_found_with_its_value_and_how_late_the_input_layer_was(tmp_path):
    text = "\n".join(
        [
            line_adc(1022, 0),
            line_adc(230, 1000),  # 音量减 held: 171 to 354
            line_ev(114, 1, 1042),  # the input layer reports it 42 ms late, on its 100 ms grid
            line_adc(1022, 1500),
            line_ev(114, 0, 1542),
            line_adc(40, 3000),  # 音量加 held: below 171
            line_ev(115, 1, 3080),
            line_adc(1022, 3200),
            line_ev(115, 0, 3280),
            "watch loops 5000 a_second 1412",
        ]
    )
    got = run(tmp_path, text, "--json")
    assert got["presses"] == 2 and got["events"] == 4 and got["events_unmatched"] == 0
    down, up = got["keys"]["114"], got["keys"]["115"]
    assert (down["name"], down["presses"], down["value_median"], down["held_median_ms"]) == (
        "音量减",
        1,
        230,
        500,
    )
    assert (down["late_min_ms"], down["late_median_ms"], down["late_max_ms"]) == (42, 42, 42)
    assert (up["name"], up["presses"], up["value_median"]) == ("音量加", 1, 40)
    assert up["late_median_ms"] == 80
    assert got["wall_clock_step_us"] == 0 and got["watch"] == {"loops": 5000, "a_second": 1412}


def test_a_bounce_is_one_press_counted_once(tmp_path):
    text = "\n".join(
        [
            line_adc(1021, 0),
            line_adc(180, 1000),
            line_adc(1020, 1010),  # up for 10 ms: a bounce
            line_adc(180, 1020),
            line_adc(1021, 2000),
            line_ev(114, 1, 1050),  # reported at the next tick of the input layer
        ]
    )
    got = run(tmp_path, text, "--json")
    assert got["presses"] == 1
    press = got["keys"]["114"]
    assert (press["bounces_total"], press["held_median_ms"], press["reported_down"]) == (1, 1000, 1)
    assert press["late_median_ms"] == 50


def test_two_presses_a_finger_apart_are_two(tmp_path):
    text = "\n".join(
        [
            line_adc(1021, 0),
            line_adc(180, 1000),
            line_adc(1021, 1100),
            line_adc(180, 1400),
            line_adc(1021, 1500),
        ]
    )
    got = run(tmp_path, text, "--json")
    assert got["presses"] == 2 and got["keys"]["114"]["bounces_total"] == 0


def test_a_key_the_body_may_not_have_is_named_by_its_band_and_the_report_is_in_words(tmp_path):
    text = "\n".join([line_adc(1022, 0), line_adc(450, 1000), line_adc(1022, 1200)])
    words = run(tmp_path, text)["text"]
    got = run(tmp_path, text, "--json")
    assert got["keys"]["407"]["name"] == "中译外"
    assert "中译外 (355 to 560): 1 presses, the channel at 450" in words
    assert "the input layer reported 0 down and 0 up" in words


def test_a_wall_clock_step_is_reported(tmp_path):
    text = "\n".join([line_adc(1022, 0), line_adc(180, 1000, 1070), line_adc(1022, 1200, 1270)])
    words = run(tmp_path, text)["text"]
    assert "the wall clock moved 70.0 ms" in words


def test_it_tells_what_it_does() -> None:
    done = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True, check=True
    )
    assert "probe P1" in done.stdout
