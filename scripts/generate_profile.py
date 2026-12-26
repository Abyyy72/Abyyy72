#!/usr/bin/env python3
"""Compose declarative profile.config.json + Itachi image + live GitHub stats into animated SVGs."""

from __future__ import annotations

import argparse
import html
import json
import math
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from PIL import Image, ImageEnhance, ImageFilter

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT_DIR / "profile.config.json"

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
    """Convert source image into color-bucketed ASCII runs per row."""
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
                ch = ramp[max(6, min(len(ramp) - 1, int((r / 255) * (len(ramp) - 1))))]
            elif is_steel:
                bucket = "steel"
                ch = "#" if lum > 130 else "+"
            elif lum < 22 and edg < 35:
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


def fetch_github_stats(username: str, token: str) -> dict:
    """Fetch live user stats and contribution calendar from GitHub GraphQL API."""
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": username}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": f"{username}-Profile-Builder",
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
    sorted_langs = sorted(lang_totals.items(), key=lambda kv: kv[1]["size"], reverse=True)
    top_langs = [
        {
            "name": name,
            "pct": round((info["size"] / total_bytes) * 100, 1),
            "color": info["color"],
        }
        for name, info in sorted_langs
    ]

    created_raw = user.get("createdAt", "2026-05-10T00:00:00Z")
    created_dt = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))

    return {
        "repo_count": repos_node.get("totalCount", 0),
        "stars": sum(r.get("stargazerCount", 0) for r in repos),
        "followers": user.get("followers", {}).get("totalCount", 0),
        "commits_1y": contrib.get("totalCommitContributions", 0)
        + contrib.get("restrictedContributionsCount", 0),
        "total_contributions": calendar.get("totalContributions", 0),
        "member_since": created_dt.strftime("%b %Y"),
        "top_langs": top_langs,
        "weeks": weeks,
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
    """Render an animated vector 3-tomoe Sharingan emblem."""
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
        f'<g class="sharingan-boot">'
        f'<g class="sharingan-spin">'
        f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="{t["sharingan_bg"]}" stroke="{t["sharingan_ring"]}" stroke-width="2"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r*0.56:.2f}" fill="none" stroke="{t["sharingan_ring"]}" stroke-width="1.2" opacity="0.85"/>'
        f'<circle cx="{cx}" cy="{cy}" r="{r*0.19:.2f}" fill="{t["sharingan_ring"]}"/>'
        + "".join(tomoes)
        + "</g></g>"
    )


def panel_frame(x: int, y: int, w: int, h: int, t: dict, title: str = "", delay: float = 0.0) -> str:
    """Draw a bordered bento container with animated border draw-in."""
    perim = 2 * (w + h)
    parts = [
        f'<g transform="translate({x},{y})">',
        f'<rect x="0" y="0" width="{w}" height="{h}" fill="{t["panel_bg"]}"/>',
        f'<rect class="border-draw" style="stroke-dasharray:{perim};stroke-dashoffset:{perim};animation-delay:{delay:.2f}s" '
        f'x="0" y="0" width="{w}" height="{h}" fill="none" stroke="{t["border"]}" stroke-width="1"/>',
        f'<g class="fade-in" style="animation-delay:{delay + 0.15:.2f}s">',
        f'<text x="6" y="13" class="mono" font-size="10" fill="{t["accent"]}">+</text>',
        f'<text x="{w - 13}" y="13" class="mono" font-size="10" fill="{t["accent"]}">+</text>',
        f'<text x="6" y="{h - 5}" class="mono" font-size="10" fill="{t["accent"]}" opacity="0.5">+</text>',
        f'<text x="{w - 13}" y="{h - 5}" class="mono" font-size="10" fill="{t["accent"]}" opacity="0.5">+</text>',
        "</g>",
    ]
    if title:
        parts.append(
            f'<text x="22" y="24" class="mono fade-in" style="animation-delay:{delay + 0.22:.2f}s" '
            f'font-size="11" font-weight="600" fill="{t["text_muted"]}" letter-spacing="1.4">{html.escape(title)}</text>'
        )
    parts.append("</g>")
    return "\n".join(parts)


