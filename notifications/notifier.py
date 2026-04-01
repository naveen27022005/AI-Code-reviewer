import requests
import os
from dotenv import load_dotenv

load_dotenv()


def send_slack_notification(analysis_result: dict):
    """Send a Slack message with the review summary."""
    webhook_url = os.getenv("SLACK_WEBHOOK_URL")
    if not webhook_url:
        print("No SLACK_WEBHOOK_URL set — skipping notification")
        return

    summary = analysis_result.get("summary", {})
    filepath = analysis_result.get("file", "unknown")
    language = analysis_result.get("language", "unknown")
    ai_review = analysis_result.get("ai_review", "")

    # Determine severity emoji
    security = summary.get("security_issues", 0)
    total = summary.get("total_issues", 0)
    if security > 0:
        emoji = "🔴"
        severity = "CRITICAL"
    elif total > 10:
        emoji = "🟠"
        severity = "WARNING"
    else:
        emoji = "🟡"
        severity = "NOTICE"

    # Build Slack block message
    message = {
        "blocks": [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"{emoji} AI Code Review — {severity}"
                }
            },
            {
                "type": "section",
                "fields": [
                    {"type": "mrkdwn", "text": f"*File:*\n`{filepath}`"},
                    {"type": "mrkdwn", "text": f"*Language:*\n{language}"},
                    {"type": "mrkdwn", "text": f"*Total Issues:*\n{total}"},
                    {"type": "mrkdwn", "text": f"*Security Issues:*\n{security}"},
                    {"type": "mrkdwn", "text": f"*Lines of Code:*\n{summary.get('lines_of_code', 'N/A')}"},
                    {"type": "mrkdwn", "text": f"*Maintainability:*\n{summary.get('maintainability_index', 'N/A')}"},
                ]
            },
        ]
    }

    # Add a snippet of the AI review if available
    if ai_review:
        short_review = ai_review[:500] + "..." if len(ai_review) > 500 else ai_review
        message["blocks"].append({
            "type": "section",
            "text": {"type": "mrkdwn", "text": f"*AI Review:*\n{short_review}"}
        })

    try:
        response = requests.post(webhook_url, json=message, timeout=10)
        response.raise_for_status()
        print("Slack notification sent.")
    except requests.RequestException as e:
        print(f"Failed to send Slack notification: {e}")