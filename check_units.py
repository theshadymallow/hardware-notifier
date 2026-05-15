#!/usr/bin/env python3
"""Check Hardware Apartments SightMap feed for new floor-1 listings."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import requests

SIGHTMAP_API = "https://sightmap.com/app/api/v1/zdqw9eg8po9/sightmaps/1363"
FLOOR_PLANS_URL = (
    "https://hardwareapartments.com/floor-plans/"
    "?spaces_sort=pr_asc&spaces_tab=map"
)
FLOOR_1_ID = "5803"
SNAPSHOT_PATH = Path(__file__).parent / "snapshot.json"
USER_AGENT = "hardware-notifier/1.0 (+github actions)"


def fetch_units() -> list[dict[str, Any]]:
    resp = requests.get(
        SIGHTMAP_API,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()["data"]["units"]


def project(unit: dict[str, Any]) -> dict[str, Any]:
    return {
        "unit_number": unit.get("unit_number"),
        "floor_id": unit.get("floor_id"),
        "price": unit.get("price"),
        "display_price": unit.get("display_price"),
        "total_display_price": unit.get("total_display_price"),
        "available_on": unit.get("available_on"),
        "display_available_on": unit.get("display_available_on"),
        "area": unit.get("area"),
        "building": unit.get("building"),
        "floor_plan_id": unit.get("floor_plan_id"),
    }


def load_snapshot() -> dict[str, Any]:
    if not SNAPSHOT_PATH.exists():
        return {}
    try:
        return json.loads(SNAPSHOT_PATH.read_text())
    except json.JSONDecodeError:
        print("WARN: snapshot.json is malformed — treating as empty", file=sys.stderr)
        return {}


def save_snapshot(units: dict[str, Any]) -> None:
    payload = {"units": units}
    tmp = SNAPSHOT_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    tmp.replace(SNAPSHOT_PATH)


def notify_ntfy(
    title: str,
    body: str,
    priority: str = "default",
    tags: str = "house",
) -> None:
    topic = os.environ.get("NTFY_TOPIC")
    if not topic:
        print(f"[dry-run notify] {title}\n{body}\n", file=sys.stderr)
        return
    server = (os.environ.get("NTFY_SERVER") or "https://ntfy.sh").rstrip("/")
    headers = {
        "Title": title,
        "Tags": tags,
        "Click": FLOOR_PLANS_URL,
        "Priority": priority,
    }
    token = os.environ.get("NTFY_TOKEN") or None
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        r = requests.post(
            f"{server}/{topic}",
            data=body.encode("utf-8"),
            headers=headers,
            timeout=15,
        )
        r.raise_for_status()
    except Exception as exc:
        print(f"WARN: ntfy push failed: {exc}", file=sys.stderr)


def format_unit(u: dict[str, Any]) -> str:
    parts = [f"Unit {u.get('unit_number')}"]
    if u.get("display_price"):
        parts.append(u["display_price"])
    if u.get("area"):
        parts.append(f"{u['area']:,} sqft")
    if u.get("display_available_on"):
        parts.append(u["display_available_on"])
    if u.get("building"):
        parts.append(f"{u['building']} bldg")
    return " · ".join(parts)


def main() -> int:
    try:
        all_units = fetch_units()
    except (requests.RequestException, KeyError, ValueError) as exc:
        print(f"ERROR: failed to fetch SightMap API: {exc}", file=sys.stderr)
        return 0

    current = {
        u["id"]: project(u)
        for u in all_units
        if u.get("floor_id") == FLOOR_1_ID
    }

    snapshot = load_snapshot()
    previous = snapshot.get("units", {})
    first_run = not snapshot

    events: list[tuple[str, str]] = []

    if first_run:
        print(
            f"First run — recording baseline of {len(current)} floor-1 units, "
            "no notifications.",
            file=sys.stderr,
        )
    else:
        for uid, unit in current.items():
            if uid not in previous:
                events.append(
                    (
                        f"New floor-1 listing: Unit {unit.get('unit_number')}",
                        format_unit(unit),
                    )
                )
                continue
            prev = previous[uid]
            if unit.get("price") != prev.get("price"):
                went_down = (unit.get("price") or 0) < (prev.get("price") or 0)
                kind = "Price drop" if went_down else "Price increase"
                events.append(
                    (
                        f"{kind}: Unit {unit.get('unit_number')}",
                        f"{prev.get('display_price')} -> {unit.get('display_price')} "
                        f"· {format_unit(unit)}",
                    )
                )

        for uid, prev in previous.items():
            if uid in current:
                continue
            events.append(
                (
                    f"No longer listed: Unit {prev.get('unit_number')}",
                    f"was {prev.get('display_price')} · {prev.get('area') or '?'} sqft"
                    + (
                        f" · had been {prev.get('display_available_on')}"
                        if prev.get("display_available_on")
                        else ""
                    ),
                )
            )

    for title, body in events:
        print(f"NOTIFY: {title} — {body}", file=sys.stderr)
        notify_ntfy(title, body)

    if not events and not first_run:
        heartbeat_title = f"OK · {len(current)} floor-1 unit{'s' if len(current) != 1 else ''} listed"
        heartbeat_body = (
            ", ".join(
                f"#{u['unit_number']} {u.get('display_price') or ''}".strip()
                for u in current.values()
            )
            or "none currently listed"
        )
        print(f"HEARTBEAT: {heartbeat_title} — {heartbeat_body}", file=sys.stderr)
        notify_ntfy(
            heartbeat_title, heartbeat_body, priority="min", tags="white_check_mark"
        )

    save_snapshot(current)
    print(
        f"OK: floor-1 units now={len(current)}, prev={len(previous)}, "
        f"events={len(events)}, first_run={first_run}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