def render_header(w: dict, cfg: dict, t: dict, _stats: dict, _ascii_cache: dict) -> str:
    p = cfg["profile"]
    c = w.get("config", {})
    width, height = w["width"], w["height"]
    role_tag = f"{p['role'].upper()} · {p['location'].upper()}"
    eyebrow = c.get("eyebrow", "// TSUKUYOMI.OS")

    parts = [panel_frame(w["x"], w["y"], width, height, t, delay=0.0), f'<g transform="translate({w["x"]},{w["y"]})">']
    parts.append(
        f'<text x="24" y="25" class="mono fade-in" style="animation-delay:0.15s" font-size="10" fill="{t["text_dim"]}" letter-spacing="1.5">{html.escape(eyebrow)}</text>'
        f'<text x="24" y="54" class="sans slide-up" style="animation-delay:0.25s" font-size="25" font-weight="800" fill="{t["text"]}" letter-spacing="0.5">{html.escape(p["displayName"])}</text>'
        f'<text x="24" y="73" class="mono fade-in" style="animation-delay:0.40s" font-size="12" fill="{t["accent"]}">@{html.escape(p["username"])}  <tspan fill="{t["text_dim"]}">//  "{html.escape(p["quote"])}"</tspan></text>'
        f'<g class="fade-in" style="animation-delay:0.35s">'
        f'<rect x="{width - 314}" y="22" width="234" height="24" fill="{t["panel_alt"]}" stroke="{t["border"]}" stroke-width="1"/>'
        f'<text x="{width - 197}" y="38" text-anchor="middle" class="mono" font-size="10.5" font-weight="600" fill="{t["text_muted"]}">[ {html.escape(role_tag)} ]</text>'
        f'<text x="{width - 80}" y="68" text-anchor="end" class="mono" font-size="10.5" fill="{t["text_dim"]}">STATUS: <tspan fill="{t["accent"]}">{html.escape(p["status"])}</tspan></text>'
        f'</g>'
    )
    if c.get("showSharingan", True):
        parts.append(sharingan_svg(width - 44, height / 2, 22, t))
    parts.append("</g>")
    return "\n".join(parts)


def render_ascii_terminal(w: dict, cfg: dict, t: dict, _stats: dict, ascii_cache: dict) -> str:
    p = cfg["profile"]
    c = w.get("config", {})
    width, height = w["width"], w["height"]
    src = c.get("sourceImage", "assets/itachi-source.jpg")
    cols = int(c.get("cols", 102))
    rows = int(c.get("rows", 47))
    cache_key = f"{src}:{cols}x{rows}"
    if cache_key not in ascii_cache:
        ascii_cache[cache_key] = build_ascii_from_image(ROOT_DIR / src, cols=cols, rows=rows)
    ascii_lines = ascii_cache[cache_key]

    parts = [panel_frame(w["x"], w["y"], width, height, t, delay=0.15), f'<g transform="translate({w["x"]},{w["y"]})">']
    parts.append(f'<rect x="1" y="1" width="{width - 2}" height="{height - 2}" fill="{t["terminal_bg"]}"/>')
    parts.append(f'<rect x="1" y="1" width="{width - 2}" height="28" fill="{t["terminal_bar"]}"/>')
    parts.append(f'<line x1="1" y1="29" x2="{width - 1}" y2="29" stroke="{t["border"]}" stroke-width="1"/>')
    parts.append(f'<circle cx="18" cy="15" r="4" fill="{t["accent"]}"/>')
    parts.append(f'<circle cx="32" cy="15" r="4" fill="{t["accent_soft"]}"/>')
    parts.append('<circle cx="46" cy="15" r="4" fill="#52525b"/>')
    parts.append(
        f'<text x="{width / 2 + 8:.0f}" y="19" text-anchor="middle" class="mono fade-in" style="animation-delay:0.25s" font-size="11" fill="{t["terminal_muted"]}">{html.escape(c.get("terminalTitle", "terminal"))}</text>'
    )

    # Compiling status overlay while ASCII builds (0.2s -> 2.3s)
    parts.append(
        f'<text x="200" y="172" text-anchor="middle" class="mono build-status" font-size="11" fill="{t["accent"]}">'
        f'[ COMPILING itachi.sh :: RECONSTRUCTING PORTRAIT... ]</text>'
    )

    inner_w = width - 28
    avail_h = height - 66
    row_step = avail_h / max(1, len(ascii_lines))
    font_size = min(5.4, row_step * 0.87)
    start_y = 40.0
    ascii_palette = t["ascii"]

    # Staggered line-by-line ASCII materialization (0.30s -> 2.35s)
    total_rows = max(1, len(ascii_lines))
    for idx, runs in enumerate(ascii_lines):
        y_pos = start_y + idx * row_step
        row_delay = 0.30 + (idx / total_rows) * 2.05
        tspans = [
            f'<tspan fill="{ascii_palette.get(bucket, ascii_palette["mid"])}">{html.escape(seg)}</tspan>'
            for bucket, seg in runs
        ]
        parts.append(
            f'<text x="14" y="{y_pos:.2f}" xml:space="preserve" class="mono ascii-row" '
            f'style="animation-delay:{row_delay:.2f}s" font-size="{font_size:.2f}" '
            f'textLength="{inner_w}" lengthAdjust="spacing">{"".join(tspans)}</text>'
        )

    # Laser scanline sweeping down synchronously with ASCII build
    parts.append(
        f'<rect class="scan-beam" x="10" y="34" width="{width - 20}" height="3" fill="{t["accent"]}"/>'
    )

    parts.append(f'<line x1="1" y1="{height - 28}" x2="{width - 1}" y2="{height - 28}" stroke="#27272a" stroke-width="1"/>')
    parts.append(
        f'<text x="16" y="{height - 11}" class="mono fade-in" style="animation-delay:2.35s" font-size="11" fill="{t["accent"]}">'
        f'❯ <tspan fill="{t["terminal_muted"]}">whoami</tspan> '
        f'<tspan fill="{t["terminal_text"]}">{html.escape(p["whoami"])}</tspan> '
        f'<tspan fill="#71717a">{html.escape(p["whoamiTag"])}</tspan> '
        f'<tspan class="cursor-blink" fill="{t["accent"]}">_</tspan></text>'
    )
    parts.append("</g>")
    return "\n".join(parts)


