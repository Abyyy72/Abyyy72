#!/usr/bin/env python3
"""Generate Itachi-themed Tsukuyomi bento SVG profile cards for Abyyy72."""

from __future__ import annotations

import argparse
import html
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
ASCII_JSON_PATH = ASSETS_DIR / "itachi-ascii.json"
SOURCE_IMAGE_PATH = ASSETS_DIR / "itachi-source.jpg"

USERNAME = "Abyyy72"
DISPLAY_NAME = "HABIBURRAHMAN"
ROLE_TAG = "INFORMATICS STUDENT · INDONESIA"

TECH_ARSENAL = [
    ("FRONTEND", [("HTML5", "#e34c26"), ("CSS3", "#3b82f6"), ("JavaScript", "#facc15")]),
    ("BACKEND", [("Python", "#38bdf8"), ("Node.js", "#22c55e"), ("MySQL", "#60a5fa")]),
    ("TOOLS", [("Git", "#f97316"), ("GitHub", "#a1a1aa"), ("VS Code", "#38bdf8")]),
]

THEMES = {
    "dark": {
        "bg": "#070709",
        "panel_bg": "#0c0c10",
        "panel_alt": "#111117",
        "border": "#27171b",
        "border_subtle": "#1c1c24",
        "accent": "#ff2a3c",
        "accent_soft": "#991b1b",
        "accent_dim": "#450a0a",
        "text": "#f4f4f5",
        "text_muted": "#a1a1aa",
        "text_dim": "#71717a",
        "pill_bg": "#15151d",
        "heat": ["#16161d", "#4c0d14", "#88131d", "#c81e2b", "#ff2a3c"],
        "terminal_bg": "#0c0c10",
        "terminal_bar": "#111117",
        "terminal_text": "#f4f4f5",
        "terminal_muted": "#a1a1aa",
        "ascii": {
            "crimson": "#ff2438",
            "steel": "#93c5fd",
            "hi": "#f4f4f5",
            "mid": "#a1a1aa",
            "lo": "#52525b",
            "bg_char": "#27272a",
        },
        "sharingan_bg": "#dc2626",
        "sharingan_ring": "#111115",
    },
    "light": {
        "bg": "#f8fafc",
        "panel_bg": "#ffffff",
        "panel_alt": "#f1f5f9",
        "border": "#e2d4d6",
        "border_subtle": "#e2e8f0",
        "accent": "#dc2626",
        "accent_soft": "#ef4444",
        "accent_dim": "#fecaca",
        "text": "#0f172a",
        "text_muted": "#475569",
        "text_dim": "#64748b",
        "pill_bg": "#f8fafc",
        "heat": ["#e2e8f0", "#fecaca", "#f87171", "#dc2626", "#991b1b"],
        "terminal_bg": "#0d0e12",
        "terminal_bar": "#181920",
        "terminal_text": "#f4f4f5",
        "terminal_muted": "#a1a1aa",
        "ascii": {
            "crimson": "#ff2438",
            "steel": "#93c5fd",
            "hi": "#f4f4f5",
            "mid": "#a1a1aa",
            "lo": "#52525b",
            "bg_char": "#27272a",
        },
        "sharingan_bg": "#dc2626",
        "sharingan_ring": "#18181b",
    },
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    createdAt
    followers { totalCount }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false) {
      totalCount
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
            date
          }
        }
      }
    }
  }
}
"""


def build_ascii_from_image(
    image_path: Path, cols: int = 102, rows: int = 47
) -> list[list[list[str]]]:
    """Convert Itachi source image into compact color-bucketed ASCII runs per line."""
    from PIL import Image, ImageEnhance, ImageFilter

    img = Image.open(image_path).convert("RGB")
    w, h = img.size
    img = img.crop((0, int(h * 0.03), w, h))
    img = ImageEnhance.Contrast(img).enhance(1.22)

    resized_rgb = img.resize((cols, rows), Image.Resampling.LANCZOS)
    gray = resized_rgb.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)

    ramp = " .,:;-=+*#%@"

    lines: list[list[list[str]]] = []
    rgb_px = resized_rgb.load()
    gray_px = gray.load()
    edge_px = edges.load()

    for y in range(rows):
        runs: list[list[str]] = []
        cur_bucket = None
        cur_chars: list[str] = []

        for x in range(cols):
            r, g, b = rgb_px[x, y]
            lum = gray_px[x, y]
            edg = edge_px[x, y]

            is_crimson = r > 125 and r > g * 2.15 and r > b * 2.15
            is_steel = b > 120 and b > r * 1.25 and b >= g
            eff_lum = max(0, min(255, int(lum * 0.88 + (255 - edg) * 0.12)))

            if is_crimson:
                bucket = "crimson"
                char_idx = max(6, min(len(ramp) - 1, int((r / 255) * (len(ramp) - 1))))
                ch = ramp[char_idx]
            elif is_steel:
                bucket = "steel"
                ch = "#" if lum > 130 else "+"
            else:
                if lum < 22 and edg < 35:
                    bucket = "bg_char"
                    ch = " "
                elif lum < 70:
                    bucket = "lo"
                    ch = ":" if edg > 55 else "."
                elif lum < 145:
                    bucket = "mid"
                    ch = ramp[max(3, min(8, int((eff_lum / 255) * (len(ramp) - 1))))]
                else:
                    bucket = "hi"
                    ch = ramp[max(6, min(len(ramp) - 1, int((eff_lum / 255) * (len(ramp) - 1))))]

            if bucket == cur_bucket:
                cur_chars.append(ch)
            else:
                if cur_bucket is not None:
                    runs.append([cur_bucket, "".join(cur_chars)])
                cur_bucket = bucket
                cur_chars = [ch]

        if cur_bucket is not None:
            runs.append([cur_bucket, "".join(cur_chars)])
        lines.append(runs)

    return lines


def fetch_github_stats(token: str) -> dict:
    """Fetch live user stats and contribution calendar from GitHub GraphQL API."""
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "Abyyy72-Profile-Generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_stats(raw: dict) -> dict:
    """Normalize raw GitHub GraphQL response into display metrics."""
    user = raw.get("data", {}).get("user", {})
    repos_node = user.get("repositories", {})
    repos = repos_node.get("nodes", [])
    contrib = user.get("contributionsCollection", {})
    calendar = contrib.get("contributionCalendar", {})
    weeks = calendar.get("weeks", [])

    total_stars = sum(r.get("stargazerCount", 0) for r in repos)
    lang_totals: dict[str, dict] = {}
    for repo in repos:
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            color = edge["node"].get("color") or "#ff2a3c"
            size = edge.get("size", 0)
            if name not in lang_totals:
                lang_totals[name] = {"size": 0, "color": color}
            lang_totals[name]["size"] += size

    total_bytes = sum(v["size"] for v in lang_totals.values()) or 1
    sorted_langs = sorted(lang_totals.items(), key=lambda kv: kv[1]["size"], reverse=True)[:5]
    top_langs = [
        {
            "name": name,
            "pct": round((info["size"] / total_bytes) * 100, 1),
            "color": info["color"],
        }
        for name, info in sorted_langs
    ]

    # Last 24 weeks for compact heatmap
    recent_weeks = weeks[-24:] if len(weeks) >= 24 else weeks
    max_day = max(
        (d.get("contributionCount", 0) for w in recent_weeks for d in w.get("contributionDays", [])),
        default=0,
    )

    created_raw = user.get("createdAt", "2026-05-10T00:00:00Z")
    created_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
    member_since = created_dt.strftime("%b %Y")

    return {
        "repo_count": repos_node.get("totalCount", 0),
        "stars": total_stars,
        "followers": user.get("followers", {}).get("totalCount", 0),
        "commits_1y": contrib.get("totalCommitContributions", 0)
        + contrib.get("restrictedContributionsCount", 0),
        "total_contributions": calendar.get("totalContributions", 0),
        "member_since": member_since,
        "top_langs": top_langs,
        "weeks": recent_weeks,
        "max_day": max_day,
    }


def heat_level(count: int, max_day: int) -> int:
    if count <= 0:
        return 0
    if max_day <= 1:
        return 4
    ratio = count / max_day
    if ratio <= 0.25:
        return 1
    if ratio <= 0.5:
        return 2
    if ratio <= 0.75:
        return 3
    return 4


def sharingan_svg(cx: float, cy: float, r: float, t: dict) -> str:
    """Render a crisp 3-tomoe Sharingan emblem at (cx, cy)."""
    # 3 tomoe angles: 30, 150, 270 degrees
    import math

    tomoes = []
    orbit_r = r * 0.55
    for deg in (270, 30, 150):
        rad = math.radians(deg)
        tx = cx + orbit_r * math.cos(rad)
        ty = cy + orbit_r * math.sin(rad)
        rot = deg + 90
        tomoes.append(
            f'<g transform="translate({tx:.2f},{ty:.2f}) rotate({rot})">'
            f'<circle cx="0" cy="0" r="{r*0.14:.2f}" fill="{t["sharingan_ring"]}"/>'
            f'<path d="M {r*0.02:.2f} {-r*0.13:.2f} Q {r*0.22:.2f} {-r*0.04:.2f} {r*0.08:.2f} {r*0.14:.2f}" '
            f'stroke="{t["sharingan_ring"]}" stroke-width="{r*0.08:.2f}" fill="none" stroke-linecap="round"/>'
            f"</g>"
        )

    return (
        f'<g id="sharingan-emblem">'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{t["sharingan_bg"]}" stroke="{t["sharingan_ring"]}" stroke-width="2"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r*0.56:.2f}" fill="none" stroke="{t["sharingan_ring"]}" stroke-width="1.2" opacity="0.85"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r*0.19:.2f}" fill="{t["sharingan_ring"]}"/>'
        + "".join(tomoes)
        + "</g>"
    )


def panel_frame(x: int, y: int, w: int, h: int, t: dict, title: str = "") -> str:
    """Draw a sharp terminal bento panel with crimson corner '+' ticks."""
    parts = [
        f'<g transform="translate({x},{y})">',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{t["panel_bg"]}" stroke="{t["border"]}" stroke-width="1"/>',
        f'<text x="6" y="13" class="mono" font-size="10" fill="{t["accent"]}">+</text>',
        f'<text x="{w - 13}" y="13" class="mono" font-size="10" fill="{t["accent"]}">+</text>',
        f'<text x="6" y="{h - 5}" class="mono" font-size="10" fill="{t["accent"]}" opacity="0.5">+</text>',
        f'<text x="{w - 13}" y="{h - 5}" class="mono" font-size="10" fill="{t["accent"]}" opacity="0.5">+</text>',
    ]
    if title:
        parts.append(
            f'<text x="22" y="24" class="mono" font-size="11" font-weight="600" fill="{t["text_muted"]}" letter-spacing="1.4">{html.escape(title)}</text>'
        )
    parts.append("</g>")
    return "\n".join(parts)


def render_svg(theme_name: str, ascii_lines: list, stats: dict) -> str:
    t = THEMES[theme_name]
    W, H = 860, 654
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    out: list[str] = [
        f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">',
        "<style>",
        "  .mono { font-family: 'Cascadia Mono', 'SFMono-Regular', 'Consolas', 'Liberation Mono', 'DejaVu Sans Mono', monospace; }",
        "  .sans { font-family: 'Inter', 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; }",
        "</style>",
        f'<rect width="{W}" height="{H}" fill="{t["bg"]}"/>',
    ]

    # 1. HEADER BAR (0, 0, 860, 86)
    out.append(panel_frame(0, 0, 860, 86, t))
    out.append(
        f'<g transform="translate(0,0)">'
        f'<text x="24" y="25" class="mono" font-size="10" fill="{t["text_dim"]}" letter-spacing="1.5">// TSUKUYOMI.OS :: PROFILE_NODE [0x72]</text>'
        f'<text x="24" y="54" class="sans" font-size="25" font-weight="800" fill="{t["text"]}" letter-spacing="0.5">{DISPLAY_NAME}</text>'
        f'<text x="24" y="73" class="mono" font-size="12" fill="{t["accent"]}">@{USERNAME}  <tspan fill="{t["text_dim"]}">//  "Build quietly. Let the code speak."</tspan></text>'
        f'<rect x="546" y="22" width="234" height="24" fill="{t["panel_alt"]}" stroke="{t["border"]}" stroke-width="1"/>'
        f'<text x="663" y="38" text-anchor="middle" class="mono" font-size="10.5" font-weight="600" fill="{t["text_muted"]}">[ {ROLE_TAG} ]</text>'
        f'<text x="780" y="68" text-anchor="end" class="mono" font-size="10.5" fill="{t["text_dim"]}">STATUS: <tspan fill="{t["accent"]}">ACTIVE // LEARNING &amp; BUILDING</tspan></text>'
        + sharingan_svg(816, 43, 22, t)
        + "</g>"
    )

    # 2. LEFT PANEL: ITACHI ASCII TERMINAL (0, 98, 400, 336)
    out.append(panel_frame(0, 98, 400, 336, t))
    out.append('<g transform="translate(0,98)">')
    out.append(f'<rect x="1" y="1" width="398" height="334" fill="{t["terminal_bg"]}"/>')
    # Terminal top bar
    out.append(f'<rect x="1" y="1" width="398" height="28" fill="{t["terminal_bar"]}"/>')
    out.append(f'<line x1="1" y1="29" x2="399" y2="29" stroke="{t["border"]}" stroke-width="1"/>')
    out.append(f'<circle cx="18" cy="15" r="4" fill="{t["accent"]}"/>')
    out.append(f'<circle cx="32" cy="15" r="4" fill="{t["accent_soft"]}"/>')
    out.append(f'<circle cx="46" cy="15" r="4" fill="#52525b"/>')
    out.append(
        f'<text x="208" y="19" text-anchor="middle" class="mono" font-size="11" fill="{t["terminal_muted"]}">abyyy72@tsukuyomi: ~/itachi.sh</text>'
    )

    # Render ASCII rows inside (x=14..386, y=38..304)
    start_y = 40.0
    row_step = 5.68
    ascii_palette = t["ascii"]
    for idx, runs in enumerate(ascii_lines):
        y_pos = start_y + idx * row_step
        tspans = []
        for bucket, segment in runs:
            fill = ascii_palette.get(bucket, ascii_palette["mid"])
            tspans.append(f'<tspan fill="{fill}">{html.escape(segment)}</tspan>')
        out.append(
            f'<text x="14" y="{y_pos:.2f}" xml:space="preserve" class="mono" font-size="4.9" textLength="372" lengthAdjust="spacing">{"".join(tspans)}</text>'
        )

    # Bottom terminal prompt
    out.append(f'<line x1="1" y1="308" x2="399" y2="308" stroke="#27272a" stroke-width="1"/>')
    out.append(
        f'<text x="16" y="325" class="mono" font-size="11" fill="{t["accent"]}">❯ <tspan fill="{t["terminal_muted"]}">whoami</tspan> <tspan fill="{t["terminal_text"]}">Habiburrahman</tspan> <tspan fill="#71717a">(Uchiha Mode)</tspan></text>'
    )
    out.append("</g>")

    # 3. RIGHT TOP PANEL: SYSTEM PROFILE & LIVE STATS (412, 98, 448, 202)
    out.append(panel_frame(412, 98, 448, 202, t, "[ SYSTEM // PROFILE.INF ]"))
    out.append('<g transform="translate(412,98)">')
    specs = [
        ("Role", "Informatics Student"),
        ("Location", "Indonesia (UTC+7)"),
        ("Focus", "Web Dev · Backend · REST API"),
        ("Mindset", "Focus • Flow • Resolve"),
    ]
    for i, (k, v) in enumerate(specs):
        yy = 50 + i * 21
        dots = "." * max(3, 17 - len(k))
        out.append(
            f'<text x="22" y="{yy}" class="mono" font-size="12" fill="{t["accent"]}">› <tspan fill="{t["text_muted"]}">{k}</tspan> <tspan fill="{t["text_dim"]}">{dots}</tspan> <tspan fill="{t["text"]}">{html.escape(v)}</tspan></text>'
        )

    # Divider + 4 telemetry tiles
    out.append(f'<line x1="20" y1="130" x2="428" y2="130" stroke="{t["border_subtle"]}" stroke-width="1"/>')
    tiles = [
        ("COMMITS (1Y)", str(stats["commits_1y"])),
        ("PUBLIC REPOS", str(stats["repo_count"])),
        ("CONTRIBUTIONS", str(stats["total_contributions"])),
        ("SINCE", stats["member_since"]),
    ]
    tile_w = 96
    for i, (label, val) in enumerate(tiles):
        tx = 20 + i * 104
        out.append(
            f'<rect x="{tx}" y="142" width="{tile_w}" height="46" fill="{t["panel_alt"]}" stroke="{t["border_subtle"]}" stroke-width="1"/>'
            f'<text x="{tx + 10}" y="160" class="mono" font-size="9" fill="{t["text_dim"]}">{label}</text>'
            f'<text x="{tx + 10}" y="179" class="mono" font-size="14" font-weight="700" fill="{t["text"] if i != 0 else t["accent"]}">{html.escape(val)}</text>'
        )
    out.append("</g>")

    # 4. RIGHT MIDDLE PANEL: TECH ARSENAL (412, 312, 448, 122)
    out.append(panel_frame(412, 312, 448, 122, t, "[ TECH ARSENAL ]"))
    out.append('<g transform="translate(412,312)">')
    for row_idx, (cat, items) in enumerate(TECH_ARSENAL):
        ry = 48 + row_idx * 27
        out.append(
            f'<text x="22" y="{ry}" class="mono" font-size="10.5" font-weight="600" fill="{t["text_dim"]}">{cat}</text>'
        )
        px = 104
        for name, dot_color in items:
            pw = max(66, len(name) * 8 + 26)
            out.append(
                f'<rect x="{px}" y="{ry - 14}" width="{pw}" height="20" fill="{t["pill_bg"]}" stroke="{t["border_subtle"]}" stroke-width="1"/>'
                f'<circle cx="{px + 11}" cy="{ry - 4}" r="3.2" fill="{dot_color}"/>'
                f'<text x="{px + 20}" y="{ry}" class="mono" font-size="10.5" fill="{t["text"]}">{html.escape(name)}</text>'
            )
            px += pw + 8
    out.append("</g>")

    # 5. BOTTOM LEFT PANEL: LANGUAGE TELEMETRY (0, 446, 360, 166)
    out.append(panel_frame(0, 446, 360, 166, t, "[ LANGUAGE TELEMETRY ]"))
    out.append('<g transform="translate(0,446)">')
    langs = stats["top_langs"]
    if not langs:
        out.append(
            f'<text x="22" y="70" class="mono" font-size="11" fill="{t["text_dim"]}">No language telemetry yet.</text>'
        )
    else:
        for i, lang in enumerate(langs[:5]):
            ly = 49 + i * 23
            bar_max = 172
            fill_w = max(4, round((lang["pct"] / 100.0) * bar_max))
            out.append(
                f'<circle cx="26" cy="{ly - 4}" r="3.5" fill="{lang["color"]}"/>'
                f'<text x="36" y="{ly}" class="mono" font-size="11" fill="{t["text"]}">{html.escape(lang["name"])}</text>'
                f'<rect x="132" y="{ly - 9}" width="{bar_max}" height="7" fill="{t["panel_alt"]}"/>'
                f'<rect x="132" y="{ly - 9}" width="{fill_w}" height="7" fill="{lang["color"]}"/>'
                f'<text x="338" y="{ly}" text-anchor="end" class="mono" font-size="10.5" fill="{t["text_muted"]}">{lang["pct"]:.1f}%</text>'
            )
    out.append("</g>")

    # 6. BOTTOM RIGHT PANEL: 24-WEEK CONTRIBUTION PULSE (372, 446, 488, 166)
    out.append(panel_frame(372, 446, 488, 166, t, "[ CONTRIBUTION PULSE // 24 WEEKS ]"))
    out.append('<g transform="translate(372,446)">')
    weeks = stats["weeks"]
    max_day = stats["max_day"]
    grid_x = 22
    grid_y = 42
    cell = 11
    gap = 4
    heat_colors = t["heat"]

    for wi, week in enumerate(weeks):
        days = week.get("contributionDays", [])
        for di, day in enumerate(days):
            cnt = day.get("contributionCount", 0)
            lvl = heat_level(cnt, max_day)
            cx = grid_x + wi * (cell + gap)
            cy = grid_y + di * (cell + gap)
            out.append(
                f'<rect x="{cx}" y="{cy}" width="{cell}" height="{cell}" rx="2" fill="{heat_colors[lvl]}"/>'
            )

    # Legend + peak readout at right/bottom (24 * 15 = 360 -> grid ends at x=378)
    out.append(
        f'<text x="398" y="56" class="mono" font-size="10" fill="{t["text_dim"]}">TOTAL</text>'
        f'<text x="398" y="75" class="mono" font-size="16" font-weight="700" fill="{t["accent"]}">{stats["total_contributions"]}</text>'
        f'<text x="398" y="102" class="mono" font-size="10" fill="{t["text_dim"]}">PEAK DAY</text>'
        f'<text x="398" y="121" class="mono" font-size="16" font-weight="700" fill="{t["text"]}">{max_day}</text>'
    )
    # Heat scale legend
    out.append(f'<text x="398" y="146" class="mono" font-size="9" fill="{t["text_dim"]}">LOW</text>')
    for i, hc in enumerate(heat_colors):
        out.append(f'<rect x="{422 + i*10}" y="138" width="8" height="8" rx="1.5" fill="{hc}"/>')
    out.append("</g>")

    # 7. STATUS BAR FOOTER (0, 622, 860, 28)
    out.append(
        f'<rect x="0" y="622" width="{W}" height="28" fill="{t["panel_bg"]}" stroke="{t["border"]}" stroke-width="1"/>'
        f'<circle cx="16" cy="636" r="3.5" fill="{t["accent"]}"/>'
        f'<text x="27" y="640" class="mono" font-size="10" fill="{t["text_muted"]}">TSUKUYOMI.OS // AUTO-SYNCED VIA GITHUB ACTIONS</text>'
        f'<text x="844" y="640" text-anchor="end" class="mono" font-size="10" fill="{t["text_dim"]}">SYNCED: {now_str}</text>'
    )

    out.append("</svg>")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate GitHub profile SVGs.")
    parser.add_argument("--rebuild-ascii", action="store_true", help="Regenerate ASCII JSON from assets/itachi-source.jpg")
    parser.add_argument("--stats-file", type=str, default="", help="Optional local JSON file with GraphQL stats")
    args = parser.parse_args()

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    if args.rebuild_ascii or not ASCII_JSON_PATH.exists():
        if not SOURCE_IMAGE_PATH.exists():
            print(f"Missing source image: {SOURCE_IMAGE_PATH}", file=sys.stderr)
            return 1
        ascii_lines = build_ascii_from_image(SOURCE_IMAGE_PATH)
        ASCII_JSON_PATH.write_text(json.dumps(ascii_lines, separators=(",", ":")), encoding="utf-8")
    else:
        ascii_lines = json.loads(ASCII_JSON_PATH.read_text(encoding="utf-8"))

    if args.stats_file:
        raw_stats = json.loads(Path(args.stats_file).read_text(encoding="utf-8-sig"))
    else:
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not token:
            print("GITHUB_TOKEN environment variable is required unless --stats-file is passed.", file=sys.stderr)
            return 1
        raw_stats = fetch_github_stats(token)

    stats = parse_stats(raw_stats)
    for theme_name in ("dark", "light"):
        svg_content = render_svg(theme_name, ascii_lines, stats)
        out_path = ASSETS_DIR / f"profile-{theme_name}.svg"
        out_path.write_text(svg_content, encoding="utf-8")
        print(f"Wrote {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
