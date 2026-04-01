import re


def analyze_java(filepath: str) -> dict:
    results = {
        "file": filepath,
        "language": "java",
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
        (re.compile(r'System\.out\.print'), "Use a logger instead of System.out.print"),
        (re.compile(r'e\.printStackTrace\(\)'), "Use a logger instead of printStackTrace"),
        (re.compile(r'catch\s*\(\s*Exception\s+'), "Avoid catching generic Exception"),
        (re.compile(r'public\s+\w+\s+\w+\s*\([^)]{80,}\)'), "Method has too many parameters"),
        (re.compile(r'\.equals\(""\)'), 'Use isEmpty() instead of .equals("")'),
    ]

    security_patterns = [
        (re.compile(r'Runtime\.getRuntime\(\)\.exec\(', re.IGNORECASE), "Runtime.exec() is dangerous"),
        (re.compile(r'MessageDigest\.getInstance\("MD5"\)', re.IGNORECASE), "MD5 is weak"),
        (re.compile(r'MessageDigest\.getInstance\("SHA-1"\)', re.IGNORECASE), "SHA1 is weak"),
        (re.compile(r'password\s*=\s*"[^"]+"', re.IGNORECASE), "Hardcoded password"),
        
        # ✅ Improved SQL Injection detection
        (re.compile(r'(Statement|PreparedStatement).*execute(Query|Update).*\+', re.IGNORECASE),
         "Possible SQL injection via string concatenation"),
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