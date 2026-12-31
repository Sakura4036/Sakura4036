import json
import subprocess
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path
from xml.etree import ElementTree

ASSETS = Path(__file__).resolve().parents[1] / "assets"
QUERY = """
query($from: DateTime!, $to: DateTime!, $cursor: String) {
  user(login: "Sakura4036") {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, after: $cursor, privacy: PUBLIC, ownerAffiliations: OWNER) {
      totalCount
      nodes { isFork primaryLanguage { name } }
      pageInfo { hasNextPage endCursor }
    }
  }
}
"""
EVENTS = [
    ("2018.08", "加入 GitHub。"),
    ("2022.10", "编写《Python 项目开发指南》。"),
    ("2025.04", "开发 Dify 插件。"),
    ("2026.03", "开发 OpenAPI2CLI。"),
    ("2026.11", "发布 Vibe Skills。"),
    ("2026.12", "发布代码奇旅。"),
]
COLORS = {"Python": "#538fcc", "TypeScript": "#46b0a4", "JavaScript": "#e0b449", "HTML": "#db7356"}


def months_for(end):
    last = end.year * 12 + end.month - 1
    return [f"{m // 12}-{m % 12 + 1:02d}" for m in range(last - 11, last + 1)]


def aggregate(end, days, repos):
    months = months_for(end)
    start = date.fromisoformat(months[0] + "-01")
    counts = Counter()
    active = 0
    if len(days) != (end - start).days + 1:
        raise ValueError("Incomplete contribution calendar")
    for i, day in enumerate(days):
        n = day["contributionCount"]
        if day["date"] != (start + timedelta(days=i)).isoformat() or type(n) is not int or n < 0:
            raise ValueError("Invalid contribution day")
        counts[day["date"][:7]] += n
        active += n > 0
    original = [r for r in repos if not r["isFork"]]
    languages = Counter(r["primaryLanguage"]["name"] for r in original if r["primaryLanguage"])
    ranked = sorted(languages.items(), key=lambda x: (-x[1], list(COLORS).index(x[0]) if x[0] in COLORS else len(COLORS), x[0]))
    if len(ranked) > 4:
        ranked = ranked[:3] + [("其他", sum(n for _, n in ranked[3:]))]
    return dict(end=end, months=months, counts=[counts[m] for m in months], active=active,
                total=len(repos), original=len(original), languages=ranked)


def fetch(end):
    variables = {"from": months_for(end)[0] + "-01T00:00:00Z", "to": end.isoformat() + "T23:59:59Z"}
    repos = []
    while True:
        payload = json.dumps({"query": QUERY, "variables": variables})
        result = json.loads(subprocess.check_output(
            ["gh", "api", "graphql", "--input", "-"], input=payload, text=True, timeout=60))
        if result.get("errors"):
            raise ValueError("GitHub returned partial data")
        user = result["data"]["user"]
        page = user["repositories"]
        repos.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            break
        variables["cursor"] = page["pageInfo"]["endCursor"]
    if not repos or len(repos) != page["totalCount"]:
        raise ValueError("Incomplete public repository list")
    calendar = user["contributionsCollection"]["contributionCalendar"]
    days = [day for week in calendar["weeks"] for day in week["contributionDays"]]
    stats = aggregate(end, days, repos)
    if sum(stats["counts"]) != calendar["totalContributions"]:
        raise ValueError("Contribution total mismatch")
    return stats


def render(s, mobile):
    width, height = (360, 694) if mobile else (860, 415)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
           """<style>
text{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;fill:#172337}
.sub{fill:#536175}.bar{fill:#4581be}path{stroke:#dce1e9}
@media(prefers-color-scheme:dark){text{fill:#edf2fb}.sub{fill:#aab5c6}.bar{fill:#83b5ed}path{stroke:#2c3340}}
</style>"""]

    def text(x, y, value, size=14, bold=400, cls="", anchor="start"):
        out.append(f'<text x="{x:g}" y="{y}" font-size="{size}" font-weight="{bold}" class="{cls}" text-anchor="{anchor}">{escape(str(value))}</text>')

    def line(d):
        out.append(f'<path d="{d}"/>')

    metrics = [(sum(s["counts"]), "近 12 个月贡献"), (s["active"], "活跃天数"),
               (s["total"], "公开仓库"), (s["original"], "非 fork 仓库")]
    for i, (n, label) in enumerate(metrics):
        x = 45 + 180 * (i % 2) if mobile else 95 + 215 * i
        y = 30 + 39 * (i // 2) if mobile else 46
        if i and not mobile:
            line(f"M{215*i} 20v34")
        text(x, y, n, 21 if mobile else 26, 650, anchor="end")
        text(x + 9, y - 2, label, 12 if mobile else 13, cls="sub")
    line(f"M0 {89 if mobile else 74}H{width}")
    top = 124 if mobile else 118
    text(0, top, "个人经历", 19, 650)
    line(f"M73 {top+35}v200")
    for i, (stamp, event) in enumerate(EVENTS):
        y = top + 40 + i * 40
        text(0, y, stamp, 13, cls="sub")
        out.append(f'<circle cx="73" cy="{y-5}" r="3.1" class="bar"/>')
        text(92, y, event)
    x, top, span = (0, 405, 360) if mobile else (453, 118, 407)
    text(x, top, "每月贡献", 19, 650)
    peak = max(1, *s["counts"])
    for i, (m, n) in enumerate(zip(s["months"], s["counts"])):
        cx = x + (i + 0.5) * span / 12
        h = round(85 * n / peak)
        y = top + 125 - h
        color = 'fill="#ea997c"' if i == 11 else 'class="bar"'
        out.append(f'<rect x="{cx-10:.2f}" y="{y}" width="20" height="{h}" rx="2" {color}><title>{m} · {n}</title></rect>')
        text(cx, y - 6, n, 11, cls="sub", anchor="middle")
        text(cx, top + 142, str(int(m[-2:])) + "月", 11, cls="sub", anchor="middle")
    text(x, top + 182, "仓库主语言", 19, 650)
    langs = s["languages"]
    total = sum(n for _, n in langs)
    offset = x
    for i, (name, count) in enumerate(langs):
        w = (span - 2 * (len(langs) - 1)) * count / total
        color = COLORS.get(name, ["#9479d5", "#cd689f", "#6b96a0", "#8995a6"][i])
        out.append(f'<rect x="{offset:.2f}" y="{top+196}" width="{w:.2f}" height="9" rx="2" fill="{color}"/>')
        offset += w + 2
        lx = x + 4 + i * span / 4
        out.append(f'<circle cx="{lx:g}" cy="{top+227}" r="4" fill="{color}"/>')
        text(lx + 8, top + 231, f"{name} {count}", 11 if mobile else 12, cls="sub")
    line(f"M0 {height-34}H{width}")
    text(width-1, height-11, f'GitHub · {s["end"]:%Y.%m.%d}', 11, cls="sub", anchor="end")
    return "\n".join(out + ["</svg>\n"])


if __name__ == "__main__":
    stats = fetch(datetime.now(timezone.utc).date())
    print(stats)
    files = {"stats.svg": render(stats, False), "stats-mobile.svg": render(stats, True)}
    for svg in files.values():
        ElementTree.fromstring(svg)
    for name, svg in files.items():
        (ASSETS / name).write_text(svg, encoding="utf-8")