def render_system_profile(w: dict, cfg: dict, t: dict, stats: dict, _ascii_cache: dict) -> str:
    p = cfg["profile"]
    width, height = w["width"], w["height"]
    parts = [
        panel_frame(w["x"], w["y"], width, height, t, w.get("title", ""), delay=0.25),
        f'<g transform="translate({w["x"]},{w["y"]})">',
    ]
    specs = [
        ("Role", p["role"]),
        ("Location", f"{p['location']} ({p['timezone']})"),
        ("Focus", p["focus"]),
        ("Mindset", p["mindset"]),
    ]
    for i, (k, v) in enumerate(specs):
        yy = 50 + i * 21
        dots = "." * max(3, 17 - len(k))
        parts.append(
            f'<text x="22" y="{yy}" class="mono slide-right" style="animation-delay:{0.65 + i * 0.14:.2f}s" font-size="12" fill="{t["accent"]}">› '
            f'<tspan fill="{t["text_muted"]}">{html.escape(k)}</tspan> '
            f'<tspan fill="{t["text_dim"]}">{dots}</tspan> '
            f'<tspan fill="{t["text"]}">{html.escape(v)}</tspan></text>'
        )

    parts.append(f'<line class="fade-in" style="animation-delay:1.15s" x1="20" y1="130" x2="{width - 20}" y2="130" stroke="{t["border_subtle"]}" stroke-width="1"/>')
    tiles = [
        ("COMMITS (1Y)", str(stats["commits_1y"])),
        ("PUBLIC REPOS", str(stats["repo_count"])),
        ("CONTRIBUTIONS", str(stats["total_contributions"])),
        ("SINCE", stats["member_since"]),
    ]
    tile_gap = 8
    tile_w = (width - 40 - tile_gap * 3) // 4
    for i, (label, val) in enumerate(tiles):
        tx = 20 + i * (tile_w + tile_gap)
        parts.append(
            f'<g class="pop-in" style="animation-delay:{1.25 + i * 0.10:.2f}s">'
            f'<rect x="{tx}" y="142" width="{tile_w}" height="46" fill="{t["panel_alt"]}" stroke="{t["border_subtle"]}" stroke-width="1"/>'
            f'<text x="{tx + 10}" y="160" class="mono" font-size="9" fill="{t["text_dim"]}">{label}</text>'
            f'<text x="{tx + 10}" y="179" class="mono" font-size="14" font-weight="700" fill="{t["text"] if i != 0 else t["accent"]}">{html.escape(val)}</text>'
            f'</g>'
        )
    parts.append("</g>")
    return "\n".join(parts)


