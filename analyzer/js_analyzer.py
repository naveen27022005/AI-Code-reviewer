import re


def analyze_javascript(filepath: str) -> dict:
    """Basic JS static analysis without external tools."""
    results = {
        "file": filepath,
        "language": "javascript",
        "issues": [],
        "security_issues": [],
        "lines_of_code": 0,
    }

    # --- Safe file reading ---
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            source = f.read()
        lines = source.splitlines()
        results["lines_of_code"] = len(lines)
    except Exception as e:
        results["error"] = f"File read error: {str(e)}"
        return results

    # --- Precompiled patterns (FASTER) ---
    quality_patterns = [
        (re.compile(r'\bvar\b'), "Prefer 'let' or 'const' over 'var'"),
        (re.compile(r'==(?!=)'), "Use '===' instead of '=='"),
        (re.compile(r'!=(?!=)'), "Use '!==' instead of '!='"),
        (re.compile(r'console\.log\('), "Remove console.log() before production"),
        (re.compile(r'debugger;'), "Remove debugger statement"),
        (re.compile(r'alert\('), "Avoid alert() in production"),
    ]

    security_patterns = [
        (re.compile(r'eval\s*\(', re.IGNORECASE), "eval() can lead to XSS"),
        (re.compile(r'innerHTML\s*=', re.IGNORECASE), "innerHTML can cause XSS"),
        (re.compile(r'document\.write\(', re.IGNORECASE), "document.write() is unsafe"),
        (re.compile(r'password\s*=\s*["\'].+["\']', re.IGNORECASE), "Hardcoded password"),
        (re.compile(r'dangerouslySetInnerHTML', re.IGNORECASE), "dangerouslySetInnerHTML is risky"),
    ]

    # --- Analyze lines ---
    for i, line in enumerate(lines, 1):

        # Quality issues
        for pattern, message in quality_patterns:
            if pattern.search(line):
                results["issues"].append({
                    "line": i,
                    "message": message,
                    "code": line.strip()
                })

        # Security issues
        for pattern, message in security_patterns:
            if pattern.search(line):
                results["security_issues"].append({
                    "line": i,
                    "message": message,
                    "code": line.strip()
                })

    return results