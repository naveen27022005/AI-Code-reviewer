import os
import requests
from dotenv import load_dotenv

load_dotenv()

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.3-70b-versatile"


def generate_ai_review(filepath: str, analysis_results: dict) -> str:
    """Generate AI-based code review using Groq API."""

    # ✅ FIX: was "ANTHROPIC_API_KEY" in CI workflow — now consistently GROQ_API_KEY
    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return "AI review skipped — GROQ_API_KEY not set."

    # ✅ FIX: Send issue-focused snippets instead of raw file top (smarter context)
    issues_text = _format_issues(analysis_results)
    issue_snippets = _extract_issue_snippets(filepath, analysis_results)

    prompt = f"""
You are a senior software engineer and expert code reviewer.

File: {filepath}
Language: {analysis_results.get('language', 'unknown')}
Lines of Code: {analysis_results.get('lines_of_code', 'N/A')}

Static Analysis Findings:
- Total Issues: {len(analysis_results.get('issues', []))}
- Security Issues: {len(analysis_results.get('security_issues', []))}
- Maintainability Index: {analysis_results.get('maintainability_index', 'N/A')}

Detected Issues:
{issues_text}

Relevant Code Snippets (around issue lines):
{issue_snippets}

Give a structured response:
1. Overall Rating (1-10)
2. Critical Issues (must fix before merging)
3. Security Risks
4. Suggested Improvements
5. What's Done Well

Keep it concise and actionable. Max 600 words.
"""

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": "You are an expert code reviewer. Be direct, concise, and actionable."},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 800,
        "temperature": 0.3,
    }

    try:
        response = requests.post(
            GROQ_API_URL,
            headers=headers,
            json=payload,
            timeout=20
        )

        if response.status_code != 200:
            return f"Groq API error: {response.status_code} - {response.text}"

        data = response.json()
        return (
            data.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "No response from AI.")
        )

    except requests.exceptions.Timeout:
        return "AI review timeout — API took too long."
    except requests.exceptions.RequestException as e:
        return f"API request failed: {str(e)}"
    except Exception as e:
        return f"Unexpected AI error: {str(e)}"


def _extract_issue_snippets(filepath: str, analysis: dict) -> str:
    """
    ✅ FIX: Instead of sending raw file top 2000 chars (missing issues in large files),
    extract ±3 lines around each issue line for targeted context.
    """
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            lines = f.readlines()
    except Exception:
        return "(Could not read source file)"

    snippets = []
    seen_lines = set()

    all_issues = (
        analysis.get("issues", []) +
        analysis.get("security_issues", []) +
        analysis.get("pylint_issues", [])
    )

    for issue in all_issues[:10]:
        line_no = issue.get("line")
        if not line_no or line_no in seen_lines:
            continue
        seen_lines.add(line_no)

        start = max(0, line_no - 3)
        end = min(len(lines), line_no + 2)
        context = "".join(lines[start:end]).strip()
        snippets.append(f"[Line {line_no}]\n{context}")

    return "\n\n".join(snippets[:6]) if snippets else "No issue snippets available."


def _format_issues(analysis: dict) -> str:
    """Format issues cleanly without duplicates."""
    lines = []
    seen = set()

    for issue in analysis.get("issues", [])[:10]:
        key = (issue.get("line"), issue.get("message"))
        if key not in seen:
            seen.add(key)
            lines.append(f"[QUALITY] Line {issue.get('line')}: {issue.get('message')}")

    for issue in analysis.get("security_issues", [])[:10]:
        lines.append(f"[SECURITY] Line {issue.get('line')}: {issue.get('message')}")

    for func in analysis.get("complexity", []):
        if func.get("complexity", 0) > 10:
            lines.append(
                f"[COMPLEXITY] {func.get('name')} → complexity {func.get('complexity')}"
            )

    return "\n".join(lines) if lines else "No major issues detected."