def render_tech_arsenal(w: dict, cfg: dict, t: dict, _stats: dict, _ascii_cache: dict) -> str:
    width, height = w["width"], w["height"]
    parts = [
        panel_frame(w["x"], w["y"], width, height, t, w.get("title", ""), delay=0.35),
        f'<g transform="translate({w["x"]},{w["y"]})">',
    ]
    pill_idx = 0
    for row_idx, group in enumerate(cfg["techArsenal"]):
        ry = 48 + row_idx * 27
        parts.append(
            f'<text x="22" y="{ry}" class="mono fade-in" style="animation-delay:{1.45 + row_idx * 0.15:.2f}s" font-size="10.5" font-weight="600" fill="{t["text_dim"]}">{html.escape(group["category"])}</text>'
        )
        px = 104
        for item in group["items"]:
            name = item["name"]
            pw = max(66, len(name) * 8 + 26)
            parts.append(
                f'<g class="pop-in" style="animation-delay:{1.55 + pill_idx * 0.08:.2f}s">'
                f'<rect x="{px}" y="{ry - 14}" width="{pw}" height="20" fill="{t["pill_bg"]}" stroke="{t["border_subtle"]}" stroke-width="1"/>'
                f'<circle cx="{px + 11}" cy="{ry - 4}" r="3.2" fill="{item["color"]}"/>'
                f'<text x="{px + 20}" y="{ry}" class="mono" font-size="10.5" fill="{t["text"]}">{html.escape(name)}</text>'
                f'</g>'
            )
            px += pw + 8
            pill_idx += 1
    parts.append("</g>")
    return "\n".join(parts)


def render_language_telemetry(w: dict, _cfg: dict, t: dict, stats: dict, _ascii_cache: dict) -> str:
    width, height = w["width"], w["height"]
    max_langs = int(w.get("config", {}).get("maxLanguages", 5))
    parts = [
        panel_frame(w["x"], w["y"], width, height, t, w.get("title", ""), delay=0.45),
        f'<g transform="translate({w["x"]},{w["y"]})">',
    ]
    langs = stats["top_langs"][:max_langs]
    if not langs:
        parts.append(f'<text x="22" y="70" class="mono" font-size="11" fill="{t["text_dim"]}">No language telemetry yet.</text>')
    else:
        bar_max = width - 188
        for i, lang in enumerate(langs):
            ly = 49 + i * 23
            fill_w = max(4, round((lang["pct"] / 100.0) * bar_max))
            delay = 1.85 + i * 0.12
            parts.append(
                f'<g class="fade-in" style="animation-delay:{delay - 0.1:.2f}s">'
                f'<circle cx="26" cy="{ly - 4}" r="3.5" fill="{lang["color"]}"/>'
                f'<text x="36" y="{ly}" class="mono" font-size="11" fill="{t["text"]}">{html.escape(lang["name"])}</text>'
                f'<rect x="132" y="{ly - 9}" width="{bar_max}" height="7" fill="{t["panel_alt"]}"/>'
                f'<rect class="bar-grow" style="animation-delay:{delay:.2f}s" x="132" y="{ly - 9}" width="{fill_w}" height="7" fill="{lang["color"]}"/>'
                f'<text x="{width - 22}" y="{ly}" text-anchor="end" class="mono" font-size="10.5" fill="{t["text_muted"]}">{lang["pct"]:.1f}%</text>'
                f'</g>'
            )
    parts.append("</g>")
    return "\n".join(parts)


