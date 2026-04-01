import os
import requests
from dotenv import load_dotenv

load_dotenv()

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "llama-3.3-70b-versatile"


def generate_ai_review(filepath: str, analysis_results: dict) -> str:
    """Generate AI-based code review using Groq API."""

    api_key = os.getenv("GROQ_API_KEY")
    if not api_key:
        return "AI review skipped — GROQ_API_KEY not set."

    # --- Safe file read ---
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            source_code = f.read()
    except Exception:
        source_code = "(Could not read source file)"

    # --- Limit code size (IMPORTANT) ---
    source_code = source_code[:2000]

    issues_text = _format_issues(analysis_results)

    prompt = f"""
You are a senior software engineer and expert code reviewer.

File: {filepath}
Language: {analysis_results.get('language', 'unknown')}
Lines of Code: {analysis_results.get('lines_of_code', 'N/A')}

Code:
{source_code}

Findings:
- Total Issues: {len(analysis_results.get('issues', []))}
- Security Issues: {len(analysis_results.get('security_issues', []))}
- Maintainability Index: {analysis_results.get('maintainability_index', 'N/A')}

Details:
{issues_text}

Give a structured response:
1. Overall Rating
2. Critical Issues
3. Security Risks
4. Improvements
5. Positives

Keep it concise and actionable.
"""

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    payload = {
        "model": GROQ_MODEL,
        "messages": [
            {"role": "system", "content": "You are an expert code reviewer."},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 800,
        "temperature": 0.3,
    }

    # --- API Call with retry ---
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
                f"[COMPLEXITY] {func.get('name')} → {func.get('complexity')}"
            )

    return "\n".join(lines) if lines else "No major issues detected."