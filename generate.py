#!/usr/bin/env python3
"""Seven Days live generator.

Picks the accepted scene for the current Asia/Dhaka weekday, bakes in
live weather (Open-Meteo, no key, no location name in art), public
GitHub data for Bee92-exe, the real Dhaka clock (Tue/Thu), and a
day/night state decided by real time + sunrise/sunset -- by freezing
each scene's 24s preview cycle at the correct phase (day or night),
so the shipped SVG never runs a decorative cycle.

Offline-safe: every fetch falls back gracefully.
Usage: python3 generate.py [--day saturday] [--out profile-scene.svg]
"""
import argparse, json, math, os, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
DHAKA = ZoneInfo("Asia/Dhaka")
# Savar coordinates for weather only; never printed in the artwork.
LAT, LON = 23.86, 90.27
USER = "Bee92-exe"
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday",
        "saturday", "sunday"]  # datetime.weekday(): Mon=0
SVG = "{http://www.w3.org/2000/svg}"
ET.register_namespace("", "http://www.w3.org/2000/svg")

WMO = {0: "clear", 1: "clear", 2: "cloudy", 3: "cloudy", 45: "fog",
       48: "fog", 51: "drizzle", 53: "drizzle", 55: "drizzle",
       61: "rain", 63: "rain", 65: "rain", 80: "rain", 81: "rain",
       82: "rain", 95: "storm", 96: "storm", 99: "storm"}


