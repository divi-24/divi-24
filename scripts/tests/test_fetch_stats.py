"""Protect saved profile data against API failures and changing response shapes."""
import copy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fetch_stats
from update_profile import snapshot_label


class FetchStatsTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(io.StringIO()))
        self.snapshot = json.loads(fetch_stats.CACHE.read_text())
        self.profile = self.snapshot["profiles"]

    def test_partial_failure_preserves_old_data_and_date(self):
        old = copy.deepcopy(self.snapshot["codechef"])
        old_date = old.get("refreshedAt", self.snapshot["refreshedAt"])
        failing = Mock(side_effect=ValueError("Changed markup"))
        fresh = {"totalSolved": 272}
        result = fetch_stats.refresh(self.snapshot, {
            "leetcode": lambda _: fresh, "codechef": failing,
        }, now="2027-01-02T03:17:00+00:00")
        self.assertEqual(result, 1)
        self.assertEqual(self.snapshot["codechef"]["data"], old["data"])
        self.assertEqual(self.snapshot["codechef"]["refreshedAt"], old_date)
        self.assertEqual(self.snapshot["leetcode"]["data"], fresh)
        self.assertEqual(snapshot_label(self.snapshot, "codechef"), f"CACHED / {old_date[:10]}")
        self.assertEqual(snapshot_label(self.snapshot, "leetcode"), "UPDATED / 2027-01-02")

    def test_total_failure_never_advances_success_date(self):
        old_date = self.snapshot["refreshedAt"]
        before = {name: copy.deepcopy(self.snapshot[name]["data"]) for name in fetch_stats.FETCHERS}
        fetchers = {name: Mock(side_effect=fetch_stats.requests.Timeout()) for name in before}
        self.assertEqual(fetch_stats.refresh(self.snapshot, fetchers), 0)
        self.assertEqual(self.snapshot["refreshedAt"], old_date)
        self.assertEqual(before, {name: self.snapshot[name]["data"] for name in before})

    def test_leetcode_requires_all_difficulties_and_consistent_total(self):
        def payload(counts):
            return {"matchedUser": {"submitStatsGlobal": {"acSubmissionNum": [
                {"difficulty": key, "count": value} for key, value in counts.items()]}}}
        counts = {"All": 0, "Easy": 0, "Medium": 0, "Hard": 0}
        parsed = fetch_stats.parse_leetcode(payload(counts), self.profile["leetcode"])
        self.assertEqual(parsed["totalSolved"], 0)
        with self.assertRaises(KeyError):
            fetch_stats.parse_leetcode(payload({"All": 0}), self.profile["leetcode"])
        with self.assertRaises(ValueError):
            fetch_stats.parse_leetcode(payload({**counts, "All": 3}), self.profile["leetcode"])

    def test_codechef_provisional_rating_and_missing_stats(self):
        html = '''<div class="rating-header"><div class="rating-number">1450?<a>i</a></div>
                  <small>(Highest Rating 1,450)</small><div class="rating-star"><span>★</span><span>★</span></div>
                  </div><h3>Total Problems Solved: 101</h3>'''
        result = fetch_stats.parse_codechef(html, self.profile["codechef"])
        self.assertEqual((result["currentRating"], result["highestRating"], result["totalProblemsSolved"]),
                         (1450, 1450, 101))
        with self.assertRaises(ValueError):
            fetch_stats.parse_codechef("<html>Checking your browser</html>", self.profile["codechef"])

    def test_github_calendar_zero_days_and_missing_tooltips(self):
        html = '''<h2>1
                  contribution
                  in the last year</h2>
                  <td class="ContributionCalendar-day" id="a" data-date="2026-12-30" data-level="0"></td>
                  <td class="ContributionCalendar-day" id="b" data-date="2026-12-31" data-level="1"></td>
                  <tool-tip for="a">No contributions on December 30th.</tool-tip>
                  <tool-tip for="b">1 contribution on December 31st.</tool-tip>'''
        total, days = fetch_stats.parse_github_calendar(html)
        self.assertEqual(total, 1)
        self.assertEqual([day["count"] for day in days], [0, 1])
        with self.assertRaises(ValueError):
            fetch_stats.parse_github_calendar(html.replace('for="a"', 'for="missing"'))

    def test_github_paginates_repositories_and_uses_graphql_calendar(self):
        repo = {"stargazers_count": 2, "forks_count": 1}
        calendar = {"user": {"contributionsCollection": {"contributionCalendar": {
            "totalContributions": 7, "weeks": [{"contributionDays": [
                {"date": "2026-12-31", "contributionCount": 7, "contributionLevel": "FOURTH_QUARTILE"}]}]}}}}
        responses = [Mock(), Mock(), Mock()]
        for response, data in zip(responses, [
            {"public_repos": 101, "followers": 47, "following": 115}, [repo] * 100, [repo],
        ]):
            response.json.return_value = data
        with patch.dict(fetch_stats.os.environ, {"GH_TOKEN": "test-token"}), \
                patch.object(fetch_stats, "get", side_effect=responses) as get, \
                patch.object(fetch_stats, "graphql", return_value=calendar):
            result = fetch_stats.fetch_github(self.profile["github"])
        self.assertEqual(result["totalStars"], 202)
        self.assertEqual(result["contributionCalendar"][0]["level"], 4)
        self.assertEqual(get.call_args_list[-1].kwargs["params"]["page"], 2)

    def test_codeforces_counts_unique_accepted_problems_across_pages(self):
        accepted = {"verdict": "OK", "problem": {"contestId": 12, "index": "A"}}
        rejected = {"verdict": "WRONG_ANSWER", "problem": {"contestId": 12, "index": "B"}}
        another = {"verdict": "OK", "problem": {"contestId": 13, "index": "A"}}
        replies = [Mock(), Mock(), Mock()]
        for reply, result in zip(replies, [[{}], [accepted] * 999 + [rejected], [another, accepted]]):
            reply.json.return_value = {"status": "OK", "result": result}
        with patch.object(fetch_stats, "get", side_effect=replies), patch.object(fetch_stats.time, "sleep"):
            result = fetch_stats.fetch_codeforces(self.profile["codeforces"])
        self.assertEqual(result["problemsSolved"], 2)
        self.assertEqual(result["rank"], "unrated")


if __name__ == "__main__":
    unittest.main()
