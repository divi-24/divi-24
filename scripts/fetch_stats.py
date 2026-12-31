#!/usr/bin/env python3
"""Refresh public coding stats, retaining each source's last good snapshot."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import time

from bs4 import BeautifulSoup
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "assets/data/coding-profiles.json"


def session():
    client = requests.Session()
    client.headers["User-Agent"] = "divi-24-profile/1.0"
    client.mount("https://", HTTPAdapter(max_retries=Retry(
        total=2, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "POST"], respect_retry_after_header=False)))
    return client


def get(client, url, **kwargs):
    response = client.get(url, timeout=(10, 30), **kwargs)
    response.raise_for_status()
    return response


def graphql(client, url, query, variables, **kwargs):
    response = client.post(url, json={"query": query, "variables": variables},
                           timeout=(10, 30), **kwargs)
    response.raise_for_status()
    payload = response.json()
    if payload.get("errors") or not payload.get("data"):
        raise ValueError("GraphQL response is incomplete")
    return payload["data"]


def integer(value):
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError("Expected a nonnegative integer")
    return value


def parse_github_calendar(html):
    soup = BeautifulSoup(html, "html.parser")
    tips = {tip.get("for"): tip.get_text(" ", strip=True) for tip in soup.select("tool-tip")}
    days = []
    for cell in soup.select(".ContributionCalendar-day[data-date]"):
        tip = tips.get(cell.get("id"), "")
        match = re.match(r"([\d,]+) contributions?\b", tip)
        if match:
            count = int(match[1].replace(",", ""))
        elif tip.startswith("No contributions"):
            count = 0
        else:
            raise ValueError("Contribution count missing")
        days.append({"date": cell["data-date"], "count": count, "level": int(cell["data-level"])})
    match = re.search(r"([\d,]+)\s+contributions?\s+in the last year", soup.get_text(" ", strip=True))
    if not days or not match:
        raise ValueError("Contribution calendar missing")
    return int(match[1].replace(",", "")), sorted(days, key=lambda day: day["date"])


def fetch_github(profile):
    with session() as client:
        token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        user = profile["username"]
        account = get(client, f"https://api.github.com/users/{user}", headers=headers).json()
        # Paginate all owned public repositories so stars aren't capped at 100 repos.
        repos, page = [], 1
        while True:
            batch = get(client, f"https://api.github.com/users/{user}/repos", headers=headers,
                        params={"type": "owner", "per_page": 100, "page": page}).json()
            if not isinstance(batch, list):
                raise ValueError("Repositories missing")
            repos.extend(batch)
            if len(batch) < 100:
                break
            page += 1
        if token:
            result = graphql(client, "https://api.github.com/graphql", """
                query($login:String!){user(login:$login){contributionsCollection{
                  contributionCalendar{totalContributions weeks{contributionDays{
                    date contributionCount contributionLevel
                  }}}
                }}}
            """, {"login": user}, headers=headers)
            calendar = result["user"]["contributionsCollection"]["contributionCalendar"]
            levels = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
                      "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
            days = [{"date": day["date"], "count": integer(day["contributionCount"]),
                     "level": levels[day["contributionLevel"]]}
                    for week in calendar["weeks"] for day in week["contributionDays"]]
            total = integer(calendar["totalContributions"])
        else:
            total, days = parse_github_calendar(get(
                client, f"https://github.com/users/{user}/contributions").text)
        if not days:
            raise ValueError("Empty contribution calendar")
        return {**profile, "publicRepos": integer(account["public_repos"]),
                "followers": integer(account["followers"]), "following": integer(account["following"]),
                "totalStars": sum(integer(repo["stargazers_count"]) for repo in repos),
                "totalForks": sum(integer(repo["forks_count"]) for repo in repos),
                "contributionsLastYear": total, "contributionCalendar": days}


def parse_leetcode(payload, profile):
    user = payload["matchedUser"]
    counts = {item["difficulty"]: integer(item["count"])
              for item in user["submitStatsGlobal"]["acSubmissionNum"]}
    if counts["All"] != sum(counts[key] for key in ["Easy", "Medium", "Hard"]):
        raise ValueError("Inconsistent solved counts")
    return {**profile, "totalSolved": counts["All"], "easySolved": counts["Easy"],
            "mediumSolved": counts["Medium"], "hardSolved": counts["Hard"]}


def fetch_leetcode(profile):
    with session() as client:
        payload = graphql(client, "https://leetcode.com/graphql/", """
            query($username:String!){matchedUser(username:$username){
              submitStatsGlobal{acSubmissionNum{difficulty count}}
            }}
        """, {"username": profile["username"]}, headers={"Referer": "https://leetcode.com/"})
        return parse_leetcode(payload, profile)


def accepted_problems(submissions):
    return {(item["problem"].get("contestId", item["problem"].get("problemsetName", "")),
             item["problem"]["index"])
            for item in submissions if item.get("verdict") == "OK"}


def fetch_codeforces(profile):
    with session() as client:
        def api(method, **params):
            payload = get(client, f"https://codeforces.com/api/{method}", params=params).json()
            if payload.get("status") != "OK":
                raise ValueError("Codeforces API error")
            return payload["result"]

        user = api("user.info", handles=profile["username"])[0]
        solved, start = set(), 1
        while True:
            time.sleep(2.1)  # Codeforces permits at most one request every two seconds.
            batch = api("user.status", handle=profile["username"], **{"from": start, "count": 1000})
            solved.update(accepted_problems(batch))
            if len(batch) < 1000:
                break
            start += len(batch)
        return {**profile, "rating": integer(user.get("rating", 0)),
                "maxRating": integer(user.get("maxRating", 0)), "rank": user.get("rank", "unrated"),
                "maxRank": user.get("maxRank", "unrated"), "problemsSolved": len(solved)}


def parse_codechef(html, profile):
    soup = BeautifulSoup(html, "html.parser")
    rating = soup.select_one(".rating-number")
    header = soup.select_one(".rating-header")
    if rating is None or header is None:
        raise ValueError("CodeChef rating missing")
    current = re.match(r"\s*([\d,]+)", rating.get_text(" ", strip=True))
    highest = re.search(r"Highest Rating\s*([\d,]+)", header.get_text(" ", strip=True))
    solved = re.search(r"Total Problems Solved\s*:\s*([\d,]+)", soup.get_text(" ", strip=True))
    if not all([current, highest, solved]):
        raise ValueError("CodeChef profile is incomplete")
    return {**profile, "currentRating": int(current[1].replace(",", "")),
            "highestRating": int(highest[1].replace(",", "")),
            "totalProblemsSolved": int(solved[1].replace(",", "")),
            "stars": len(header.select(".rating-star span"))}


def fetch_codechef(profile):
    with session() as client:
        return parse_codechef(get(client, profile["url"]).text, profile)


FETCHERS = {"github": fetch_github, "leetcode": fetch_leetcode,
            "codeforces": fetch_codeforces, "codechef": fetch_codechef}


def refresh(snapshot, fetchers=None, now=None):
    """Failures retain both the source's data and its actual last-success date."""
    fetchers = FETCHERS if fetchers is None else fetchers
    now = now or datetime.now(timezone.utc).isoformat(timespec="seconds")
    success = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {name: pool.submit(fetcher, snapshot["profiles"][name])
                   for name, fetcher in fetchers.items()}
        for name, future in futures.items():
            entry = snapshot[name]
            entry.setdefault("refreshedAt", snapshot["refreshedAt"])
            entry["attemptedAt"] = now
            try:
                data = future.result()
                if not isinstance(data, dict) or not data:
                    raise ValueError("Empty profile")
                entry.update(data=data, error=None, refreshedAt=now)
                success += 1
                print(f"{name}: refreshed")
            except (requests.RequestException, ValueError, KeyError, TypeError, IndexError) as exc:
                # Avoid logging response bodies or authentication headers.
                code = getattr(getattr(exc, "response", None), "status_code", None)
                entry["error"] = f"HTTP {code}" if code is not None else type(exc).__name__
                print(f"::warning::{name}: {entry['error']}; retaining snapshot from {entry['refreshedAt'][:10]}")
    snapshot["attemptedAt"] = now
    if success:
        snapshot["refreshedAt"] = now
    return success


def main():
    snapshot = json.loads(CACHE.read_text())
    success = refresh(snapshot)
    temporary = CACHE.with_suffix(".tmp")
    temporary.write_text(json.dumps(snapshot, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(CACHE)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        lines = ["### Coding profile refresh", "", "| Platform | Status | Last success |",
                 "| --- | --- | --- |"]
        for name in FETCHERS:
            entry = snapshot[name]
            status = "Updated" if entry["error"] is None else f"Cached ({entry['error']})"
            lines.append(f"| {name} | {status} | {entry['refreshedAt'][:10]} |")
        with open(summary, "a") as output:
            output.write("\n".join(lines) + "\n")
    if not success:
        raise SystemExit("All sources failed; previous profile data retained.")


if __name__ == "__main__":
    main()
