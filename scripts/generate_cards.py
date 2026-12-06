#!/usr/bin/env python3
"""Generate the profile README cards (stats, top languages, activity graph) as SVGs.

Runs from the "Update profile cards" workflow with the repo's GITHUB_TOKEN, so the
README no longer depends on public card services that go down or hit rate limits.

Usage: GITHUB_TOKEN=... python scripts/generate_cards.py [output_dir]
"""
import datetime as dt
import html
import json
import os
import sys
import urllib.request
from pathlib import Path

LOGIN = os.environ.get("GH_LOGIN", "sainag7")
TOKEN = os.environ.get("GITHUB_TOKEN") or sys.exit("GITHUB_TOKEN is not set")
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "assets")
ICONS = json.loads((Path(__file__).parent / "octicons.json").read_text())

BG = "#0D1117"
TITLE = "#C084FC"
TEXT = "#C9D1D9"
ACCENT = "#7AA2FF"
MUTED = "#8B949E"
GRID = "#21262D"
FONT = "'Segoe UI', Ubuntu, 'Helvetica Neue', Arial, sans-serif"
DAYS = 31


def graphql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {TOKEN}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if body.get("errors"):
        sys.exit(f"GraphQL error: {body['errors']}")
    return body["data"]


PROFILE_QUERY = """
query($login: String!) {
  user(login: $login) {
    name
    pullRequests { totalCount }
    issues { totalCount }
    repositoriesContributedTo(contributionTypes: [COMMIT, PULL_REQUEST, ISSUE, REPOSITORY]) { totalCount }
    contributionsCollection {
      totalCommitContributions
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}"""

REPOS_QUERY = """
query($login: String!, $after: String) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC, first: 100, after: $after) {
      pageInfo { hasNextPage endCursor }
      nodes {
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
  }
}"""


def fetch():
    user = graphql(PROFILE_QUERY, login=LOGIN)["user"]
    repos, after = [], None
    while True:
        page = graphql(REPOS_QUERY, login=LOGIN, after=after)["user"]["repositories"]
        repos += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        after = page["pageInfo"]["endCursor"]
    return user, repos


def esc(s):
    return html.escape(str(s), quote=True)


def svg(width, height, body, label):
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{esc(label)}">\n'
        f"<style>text{{font-family:{FONT}}}</style>\n"
        f'<rect width="{width}" height="{height}" rx="6" fill="{BG}"/>\n{body}</svg>\n'
    )


def stats_card(user, repos):
    first = (user["name"] or LOGIN).split()[0]
    cc = user["contributionsCollection"]
    rows = [
        ("star", "Total stars earned", sum(r["stargazerCount"] for r in repos)),
        ("git-commit", "Commits (last year)", cc["totalCommitContributions"]),
        ("git-pull-request", "Pull requests", user["pullRequests"]["totalCount"]),
        ("issue-opened", "Issues", user["issues"]["totalCount"]),
        ("repo", "Contributed to (last year)", user["repositoriesContributedTo"]["totalCount"]),
    ]
    parts = [f'<text x="25" y="35" fill="{TITLE}" font-size="18" font-weight="600">{esc(first)}\'s GitHub Stats</text>']
    for i, (icon, label, value) in enumerate(rows):
        y = 70 + i * 25
        parts.append(
            f'<g transform="translate(25 {y - 12})"><path fill="{ACCENT}" d="{ICONS[icon]}"/></g>'
            f'<text x="50" y="{y}" fill="{TEXT}" font-size="14" font-weight="600">{label}:</text>'
            f'<text x="265" y="{y}" fill="{TEXT}" font-size="14" font-weight="700">{value:,}</text>'
        )
    total = cc["contributionCalendar"]["totalContributions"]
    parts.append(
        f'<circle cx="400" cy="100" r="50" fill="none" stroke="{TITLE}" stroke-width="6"/>'
        f'<text x="400" y="104" fill="{TEXT}" font-size="22" font-weight="700" text-anchor="middle">{total:,}</text>'
        f'<text x="400" y="172" fill="{MUTED}" font-size="12" text-anchor="middle">contributions (last year)</text>'
    )
    return svg(495, 195, "\n".join(parts) + "\n", f"{first}'s GitHub stats")


