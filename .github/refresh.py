"""Render public GitHub statistics and refresh the four featured PR states."""
import calendar
import json
import re
import subprocess
from collections import Counter
from html import escape
from pathlib import Path

QUERY = """
query($cursor: String) {
  user(login: "GurnoorArora") {
    repositories(first:100,after:$cursor,privacy:PUBLIC,ownerAffiliations:OWNER,isFork:false) {
      pageInfo { hasNextPage endCursor }
      nodes { primaryLanguage { name } }
    }
    contributionsCollection {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""


def api(*args):
    return json.loads(subprocess.check_output(["gh", "api", *args], encoding="utf8"))


def activity():
    languages = Counter()
    repo_count = 0
    cursor = []
    while True:
        user = api("graphql", "-f", "query=" + QUERY, *cursor)["data"]["user"]
        repos = user["repositories"]
        repo_count += len(repos["nodes"])
        for repo in repos["nodes"]:
            if lang := repo["primaryLanguage"]:
                languages[lang["name"]] += 1
        page = repos["pageInfo"]
        if not page["hasNextPage"]:
            break
        cursor = ["-f", "cursor=" + page["endCursor"]]
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    commits = api("search/commits?q=author%3AGurnoorArora+is%3Apublic&per_page=1")
    if commits["incomplete_results"]:
        raise RuntimeError("GitHub commit search incomplete")
    return [w["contributionDays"] for w in weeks], languages, repo_count, commits["total_count"]


def render(weeks, languages, repo_count, commits):
    days = [d for week in weeks for d in week]
    total = sum(d["contributionCount"] for d in days)
    active = sum(d["contributionCount"] > 0 for d in days)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="286" viewBox="0 0 1080 286">',
           f'<title>{total} contributions on {active} days over the last year</title>',
           '<rect width="1080" height="286" rx="16" fill="#0b1125"/>',
           '<path d="M735 33v220" stroke="#303758"/>',
           '<g font-family="Arial,Helvetica,sans-serif" fill="#f5f7ff">']

    def label(x, y, value, size=18, color="#c7cee7", weight="normal"):
        svg.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
                   f'font-weight="{weight}">{escape(str(value))}</text>')

    for x, value, caption in [(36, commits, "Public commits"), (248, repo_count, "Original repos"),
                              (455, total, "Contributions · 12 mo")]:
        label(x, 65, value, 43, "#f4f5ff", "bold")
        label(x, 94, caption, 19, "#54e5dc")
    colors = ["#212b48", "#186071", "#2aa2ab", "#54e5dc", "#ff79ac"]
    last_label = -6
    for i, week in enumerate(weeks):
        x = 36 + i * 12.5
        for j, day in enumerate(week):
            n = day["contributionCount"]
            color = colors[min(4, n.bit_length())]
            svg.append(f'<rect x="{x}" y="{123 + j * 13}" width="10" height="10" '
                       f'rx="2" fill="{color}"/>')
            if day["date"].endswith("-01") and i - last_label >= 6 and i < len(weeks) - 2:
                label(x, 245, calendar.month_abbr[int(day["date"][5:7])], 16)
                last_label = i
    label(770, 44, "REPOS BY LANGUAGE", 16, "#ff89ae", "bold")
    for i, (name, count) in enumerate(sorted(languages.items(), key=lambda p: (-p[1], p[0]))[:5]):
        y = 84 + i * 39
        label(770, y, name)
        label(1018, y, count, 18, "#f5f7ff", "bold")
        width = round(110 * count / max(languages.values()), 1)
        svg.append(f'<rect x="890" y="{y-11}" width="110" height="8" rx="4" fill="#222c49"/>')
        svg.append(f'<rect x="890" y="{y-11}" width="{width}" height="8" rx="4" fill="#59dcd6"/>')
    return "\n".join(svg + ["</g></svg>", ""])


def update_state(match):
    repo, number = match.groups()
    pr = api(f"repos/{repo}/pulls/{number}")
    state = "Merged" if pr["merged"] else pr["state"].capitalize()
    return f"https://github.com/{repo}/pull/{number}) · **{state}**"


if __name__ == "__main__":
    readme = Path("README.md")
    text = re.sub(r"https://github.com/([\w.-]+/[\w.-]+)/pull/(\d+)\) · \*\*\w+\*\*",
                  update_state, readme.read_text(encoding="utf8"))
    Path("assets/activity.svg").write_text(render(*activity()), encoding="utf8", newline="\n")
    readme.write_text(text, encoding="utf8", newline="\n")