def render_contribution_pulse(w: dict, _cfg: dict, t: dict, stats: dict, _ascii_cache: dict) -> str:
    width, height = w["width"], w["height"]
    num_weeks = int(w.get("config", {}).get("weeks", 24))
    weeks = stats["weeks"][-num_weeks:] if len(stats["weeks"]) >= num_weeks else stats["weeks"]
    max_day = max((d.get("contributionCount", 0) for wk in weeks for d in wk.get("contributionDays", [])), default=0)

    parts = [
        panel_frame(w["x"], w["y"], width, height, t, w.get("title", ""), delay=0.55),
        f'<g transform="translate({w["x"]},{w["y"]})">',
    ]
    grid_x, grid_y, cell, gap = 22, 42, 11, 4
    heat_colors = t["heat"]

    for wi, week in enumerate(weeks):
        col_delay = 2.05 + wi * 0.04
        parts.append(f'<g class="fade-in" style="animation-delay:{col_delay:.2f}s">')
        for di, day in enumerate(week.get("contributionDays", [])):
            lvl = heat_level(day.get("contributionCount", 0), max_day)
            cx = grid_x + wi * (cell + gap)
            cy = grid_y + di * (cell + gap)
            parts.append(f'<rect x="{cx}" y="{cy}" width="{cell}" height="{cell}" rx="2" fill="{heat_colors[lvl]}"/>')
        parts.append("</g>")

    rx = grid_x + num_weeks * (cell + gap) + 16
    parts.append(
        f'<g class="fade-in" style="animation-delay:2.65s">'
        f'<text x="{rx}" y="56" class="mono" font-size="10" fill="{t["text_dim"]}">TOTAL</text>'
        f'<text x="{rx}" y="75" class="mono" font-size="16" font-weight="700" fill="{t["accent"]}">{stats["total_contributions"]}</text>'
        f'<text x="{rx}" y="102" class="mono" font-size="10" fill="{t["text_dim"]}">PEAK DAY</text>'
        f'<text x="{rx}" y="121" class="mono" font-size="16" font-weight="700" fill="{t["text"]}">{max_day}</text>'
        f'<text x="{rx}" y="146" class="mono" font-size="9" fill="{t["text_dim"]}">LOW</text>'
    )
    for i, hc in enumerate(heat_colors):
        parts.append(f'<rect x="{rx + 24 + i*10}" y="138" width="8" height="8" rx="1.5" fill="{hc}"/>')
    parts.append("</g></g>")
    return "\n".join(parts)


def render_status_footer(w: dict, _cfg: dict, t: dict, _stats: dict, _ascii_cache: dict) -> str:
    width, height = w["width"], w["height"]
    label = w.get("config", {}).get("label", "AUTO-BUILT VIA GITHUB ACTIONS")
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return (
        f'<g class="fade-in" style="animation-delay:2.75s" transform="translate({w["x"]},{w["y"]})">'
        f'<rect x="0" y="0" width="{width}" height="{height}" fill="{t["panel_bg"]}" stroke="{t["border"]}" stroke-width="1"/>'
        f'<circle class="pulse-dot" cx="16" cy="{height / 2:.0f}" r="3.5" fill="{t["accent"]}"/>'
        f'<text x="27" y="{height / 2 + 4:.0f}" class="mono" font-size="10" fill="{t["text_muted"]}">{html.escape(label)}</text>'
        f'<text x="{width - 16}" y="{height / 2 + 4:.0f}" text-anchor="end" class="mono" font-size="10" fill="{t["text_dim"]}">SYNCED: {now_str}</text>'
        f"</g>"
    )


WIDGET_RENDERERS = {
    "header": render_header,
    "ascii_terminal": render_ascii_terminal,
    "system_profile": render_system_profile,
    "tech_arsenal": render_tech_arsenal,
    "language_telemetry": render_language_telemetry,
    "contribution_pulse": render_contribution_pulse,
    "status_footer": render_status_footer,
}