def fetch_json(url, timeout=10):
    req = urllib.request.Request(url, headers={
        "User-Agent": "seven-days-profile-generator",
        "Accept": "application/vnd.github+json"})
    token = os.environ.get("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def get_weather(now):
    """Return (label like '24C clear', is_day, sunrise, sunset)."""
    try:
        d = fetch_json(
            "https://api.open-meteo.com/v1/forecast"
            f"?latitude={LAT}&longitude={LON}"
            "&current=temperature_2m,weather_code,is_day"
            "&daily=sunrise,sunset&timezone=Asia%2FDhaka&forecast_days=1")
        cur = d["current"]
        label = f"{round(cur['temperature_2m'])}C {WMO.get(cur['weather_code'], 'clear')}"
        sr = datetime.fromisoformat(d["daily"]["sunrise"][0]).replace(tzinfo=DHAKA)
        ss = datetime.fromisoformat(d["daily"]["sunset"][0]).replace(tzinfo=DHAKA)
        return label, bool(cur.get("is_day")), sr, ss
    except Exception as e:
        print(f"weather fallback ({e})", file=sys.stderr)
        # Rough Dhaka sunrise/sunset fallback.
        sr = now.replace(hour=6, minute=30, second=0, microsecond=0)
        ss = now.replace(hour=17, minute=45, second=0, microsecond=0)
        return "24C clear", sr <= now < ss, sr, ss


def get_github():
    """Return (stats dict, recent commit lines). Fallbacks offline."""
    stats, lines = {}, []
    try:
        u = fetch_json(f"https://api.github.com/users/{USER}")
        stats = {"repos": u.get("public_repos"), "followers": u.get("followers")}
    except Exception as e:
        print(f"github user fallback ({e})", file=sys.stderr)
    try:
        events = fetch_json(f"https://api.github.com/users/{USER}/events/public?per_page=30")
        for ev in events:
            if ev.get("type") == "PushEvent":
                for c in ev["payload"].get("commits", []):
                    msg = c["message"].splitlines()[0][:34]
                    lines.append(f"{c['sha'][:7]} {msg}")
            if len(lines) >= 8:
                break
    except Exception as e:
        print(f"github events fallback ({e})", file=sys.stderr)
    return stats, lines[:8]


def interp(values, key_times, t):
    if t <= key_times[0]:
        return values[0]
    for i in range(1, len(key_times)):
        if t <= key_times[i]:
            span = key_times[i] - key_times[i - 1] or 1
            f = (t - key_times[i - 1]) / span
            return values[i - 1], values[i], f
    return values[-1]


def freeze_day_night(root, is_day):
    """Freeze 24s preview-cycle animations at day (0.2) or night (0.72)."""
    t = 0.20 if is_day else 0.72
    parents = {c: p for p in root.iter() for c in p}
    frozen = 0
    for el in list(root.iter()):
        if el.tag not in (SVG + "animate", SVG + "animateTransform"):
            continue
        if el.get("dur") != "24s":
            continue
        vals = [v.strip() for v in el.get("values", "").split(";")]
        kts = [float(x) for x in el.get("keyTimes", "").split(";") if x]
        if len(vals) != len(kts) or not vals:
            continue
        r = interp(vals, kts, t)
        if isinstance(r, tuple):
            a, b, f = r
            if a.startswith("#") and b.startswith("#"):
                rgb = [round(int(a[i:i+2], 16) + (int(b[i:i+2], 16) - int(a[i:i+2], 16)) * f)
                       for i in (1, 3, 5)]
                value = "#%02x%02x%02x" % tuple(rgb)
            elif " " in a:  # translate pair
                pa = [float(x) for x in a.split()]; pb = [float(x) for x in b.split()]
                value = " ".join(f"{pa[i] + (pb[i] - pa[i]) * f:.1f}" for i in range(len(pa)))
            else:
                value = f"{float(a) + (float(b) - float(a)) * f:.3f}"
        else:
            value = r
        parent = parents.get(el)
        if parent is None:
            continue
        attr = el.get("attributeName")
        if el.tag == SVG + "animateTransform":
            existing = parent.get("transform", "")
            parent.set("transform", (existing + f" translate({value})").strip())
        else:
            parent.set(attr, value)
        parent.remove(el)
        frozen += 1
    return frozen


def set_clock(root, day, now):
    """Redraw Tue/Thu wall-clock hands at real Dhaka time."""
    centers = {"tuesday": (660, 66, 24), "thursday": (228, 66, 26)}
    if day not in centers:
        return False
    cx, cy, r = centers[day]
    ha = math.radians(((now.hour % 12) + now.minute / 60) * 30 - 90)
    ma = math.radians(now.minute * 6 - 90)
    g = ET.SubElement(root, SVG + "g")
    ET.SubElement(g, SVG + "circle", cx=str(cx), cy=str(cy), r=str(r),
                  fill="#f7f1e6", stroke="#4a3320", **{"stroke-width": "6"})
    ET.SubElement(g, SVG + "line", x1=str(cx), y1=str(cy),
                  x2=f"{cx + (r-10) * math.cos(ha):.1f}",
                  y2=f"{cy + (r-10) * math.sin(ha):.1f}",
                  stroke="#12211d", **{"stroke-width": "4"})
    ET.SubElement(g, SVG + "line", x1=str(cx), y1=str(cy),
                  x2=f"{cx + (r-6) * math.cos(ma):.1f}",
                  y2=f"{cy + (r-6) * math.sin(ma):.1f}",
                  stroke="#c0392b", **{"stroke-width": "3"})
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--day", choices=DAYS, help="override Dhaka weekday")
    ap.add_argument("--out", default=str(HERE / "profile-scene.svg"))
    args = ap.parse_args()

    now = datetime.now(DHAKA)
    day = args.day or DAYS[now.weekday()]
    weather, is_day, sunrise, sunset = get_weather(now)
    # Sunrise/sunset aware: trust the sun times over the flag.
    is_day = sunrise <= now < sunset
    stats, commits = get_github()

    tree = ET.parse(HERE / "scenes" / f"{day}.svg")
    root = tree.getroot()

    # Weather text: small words only, no location name.
    replaced = 0
    for el in root.iter(SVG + "text"):
        if el.text and re.fullmatch(r"\d+C \w+", el.text.strip()):
            el.text = weather
            replaced += 1

    # Saturday monitor: real recent commits when available.
    if day == "saturday" and commits:
        i = 0
        for el in root.iter(SVG + "text"):
            if el.text and re.match(r"^[0-9a-f]{7} |^(feat|fix|docs|merge):", el.text):
                el.text = commits[i % len(commits)]
                i += 1

    frozen = freeze_day_night(root, is_day)
    clock = set_clock(root, day, now)

    # Live-data comment (invisible in render, useful when debugging).
    root.insert(0, ET.Comment(
        f" Seven Days: {day}, Dhaka {now:%Y-%m-%d %H:%M}, "
        f"{'day' if is_day else 'night'} (sunrise {sunrise:%H:%M}, "
        f"sunset {sunset:%H:%M}), weather {weather}, "
        f"github {stats or 'offline'} "))

    tree.write(args.out, encoding="utf-8", xml_declaration=True)
    try:
        import pacman; pacman.build()
    except Exception as e:
        print(f"pacman skipped ({e})", file=sys.stderr)
    print(f"{day}: {'day' if is_day else 'night'}, weather={weather!r} "
          f"(replaced {replaced}), frozen {frozen} cycle animations, "
          f"clock={'set ' + now.strftime('%H:%M') if clock else 'n/a'}, "
          f"github stats={stats}, commits={len(commits)} -> {args.out}")


if __name__ == "__main__":
    main()
