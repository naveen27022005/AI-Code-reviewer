import sys
import json
import os
from analyzer.analyzer import analyze_file
from notifications.notifier import send_slack_notification

def main():
    if len(sys.argv) < 2:
        print("Usage: python ci_runner.py <changed_files.txt>")
        sys.exit(1)

    changed_files_path = sys.argv[1]

    try:
        with open(changed_files_path, "r") as f:
            files = [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        print(f"File list not found: {changed_files_path}")
        sys.exit(1)

    supported_extensions = {".py", ".js", ".jsx", ".ts", ".java"}
    files_to_review = [
        f for f in files
        if os.path.exists(f) and os.path.splitext(f)[1].lower() in supported_extensions
    ]

    if not files_to_review:
        print("No supported files changed. Skipping review.")
        sys.exit(0)

    print(f"Reviewing {len(files_to_review)} file(s)...")

    all_results = []
    has_critical = False

    for filepath in files_to_review:
        print(f"  Analyzing: {filepath}")
        result = analyze_file(filepath, use_ai=True)
        all_results.append(result)

        security_issues = result.get("summary", {}).get("security_issues", 0)
        if security_issues > 0:
            has_critical = True
            send_slack_notification(result)

        print(f"    Issues: {result.get('summary', {}).get('total_issues', 0)}, "
              f"Security: {security_issues}")

    # Save report
    with open("review_report.json", "w") as f:
        json.dump(all_results, f, indent=2)

    print(f"\nReview complete. Report saved to review_report.json")

    # Fail the CI pipeline if critical security issues found
    if has_critical:
        print("⛔ Critical security issues detected! Review required before merging.")
        sys.exit(1)
    else:
        print("✅ Code review passed.")
        sys.exit(0)


if __name__ == "__main__":
    main()