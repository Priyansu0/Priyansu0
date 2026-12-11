"""Draw the stat cards on the profile README from live data.

Writes three SVGs into assets/:

  github.svg     contributions this year, repositories, stars and a 20-week activity map
  languages.svg  the languages across my own (non-fork) repositories, by code size
  leetcode.svg   problems solved by difficulty, ranking and languages used

Run by .github/workflows/cards.yml every day. Only the standard library is used.
GITHUB_TOKEN is needed for the GitHub GraphQL API; LeetCode's public API needs no key.
Each card follows the viewer's light or dark colour scheme.
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import sys
import urllib.request
from html import escape
from pathlib import Path

GITHUB_USER = "Priyansu0"
LEETCODE_USER = "yzliV5e6lW"
ASSETS = Path(__file__).resolve().parent.parent / "assets"

FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,monospace"
WIDTH = 840

# Shared look: text inks, surfaces and one accent ramp (indigo) for magnitude.
STYLE = f"""
<style>
  .bg {{ fill: #ffffff; stroke: #d0d7de; }}
  .ink {{ fill: #1f2328; font-family: {FONT}; }}
  .muted {{ fill: #59636e; font-family: {FONT}; }}
  .mono {{ font-family: {MONO}; }}
  .track {{ fill: #eaeef2; }}
  .accent {{ fill: #4f46e5; }}
  .rule {{ stroke: #d8dee4; }}
  .ring {{ stroke: #4f46e5; }} .ringtrack {{ stroke: #eaeef2; }}
  .h0 {{ fill: #eaeef2; }} .h1 {{ fill: #c7d2fe; }} .h2 {{ fill: #a5b4fc; }} .h3 {{ fill: #6366f1; }} .h4 {{ fill: #3730a3; }}
  .easy {{ fill: #1a7f37; }} .medium {{ fill: #9a6700; }} .hard {{ fill: #cf222e; }}
  .s-easy {{ stroke: #1a7f37; }} .s-medium {{ stroke: #9a6700; }} .s-hard {{ stroke: #cf222e; }}
  @media (prefers-color-scheme: dark) {{
    .bg {{ fill: #0d1117; stroke: #30363d; }}
    .ink {{ fill: #e6edf3; }}
    .muted {{ fill: #9198a1; }}
    .track {{ fill: #21262d; }}
    .accent {{ fill: #818cf8; }}
    .rule {{ stroke: #30363d; }}
    .ring {{ stroke: #818cf8; }} .ringtrack {{ stroke: #21262d; }}
    .h0 {{ fill: #161b22; }} .h1 {{ fill: #312e81; }} .h2 {{ fill: #4338ca; }} .h3 {{ fill: #6366f1; }} .h4 {{ fill: #a5b4fc; }}
    .easy {{ fill: #3fb950; }} .medium {{ fill: #d29922; }} .hard {{ fill: #f85149; }}
    .s-easy {{ stroke: #3fb950; }} .s-medium {{ stroke: #d29922; }} .s-hard {{ stroke: #f85149; }}
  }}
</style>"""


def svg(height: int, title: str, body: str) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{height}" '
        f'viewBox="0 0 {WIDTH} {height}" role="img" aria-label="{escape(title)}">'
        f"<title>{escape(title)}</title>{STYLE}"
        f'<rect class="bg" x="0.5" y="0.5" width="{WIDTH - 1}" height="{height - 1}" rx="12"/>'
        f"{body}</svg>\n"
    )


def text(x, y, value, cls="ink", size=14, weight=400, anchor="start", extra=""):
    return (
        f'<text x="{x}" y="{y}" class="{cls}" font-size="{size}" font-weight="{weight}" '
        f'text-anchor="{anchor}" {extra}>{escape(str(value))}</text>'
    )


def header(label: str, note: str) -> str:
    return (
        text(28, 40, label, size=16, weight=600)
        + text(WIDTH - 28, 40, note, cls="muted", size=12, anchor="end")
        + f'<line class="rule" x1="28" x2="{WIDTH - 28}" y1="56" y2="56" stroke-width="1"/>'
    )


def stat(x, y, value, label):
    return text(x, y, value, size=26, weight=700) + text(x, y + 22, label, cls="muted", size=12)


def post(url: str, payload: dict, headers: dict) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json", "User-Agent": "profile-cards", **headers})
    with urllib.request.urlopen(req, timeout=60) as res:
        data = json.load(res)
    if data.get("errors"):
        raise RuntimeError(data["errors"])
    return data["data"]


# ---------------------------------------------------------------- GitHub

GITHUB_QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    pullRequests { totalCount }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar { totalContributions weeks { contributionDays { contributionCount date } } }
    }
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100) {
      totalCount
      nodes { stargazerCount languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name color } } } }
    }
  }
}"""


def github_data() -> dict:
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("GITHUB_TOKEN is not set")
    return post("https://api.github.com/graphql", {"query": GITHUB_QUERY, "variables": {"login": GITHUB_USER}}, {"Authorization": f"Bearer {token}"})["user"]


def streaks(days: list[dict]) -> tuple[int, int]:
    """Current and longest run of days with at least one contribution."""
    longest = run = 0
    for day in days:
        run = run + 1 if day["contributionCount"] else 0
        longest = max(longest, run)
    current = 0
    for i, day in enumerate(reversed(days)):
        if day["contributionCount"]:
            current += 1
        elif i > 0:  # today may still be empty
            break
    return current, longest


def github_card(user: dict) -> str:
    cal = user["contributionsCollection"]["contributionCalendar"]
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    current, longest = streaks(days)
    repos = user["repositories"]
    stars = sum(r["stargazerCount"] for r in repos["nodes"])

    body = header("GitHub activity", f"last 12 months · updated {dt.date.today():%d %b %Y}")
    stats = [
        (f"{cal['totalContributions']:,}", "contributions"),
        (f"{user['contributionsCollection']['totalCommitContributions']:,}", "commits"),
        (str(repos["totalCount"]), "public repositories"),
        (str(stars), "stars earned"),
        (f"{current} d", f"current streak · best {longest} d"),
    ]
    for i, (value, label) in enumerate(stats):
        body += stat(28 + i * 160, 100, value, label)

    # Activity map: the last 20 weeks, one cell per day, five shades of one hue.
    weeks = cal["weeks"][-20:]
    peak = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=0) or 1
    cell, gap, x0, y0 = 14, 3, 28, 172
    body += text(x0, y0 - 10, "Last 20 weeks", cls="muted", size=12)
    for wi, week in enumerate(weeks):
        for day in week["contributionDays"]:
            n = day["contributionCount"]
            level = 0 if n == 0 else min(4, 1 + int(3 * n / peak))
            weekday = dt.date.fromisoformat(day["date"]).isoweekday() % 7
            x, y = x0 + wi * (cell + gap), y0 + weekday * (cell + gap)
            body += f'<rect class="h{level}" x="{x}" y="{y}" width="{cell}" height="{cell}" rx="3"><title>{n} on {day["date"]}</title></rect>'
    # Legend for the shades.
    lx = x0 + 20 * (cell + gap) + 24
    body += text(lx, y0 + 4 * (cell + gap) - 18, "Less", cls="muted", size=11)
    for level in range(5):
        body += f'<rect class="h{level}" x="{lx + 30 + level * 16}" y="{y0 + 4 * (cell + gap) - 29}" width="12" height="12" rx="3"/>'
    body += text(lx + 30 + 5 * 16 + 4, y0 + 4 * (cell + gap) - 18, "More", cls="muted", size=11)
    body += text(lx, y0 + 4 * (cell + gap) + 8, f"Busiest day: {peak} contribution{'s' if peak != 1 else ''}", cls="muted", size=11)
    return svg(y0 + 7 * (cell + gap) + 24, "GitHub activity", body)


def languages_card(user: dict) -> str:
    totals: dict[str, list] = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            entry = totals.setdefault(edge["node"]["name"], [0, edge["node"]["color"] or "#8b949e"])
            entry[0] += edge["size"]
    ranked = sorted(totals.items(), key=lambda kv: -kv[1][0])
    top, rest = ranked[:6], ranked[6:]
    if rest:
        top.append(("Other", [sum(v[0] for _, v in rest), "#8b949e"]))
    total = sum(v[0] for _, v in top) or 1

    body = header("Languages", "by code size across my own public repositories")
    # One stacked bar, a 2px surface gap between segments, then a labelled legend.
    x, y, w, h = 28, 80, WIDTH - 56, 12
    body += f'<rect class="track" x="{x}" y="{y}" width="{w}" height="{h}" rx="6"/>'
    cursor = x
    for name, (size, color) in top:
        seg = max(2, w * size / total - 2)
        body += f'<rect x="{cursor:.1f}" y="{y}" width="{seg:.1f}" height="{h}" rx="3" fill="{color}"><title>{escape(name)} {100 * size / total:.1f}%</title></rect>'
        cursor += seg + 2
    cols = 4
    for i, (name, (size, color)) in enumerate(top):
        cx, cy = 28 + (i % cols) * 200, 128 + (i // cols) * 28
        body += f'<circle cx="{cx + 5}" cy="{cy - 4}" r="5" fill="{color}"/>'
        body += text(cx + 16, cy, name, size=13, weight=500) + text(cx + 180, cy, f"{100 * size / total:.1f}%", cls="muted", size=12, anchor="end")
    rows = (len(top) + cols - 1) // cols
    return svg(128 + rows * 28 + 8, "Languages", body)


# ---------------------------------------------------------------- LeetCode

LEETCODE_QUERY = """
query($u: String!) {
  allQuestionsCount { difficulty count }
  matchedUser(username: $u) {
    submitStatsGlobal { acSubmissionNum { difficulty count } }
    languageProblemCount { languageName problemsSolved }
  }
}"""


def leetcode_data() -> dict:
    return post("https://leetcode.com/graphql", {"query": LEETCODE_QUERY, "variables": {"u": LEETCODE_USER}}, {"Referer": "https://leetcode.com"})


def leetcode_card(data: dict) -> str:
    user = data["matchedUser"]
    solved = {s["difficulty"]: s["count"] for s in user["submitStatsGlobal"]["acSubmissionNum"]}
    total = {q["difficulty"]: q["count"] for q in data["allQuestionsCount"]}
    langs = sorted(user["languageProblemCount"], key=lambda l: -l["problemsSolved"])[:3]

    body = header("LeetCode", f"@{LEETCODE_USER} · updated {dt.date.today():%d %b %Y}")
    levels = ["Easy", "Medium", "Hard"]
    all_solved = sum(solved.get(level, 0) for level in levels) or 1

    # Donut: how the solved problems split by difficulty, 2px gaps between segments.
    cx, cy, r = 110, 150, 58
    circ = 2 * math.pi * r
    body += f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" class="ringtrack" stroke-width="12"/>'
    offset = 0.0
    for level in levels:
        arc = circ * solved.get(level, 0) / all_solved
        if arc > 0:
            body += (
                f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" class="s-{level.lower()}" stroke-width="12" '
                f'stroke-dasharray="{max(0.5, arc - 3):.1f} {circ:.1f}" stroke-dashoffset="{-offset:.1f}" '
                f'transform="rotate(-90 {cx} {cy})"><title>{level}: {solved.get(level, 0)}</title></circle>'
            )
        offset += arc
    body += text(cx, cy + 4, solved.get("All", all_solved), size=30, weight=700, anchor="middle")
    body += text(cx, cy + 24, "solved", cls="muted", size=12, anchor="middle")

    # Bars per difficulty, relative to the largest; labelled so colour is never the only cue.
    x, w = 240, 380
    peak = max(solved.get(level, 0) for level in levels) or 1
    for i, level in enumerate(levels):
        y = 100 + i * 44
        n, of = solved.get(level, 0), total.get(level, 0)
        body += text(x, y, level, size=13, weight=600)
        body += text(x + w, y, f"{n} solved · {100 * n / all_solved:.0f}%", cls="muted", size=12, anchor="end")
        body += f'<rect class="track" x="{x}" y="{y + 8}" width="{w}" height="8" rx="4"/>'
        body += f'<rect class="{level.lower()}" x="{x}" y="{y + 8}" width="{max(8, w * n / peak):.1f}" height="8" rx="4"><title>{n} of {of:,} {level} problems</title></rect>'

    # Side column: the share of harder problems, and languages used.
    sx = 660
    harder = solved.get("Medium", 0) + solved.get("Hard", 0)
    body += text(sx, 100, f"{100 * harder / all_solved:.0f}%", size=22, weight=700)
    body += text(sx, 120, "Medium or Hard", cls="muted", size=12)
    body += text(sx, 160, "Solved in", cls="muted", size=12)
    for i, lang in enumerate(langs):
        body += text(sx, 182 + i * 20, f"{lang['languageName']}  {lang['problemsSolved']}", cls="ink mono", size=13)
    return svg(240, "LeetCode progress", body)


def main() -> int:
    ASSETS.mkdir(exist_ok=True)
    failures = 0
    for name, build in [
        ("github.svg", lambda: github_card(gh())),
        ("languages.svg", lambda: languages_card(gh())),
        ("leetcode.svg", lambda: leetcode_card(leetcode_data())),
    ]:
        try:
            (ASSETS / name).write_text(build(), encoding="utf-8")
            print(f"wrote {name}")
        except Exception as exc:  # keep the previous card if a source is down
            failures += 1
            print(f"skipped {name}: {exc}", file=sys.stderr)
    return 1 if failures == 3 else 0


_cache: dict = {}


def gh() -> dict:
    if "gh" not in _cache:
        _cache["gh"] = github_data()
    return _cache["gh"]


if __name__ == "__main__":
    sys.exit(main())
