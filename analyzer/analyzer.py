import os
from analyzer.python_analyzer import analyze_python, get_summary
from analyzer.js_analyzer import analyze_javascript
from analyzer.java_analyzer import analyze_java
from analyzer.ai_reviewer import generate_ai_review


LANGUAGE_MAP = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".ts": "javascript",
    ".java": "java",
}


def detect_language(filepath: str) -> str:
    ext = os.path.splitext(filepath)[1].lower()
    return LANGUAGE_MAP.get(ext, "unknown")


def analyze_file(filepath: str, use_ai: bool = True) -> dict:
    """Main entry point: analyze any supported file."""
    language = detect_language(filepath)

    if language == "python":
        analysis = analyze_python(filepath)
        summary = get_summary(analysis)
    elif language == "javascript":
        analysis = analyze_javascript(filepath)
        summary = {
            "total_issues": len(analysis.get("issues", [])),
            "security_issues": len(analysis.get("security_issues", [])),
            "lines_of_code": analysis.get("lines_of_code", 0),
        }
    elif language == "java":
        analysis = analyze_java(filepath)
        summary = {
            "total_issues": len(analysis.get("issues", [])),
            "security_issues": len(analysis.get("security_issues", [])),
            "lines_of_code": analysis.get("lines_of_code", 0),
        }
    else:
        return {"error": f"Unsupported language for file: {filepath}"}

    result = {
        "file": filepath,
        "language": language,
        "summary": summary,
        "details": analysis,
        "ai_review": None,
    }

    if use_ai:
        try:
            result["ai_review"] = generate_ai_review(filepath, analysis)
        except Exception as e:
            result["ai_review"] = f"AI review unavailable: {str(e)}"

    return result


def analyze_directory(directory: str, use_ai: bool = True) -> list:
    """Scan all supported files in a directory."""
    results = []
    supported_extensions = set(LANGUAGE_MAP.keys())

    for root, _, files in os.walk(directory):
        # Skip hidden and dependency folders
        if any(part.startswith('.') or part in ['node_modules', '__pycache__', 'venv']
               for part in root.split(os.sep)):
            continue
        for file in files:
            if os.path.splitext(file)[1].lower() in supported_extensions:
                filepath = os.path.join(root, file)
                results.append(analyze_file(filepath, use_ai))

    return results