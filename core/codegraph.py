"""Lightweight code graph module for project structure understanding.

Provides import graph analysis for Python projects:
- Scan .py files for import statements using AST
- Build a dependency graph (who imports whom)
- Query references and dependencies for a file
- Locate files related to error tracebacks
"""

from __future__ import annotations

import ast
import json
import logging
import re
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

# File extensions to scan
_SCAN_EXTENSIONS = {".py", ".js", ".ts", ".jsx", ".tsx", ".java", ".go", ".rs"}

# Directories to skip
_SKIP_DIRS = {
    ".git", ".moyun-agent", "__pycache__", ".venv", "venv",
    "node_modules", ".pytest_cache", ".ruff_cache", "dist",
    "build", ".idea", ".vscode", ".next", "target",
}


def scan_file_imports(file_path: Path) -> list[str]:
    """Parse a single file and extract import targets.

    For Python: uses AST to extract import/from-import module names.
    For JS/TS: uses regex to extract import paths.
    Returns a list of module/path strings.
    """
    ext = file_path.suffix.lower()

    if ext == ".py":
        return _scan_python_imports(file_path)
    elif ext in (".js", ".ts", ".jsx", ".tsx"):
        return _scan_js_imports(file_path)
    else:
        return []


def _scan_python_imports(file_path: Path) -> list[str]:
    """Extract Python imports using AST."""
    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source, filename=str(file_path))
    except (SyntaxError, UnicodeDecodeError):
        return []

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)
    return imports


def _scan_js_imports(file_path: Path) -> list[str]:
    """Extract JS/TS imports using regex (no AST parser needed)."""
    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return []

    imports = []
    # Match: import ... from "path" / require("path") / import("path")
    patterns = [
        r'''import\s+.*?from\s+['"]([^'"]+)['"]''',
        r'''require\s*\(\s*['"]([^'"]+)['"]\s*\)''',
        r'''import\s*\(\s*['"]([^'"]+)['"]\s*\)''',
    ]
    for pat in patterns:
        for match in re.finditer(pat, source):
            imports.append(match.group(1))
    return imports


def _scan_python_symbols(file_path: Path) -> list[dict]:
    """Extract top-level function and class definitions from Python source using AST.

    Returns: [{name: str, type: "function"|"class", line: int, end_line: int}]
    """
    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source, filename=str(file_path))
    except (SyntaxError, UnicodeDecodeError):
        return []

    symbols = []
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.FunctionDef) or isinstance(node, ast.AsyncFunctionDef):
            symbols.append({
                "name": node.name,
                "type": "function",
                "line": node.lineno,
                "end_line": getattr(node, "end_lineno", node.lineno),
            })
        elif isinstance(node, ast.ClassDef):
            symbols.append({
                "name": node.name,
                "type": "class",
                "line": node.lineno,
                "end_line": getattr(node, "end_lineno", node.lineno),
            })
    return symbols


def _scan_python_calls(file_path: Path) -> dict[str, list[str]]:
    """Extract function-level call relationships from Python source using AST.

    Returns: {caller_function_name: [called_function_names]}
    Only tracks calls within function/class method bodies.
    """
    try:
        source = file_path.read_text(encoding="utf-8", errors="replace")
        tree = ast.parse(source, filename=str(file_path))
    except (SyntaxError, UnicodeDecodeError):
        return {}

    calls: dict[str, list[str]] = {}

    def _extract_call_name(node) -> str | None:
        """Get the name string from a Call node's func attribute."""
        if isinstance(node.func, ast.Name):
            return node.func.id
        if isinstance(node.func, ast.Attribute):
            return node.func.attr
        return None

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            func_name = node.name
            func_calls = []
            for child in ast.walk(node):
                if isinstance(child, ast.Call):
                    name = _extract_call_name(child)
                    if name and name not in func_calls:
                        func_calls.append(name)
            if func_calls:
                calls[func_name] = func_calls

    return calls


def build_graph(project_path: Path, max_files: int = 500) -> dict[str, Any]:
    """Scan a project directory and build an import graph.

    Returns a dict:
    {
        "files": {relative_path: {"imports": [...], "ext": ".py"}},
        "module_map": {module_name: relative_path},  # for Python
        "stats": {"scanned": N, "errors": M}
    }
    """
    graph: dict[str, Any] = {
        "files": {},
        "module_map": {},
        "stats": {"scanned": 0, "errors": 0, "skipped": 0},
    }

    project_path = project_path.resolve()
    scanned = 0

    for file_path in project_path.rglob("*"):
        if scanned >= max_files:
            break
        if not file_path.is_file():
            continue
        # Skip hidden/ignored dirs
        parts = file_path.relative_to(project_path).parts
        if any(p in _SKIP_DIRS or p.startswith(".") for p in parts):
            graph["stats"]["skipped"] += 1
            continue
        if file_path.suffix.lower() not in _SCAN_EXTENSIONS:
            continue

        rel_path = str(file_path.relative_to(project_path))
        try:
            imports = scan_file_imports(file_path)
            file_data: dict[str, Any] = {
                "imports": imports,
                "ext": file_path.suffix.lower(),
            }
            # Add symbol and call graph for Python files
            if file_path.suffix == ".py":
                file_data["symbols"] = _scan_python_symbols(file_path)
                file_data["calls"] = _scan_python_calls(file_path)
                # Build module map
                module_name = rel_path.replace("/", ".").replace("\\", ".")
                if module_name.endswith(".py"):
                    module_name = module_name[:-3]
                # Also handle __init__.py
                if module_name.endswith(".__init__"):
                    module_name = module_name[:-9]
                graph["module_map"][module_name] = rel_path
            graph["files"][rel_path] = file_data
            scanned += 1
        except Exception as exc:
            log.debug("Failed to scan %s: %s", rel_path, exc)
            graph["stats"]["errors"] += 1

    graph["stats"]["scanned"] = scanned
    return graph


