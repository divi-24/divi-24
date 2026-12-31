# Profile maintenance

The `Update profile` GitHub Actions workflow fetches public GitHub, LeetCode,
Codeforces, and CodeChef statistics, then regenerates the README and SVG panels.
It is scheduled daily at **08:47 IST / 03:17 UTC** and can also be started from
**Actions → Update profile → Run workflow**. GitHub may delay scheduled runs.

Commit and push `.github/workflows/profile.yml` and the accompanying scripts to
`main` to activate it. Changes to the profile configuration, scripts, or workflow
also trigger an update. The workflow uses GitHub's automatic `GITHUB_TOKEN` with
`contents: write`; no additional secrets are required. Repository rules must
permit this workflow to push to the default branch.

Each source has its own last-success date. If a source times out, is blocked, or
changes its response format, its old data stays visible and its card says
`CACHED` with the original date. Other sources still update. If all sources fail,
the workflow fails without publishing changes. The Actions summary reports which
sources updated and which used the cache.

LeetCode uses its public website's GraphQL endpoint; CodeChef uses its public
profile HTML. These interfaces can change, so a cached card or workflow warning
is the signal to inspect the corresponding fetcher. GitHub and Codeforces use
their APIs. Local GitHub fetching without a token uses the public contribution
calendar alongside the REST API.

To update locally:

```sh
python3 -m pip install -r scripts/requirements.txt
python3 scripts/fetch_stats.py
python3 scripts/update_profile.py
```

To change the text, projects, links, or toolkit, edit `profile.json` and run only
`python3 scripts/update_profile.py`. Rendering alone stays offline. Coding
usernames and profile URLs are configured in `assets/data/coding-profiles.json`.

Run the parser, pagination, and failure-handling checks with:

```sh
python3 -m unittest discover -s scripts/tests -v
```

Workflow reference: [GitHub scheduled events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
