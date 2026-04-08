import re


def analyze_javascript(filepath: str) -> dict:
    results = {
        "file": filepath,
        "language": "javascript",
        "issues": [],
        "security_issues": [],
        "lines_of_code": 0,
    }

    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            source = f.read()
        lines = source.splitlines()
        results["lines_of_code"] = len(lines)
    except Exception as e:
        results["error"] = f"File read error: {str(e)}"
        return results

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
        (re.compile(r'password\s*=\s*["\'].+["\']', re.IGNORECASE), "Hardcoded password detected"),
        (re.compile(r'dangerouslySetInnerHTML', re.IGNORECASE), "dangerouslySetInnerHTML is risky"),
    ]

    for i, line in enumerate(lines, 1):
        for pattern, message in quality_patterns:
            if pattern.search(line):
                results["issues"].append({"line": i, "message": message, "code": line.strip()})
        for pattern, message in security_patterns:
            if pattern.search(line):
                results["security_issues"].append({"line": i, "message": message, "code": line.strip()})

    return results