SVG_ANIMATIONS = """
  .mono { font-family: 'Cascadia Mono', 'SFMono-Regular', 'Consolas', 'Liberation Mono', 'DejaVu Sans Mono', monospace; }
  .sans { font-family: 'Inter', 'Segoe UI', -apple-system, BlinkMacSystemFont, sans-serif; }

  @keyframes borderDraw {
    to { stroke-dashoffset: 0; }
  }
  @keyframes fadeIn {
    from { opacity: 0; }
    to { opacity: 1; }
  }
  @keyframes slideUp {
    from { opacity: 0; transform: translateY(8px); }
    to { opacity: 1; transform: translateY(0); }
  }
  @keyframes slideRight {
    from { opacity: 0; transform: translateX(-10px); }
    to { opacity: 1; transform: translateX(0); }
  }
  @keyframes popIn {
    from { opacity: 0; transform: scale(0.92); }
    to { opacity: 1; transform: scale(1); }
  }
  @keyframes asciiRowIn {
    0% { opacity: 0; transform: translateX(-5px); }
    100% { opacity: 1; transform: translateX(0); }
  }
  @keyframes scanSweep {
    0% { opacity: 0; transform: translateY(0px); }
    6% { opacity: 0.9; transform: translateY(0px); }
    92% { opacity: 0.9; transform: translateY(266px); }
    100% { opacity: 0; transform: translateY(270px); }
  }
  @keyframes buildStatusFade {
    0% { opacity: 0; }
    12% { opacity: 0.9; }
    72% { opacity: 0.7; }
    100% { opacity: 0; }
  }
  @keyframes barGrow {
    from { transform: scaleX(0); }
    to { transform: scaleX(1); }
  }
  @keyframes sharinganBoot {
    0% { opacity: 0; transform: scale(0.45) rotate(-180deg); }
    100% { opacity: 1; transform: scale(1) rotate(0deg); }
  }
  @keyframes sharinganSpin {
    from { transform: rotate(0deg); }
    to { transform: rotate(360deg); }
  }
  @keyframes cursorBlink {
    0%, 49% { opacity: 1; }
    50%, 100% { opacity: 0; }
  }
  @keyframes pulseDot {
    0%, 100% { opacity: 1; }
    50% { opacity: 0.35; }
  }

  .border-draw { animation: borderDraw 0.65s ease-out forwards; }
  .fade-in { opacity: 0; animation: fadeIn 0.45s ease-out forwards; }
  .slide-up { opacity: 0; animation: slideUp 0.45s ease-out forwards; }
  .slide-right { opacity: 0; animation: slideRight 0.4s ease-out forwards; }
  .pop-in { opacity: 0; transform-box: fill-box; transform-origin: center; animation: popIn 0.35s ease-out forwards; }
  .ascii-row { opacity: 0; animation: asciiRowIn 0.25s ease-out forwards; }
  .scan-beam { opacity: 0; animation: scanSweep 2.15s linear 0.28s forwards; }
  .build-status { opacity: 0; animation: buildStatusFade 1.5s ease-out 0.15s forwards; }
  .bar-grow { transform-box: fill-box; transform-origin: left center; transform: scaleX(0); animation: barGrow 0.65s cubic-bezier(0.22, 1, 0.36, 1) forwards; }
  .sharingan-boot { opacity: 0; transform-box: fill-box; transform-origin: center; animation: sharinganBoot 0.75s cubic-bezier(0.22, 1, 0.36, 1) 0.15s forwards; }
  .sharingan-spin { transform-box: fill-box; transform-origin: center; animation: sharinganSpin 16s linear 0.9s infinite; }
  .cursor-blink { animation: cursorBlink 1s steps(2, start) 2.4s infinite; }
  .pulse-dot { animation: pulseDot 2.2s ease-in-out 2.8s infinite; }
"""


def render_svg(theme_name: str, cfg: dict, stats: dict, ascii_cache: dict) -> str:
    t = cfg["themes"][theme_name]
    W, H = cfg["canvas"]["width"], cfg["canvas"]["height"]
    out = [
        f'<svg width="{W}" height="{H}" viewBox="0 0 {W} {H}" fill="none" xmlns="http://www.w3.org/2000/svg">',
        "<style>",
        SVG_ANIMATIONS,
        "</style>",
        f'<rect width="{W}" height="{H}" fill="{t["bg"]}"/>',
    ]

    for widget in cfg["widgets"]:
        if not widget.get("visible", True):
            continue
        renderer = WIDGET_RENDERERS.get(widget["type"])
        if renderer:
            out.append(renderer(widget, cfg, t, stats, ascii_cache))

    out.append("</svg>")
    return "\n".join(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build animated profile SVGs from profile.config.json.")
    parser.add_argument("--config", type=str, default=str(DEFAULT_CONFIG), help="Path to profile.config.json")
    parser.add_argument("--out-dir", type=str, default="dist", help="Output directory for built SVGs")
    parser.add_argument("--stats-file", type=str, default="", help="Optional local JSON file with GraphQL stats")
    args = parser.parse_args()

    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    username = cfg["profile"]["username"]

    if args.stats_file:
        raw_stats = json.loads(Path(args.stats_file).read_text(encoding="utf-8-sig"))
    else:
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not token:
            print("GITHUB_TOKEN environment variable is required unless --stats-file is passed.", file=sys.stderr)
            return 1
        raw_stats = fetch_github_stats(username, token)

    stats = parse_stats(raw_stats)
    ascii_cache: dict = {}
    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT_DIR / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    for theme_name in ("dark", "light"):
        svg_content = render_svg(theme_name, cfg, stats, ascii_cache)
        out_path = out_dir / f"profile-{theme_name}.svg"
        out_path.write_text(svg_content, encoding="utf-8")
        print(f"Built {out_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
