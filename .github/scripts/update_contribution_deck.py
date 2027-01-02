import html
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


OWNER = "piyush-1331"
PROFILE_REPOSITORY = f"{OWNER}/{OWNER}"
README_PATH = Path("README.md")
CHART_PATH = Path("assets/contribution-deck.svg")
LINKS_START = "<!-- contribution-links:start -->"
LINKS_END = "<!-- contribution-links:end -->"
REPOSITORY_LIMIT = 8

QUERY = """
query($from: DateTime!, $to: DateTime!) {
  user(login: "piyush-1331") {
    contributionsCollection(from: $from, to: $to) {
      commitContributionsByRepository(maxRepositories: 20) {
        repository {
          name
          nameWithOwner
          url
          isPrivate
        }
        contributions {
          totalCount
        }
      }
    }
  }
}
"""

ACCENTS = [
    ("#83f0ed", "#428bd7"),
    ("#c4a3ff", "#6b57c9"),
    ("#ffb3cf", "#c44e9a"),
    ("#ffe09a", "#d9864b"),
    ("#9de7b7", "#45a873"),
    ("#bcacff", "#806dcc"),
    ("#ffb8a4", "#d77b76"),
    ("#8ee0ff", "#4886cf"),
]


def fetch_repositories(token, start, end):
    payload = json.dumps(
        {
            "query": QUERY,
            "variables": {
                "from": start.isoformat().replace("+00:00", "Z"),
                "to": end.isoformat().replace("+00:00", "Z"),
            },
        }
    ).encode("utf-8")
    request = Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "piyush-profile-contribution-chart",
        },
    )

    try:
        with urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL request failed ({error.code}): {detail}") from error
    except URLError as error:
        raise RuntimeError(f"Could not reach GitHub GraphQL: {error}") from error

    if result.get("errors"):
        messages = "; ".join(item.get("message", "Unknown GraphQL error") for item in result["errors"])
        raise RuntimeError(f"GitHub GraphQL query failed: {messages}")

    user = result.get("data", {}).get("user")
    if user is None:
        raise RuntimeError(f"GitHub user {OWNER} was not returned by GraphQL.")

    contributions = user["contributionsCollection"]["commitContributionsByRepository"]
    repositories = []
    for item in contributions:
        repository = item.get("repository")
        if (
            repository is None
            or repository["isPrivate"]
            or repository["nameWithOwner"].lower() == PROFILE_REPOSITORY.lower()
        ):
            continue
        repositories.append(
            {
                "name": repository["name"],
                "full_name": repository["nameWithOwner"],
                "url": repository["url"],
                "count": item["contributions"]["totalCount"],
            }
        )

    repositories.sort(key=lambda item: (-item["count"], item["full_name"].lower()))
    return repositories[:REPOSITORY_LIMIT]


def render_card(repository, index, maximum):
    y = 92 + index * 68
    color = ACCENTS[index % len(ACCENTS)][0]
    name = repository["name"]
    if len(name) > 28:
        name = name[:27] + "\u2026"
    count = repository["count"]
    width = max(8, round(300 * count / maximum)) if maximum else 0
    return f"""
  <text x="40" y="{y}" fill="#ffffff" font-size="24" font-weight="600">{html.escape(name)}</text>
  <rect x="460" y="{y - 16}" width="300" height="14" rx="7" fill="#ffffff" fill-opacity=".2"/>
  <rect x="460" y="{y - 16}" width="{width}" height="14" rx="7" fill="{color}"/>
  <text x="860" y="{y}" text-anchor="end" fill="#ffffff" font-size="24" font-weight="800">{count}</text>
  <path d="M40 {y + 26}H860" stroke="#ffffff" stroke-opacity=".25"/>"""


def render_chart(repositories, end):
    maximum = max((item["count"] for item in repositories), default=0)
    rows = "".join(render_card(item, index, maximum) for index, item in enumerate(repositories))
    if not repositories:
        rows = '<text x="40" y="92" fill="#ffffff" font-size="24">No public commits in this period yet.</text>'
    height = 72 + max(1, len(repositories)) * 68

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 {height}" role="img" aria-label="Public commit contributions by repository over the last 365 days">
  <style>text{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}}</style>
  <defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#312e81"/><stop offset=".5" stop-color="#6d28d9"/><stop offset="1" stop-color="#0369a1"/></linearGradient></defs>
  <rect width="900" height="{height}" rx="24" fill="url(#bg)"/>
  <rect x="10" y="10" width="880" height="{height - 20}" rx="18" fill="#ffffff" fill-opacity=".1" stroke="#ffffff" stroke-opacity=".5"/>
  <text x="40" y="44" fill="#ffffff" font-size="18">Commits, last 365 days</text>
  <text x="860" y="44" text-anchor="end" fill="#ffffff" font-size="18">Updated {end:%Y-%m-%d}</text>{rows}
</svg>
"""


def render_links(repositories):
    if not repositories:
        return '<div align="center">No public commit contributions during this period yet.</div>'

    links = " ·\n".join(
        f'<a href="{html.escape(repository["url"], quote=True)}">{html.escape(repository["name"])}</a>'
        for repository in repositories
    )
    return f'<div align="center">\n\n{links}\n\n</div>'


def replace_link_block(readme, replacement):
    if readme.count(LINKS_START) != 1 or readme.count(LINKS_END) != 1:
        raise RuntimeError("README must contain exactly one contribution-links marker pair.")
    start = readme.index(LINKS_START) + len(LINKS_START)
    end = readme.index(LINKS_END)
    if end < start:
        raise RuntimeError("README contribution-links markers are out of order.")
    return readme[:start] + "\n" + replacement + "\n" + readme[end:]


def write_if_changed(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text(encoding="utf-8") == content:
        return False
    with path.open("w", encoding="utf-8", newline="\n") as output:
        output.write(content)
    return True


def main():
    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required to query GitHub contributions.")

    end = datetime.now(timezone.utc).replace(microsecond=0)
    start = end - timedelta(days=365)
    repositories = fetch_repositories(token, start, end)
    if len(repositories) > REPOSITORY_LIMIT:
        raise RuntimeError("GitHub returned more repositories than the chart can display.")

    readme = README_PATH.read_text(encoding="utf-8")
    updated_readme = replace_link_block(readme, render_links(repositories))
    chart = render_chart(repositories, end)
    changed_readme = write_if_changed(README_PATH, updated_readme)
    changed_chart = write_if_changed(CHART_PATH, chart)

    print(
        f"Updated {len(repositories)} public repository cards for "
        f"{start:%Y-%m-%d} through {end:%Y-%m-%d}."
    )
    for repository in repositories:
        print(f'{repository["full_name"]}: {repository["count"]} commits')
    print(f"README changed: {changed_readme}; chart changed: {changed_chart}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, KeyError, ValueError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
