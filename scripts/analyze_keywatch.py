#!/usr/bin/env python3
"""What a finger did to the pen's side keys, out of a watch of `tools/keyprobe W`.

    scripts/analyze_keywatch.py LOG            a report in words
    scripts/analyze_keywatch.py LOG --json     the same numbers for a program

The watch writes one line whenever the keys' ADC channel moves eight counts or
more (`adc VALUE monotonic_us wall_us`) and one a key event the input layer
reported (`ev CODE VALUE event_wall_us read_wall_us`). A press is a fall of the
channel below 1000 counts after a rest; it ends at the first line back at
1000 or more; falls less than 30 ms apart are one press and its bounces. The
report says, for each key: how many presses, what the channel read while it was
held, how long it was held, how many times it bounced, and how late the input
layer reported it against the channel (docs/research/plays/games.md, probe P1).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

REST = 1000  # the channel at rest reads 1015 to 1023; a held key 746 or below
BOUNCE_MS = 30
REPORT_WINDOW_MS = 400  # an event belongs to a press it follows by less than this
KEYS = {
    "115": ("音量加", "below 171"),
    "114": ("音量减", "171 to 354"),
    "407": ("中译外", "355 to 560"),
    "412": ("外译中", "561 to 745"),
    "1": ("返回", "746 to 1023"),
}


def band(value: int) -> str:
    """The key a reading belongs to, by the device tree's thresholds."""
    for edge, key in ((171, "115"), (355, "114"), (561, "407"), (746, "412")):
        if value < edge:
            return key
    return "1"


def parse(text: str) -> tuple[list[dict], list[dict], dict]:
    """The channel's lines, the input layer's events, and how the watch ended."""
    adc: list[dict] = []
    ev: list[dict] = []
    tail: dict = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 4 and parts[0] == "adc":
            adc.append({"value": int(parts[1]), "mono": int(parts[2]), "wall": int(parts[3])})
        elif len(parts) >= 5 and parts[0] == "ev":
            ev.append(
                {
                    "code": parts[1],
                    "value": int(parts[2]),
                    "wall": int(parts[3]),
                    "read": int(parts[4]),
                }
            )
        elif len(parts) >= 5 and parts[:2] == ["watch", "loops"]:
            tail = {"loops": int(parts[2]), "a_second": int(parts[4])}
    return adc, ev, tail


def presses(adc: list[dict]) -> list[dict]:
    """The presses in the channel's lines.

    A press opens at the first line below REST. A line back at rest ends it,
    unless a line below REST follows within BOUNCE_MS: then it was a bounce.
    Each carries its times in both clocks: `begin` and `end` monotonic, `wall`
    and `wall_end` the pen's wall clock, all in microseconds.
    """
    out: list[dict] = []
    current: dict | None = None
    for line in adc:
        if line["value"] < REST:
            if current is None:
                current = {
                    "begin": line["mono"],
                    "wall": line["wall"],
                    "end": None,
                    "wall_end": None,
                    "values": [],
                    "bounces": 0,
                }
            elif current["end"] is not None:
                if line["mono"] - current["end"] < BOUNCE_MS * 1000:
                    current["bounces"] += 1
                else:
                    out.append(current)
                    current = {
                        "begin": line["mono"],
                        "wall": line["wall"],
                        "end": None,
                        "wall_end": None,
                        "values": [],
                        "bounces": 0,
                    }
                current["end"] = current["wall_end"] = None
            current["values"].append(line["value"])
        elif current is not None and current["end"] is None:
            current["end"] = line["mono"]
            current["wall_end"] = line["wall"]
    if current is not None:
        if current["end"] is None:
            current["end"], current["wall_end"] = current["begin"], current["wall"]
        out.append(current)
    return out


def report(adc: list[dict], ev: list[dict], tail: dict) -> dict:
    """The presses by key, each key's input-layer events and how late they were."""
    found = presses(adc)
    for press in found:
        press["key"] = band(min(press["values"]))
        press["downs"] = []
        press["ups"] = 0
    window = REPORT_WINDOW_MS * 1000
    for event in ev:
        for press in found:
            if press["key"] != event["code"]:
                continue
            start = press["wall"] if event["value"] == 1 else press["wall_end"]
            if start <= event["wall"] < start + window:
                if event["value"] == 1:
                    press["downs"].append((event["wall"] - start) / 1000)
                else:
                    press["ups"] += 1
                break
    by_key: dict[str, dict] = {}
    for press in found:
        entry = by_key.setdefault(
            press["key"],
            {
                "name": KEYS[press["key"]][0],
                "band": KEYS[press["key"]][1],
                "presses": 0,
                "values": [],
                "held_ms": [],
                "bounces": [],
                "late_ms": [],
                "reported_up": 0,
            },
        )
        entry["presses"] += 1
        entry["values"].append(min(press["values"]))
        entry["held_ms"].append((press["end"] - press["begin"]) / 1000)
        entry["bounces"].append(press["bounces"])
        entry["late_ms"] += press["downs"]
        entry["reported_up"] += press["ups"]
    matched = sum(len(press["downs"]) + press["ups"] for press in found)
    for entry in by_key.values():
        late = entry.pop("late_ms")
        entry["value_min"] = min(entry["values"])
        entry["value_median"] = statistics.median(entry["values"])
        entry["held_median_ms"] = statistics.median(entry["held_ms"])
        entry["bounces_total"] = sum(entry["bounces"])
        entry["reported_down"] = len(late)
        entry["late_min_ms"] = min(late) if late else None
        entry["late_median_ms"] = statistics.median(late) if late else None
        entry["late_max_ms"] = max(late) if late else None
        del entry["values"], entry["held_ms"], entry["bounces"]
    offsets = [line["wall"] - line["mono"] for line in adc]
    return {
        "presses": len(found),
        "keys": by_key,
        "events": len(ev),
        "events_unmatched": len(ev) - matched,
        "wall_clock_step_us": max(offsets) - min(offsets) if offsets else 0,
        "watch": tail,
    }


def in_words(result: dict) -> str:
    lines = [
        f"{result['presses']} presses, {result['events']} key events from the input layer "
        f"({result['watch'].get('loops', 0)} reads, {result['watch'].get('a_second', 0)} a second)"
    ]
    step = result["wall_clock_step_us"]
    if step > 2000:
        lines.append(
            f"the wall clock moved {step / 1000:.1f} ms against the monotonic one: "
            "the late times are off by as much"
        )
    for entry in result["keys"].values():
        late = entry["late_median_ms"]
        said = (
            f", {entry['late_min_ms']:.0f} / {late:.0f} / {entry['late_max_ms']:.0f} ms late "
            "(least / middle / most)"
            if late is not None
            else ""
        )
        lines.append(
            f"{entry['name']} ({entry['band']}): {entry['presses']} presses, the channel at "
            f"{entry['value_median']:.0f} ({entry['value_min']} at the least), held "
            f"{entry['held_median_ms']:.0f} ms, {entry['bounces_total']} bounces; the input layer "
            f"reported {entry['reported_down']} down and {entry['reported_up']} up" + said
        )
    if result["events_unmatched"]:
        lines.append(f"{result['events_unmatched']} key events had no press in the channel")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("log", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = report(*parse(args.log.read_text(encoding="utf-8", errors="replace")))
    print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else in_words(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