def langs_card(repos, top=6):
    sizes, colors = {}, {}
    for repo in repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            sizes[name] = sizes.get(name, 0) + edge["size"]
            colors[name] = edge["node"]["color"] or MUTED
    ranked = sorted(sizes.items(), key=lambda kv: kv[1], reverse=True)[:top]
    total = sum(s for _, s in ranked) or 1
    width, bar_w = 350, 300
    parts = [f'<text x="25" y="35" fill="{TITLE}" font-size="18" font-weight="600">Most Used Languages</text>']
    parts.append(f'<clipPath id="bar"><rect x="25" y="55" width="{bar_w}" height="8" rx="4"/></clipPath><g clip-path="url(#bar)">')
    x = 25.0
    for name, size in ranked:
        w = bar_w * size / total
        parts.append(f'<rect x="{x:.2f}" y="55" width="{w + 0.5:.2f}" height="8" fill="{colors[name]}"/>')
        x += w
    parts.append("</g>")
    for i, (name, size) in enumerate(ranked):
        col, row = i % 2, i // 2
        lx, ly = 25 + col * 160, 90 + row * 25
        parts.append(
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="5" fill="{colors[name]}"/>'
            f'<text x="{lx + 16}" y="{ly}" fill="{TEXT}" font-size="12">{esc(name)} '
            f'<tspan fill="{MUTED}">{100 * size / total:.1f}%</tspan></text>'
        )
    height = 90 + ((len(ranked) + 1) // 2) * 25
    return svg(width, height, "\n".join(parts) + "\n", "Most used languages")


def nice_max(n):
    for step in (4, 8, 12, 20, 40, 80, 120, 200, 400, 800):
        if n <= step:
            return step
    return ((n // 400) + 1) * 400


def activity_graph(user):
    days = [d for w in user["contributionsCollection"]["contributionCalendar"]["weeks"] for d in w["contributionDays"]]
    days = days[-DAYS:]
    width, height = 840, 300
    left, right, top, bottom = 50, 25, 60, 45
    pw, ph = width - left - right, height - top - bottom
    ymax = nice_max(max(d["contributionCount"] for d in days))
    pts = [
        (left + pw * i / (len(days) - 1), top + ph * (1 - d["contributionCount"] / ymax))
        for i, d in enumerate(days)
    ]
    total = sum(d["contributionCount"] for d in days)
    parts = [
        f'<defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1">'
        f'<stop offset="0" stop-color="{ACCENT}" stop-opacity="0.35"/>'
        f'<stop offset="1" stop-color="{ACCENT}" stop-opacity="0"/></linearGradient></defs>',
        f'<text x="{left}" y="32" fill="{TITLE}" font-size="18" font-weight="600">Contribution activity</text>',
        f'<text x="{width - right}" y="32" fill="{MUTED}" font-size="13" text-anchor="end">'
        f"{total:,} contributions in the last {len(days)} days</text>",
    ]
    for k in range(5):
        y = top + ph * k / 4
        parts.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" stroke="{GRID}"/>'
            f'<text x="{left - 10}" y="{y + 4:.1f}" fill="{MUTED}" font-size="11" text-anchor="end">{ymax * (4 - k) // 4}</text>'
        )
    for i, d in enumerate(days):
        if i % 5 == 0 or i == len(days) - 1:
            date = dt.date.fromisoformat(d["date"])
            parts.append(
                f'<text x="{pts[i][0]:.1f}" y="{height - bottom + 22}" fill="{MUTED}" font-size="11" '
                f'text-anchor="middle">{date.strftime("%b")} {date.day}</text>'
            )
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    base = top + ph
    parts.append(f'<polygon points="{left},{base} {line} {pts[-1][0]:.1f},{base}" fill="url(#area)"/>')
    parts.append(f'<polyline points="{line}" fill="none" stroke="{ACCENT}" stroke-width="2.5" stroke-linejoin="round"/>')
    for (x, y), d in zip(pts, days):
        parts.append(
            f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{TITLE}">'
            f'<title>{d["date"]}: {d["contributionCount"]}</title></circle>'
        )
    return svg(width, height, "\n".join(parts) + "\n", "Contribution activity graph")


def main():
    user, repos = fetch()
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "stats.svg").write_text(stats_card(user, repos))
    (OUT / "top-langs.svg").write_text(langs_card(repos))
    (OUT / "activity-graph.svg").write_text(activity_graph(user))
    print(f"Wrote cards for {LOGIN} to {OUT}/")


if __name__ == "__main__":
    main()
