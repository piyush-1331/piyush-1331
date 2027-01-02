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
    x = 30 if index % 2 == 0 else 612
    y = 60 + (index // 2) * 140
    accent_start, accent_end = ACCENTS[index % len(ACCENTS)]
    name = html.escape(repository["name"])
    full_name = html.escape(repository["full_name"])
    if len(full_name) > 42:
        full_name = full_name[:39] + "..."
    name_size = 15 if len(repository["name"]) > 31 else 19
    progress = round(140 * repository["count"] / maximum) if maximum else 0
    count = repository["count"]

    return f"""
  <g class="tile" style="animation-delay:-{(index % 4) * 0.6}s">
    <rect x="{x}" y="{y + 5}" width="558" height="108" rx="16" fill="#080c1d" stroke="{accent_start}" stroke-opacity=".5"/>
    <rect x="{x}" y="{y}" width="558" height="108" rx="16" fill="url(#card)" stroke="{accent_start}" stroke-opacity=".55"/>
    <path d="M{x + 1} {y + 15}Q{x + 1} {y + 1} {x + 16} {y + 1}H{x + 527}" fill="none" stroke="#f1f5ff" stroke-opacity=".28"/>
    <text x="{x + 21}" y="{y + 39}" fill="#f7f8ff" font-size="{name_size}" font-weight="700">{name}</text>
    <text x="{x + 22}" y="{y + 60}" fill="#aab5d7" font-size="11">{full_name}</text>
    <rect x="{x + 22}" y="{y + 80}" width="140" height="4" rx="2" fill="#ffffff" fill-opacity=".1"/>
    <rect x="{x + 22}" y="{y + 80}" width="{progress}" height="4" rx="2" fill="url(#accent{index % len(ACCENTS)})"/>
    <g transform="translate({x + 405} {y + 25})" stroke="#edf8ff" stroke-opacity=".68" stroke-width="1">
      <path d="m0 13 17-10 18 10-17 11Z" fill="url(#accent{index % len(ACCENTS)})"/>
      <path d="m0 13 18 11v23L0 36Z" fill="{accent_end}"/>
      <path d="M35 13 18 24v23l17-11Z" fill="{accent_start}" fill-opacity=".72"/>
      <path d="m16 0 18-10 18 10-18 11Z" fill="{accent_start}" fill-opacity=".88"/>
      <path d="M34 11 52 0v22L34 33Z" fill="{accent_end}" fill-opacity=".9"/>
    </g>
    <text x="{x + 512}" y="{y + 44}" text-anchor="middle" fill="{accent_start}" font-size="24" font-weight="800">{count}</text>
    <text x="{x + 512}" y="{y + 63}" text-anchor="middle" fill="#aab5d7" font-size="9" letter-spacing="1">COMMITS</text>
  </g>"""


def render_chart(repositories, end):
    fillers = [
        {
            "name": "New contributions soon",
            "full_name": "A repository will appear here when you contribute",
            "url": "",
            "count": 0,
        }
        for _ in range(REPOSITORY_LIMIT - len(repositories))
    ]
    items = repositories + fillers
    maximum = max((item["count"] for item in repositories), default=0)
    gradients = "\n".join(
        f'<linearGradient id="accent{index}" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{start}"/><stop offset="1" stop-color="{finish}"/></linearGradient>'
        for index, (start, finish) in enumerate(ACCENTS)
    )
    cards = "\n".join(render_card(item, index, maximum) for index, item in enumerate(items))

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="620" viewBox="0 0 1200 620" role="img" aria-labelledby="title description">
  <title id="title">Top repository commit contributions in the last 365 days</title>
  <desc id="description">A 3D-style grid of up to eight public GitHub repositories, ranked by commit contributions from the last 365 days and refreshed automatically.</desc>
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#10152f"/><stop offset=".56" stop-color="#171638"/><stop offset="1" stop-color="#092b3d"/></linearGradient>
    <linearGradient id="card" x1="0" y1="0" x2="1" y2="1"><stop stop-color="#1c2448"/><stop offset="1" stop-color="#121b33"/></linearGradient>
    {gradients}
    <filter id="shadow" x="-15%" y="-25%" width="130%" height="170%"><feGaussianBlur in="SourceAlpha" stdDeviation="5"/><feOffset dy="7"/><feComponentTransfer><feFuncA type="linear" slope=".38"/></feComponentTransfer><feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>
    <style>
      text{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif}}
      @keyframes hover{{0%,100%{{transform:translateY(0)}}50%{{transform:translateY(-3px)}}}}
      .tile{{transform-box:fill-box;transform-origin:center;filter:url(#shadow);animation:hover 5s ease-in-out infinite}}
      @media(prefers-reduced-motion:reduce){{.tile{{animation:none}}}}
    </style>
  </defs>
  <rect width="1200" height="620" rx="24" fill="url(#bg)"/>
  <text x="31" y="36" fill="#81e8f0" font-size="12" font-weight="700" letter-spacing="3">REPOSITORY ACTIVITY · LAST 365 DAYS</text>
  <text x="1168" y="37" text-anchor="end" fill="#aeb7da" font-size="11" letter-spacing="1">UPDATED {end:%Y-%m-%d} · COMMITS</text>
{cards}
  <rect x=".75" y=".75" width="1198.5" height="618.5" rx="23.25" fill="none" stroke="#c4d1ff" stroke-opacity=".24" stroke-width="1.5"/>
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
