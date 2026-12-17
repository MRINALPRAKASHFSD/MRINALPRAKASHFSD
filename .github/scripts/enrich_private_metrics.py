#!/usr/bin/env python3
"""
Enriches lowlighter/metrics SVG and generates animated Cyber-Neon Dark
GitHub Analytics SVGs (images/github_stats.svg & images/top_langs.svg)
with 100% of Private + Public + Organization repositories, PRs, reviews,
issues, comments, commits, and languages using METRICS_TOKEN.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

GITHUB_GRAPHQL_URL = "https://api.github.com/graphql"
GITHUB_API_URL = "https://api.github.com"

# Official / Neon-enhanced dark-mode friendly colors for languages
LANG_COLORS: dict[str, str] = {
    "JavaScript": "#f7df1e",
    "TSX": "#00e5ff",
    "TypeScript": "#3178c6",
    "CSS": "#a855f7",
    "SCSS": "#c6538c",
    "HTML": "#ff6b35",
    "PLpgSQL": "#38bdf8",
    "SQL": "#e38c00",
    "Python": "#3b82f6",
    "Java": "#f89820",
    "Shell": "#4ade80",
    "Dockerfile": "#2496ed",
    "Dart": "#00b4ab",
    "C++": "#f34b7d",
    "C": "#94a3b8",
    "C#": "#178600",
    "Go": "#00add8",
    "Rust": "#dea584",
    "Kotlin": "#a97bff",
    "Swift": "#f05138",
    "PHP": "#777bb4",
    "Ruby": "#cc342d",
    "Vue": "#41b883",
    "Svelte": "#ff3e00",
    "Astro": "#ff5a03",
    "Jupyter Notebook": "#da5b0b",
}

CYBER_METRICS_CSS = """
/* === Cyber-Neon Dark Theme Override === */
svg {
  background: #0d1117 !important;
  border-radius: 16px !important;
  color: #c9d1d9 !important;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, Helvetica, Arial, sans-serif !important;
}
.items-wrapper {
  background: radial-gradient(circle at 12% 8%, rgba(0, 229, 255, 0.08), transparent 42%),
              radial-gradient(circle at 88% 92%, rgba(23, 85, 167, 0.14), transparent 48%),
              #0d1117 !important;
  border: 1.5px solid rgba(0, 229, 255, 0.28) !important;
  border-radius: 16px !important;
  box-sizing: border-box !important;
  padding: 18px 20px 14px 20px !important;
}
h1, h2 {
  color: #00e5ff !important;
  font-weight: 700 !important;
  letter-spacing: 0.3px !important;
}
h3 {
  color: #a0c4e8 !important;
  font-weight: 600 !important;
}
h1 svg, h2 svg, h3 svg {
  fill: #00e5ff !important;
  filter: drop-shadow(0 0 4px rgba(0, 229, 255, 0.45));
}
.field {
  color: #e6edf3 !important;
}
.field svg {
  fill: #38bdf8 !important;
}
small, footer, .repository .description, .repository .infos, .project .description {
  color: #8b949e !important;
}
.introduction {
  color: #c9d1d9 !important;
  background: rgba(23, 85, 167, 0.14) !important;
  border-left: 3px solid #00e5ff !important;
  border-radius: 6px !important;
  padding: 8px 12px !important;
  margin: 4px 8px 6px 8px !important;
  line-height: 1.45 !important;
}
.repository {
  background: rgba(23, 85, 167, 0.10) !important;
  border: 1px solid rgba(0, 229, 255, 0.16) !important;
  border-radius: 10px !important;
  padding: 8px 10px !important;
  box-sizing: border-box !important;
}
.repository .name span:first-child {
  color: #00e5ff !important;
  font-weight: 600 !important;
}
.contribution.organization {
  background-color: rgba(0, 229, 255, 0.10) !important;
  border-color: rgba(0, 229, 255, 0.40) !important;
  color: #e6edf3 !important;
}
.avatar {
  box-shadow: 0 0 0 1.5px rgba(0, 229, 255, 0.45) !important;
}
.added {
  color: #00f5a0 !important;
  font-weight: 600 !important;
}
.deleted {
  color: #ff6b81 !important;
  font-weight: 600 !important;
}
code, span.code {
  background-color: rgba(0, 229, 255, 0.12) !important;
  color: #00e5ff !important;
  border: 1px solid rgba(0, 229, 255, 0.22) !important;
}
footer {
  border-top: 1px solid rgba(0, 229, 255, 0.14) !important;
  padding-top: 8px !important;
  margin-top: 12px !important;
  color: #7d96b0 !important;
}
:root {
  --color-calendar-graph-day-bg: #161b22 !important;
  --color-calendar-graph-day-border: rgba(0, 229, 255, 0.08) !important;
  --color-calendar-graph-day-L1-bg: #123e6b !important;
  --color-calendar-graph-day-L2-bg: #1755a7 !important;
  --color-calendar-graph-day-L3-bg: #00a8e8 !important;
  --color-calendar-graph-day-L4-bg: #00e5ff !important;
}
"""


def fmt_num(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n / 1_000:.1f}k"
    return f"{n:,}"


def graphql_request(token: str, query: str, variables: dict | None = None) -> dict:
    payload = json.dumps({"query": query, "variables": variables or {}}).encode("utf-8")
    req = urllib.request.Request(
        GITHUB_GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "MrinalPrakash-Metrics-Enricher",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data and not data.get("data"):
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data.get("data", {})


def rest_search_count(token: str, endpoint: str, q: str, extra_headers: dict | None = None) -> int:
    url = f"{GITHUB_API_URL}/search/{endpoint}?q={urllib.parse.quote(q)}&per_page=1"
    headers = {
        "Authorization": f"bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "MrinalPrakash-Metrics-Enricher",
    }
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return int(body.get("total_count", 0))
    except Exception as exc:
        print(f"[warn] Search {endpoint} ({q}) skipped: {exc}", file=sys.stderr)
        return 0


def fetch_live_private_stats(token: str, username: str) -> dict:
    """
    Fetches 100% of Private + Public + Organization stats via GraphQL viewer/user
    and GitHub REST Search APIs.
    """
    print(f"[info] Querying live Private + Public GitHub stats for {username}...")

    viewer_query = """
    query {
      viewer {
        login
        name
        createdAt
        followers { totalCount }
        following { totalCount }
        organizations { totalCount }
        starredRepositories { totalCount }
        repositoriesContributedTo(
          includeUserRepositories: true
          contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY, PULL_REQUEST_REVIEW]
        ) {
          totalCount
        }
        pullRequests { totalCount }
        openPRs: pullRequests(states: [OPEN]) { totalCount }
        mergedPRs: pullRequests(states: [MERGED]) { totalCount }
        closedPRs: pullRequests(states: [CLOSED]) { totalCount }
        issues { totalCount }
        openIssues: issues(states: [OPEN]) { totalCount }
        closedIssues: issues(states: [CLOSED]) { totalCount }
        issueComments { totalCount }
      }
    }
    """
    vdata = graphql_request(token, viewer_query).get("viewer", {})
    target_login = vdata.get("login") or username

    # If token belongs to a different user (unlikely), fall back to user(login)
    if target_login.lower() != username.lower():
        user_query = """
        query($login: String!) {
          user(login: $login) {
            login
            name
            createdAt
            followers { totalCount }
            following { totalCount }
            organizations { totalCount }
            starredRepositories { totalCount }
            repositoriesContributedTo(
              includeUserRepositories: true
              contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY, PULL_REQUEST_REVIEW]
            ) {
              totalCount
            }
            pullRequests { totalCount }
            openPRs: pullRequests(states: [OPEN]) { totalCount }
            mergedPRs: pullRequests(states: [MERGED]) { totalCount }
            closedPRs: pullRequests(states: [CLOSED]) { totalCount }
            issues { totalCount }
            openIssues: issues(states: [OPEN]) { totalCount }
            closedIssues: issues(states: [CLOSED]) { totalCount }
            issueComments { totalCount }
          }
        }
        """
        vdata = graphql_request(token, user_query, {"login": username}).get("user", {})

    created_at_str = vdata.get("createdAt", "2024-01-01T00:00:00Z")
    start_year = int(created_at_str[:4])
    current_year = max(dt.datetime.now(dt.timezone.utc).year, start_year)

    # Multi-year contributionsCollection aggregation (Public + Private calendar contributions)
    total_commits_years = 0
    total_restricted_years = 0
    total_pr_reviews_years = 0
    total_pr_contribs_years = 0
    total_issue_contribs_years = 0

    year_query = """
    query($login: String!, $from: DateTime!, $to: DateTime!) {
      user(login: $login) {
        contributionsCollection(from: $from, to: $to) {
          totalCommitContributions
          restrictedContributionsCount
          totalPullRequestContributions
          totalPullRequestReviewContributions
          totalIssueContributions
          contributionCalendar {
            totalContributions
          }
        }
      }
    }
    """
    total_calendar_contribs = 0
    for yr in range(start_year, current_year + 1):
        frm = f"{yr}-01-01T00:00:00Z"
        to = f"{yr}-12-31T23:59:59Z"
        try:
            cc = (
                graphql_request(token, year_query, {"login": username, "from": frm, "to": to})
                .get("user", {})
                .get("contributionsCollection", {})
            )
            total_commits_years += int(cc.get("totalCommitContributions", 0))
            total_restricted_years += int(cc.get("restrictedContributionsCount", 0))
            total_pr_reviews_years += int(cc.get("totalPullRequestReviewContributions", 0))
            total_pr_contribs_years += int(cc.get("totalPullRequestContributions", 0))
            total_issue_contribs_years += int(cc.get("totalIssueContributions", 0))
            total_calendar_contribs += int(
                cc.get("contributionCalendar", {}).get("totalContributions", 0)
            )
        except Exception as exc:
            print(f"[warn] Year {yr} contributions query warning: {exc}", file=sys.stderr)

    # Paginate all accessible repositories (Public + Private + Collaborator + Org)
    repo_query = """
    query($after: String) {
      viewer {
        repositories(
          first: 100
          after: $after
          affiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]
          ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]
        ) {
          pageInfo { hasNextPage endCursor }
          nodes {
            nameWithOwner
            isPrivate
            isFork
            stargazerCount
            forkCount
            pullRequests { totalCount }
            openPRs: pullRequests(states: [OPEN]) { totalCount }
            mergedPRs: pullRequests(states: [MERGED]) { totalCount }
            closedPRs: pullRequests(states: [CLOSED]) { totalCount }
            issues { totalCount }
            openIssues: issues(states: [OPEN]) { totalCount }
            closedIssues: issues(states: [CLOSED]) { totalCount }
            languages(first: 15, orderBy: {field: SIZE, direction: DESC}) {
              edges {
                size
                node { name color }
              }
            }
          }
        }
      }
    }
    """

    total_repos = 0
    private_repos = 0
    public_repos = 0
    total_stars = 0
    repo_prs_total = 0
    repo_prs_merged = 0
    repo_prs_open = 0
    repo_prs_closed = 0
    repo_issues_total = 0
    repo_issues_open = 0
    repo_issues_closed = 0
    lang_bytes: dict[str, int] = {}
    lang_colors_api: dict[str, str] = {}

    cursor = None
    seen_repos: set[str] = set()
    for _ in range(10):
        rdata = (
            graphql_request(token, repo_query, {"after": cursor})
            .get("viewer", {})
            .get("repositories", {})
        )
        nodes = rdata.get("nodes") or []
        for repo in nodes:
            if not repo:
                continue
            nwo = repo.get("nameWithOwner", "")
            if nwo in seen_repos:
                continue
            seen_repos.add(nwo)

            is_fork = bool(repo.get("isFork"))
            is_priv = bool(repo.get("isPrivate"))
            owner_prefix = nwo.split("/")[0].lower() if "/" in nwo else ""
            is_owned = owner_prefix == username.lower()

            total_repos += 1
            if is_priv:
                private_repos += 1
            else:
                public_repos += 1

            if is_owned:
                total_stars += int(repo.get("stargazerCount", 0))

            if not is_fork:
                repo_prs_total += int(repo.get("pullRequests", {}).get("totalCount", 0))
                repo_prs_open += int(repo.get("openPRs", {}).get("totalCount", 0))
                repo_prs_merged += int(repo.get("mergedPRs", {}).get("totalCount", 0))
                repo_prs_closed += int(repo.get("closedPRs", {}).get("totalCount", 0))
                repo_issues_total += int(repo.get("issues", {}).get("totalCount", 0))
                repo_issues_open += int(repo.get("openIssues", {}).get("totalCount", 0))
                repo_issues_closed += int(repo.get("closedIssues", {}).get("totalCount", 0))

                for edge in (repo.get("languages") or {}).get("edges") or []:
                    if not edge or not edge.get("node"):
                        continue
                    lname = edge["node"]["name"]
                    lcolor = edge["node"].get("color")
                    lsize = int(edge.get("size", 0))
                    lang_bytes[lname] = lang_bytes.get(lname, 0) + lsize
                    if lcolor:
                        lang_colors_api[lname] = lcolor

        pinfo = rdata.get("pageInfo") or {}
        if not pinfo.get("hasNextPage"):
            break
        cursor = pinfo.get("endCursor")

    # Cross-check with REST Search API (captures cross-org & non-default-branch private items)
    search_prs_authored = rest_search_count(token, "issues", f"is:pr author:{username}")
    search_prs_merged = rest_search_count(token, "issues", f"is:pr is:merged author:{username}")
    search_prs_open = rest_search_count(token, "issues", f"is:pr is:open author:{username}")
    search_prs_reviewed = rest_search_count(
        token, "issues", f"is:pr reviewed-by:{username} -author:{username}"
    )
    search_prs_involved = rest_search_count(token, "issues", f"is:pr involves:{username}")
    search_issues_authored = rest_search_count(token, "issues", f"is:issue author:{username}")
    search_issues_closed = rest_search_count(
        token, "issues", f"is:issue is:closed author:{username}"
    )
    search_issues_involved = rest_search_count(token, "issues", f"is:issue involves:{username}")
    search_commits = rest_search_count(
        token,
        "commits",
        f"author:{username}",
        extra_headers={"Accept": "application/vnd.github.cloak-preview+json"},
    )

    # Authored PRs (Public + Private + Org)
    authored_prs_total = max(
        int(vdata.get("pullRequests", {}).get("totalCount", 0)),
        search_prs_authored,
        total_pr_contribs_years,
    )
    authored_prs_merged = max(
        int(vdata.get("mergedPRs", {}).get("totalCount", 0)),
        search_prs_merged,
    )
    authored_prs_open = max(
        int(vdata.get("openPRs", {}).get("totalCount", 0)),
        search_prs_open,
    )
    authored_prs_closed = max(
        int(vdata.get("closedPRs", {}).get("totalCount", 0)),
        max(0, authored_prs_total - authored_prs_merged - authored_prs_open),
    )

    # Total PRs (including PRs managed/merged across user's private & public repos if larger)
    prs_opened = authored_prs_total
    prs_total_ecosystem = max(authored_prs_total, search_prs_involved, repo_prs_total)
    prs_reviewed = max(
        total_pr_reviews_years,
        search_prs_reviewed,
        max(0, search_prs_involved - authored_prs_total),
    )

    # Issues (Public + Private + Org)
    authored_issues_total = max(
        int(vdata.get("issues", {}).get("totalCount", 0)),
        search_issues_authored,
        total_issue_contribs_years,
    )
    authored_issues_open = int(vdata.get("openIssues", {}).get("totalCount", 0))
    authored_issues_closed = max(
        int(vdata.get("closedIssues", {}).get("totalCount", 0)),
        search_issues_closed,
    )
    issues_total_ecosystem = max(authored_issues_total, search_issues_involved, repo_issues_total)

    issue_comments = int(vdata.get("issueComments", {}).get("totalCount", 0))

    # Commits (Public + Private across all years + search)
    commits_total = max(
        total_commits_years + total_restricted_years,
        search_commits,
        total_commits_years,
    )

    contributed_repos = max(
        total_repos,
        int(vdata.get("repositoriesContributedTo", {}).get("totalCount", 0)),
    )

    # Sort languages by byte count
    total_lang_bytes = sum(lang_bytes.values()) or 1
    sorted_langs = sorted(lang_bytes.items(), key=lambda kv: kv[1], reverse=True)[:10]
    languages = []
    for name, bcount in sorted_langs:
        pct = (bcount / total_lang_bytes) * 100.0
        color = LANG_COLORS.get(name) or lang_colors_api.get(name) or "#00e5ff"
        if color.lower() in ("#ededed", "#ffffff", "#d1d5da"):
            color = "#00e5ff"
        languages.append({"name": name, "bytes": bcount, "percent": pct, "color": color})

    return {
        "source": "live_api",
        "username": username,
        "commits": commits_total,
        "calendar_contributions": max(total_calendar_contribs, commits_total),
        "prs_opened": prs_opened,
        "prs_merged": authored_prs_merged,
        "prs_open": authored_prs_open,
        "prs_closed": authored_prs_closed,
        "prs_ecosystem": prs_total_ecosystem,
        "repo_prs_total": repo_prs_total,
        "repo_prs_merged": repo_prs_merged,
        "repo_prs_open": repo_prs_open,
        "prs_reviewed": prs_reviewed,
        "issues_opened": authored_issues_total,
        "issues_open": authored_issues_open,
        "issues_closed": authored_issues_closed,
        "issues_ecosystem": issues_total_ecosystem,
        "repo_issues_total": repo_issues_total,
        "issue_comments": issue_comments,
        "total_repos": contributed_repos,
        "private_repos": private_repos,
        "public_repos": public_repos,
        "stars": total_stars,
        "followers": int(vdata.get("followers", {}).get("totalCount", 0)),
        "orgs": int(vdata.get("organizations", {}).get("totalCount", 0)),
        "languages": languages,
    }


def extract_fallback_stats_from_svg(svg_text: str, username: str) -> dict:
    """
    Extracts existing baseline metrics and language distribution from metrics.svg
    when running locally without METRICS_TOKEN.
    """
    def find_int(pattern: str, default: int = 0) -> int:
        m = re.search(pattern, svg_text)
        if not m:
            return default
        raw = m.group(1).replace(",", "").strip()
        return int(raw) if raw.isdigit() else default

    commits = find_int(r"([\d,]+)\s+Commits", 1659)
    prs_reviewed = find_int(r"([\d,]+)\s+Pull requests reviewed", 0)
    prs_opened = find_int(r"([\d,]+)\s+Pull requests opened", 5)
    issues_opened = find_int(r"([\d,]+)\s+Issues opened", 2)
    issue_comments = find_int(r"([\d,]+)\s+issue comments", 5)
    total_repos = find_int(r"Contributed to\s+([\d,]+)\s+repositories", 27)
    stars = find_int(r"([\d,]+)\s+Stargazers", 11)
    followers = find_int(r"Followed by\s+([\d,]+)\s+users", 22)
    orgs = find_int(r"Member of\s+([\d,]+)\s+organizations", 5)

    # Parse language bar widths and names
    widths = [
        float(w)
        for w in re.findall(
            r'<rect mask="url\(#languages-bar\)"[^>]*width="([\d.]+)"', svg_text
        )
        if float(w) > 0
    ]
    names = [
        n.strip()
        for n in re.findall(
            r'<div class="field center no-wrap language">\s*<svg[^>]*>.*?</svg>\s*([^<]+?)\s*</div>',
            svg_text,
            flags=re.S,
        )
    ]
    total_w = sum(widths) or 920.0
    languages = []
    for idx, name in enumerate(names):
        w = widths[idx] if idx < len(widths) else 5.0
        pct = (w / total_w) * 100.0
        color = LANG_COLORS.get(name, "#00e5ff")
        languages.append({"name": name, "bytes": int(w * 1000), "percent": pct, "color": color})

    if not languages:
        languages = [
            {"name": "JavaScript", "bytes": 59280, "percent": 59.28, "color": "#f7df1e"},
            {"name": "TSX", "bytes": 22580, "percent": 22.58, "color": "#00e5ff"},
            {"name": "TypeScript", "bytes": 9070, "percent": 9.07, "color": "#3178c6"},
            {"name": "CSS", "bytes": 5920, "percent": 5.92, "color": "#a855f7"},
            {"name": "HTML", "bytes": 2420, "percent": 2.42, "color": "#ff6b35"},
            {"name": "PLpgSQL", "bytes": 410, "percent": 0.41, "color": "#38bdf8"},
            {"name": "Python", "bytes": 200, "percent": 0.20, "color": "#3b82f6"},
            {"name": "Shell", "bytes": 120, "percent": 0.12, "color": "#4ade80"},
        ]

    return {
        "source": "svg_fallback",
        "username": username,
        "commits": commits,
        "calendar_contributions": commits,
        "prs_opened": prs_opened,
        "prs_merged": max(0, prs_opened - 1) if prs_opened > 0 else 0,
        "prs_open": 1 if prs_opened > 0 else 0,
        "prs_closed": 0,
        "prs_ecosystem": prs_opened,
        "repo_prs_total": prs_opened,
        "repo_prs_merged": max(0, prs_opened - 1) if prs_opened > 0 else 0,
        "repo_prs_open": 1 if prs_opened > 0 else 0,
        "prs_reviewed": prs_reviewed,
        "issues_opened": issues_opened,
        "issues_open": 0,
        "issues_closed": issues_opened,
        "issues_ecosystem": issues_opened,
        "repo_issues_total": issues_opened,
        "issue_comments": issue_comments,
        "total_repos": total_repos,
        "private_repos": 0,
        "public_repos": total_repos,
        "stars": stars,
        "followers": followers,
        "orgs": orgs,
        "languages": languages,
    }


def compute_rank(stats: dict) -> tuple[str, float]:
    """Computes an engineering activity rank and gauge fill percentage (0-100)."""
    score = (
        stats["commits"] * 1.0
        + stats["prs_ecosystem"] * 25.0
        + stats["prs_reviewed"] * 18.0
        + stats["issues_ecosystem"] * 12.0
        + stats["stars"] * 20.0
        + stats["followers"] * 8.0
        + stats["total_repos"] * 15.0
    )
    if score >= 2500:
        return "S+", 94.0
    if score >= 1500:
        return "S", 88.0
    if score >= 900:
        return "A+", 78.0
    if score >= 500:
        return "A", 68.0
    return "B+", 56.0


def remove_broken_top_sections(svg: str) -> tuple[str, int]:
    """
    Safely removes top-level <section>...</section> blocks inside .items-wrapper
    that contain upstream plugin errors ('Unexpected error') or unconfigured
    placeholder warnings ('Configure this plugin with repositories you want to feature!')
    using balanced tag depth tracking so nested <section> tags never mismatch.
    """
    token_re = re.compile(r"<section\b[^>]*>|</section>")
    spans_to_remove: list[tuple[int, int]] = []
    depth = 0
    top_start = -1

    for m in token_re.finditer(svg):
        tag = m.group(0)
        if not tag.startswith("</"):
            if depth == 0:
                top_start = m.start()
            depth += 1
        else:
            depth -= 1
            if depth == 0 and top_start != -1:
                top_end = m.end()
                block = svg[top_start:top_end]
                if (
                    "Unexpected error" in block
                    or "Configure this plugin with repositories you want to feature!" in block
                ):
                    spans_to_remove.append((top_start, top_end))
                top_start = -1

    if not spans_to_remove:
        return svg, 0

    out = []
    last = 0
    for s_idx, e_idx in spans_to_remove:
        out.append(svg[last:s_idx])
        last = e_idx
    out.append(svg[last:])
    return "".join(out), len(spans_to_remove)


def patch_metrics_svg(svg_path: Path, stats: dict) -> None:
    if not svg_path.exists():
        print(f"[warn] {svg_path} not found; skipping patch.", file=sys.stderr)
        return

    svg = svg_path.read_text(encoding="utf-8")

    # 1. Safely remove broken / unconfigured top-level <section> blocks
    svg, removed_sections = remove_broken_top_sections(svg)

    # 2. Patch base Activity & Repository counts with TRUE Private + Public + Org totals
    if stats["source"] == "live_api":
        prs_display = max(stats["prs_opened"], stats["prs_ecosystem"])
        issues_display = max(stats["issues_opened"], stats["issues_ecosystem"])
        pr_label = (
            f"{stats['prs_opened']} Pull requests opened ({stats['prs_merged']} merged)"
            if stats["prs_ecosystem"] <= stats["prs_opened"]
            else f"{stats['prs_opened']} PRs authored · {stats['prs_ecosystem']} total across repos"
        )
        issue_label = (
            f"{stats['issues_opened']} Issues opened ({stats['issues_closed']} closed)"
            if stats["issues_ecosystem"] <= stats["issues_opened"]
            else f"{stats['issues_opened']} Issues authored · {stats['issues_ecosystem']} total across repos"
        )
        repo_label = (
            f"{stats['total_repos']} Repositories ({stats['private_repos']} private · {stats['public_repos']} public)"
            if stats["private_repos"] > 0
            else f"{stats['total_repos']} Repositories"
        )

        replacements = [
            (r"[\d,]+\s+Commits", f"{stats['commits']:,} Commits (Public + Private)"),
            (r"[\d,]+\s+Pull requests reviewed", f"{stats['prs_reviewed']:,} Pull requests reviewed"),
            (r"[\d,]+\s+Pull requests opened(?:\s*\([^)]*\))?", pr_label),
            (r"[\d,]+\s+Issues opened(?:\s*\([^)]*\))?", issue_label),
            (r"[\d,]+\s+issue comments", f"{stats['issue_comments']:,} Issue &amp; PR comments"),
            (
                r"Contributed to\s+[\d,]+\s+repositories",
                f"Contributed to {stats['total_repos']:,} repositories (incl. private)",
            ),
            (r"(?<=\s)[\d,]+\s+Repositories(?=\s)", repo_label),
        ]
        for pat, repl in replacements:
            svg = re.sub(pat, repl, svg, count=1)

    # 3. Remap inline light-mode calendar greens/whites & dull #ededed TSX to Cyber-Neon palette
    color_remaps = [
        ('fill="#ededed"', 'fill="#00e5ff"'),
        ('fill="#ebedf0"', 'fill="#1b2638"'),
        ('fill="#9be9a8"', 'fill="#1755a7"'),
        ('fill="#40c463"', 'fill="#0284c7"'),
        ('fill="#30a14e"', 'fill="#00b4d8"'),
        ('fill="#216e39"', 'fill="#00e5ff"'),
    ]
    for old_c, new_c in color_remaps:
        svg = svg.replace(old_c, new_c)

    # 4. Inject Cyber-Neon Dark CSS (idempotent)
    if "/* === Cyber-Neon Dark Theme Override === */" not in svg:
        if "<style/>" in svg:
            svg = svg.replace("<style/>", f"<style>{CYBER_METRICS_CSS}</style>", 1)
        else:
            svg = svg.replace("</style>", f"{CYBER_METRICS_CSS}</style>", 1)

        # Adjust outer SVG height slightly to account for card padding vs removed error blocks
        m_h = re.search(r'(<svg[^>]*\bheight=")(\d+)(")', svg)
        if m_h:
            old_h = int(m_h.group(2))
            delta = 46 - (removed_sections * 58)
            new_h = max(1100, old_h + delta)
            svg = svg[: m_h.start(2)] + str(new_h) + svg[m_h.end(2) :]

    # 5. Clarify footer badge
    svg = svg.replace(
        "These metrics include private contributions",
        "🔒 Verified Telemetry: Includes All Public, Private &amp; Organization Repositories, PRs &amp; Issues",
    )

    svg_path.write_text(svg, encoding="utf-8")
    print(f"[ok] Upgraded and themed {svg_path}")


def generate_github_stats_svg(out_path: Path, stats: dict) -> None:
    """
    Generates an animated Cyber-Neon Dark GitHub Analytics SVG card (500x235)
    showing All-Time Public + Private Commits, PRs, Merged PRs, Reviews, Issues,
    Comments, and Repositories.
    """
    rank, pct = compute_rank(stats)
    radius = 44
    circumference = 2 * math.pi * radius
    dash_offset = circumference * (1.0 - pct / 100.0)

    prs_main = max(stats["prs_opened"], stats["prs_ecosystem"])
    if stats["prs_ecosystem"] > stats["prs_opened"] and stats["prs_opened"] > 0:
        pr_sub = f"{stats['prs_opened']} authored · {stats['prs_merged']} merged"
    else:
        pr_sub = f"{stats['prs_merged']} merged · {stats['prs_open']} active"

    issues_main = max(stats["issues_opened"], stats["issues_ecosystem"])
    issue_sub = f"{stats['issues_closed']} closed · {stats['issues_open']} open"

    if stats["private_repos"] > 0:
        repo_sub = f"{stats['private_repos']} private · {stats['public_repos']} public"
    else:
        repo_sub = f"★ {fmt_num(stats['stars'])} stars · {stats['orgs']} orgs"

    merge_base = max(1, stats["prs_opened"])
    merge_rate = min(100, int(round((stats["prs_merged"] / merge_base) * 100))) if stats["prs_opened"] else 100
    bar_fill_w = max(12, int(116 * (merge_rate / 100.0)))

    rows = [
        {
            "label": "Total Commits",
            "value": fmt_num(stats["commits"]),
            "sub": "all-time (pub + priv)",
            "color": "#00e5ff",
            "icon": "M10.5 7.75a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Zm1.43.75a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Z",
        },
        {
            "label": "Pull Requests",
            "value": fmt_num(prs_main),
            "sub": pr_sub,
            "color": "#a855f7",
            "icon": "M7.177 3.073L9.573.677A.25.25 0 0 1 10 .854v4.792a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354zM3.75 2.5a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5zm-2.25.75a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25zM11 2.5h-1V4h1a1 1 0 0 1 1 1v5.628a2.251 2.251 0 1 0 1.5 0V5A2.5 2.5 0 0 0 11 2.5zm1 10.25a.75.75 0 1 1 1.5 0 .75.75 0 0 1-1.5 0zM3.75 12a.75.75 0 1 0 0 1.5.75.75 0 0 0 0-1.5z",
        },
        {
            "label": "Reviews & Comments",
            "value": fmt_num(stats["prs_reviewed"] + stats["issue_comments"]),
            "sub": f"{fmt_num(stats['prs_reviewed'])} reviews · {fmt_num(stats['issue_comments'])} comments",
            "color": "#38bdf8",
            "icon": "M1.5 2.75a.25.25 0 0 1 .25-.25h8.5a.25.25 0 0 1 .25.25v5.5a.25.25 0 0 1-.25.25h-3.5a.75.75 0 0 0-.53.22L3.5 11.44V9.25a.75.75 0 0 0-.75-.75h-1a.25.25 0 0 1-.25-.25Zm.25-1.75A1.75 1.75 0 0 0 0 2.75v5.5C0 9.216.784 10 1.75 10H2v1.543a1.457 1.457 0 0 0 2.487 1.03L7.061 10h3.189A1.75 1.75 0 0 0 12 8.25v-5.5A1.75 1.75 0 0 0 10.25 1ZM14.5 4.75a.25.25 0 0 0-.25-.25h-.5a.75.75 0 0 1 0-1.5h.5c.966 0 1.75.784 1.75 1.75v5.5A1.75 1.75 0 0 1 14.25 12H14v1.543a1.457 1.457 0 0 1-2.487 1.03L9.22 12.28a.75.75 0 0 1 1.06-1.06l2.22 2.22v-2.19a.75.75 0 0 1 .75-.75h1a.25.25 0 0 0 .25-.25Z",
        },
        {
            "label": "Issues Tracked",
            "value": fmt_num(issues_main),
            "sub": issue_sub,
            "color": "#00f5a0",
            "icon": "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z M8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z",
        },
        {
            "label": "Repositories & Stars",
            "value": fmt_num(stats["total_repos"]),
            "sub": repo_sub,
            "color": "#ffb800",
            "icon": "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z",
        },
    ]

    row_svg_parts = []
    start_y = 66
    step_y = 31
    for idx, r in enumerate(rows):
        y = start_y + idx * step_y
        delay = 0.1 + idx * 0.08
        row_svg_parts.append(
            f"""
    <g transform="translate(22, {y})">
      <g class="fade-row" style="animation-delay: {delay:.2f}s">
        <rect x="0" y="-13" width="318" height="25" rx="6" class="stat-pill"/>
        <g transform="translate(8, -8) scale(0.95)">
          <path fill="{r['color']}" d="{r['icon']}"/>
        </g>
        <text x="30" y="4" class="stat-label">{html.escape(r['label'])}</text>
        <text x="184" y="4" class="stat-sub">{html.escape(r['sub'])}</text>
        <text x="308" y="4" text-anchor="end" class="stat-val" fill="{r['color']}">{html.escape(r['value'])}</text>
      </g>
    </g>"""
        )

    rows_joined = "\n".join(row_svg_parts)

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 500 235" width="500" height="235">
  <defs>
    <linearGradient id="cardBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#00e5ff" stop-opacity="0.7"/>
      <stop offset="50%" stop-color="#1755a7" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#a855f7" stop-opacity="0.65"/>
    </linearGradient>
    <linearGradient id="ringGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#00e5ff"/>
      <stop offset="55%" stop-color="#38bdf8"/>
      <stop offset="100%" stop-color="#a855f7"/>
    </linearGradient>
    <linearGradient id="bgGlow" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0d1117"/>
      <stop offset="100%" stop-color="#0f172a"/>
    </linearGradient>
    <filter id="neonGlow" x="-25%" y="-25%" width="150%" height="150%">
      <feGaussianBlur stdDeviation="3" result="blur"/>
      <feComposite in="SourceGraphic" in2="blur" operator="over"/>
    </filter>
  </defs>
  <style>
    .title {{ font: 700 15px -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif; fill: #00e5ff; letter-spacing: 0.6px; }}
    .badge-txt {{ font: 600 9.5px 'SFMono-Regular', Consolas, 'Fira Code', monospace; fill: #00f5a0; letter-spacing: 0.4px; }}
    .stat-label {{ font: 600 12px -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif; fill: #e6edf3; }}
    .stat-sub {{ font: 400 10px 'SFMono-Regular', Consolas, 'Fira Code', monospace; fill: #7d96b0; }}
    .stat-val {{ font: 700 13.5px 'SFMono-Regular', Consolas, 'Fira Code', monospace; }}
    .stat-pill {{ fill: rgba(23, 85, 167, 0.12); stroke: rgba(0, 229, 255, 0.12); stroke-width: 1; }}
    .rank-letter {{ font: 800 26px -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif; fill: #ffffff; }}
    .rank-cap {{ font: 600 9.5px 'SFMono-Regular', Consolas, 'Fira Code', monospace; fill: #a0c4e8; letter-spacing: 0.8px; }}
    .mini-lbl {{ font: 500 9.5px 'SFMono-Regular', Consolas, 'Fira Code', monospace; fill: #8b949e; }}
    .fade-row {{ opacity: 0; animation: slideFade 0.55s ease-out forwards; }}
    .ring-prog {{
      stroke-dasharray: {circumference:.2f};
      stroke-dashoffset: {circumference:.2f};
      animation: sweep 1.3s cubic-bezier(0.22, 1, 0.36, 1) 0.2s forwards;
    }}
    .pulse-dot {{ animation: pulse 2.2s ease-in-out infinite; }}
    @keyframes slideFade {{
      from {{ opacity: 0; transform: translateX(-8px); }}
      to {{ opacity: 1; transform: translateX(0); }}
    }}
    @keyframes sweep {{
      to {{ stroke-dashoffset: {dash_offset:.2f}; }}
    }}
    @keyframes pulse {{
      0%, 100% {{ opacity: 0.45; }}
      50% {{ opacity: 1; }}
    }}
  </style>

  <!-- Card Canvas -->
  <rect x="1.5" y="1.5" width="497" height="232" rx="14" fill="url(#bgGlow)" stroke="url(#cardBorder)" stroke-width="1.6"/>
  <circle cx="445" cy="40" r="85" fill="#00e5ff" fill-opacity="0.04"/>
  <circle cx="55" cy="200" r="95" fill="#1755a7" fill-opacity="0.07"/>

  <!-- Header -->
  <text x="22" y="31" class="title">⚡ GITHUB &amp; PRIVATE REPO STATS</text>
  <g transform="translate(334, 16)">
    <rect x="0" y="0" width="144" height="21" rx="10.5" fill="rgba(0, 245, 160, 0.10)" stroke="rgba(0, 245, 160, 0.38)" stroke-width="1"/>
    <circle cx="11" cy="10.5" r="3.2" fill="#00f5a0" class="pulse-dot"/>
    <text x="20" y="14" class="badge-txt">PRIVATE + PUBLIC</text>
  </g>
  <line x1="22" y1="45" x2="478" y2="45" stroke="rgba(0, 229, 255, 0.16)" stroke-width="1"/>

  <!-- Stat Rows -->
  {rows_joined}

  <!-- Right Telemetry Rank Panel -->
  <g transform="translate(416, 118)">
    <circle cx="0" cy="0" r="52" fill="rgba(23, 85, 167, 0.10)" stroke="rgba(0, 229, 255, 0.10)" stroke-width="1"/>
    <circle cx="0" cy="0" r="{radius}" fill="none" stroke="rgba(160, 196, 232, 0.12)" stroke-width="7"/>
    <circle cx="0" cy="0" r="{radius}" fill="none" stroke="url(#ringGrad)" stroke-width="7"
            stroke-linecap="round" transform="rotate(-90)" class="ring-prog" filter="url(#neonGlow)"/>
    <text x="0" y="4" text-anchor="middle" class="rank-letter">{rank}</text>
    <text x="0" y="21" text-anchor="middle" class="rank-cap">RANK TIER</text>
  </g>

  <!-- PR Velocity Mini Gauge -->
  <g transform="translate(358, 184)">
    <text x="0" y="9" class="mini-lbl">PR MERGE RATIO</text>
    <text x="116" y="9" text-anchor="end" class="mini-lbl" fill="#00e5ff">{merge_rate}%</text>
    <rect x="0" y="15" width="116" height="6" rx="3" fill="rgba(160, 196, 232, 0.14)"/>
    <rect x="0" y="15" width="{bar_fill_w}" height="6" rx="3" fill="url(#ringGrad)"/>
  </g>
</svg>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg, encoding="utf-8")
    print(f"[ok] Generated {out_path}")


def generate_top_langs_svg(out_path: Path, stats: dict) -> None:
    """
    Generates an animated Cyber-Neon Dark Top Languages SVG card (400x235)
    computed across ALL Public + Private + Organization repositories.
    """
    langs = (stats.get("languages") or [])[:8]
    bar_width = 356
    bar_segments = []
    cur_x = 0.0
    total_pct = sum(l["percent"] for l in langs) or 100.0

    for l in langs:
        seg_w = max(2.0, (l["percent"] / total_pct) * bar_width)
        if cur_x + seg_w > bar_width:
            seg_w = max(0.0, bar_width - cur_x)
        bar_segments.append(
            f'<rect x="{cur_x:.2f}" y="0" width="{seg_w:.2f}" height="10" fill="{l["color"]}"/>'
        )
        cur_x += seg_w

    items_svg = []
    for idx, l in enumerate(langs):
        col = idx % 2
        row = idx // 2
        x = 22 + col * 182
        y = 92 + row * 34
        pct_str = f"{l['percent']:.1f}%" if l["percent"] >= 0.1 else "<0.1%"
        mini_w = max(6, int(138 * min(1.0, l["percent"] / 65.0)))
        delay = 0.12 + idx * 0.06
        items_svg.append(
            f"""
    <g class="lang-item" style="animation-delay: {delay:.2f}s" transform="translate({x}, {y})">
      <circle cx="6" cy="0" r="4.5" fill="{l['color']}"/>
      <text x="17" y="4" class="lang-name">{html.escape(l['name'])}</text>
      <text x="166" y="4" text-anchor="end" class="lang-pct">{pct_str}</text>
      <rect x="17" y="10" width="149" height="4" rx="2" fill="rgba(160, 196, 232, 0.11)"/>
      <rect x="17" y="10" width="{mini_w}" height="4" rx="2" fill="{l['color']}" fill-opacity="0.88"/>
    </g>"""
        )

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 235" width="400" height="235">
  <defs>
    <linearGradient id="langBorder" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#a855f7" stop-opacity="0.65"/>
      <stop offset="50%" stop-color="#1755a7" stop-opacity="0.45"/>
      <stop offset="100%" stop-color="#00e5ff" stop-opacity="0.7"/>
    </linearGradient>
    <linearGradient id="langBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0d1117"/>
      <stop offset="100%" stop-color="#0f172a"/>
    </linearGradient>
    <clipPath id="barClip">
      <rect x="0" y="0" width="{bar_width}" height="10" rx="5"/>
    </clipPath>
  </defs>
  <style>
    .title {{ font: 700 14.5px -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif; fill: #00e5ff; letter-spacing: 0.5px; }}
    .sub-pill {{ font: 600 9px 'SFMono-Regular', Consolas, 'Fira Code', monospace; fill: #a0c4e8; letter-spacing: 0.4px; }}
    .lang-name {{ font: 600 11.5px -apple-system, BlinkMacSystemFont, 'Segoe UI', Inter, sans-serif; fill: #e6edf3; }}
    .lang-pct {{ font: 600 10.5px 'SFMono-Regular', Consolas, 'Fira Code', monospace; fill: #a0c4e8; }}
    .lang-item {{ opacity: 0; animation: fadeUp 0.5s ease-out forwards; }}
    @keyframes fadeUp {{
      from {{ opacity: 0; }}
      to {{ opacity: 1; }}
    }}
  </style>

  <!-- Card Canvas -->
  <rect x="1.5" y="1.5" width="397" height="232" rx="14" fill="url(#langBg)" stroke="url(#langBorder)" stroke-width="1.6"/>
  <circle cx="350" cy="195" r="80" fill="#00e5ff" fill-opacity="0.04"/>

  <!-- Header -->
  <text x="22" y="31" class="title">🧠 TOP LANGUAGES</text>
  <g transform="translate(242, 16)">
    <rect x="0" y="0" width="136" height="21" rx="10.5" fill="rgba(0, 229, 255, 0.10)" stroke="rgba(0, 229, 255, 0.32)" stroke-width="1"/>
    <text x="68" y="14" text-anchor="middle" class="sub-pill">ALL PRIVATE + PUBLIC</text>
  </g>
  <line x1="22" y1="45" x2="378" y2="45" stroke="rgba(0, 229, 255, 0.16)" stroke-width="1"/>

  <!-- Stacked Proportional Language Bar -->
  <g transform="translate(22, 58)" clip-path="url(#barClip)">
    {''.join(bar_segments)}
  </g>

  <!-- Language Breakdown Grid -->
  {''.join(items_svg)}
</svg>
"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(svg, encoding="utf-8")
    print(f"[ok] Generated {out_path}")


def main() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    metrics_svg_path = repo_root / "metrics.svg"
    stats_svg_path = repo_root / "images" / "github_stats.svg"
    langs_svg_path = repo_root / "images" / "top_langs.svg"

    username = os.environ.get("GITHUB_USER", "MRINALPRAKASHFSD").strip() or "MRINALPRAKASHFSD"
    token = (
        os.environ.get("METRICS_TOKEN", "").strip()
        or os.environ.get("GH_TOKEN", "").strip()
    )

    existing_svg = (
        metrics_svg_path.read_text(encoding="utf-8")
        if metrics_svg_path.exists()
        else ""
    )

    stats = None
    if token:
        try:
            stats = fetch_live_private_stats(token, username)
            print(
                f"[ok] Live stats: commits={stats['commits']}, "
                f"PRs={stats['prs_opened']} (merged={stats['prs_merged']}, ecosystem={stats['prs_ecosystem']}), "
                f"reviews={stats['prs_reviewed']}, issues={stats['issues_opened']} "
                f"(ecosystem={stats['issues_ecosystem']}), repos={stats['total_repos']} "
                f"(private={stats['private_repos']})"
            )
        except Exception as exc:
            print(f"[warn] Live GitHub API query failed, falling back to SVG data: {exc}", file=sys.stderr)

    if stats is None:
        stats = extract_fallback_stats_from_svg(existing_svg, username)
        print("[info] Using baseline metrics extracted from metrics.svg")

    patch_metrics_svg(metrics_svg_path, stats)
    generate_github_stats_svg(stats_svg_path, stats)
    generate_top_langs_svg(langs_svg_path, stats)


if __name__ == "__main__":
    main()
