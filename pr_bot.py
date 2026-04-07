"""
pr_bot.py — GitHub PR Review Bot
---------------------------------
When triggered by a PR event, this bot:
1. Fetches changed files in the PR via GitHub API
2. Runs full static + AI analysis on each file
3. Posts inline review comments on the exact lines with issues
4. Posts a summary review comment with overall score
5. Approves the PR if clean, requests changes if critical issues found

Required env vars:
  GITHUB_TOKEN       — Personal Access Token or Actions GITHUB_TOKEN
  GROQ_API_KEY       — For AI review generation
  SLACK_WEBHOOK_URL  — Optional, for Slack notifications

Usage (local):
  python pr_bot.py --repo owner/repo --pr 42

Usage (GitHub Actions):
  Triggered automatically via workflow (see .github/workflows/pr-review.yml)
"""

import os
import sys
import json
import argparse
import requests
import tempfile
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

GITHUB_API = "https://api.github.com"
SUPPORTED_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".java"}


class GitHubPRBot:
    def __init__(self, repo: str, pr_number: int):
        self.repo = repo          # "owner/repo"
        self.pr_number = pr_number
        self.token = os.getenv("GITHUB_TOKEN")
        if not self.token:
            raise ValueError("GITHUB_TOKEN env var is required")

        self.headers = {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        self.review_comments = []   # inline comments on specific lines
        self.summary_lines = []     # overall PR summary text
        self.total_issues = 0
        self.total_security = 0
        self.files_reviewed = 0

    # ─── GitHub API helpers ───────────────────────────────────────────────────

    def get_pr_files(self) -> list:
        """Fetch list of files changed in this PR."""
        url = f"{GITHUB_API}/repos/{self.repo}/pulls/{self.pr_number}/files"
        resp = requests.get(url, headers=self.headers, timeout=15)
        resp.raise_for_status()
        return resp.json()

    def get_file_content(self, raw_url: str) -> str:
        """Download raw file content from GitHub."""
        resp = requests.get(raw_url, headers=self.headers, timeout=15)
        resp.raise_for_status()
        return resp.text

    def get_pr_head_sha(self) -> str:
        """Get the HEAD commit SHA of the PR (required for review comments)."""
        url = f"{GITHUB_API}/repos/{self.repo}/pulls/{self.pr_number}"
        resp = requests.get(url, headers=self.headers, timeout=15)
        resp.raise_for_status()
        return resp.json()["head"]["sha"]

    def post_review(self, commit_sha: str, event: str):
        """
        Post a full review to the PR.
        event = "APPROVE" | "REQUEST_CHANGES" | "COMMENT"
        """
        body = self._build_summary_body()
        payload = {
            "commit_id": commit_sha,
            "body": body,
            "event": event,
            "comments": self.review_comments,
        }
        url = f"{GITHUB_API}/repos/{self.repo}/pulls/{self.pr_number}/reviews"
        resp = requests.post(url, headers=self.headers, json=payload, timeout=15)

        if resp.status_code not in (200, 201):
            print(f"❌ Failed to post review: {resp.status_code} — {resp.text}")
        else:
            print(f"✅ Review posted ({event}) to PR #{self.pr_number}")

    # ─── Analysis ────────────────────────────────────────────────────────────

    def analyze_pr(self):
        """Main entry: analyze all changed files and post review."""
        # Import here so this module works standalone
        from analyzer.analyzer import analyze_file

        print(f"\n🔍 Analyzing PR #{self.pr_number} in {self.repo}...")
        commit_sha = self.get_pr_head_sha()
        pr_files = self.get_pr_files()

        reviewable = [
            f for f in pr_files
            if Path(f["filename"]).suffix.lower() in SUPPORTED_EXTENSIONS
            and f.get("status") != "removed"
        ]

        if not reviewable:
            print("ℹ️  No supported files changed — skipping review.")
            self._post_no_files_comment(commit_sha)
            return 0

        print(f"📂 Found {len(reviewable)} file(s) to review\n")

        for pr_file in reviewable:
            filename = pr_file["filename"]
            raw_url = pr_file.get("raw_url") or pr_file.get("contents_url")
            patch = pr_file.get("patch", "")

            print(f"  Analyzing: {filename}")

            # Download the file to a temp location for the analyzer
            try:
                content = self.get_file_content(pr_file["raw_url"])
            except Exception as e:
                print(f"    ⚠️  Could not fetch {filename}: {e}")
                continue

            with tempfile.NamedTemporaryFile(
                mode="w",
                suffix=Path(filename).suffix,
                delete=False,
                encoding="utf-8"
            ) as tmp:
                tmp.write(content)
                tmp_path = tmp.name

            try:
                result = analyze_file(tmp_path, use_ai=True)
                result["file"] = filename   # restore original name in output
            finally:
                os.unlink(tmp_path)

            self._process_file_result(filename, result, patch)
            self.files_reviewed += 1

        # Decide review outcome
        event = "REQUEST_CHANGES" if self.total_security > 0 else (
            "COMMENT" if self.total_issues > 0 else "APPROVE"
        )
        self.post_review(commit_sha, event)

        # Slack notification if needed
        if self.total_security > 0:
            self._send_slack_alert()

        return 1 if self.total_security > 0 else 0

    def _process_file_result(self, filename: str, result: dict, patch: str):
        """Convert analysis result into GitHub review comments."""
        summary = result.get("summary", {})
        details = result.get("details", {})
        ai_review = result.get("ai_review", "")

        q = summary.get("total_issues", 0)
        s = summary.get("security_issues", 0)
        self.total_issues += q
        self.total_security += s

        # Build per-file summary for the review body
        status_icon = "🔴" if s > 0 else ("🟡" if q > 0 else "🟢")
        self.summary_lines.append(
            f"{status_icon} **`{filename}`** — "
            f"{q} quality issue(s), {s} security issue(s), "
            f"{summary.get('lines_of_code', 0)} lines"
        )

        # Add AI review under the file entry
        if ai_review and not ai_review.startswith("AI review"):
            self.summary_lines.append(
                f"\n<details><summary>🤖 AI Review for <code>{filename}</code></summary>\n\n"
                f"{ai_review}\n\n</details>\n"
            )

        # Map patch lines → actual file line numbers for inline comments
        patch_line_map = _parse_patch_line_map(patch)

        all_issues = (
            [{"kind": "SECURITY", "issue": i} for i in details.get("security_issues", [])] +
            [{"kind": "QUALITY", "issue": i} for i in details.get("issues", [])[:15]]
        )

        for item in all_issues:
            line_no = item["issue"].get("line")
            message = item["issue"].get("message", "")
            kind = item["kind"]

            # Only post inline comments if line is in the PR diff
            if line_no and line_no in patch_line_map:
                emoji = "🚨" if kind == "SECURITY" else "⚠️"
                self.review_comments.append({
                    "path": filename,
                    "line": line_no,
                    "side": "RIGHT",
                    "body": f"{emoji} **[{kind}]** {message}",
                })
            # else: it'll appear in the summary anyway

    def _build_summary_body(self) -> str:
        """Build the markdown body for the overall PR review comment."""
        total_icon = "🔴" if self.total_security > 0 else (
            "🟡" if self.total_issues > 0 else "🟢"
        )
        verdict = (
            "❌ **Changes requested** — critical security issues found."
            if self.total_security > 0
            else (
                "⚠️ **Review suggested** — quality issues detected."
                if self.total_issues > 0
                else "✅ **Approved** — no issues detected."
            )
        )

        lines = [
            f"## {total_icon} AI Code Review — PR #{self.pr_number}",
            "",
            verdict,
            "",
            f"| Metric | Value |",
            f"|--------|-------|",
            f"| Files reviewed | {self.files_reviewed} |",
            f"| Total quality issues | {self.total_issues} |",
            f"| Security issues | {self.total_security} |",
            "",
            "### Per-file Results",
            "",
            *self.summary_lines,
            "",
            "---",
            "*Powered by AI Code Review Bot · Static analysis + Groq LLaMA-3.3*",
        ]
        return "\n".join(lines)

    def _post_no_files_comment(self, commit_sha: str):
        payload = {
            "commit_id": commit_sha,
            "body": "## 🤖 AI Code Review\n\nNo supported files changed in this PR (.py, .js, .ts, .java). Skipping review.",
            "event": "COMMENT",
            "comments": [],
        }
        url = f"{GITHUB_API}/repos/{self.repo}/pulls/{self.pr_number}/reviews"
        requests.post(url, headers=self.headers, json=payload, timeout=15)

    def _send_slack_alert(self):
        from notifications.notifier import send_slack_notification
        send_slack_notification({
            "file": f"PR #{self.pr_number} in {self.repo}",
            "language": "multiple",
            "summary": {
                "total_issues": self.total_issues,
                "security_issues": self.total_security,
            },
            "ai_review": f"PR #{self.pr_number} has {self.total_security} security issue(s). Review required.",
        })


# ─── Patch parser ─────────────────────────────────────────────────────────────

def _parse_patch_line_map(patch: str) -> set:
    """
    Parse a git unified diff patch and return the set of NEW file line numbers
    that appear in the diff (i.e., lines you can comment on in a PR review).
    """
    if not patch:
        return set()

    lines_in_diff = set()
    current_line = 0

    for line in patch.splitlines():
        if line.startswith("@@"):
            # e.g. @@ -10,6 +12,8 @@ def foo():
            # Extract the new file start line from +start,count
            import re
            match = re.search(r"\+(\d+)", line)
            if match:
                current_line = int(match.group(1)) - 1
        elif line.startswith("+") and not line.startswith("+++"):
            current_line += 1
            lines_in_diff.add(current_line)
        elif not line.startswith("-"):
            current_line += 1

    return lines_in_diff


# ─── CLI entry ────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="AI Code Review PR Bot")
    parser.add_argument("--repo", required=True, help="owner/repo")
    parser.add_argument("--pr", type=int, required=True, help="PR number")
    args = parser.parse_args()

    bot = GitHubPRBot(repo=args.repo, pr_number=args.pr)
    exit_code = bot.analyze_pr()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()