def save_graph(graph: dict[str, Any], path: Path) -> None:
    """Save graph to JSON file atomically (write .tmp then rename)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".json.tmp")
    tmp_path.write_text(
        json.dumps(graph, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    # Atomic rename (on same filesystem)
    if path.exists():
        path.unlink()
    tmp_path.rename(path)


def load_graph(path: Path) -> dict[str, Any] | None:
    """Load graph from JSON file. Returns None if not found."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def find_references(graph: dict[str, Any], target_file: str) -> list[str]:
    """Find files that import/reference the target file.

    Args:
        graph: The import graph
        target_file: Relative path of the target file (e.g., "core/agent.py")

    Returns:
        List of relative paths that import the target
    """
    # Build possible module names for the target
    target_modules = set()
    if target_file.endswith(".py"):
        module = target_file.replace("/", ".").replace("\\", ".")[:-3]
        target_modules.add(module)
        if module.endswith(".__init__"):
            target_modules.add(module[:-9])
        # Also add just the filename without extension
        target_modules.add(Path(target_file).stem)

    refs = []
    for file_path, info in graph.get("files", {}).items():
        if file_path == target_file:
            continue
        for imp in info.get("imports", []):
            # Check if any import matches the target
            if any(imp == tm or imp.startswith(tm + ".") for tm in target_modules):
                refs.append(file_path)
                break
            # Also check partial match (e.g., "from core import agent")
            if any(tm.split(".")[-1] in imp for tm in target_modules):
                refs.append(file_path)
                break
    return refs


def find_dependencies(graph: dict[str, Any], target_file: str) -> list[str]:
    """Find files that the target file depends on (imports).

    Args:
        graph: The import graph
        target_file: Relative path of the target file

    Returns:
        List of relative paths that the target imports
    """
    module_map = graph.get("module_map", {})
    file_info = graph.get("files", {}).get(target_file)
    if not file_info:
        return []

    deps = []
    for imp in file_info.get("imports", []):
        # Try exact match in module map
        if imp in module_map:
            deps.append(module_map[imp])
            continue
        # Try partial match (e.g., "core.agent" -> "core/agent.py")
        parts = imp.split(".")
        for i in range(len(parts), 0, -1):
            partial = ".".join(parts[:i])
            if partial in module_map:
                deps.append(module_map[partial])
                break
    return list(set(deps))


def locate_error(error_text: str, graph: dict[str, Any], project_path: Path) -> dict[str, Any]:
    """Extract file references from error text and find related files.

    Looks for:
    - Python traceback: File "path/to/file.py", line N
    - Node.js: at path/to/file.js:N:M
    - General: path/to/file.ext patterns

    Returns:
        {
            "error_files": [(path, line_number)],
            "related_files": [paths from import graph],
        }
    """
    result: dict[str, Any] = {"error_files": [], "related_files": set()}

    # Python traceback: File "...", line N
    py_pattern = re.compile(r'File "([^"]+)", line (\d+)')
    for match in py_pattern.finditer(error_text):
        file_path = match.group(1)
        line_num = int(match.group(2))
        # Normalize path relative to project
        try:
            abs_path = Path(file_path)
            if abs_path.is_absolute():
                rel = str(abs_path.relative_to(project_path))
            else:
                rel = file_path
        except ValueError:
            rel = file_path
        result["error_files"].append((rel, line_num))
        # Find related files via import graph
        for ref in find_references(graph, rel):
            result["related_files"].add(ref)
        for dep in find_dependencies(graph, rel):
            result["related_files"].add(dep)

    # Node.js: at /path/to/file.js:N:M
    node_pattern = re.compile(r'at\s+(?:.*?\s+)?(\S+\.(?:js|ts|jsx|tsx)):(\d+)')
    for match in node_pattern.finditer(error_text):
        file_path = match.group(1)
        line_num = int(match.group(2))
        try:
            abs_path = Path(file_path)
            if abs_path.is_absolute():
                rel = str(abs_path.relative_to(project_path))
            else:
                rel = file_path
        except ValueError:
            rel = file_path
        result["error_files"].append((rel, line_num))

    result["related_files"] = sorted(result["related_files"])
    return result
