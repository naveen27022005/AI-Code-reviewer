import subprocess
import json
import re
from radon.complexity import cc_visit
from radon.metrics import mi_visit


def analyze_python(filepath: str) -> dict:
    """Run full static analysis on a Python file."""
    results = {
        "file": filepath,
        "language": "python",
        "issues": [],   # ✅ unified issues
        "pylint_issues": [],
        "complexity": [],
        "maintainability_index": None,
        "security_issues": [],
        "lines_of_code": 0,
    }

    # --- Read source safely ---
    try:
        with open(filepath, "r", encoding="utf-8", errors="ignore") as f:
            source = f.read()
        lines = source.splitlines()
        results["lines_of_code"] = len(lines)
    except Exception as e:
        results["error"] = f"File read error: {str(e)}"
        return results

    # --- Pylint Analysis ---
    try:
        proc = subprocess.run(
            ["pylint", filepath, "--output-format=json", "--disable=C0114,C0115,C0116"],
            capture_output=True,
            text=True,
            timeout=15  # ✅ prevent hanging
        )

        if proc.stdout.strip():
            try:
                issues = json.loads(proc.stdout)
                for i in issues:
                    issue = {
                        "line": i.get("line"),
                        "message": i.get("message"),
                        "symbol": i.get("symbol"),
                        "type": i.get("type"),
                    }
                    results["pylint_issues"].append(issue)
                    results["issues"].append(issue)  # ✅ unified
            except json.JSONDecodeError:
                results["pylint_error"] = "Invalid JSON from pylint"

    except FileNotFoundError:
        results["pylint_error"] = "pylint not installed"
    except subprocess.TimeoutExpired:
        results["pylint_error"] = "pylint timeout"
    except Exception as e:
        results["pylint_error"] = str(e)

    # --- Cyclomatic Complexity ---
    try:
        blocks = cc_visit(source)
        results["complexity"] = [
            {
                "name": block.name,
                "complexity": block.complexity,
                "rank": block.rank,
                "lineno": block.lineno,
            }
            for block in blocks
        ]
    except Exception as e:
        results["complexity_error"] = str(e)

    # --- Maintainability Index ---
    try:
        mi = mi_visit(source, multi=True)
        results["maintainability_index"] = round(mi, 2)
    except Exception:
        pass

    # --- Security Checks (Optimized) ---
    security_patterns = [
        (re.compile(r'eval\s*\(', re.IGNORECASE), "Use of eval() is dangerous"),
        (re.compile(r'exec\s*\(', re.IGNORECASE), "Use of exec() is dangerous"),
        (re.compile(r'pickle\.loads\s*\(', re.IGNORECASE), "pickle.loads can lead to RCE"),
        (re.compile(r'subprocess\..*shell=True', re.IGNORECASE), "shell=True is risky"),
        (re.compile(r'os\.system\s*\(', re.IGNORECASE), "os.system() is unsafe"),
        (re.compile(r'hashlib\.md5\s*\(', re.IGNORECASE), "MD5 is weak"),
        (re.compile(r'hashlib\.sha1\s*\(', re.IGNORECASE), "SHA1 is weak"),
        (re.compile(r'password\s*=\s*["\'].+["\']', re.IGNORECASE), "Hardcoded password"),
        (re.compile(r'secret\s*=\s*["\'].+["\']', re.IGNORECASE), "Hardcoded secret"),
        (re.compile(r'DEBUG\s*=\s*True', re.IGNORECASE), "Debug mode enabled"),
    ]

    for i, line in enumerate(lines, 1):
        for pattern, message in security_patterns:
            if pattern.search(line):
                results["security_issues"].append({
                    "line": i,
                    "message": message,
                    "code": line.strip()
                })

    return results


def get_summary(analysis: dict) -> dict:
    """Produce a high-level summary from analysis results."""
    high_complexity = [
        c for c in analysis.get("complexity", [])
        if c.get("complexity", 0) > 10
    ]

    return {
        "total_issues": len(analysis.get("issues", [])),  # ✅ fixed
        "security_issues": len(analysis.get("security_issues", [])),
        "high_complexity_functions": len(high_complexity),
        "maintainability_index": analysis.get("maintainability_index"),
        "lines_of_code": analysis.get("lines_of_code", 0),
    }