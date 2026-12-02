#!/usr/bin/env python3
"""Line-accurate symbol and notebook cell parser for Inquisitor.

Usage:
    python3 parse_symbols.py <file_or_dir> [--json] [--max-files 40]

Supports:
- Python (.py): AST classes, functions, async functions, methods, imports with exact line ranges.
- Jupyter Notebooks (.ipynb): 1-based cell index, cell type, markdown headings, code cell symbols,
  and cell-local line numbers (handling IPython magics cleanly without shifting line numbers).
- JavaScript / TypeScript (.js, .jsx, .ts, .tsx, .mjs, .cjs): functions, classes, exported
  arrow/const symbols, interfaces, types, enums with estimated block end lines.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import sys
from typing import Any

PY_EXT = {".py"}
JS_EXT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
NB_EXT = {".ipynb"}
SUPPORTED_EXT = PY_EXT | JS_EXT | NB_EXT

SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next", "target", ".inquisitor"
}

JS_DECL_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("function", re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s*\*?\s+([A-Za-z_$][\w$]*)")),
    ("class", re.compile(r"^\s*(?:export\s+(?:default\s+)?)?(?:abstract\s+)?class\s+([A-Za-z_$][\w$]*)")),
    ("interface", re.compile(r"^\s*(?:export\s+)?interface\s+([A-Za-z_$][\w$]*)")),
    ("type", re.compile(r"^\s*(?:export\s+)?type\s+([A-Za-z_$][\w$]*)\s*=")),
    ("enum", re.compile(r"^\s*(?:export\s+)?enum\s+([A-Za-z_$][\w$]*)")),
    (
        "const",
        re.compile(
            r"^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>"
        ),
    ),
    (
        "const",
        re.compile(
            r"^\s*export\s+(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*(?::[^=]+)?=\s*(?:async\s+)?function\b"
        ),
    ),
]


def _sanitize_ipython_source(source: str) -> str:
    """Replace IPython line/cell magics and shell escapes with comments preserving line numbers."""
    out: list[str] = []
    for line in source.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("%", "!")):
            indent = line[: len(line) - len(stripped)]
            out.append(f"{indent}# {stripped}")
        else:
            out.append(line)
    return "\n".join(out)


def _extract_py_ast(source: str) -> dict[str, Any]:
    symbols: list[dict[str, Any]] = []
    imports: list[dict[str, Any]] = []
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return {"symbols": symbols, "imports": imports, "syntax_error": f"L{exc.lineno}: {exc.msg}"}

    def visit_body(body: list[ast.stmt], prefix: str = "") -> None:
        for node in body:
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
                imports.append({"line": node.lineno, "module": ", ".join(names)})
            elif isinstance(node, ast.ImportFrom):
                mod = ("." * node.level) + (node.module or "")
                names = [alias.name for alias in node.names]
                imports.append({"line": node.lineno, "module": f"{mod} ({', '.join(names)})"})
            elif isinstance(node, ast.ClassDef):
                name = f"{prefix}{node.name}"
                symbols.append({
                    "kind": "class",
                    "name": name,
                    "start_line": node.lineno,
                    "end_line": getattr(node, "end_lineno", node.lineno),
                })
                visit_body(node.body, prefix=f"{name}.")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                kind = "async_function" if isinstance(node, ast.AsyncFunctionDef) else "function"
                if prefix:
                    kind = "method"
                name = f"{prefix}{node.name}"
                symbols.append({
                    "kind": kind,
                    "name": name,
                    "start_line": node.lineno,
                    "end_line": getattr(node, "end_lineno", node.lineno),
                })

    visit_body(tree.body)
    return {"symbols": symbols, "imports": imports}


def parse_python_file(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8", errors="replace") as fh:
        source = fh.read()
    parsed = _extract_py_ast(source)
    return {
        "path": path,
        "type": "python",
        "total_lines": len(source.splitlines()),
        **parsed,
    }


def parse_notebook_file(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8", errors="replace") as fh:
        raw = fh.read()
    try:
        nb = json.loads(raw)
    except json.JSONDecodeError as exc:
        return {"path": path, "type": "notebook", "error": f"Invalid notebook JSON: {exc}"}

    cells_out: list[dict[str, Any]] = []
    for idx, cell in enumerate(nb.get("cells", []), start=1):
        ctype = cell.get("cell_type", "unknown")
        src = cell.get("source", [])
        text = "".join(src) if isinstance(src, list) else str(src)
        lines = text.splitlines()
        entry: dict[str, Any] = {
            "cell": idx,
            "cell_type": ctype,
            "total_lines": len(lines),
        }
        if ctype == "markdown":
            headings = [ln.strip() for ln in lines if ln.lstrip().startswith("#")]
            if headings:
                entry["headings"] = headings[:4]
            elif lines:
                entry["preview"] = lines[0].strip()[:100]
        elif ctype == "code":
            sanitized = _sanitize_ipython_source(text)
            parsed = _extract_py_ast(sanitized)
            entry.update(parsed)
            first_non_empty = next((ln.strip() for ln in lines if ln.strip()), "")
            if first_non_empty:
                entry["preview"] = first_non_empty[:100]
        cells_out.append(entry)

    return {
        "path": path,
        "type": "notebook",
        "total_cells": len(cells_out),
        "cells": cells_out,
    }


def _estimate_js_end_line(lines: list[str], start_idx: int) -> int:
    """Estimate end line for a brace-delimited JS/TS declaration."""
    depth = 0
    seen_open = False
    for idx in range(start_idx, len(lines)):
        line = lines[idx]
        in_str: str | None = None
        escaped = False
        i = 0
        while i < len(line):
            ch = line[i]
            if escaped:
                escaped = False
                i += 1
                continue
            if in_str:
                if ch == "\\":
                    escaped = True
                elif ch == in_str:
                    in_str = None
                i += 1
                continue
            if ch == "/" and i + 1 < len(line) and line[i + 1] == "/":
                break
            if ch in ("'", '"', "`"):
                in_str = ch
            elif ch == "{":
                depth += 1
                seen_open = True
            elif ch == "}":
                depth -= 1
                if seen_open and depth <= 0:
                    return idx + 1
            i += 1
        if not seen_open and idx > start_idx and line.rstrip().endswith(";"):
            return idx + 1
    return start_idx + 1


def parse_js_file(path: str) -> dict[str, Any]:
    with open(path, encoding="utf-8", errors="replace") as fh:
        source = fh.read()
    lines = source.splitlines()
    symbols: list[dict[str, Any]] = []
    imports: list[dict[str, Any]] = []

    import_re = re.compile(r"""^\s*import\s+.*?from\s+['"]([^'"]+)['"]""")
    for idx, line in enumerate(lines):
        lineno = idx + 1
        imp = import_re.match(line)
        if imp:
            imports.append({"line": lineno, "module": imp.group(1)})
            continue
        for kind, pat in JS_DECL_PATTERNS:
            m = pat.match(line)
            if m:
                end_line = _estimate_js_end_line(lines, idx)
                symbols.append({
                    "kind": kind,
                    "name": m.group(1),
                    "start_line": lineno,
                    "end_line": end_line,
                })
                break

    return {
        "path": path,
        "type": "js_ts",
        "total_lines": len(lines),
        "symbols": symbols,
        "imports": imports,
    }


def parse_target(target: str, max_files: int = 40) -> list[dict[str, Any]]:
    abs_target = os.path.abspath(target)
    files: list[str] = []
    if os.path.isfile(abs_target):
        files = [abs_target]
    elif os.path.isdir(abs_target):
        for root, dirs, names in os.walk(abs_target):
            dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
            for name in sorted(names):
                ext = os.path.splitext(name)[1].lower()
                if ext in SUPPORTED_EXT and not name.endswith(".d.ts"):
                    files.append(os.path.join(root, name))
                    if len(files) >= max_files:
                        break
            if len(files) >= max_files:
                break
    else:
        raise FileNotFoundError(f"Path not found: {target}")

    results: list[dict[str, Any]] = []
    for f in files:
        ext = os.path.splitext(f)[1].lower()
        if ext in PY_EXT:
            results.append(parse_python_file(f))
        elif ext in NB_EXT:
            results.append(parse_notebook_file(f))
        elif ext in JS_EXT:
            results.append(parse_js_file(f))
    return results


def format_text(results: list[dict[str, Any]], base_dir: str | None = None) -> str:
    out: list[str] = []
    for item in results:
        path = item["path"]
        if base_dir:
            try:
                path = os.path.relpath(path, base_dir)
            except ValueError:
                pass
        path = path.replace("\\", "/")

        if item["type"] == "notebook":
            out.append(f"## {path} (notebook, {item.get('total_cells', 0)} cells)")
            if "error" in item:
                out.append(f"  error: {item['error']}")
                continue
            for cell in item.get("cells", []):
                cnum = cell["cell"]
                ctype = cell["cell_type"]
                tlines = cell["total_lines"]
                if ctype == "markdown":
                    detail = " | ".join(cell.get("headings", [])) or cell.get("preview", "")
                    out.append(f"  Cell {cnum} [markdown, {tlines}L]: {detail}")
                else:
                    syms = cell.get("symbols", [])
                    if syms:
                        sym_str = ", ".join(
                            f"{s['name']} (L{s['start_line']}-L{s['end_line']})" for s in syms
                        )
                        out.append(f"  Cell {cnum} [code, {tlines}L]: {sym_str}")
                    else:
                        prev = cell.get("preview", "(empty)")
                        out.append(f"  Cell {cnum} [code, {tlines}L]: {prev}")
        else:
            out.append(f"## {path} ({item['type']}, {item.get('total_lines', 0)}L)")
            if "syntax_error" in item:
                out.append(f"  syntax_error: {item['syntax_error']}")
            for imp in item.get("imports", [])[:15]:
                out.append(f"  import L{imp['line']}: {imp['module']}")
            for sym in item.get("symbols", []):
                out.append(f"  {sym['kind']} {sym['name']} (L{sym['start_line']}-L{sym['end_line']})")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract line-accurate symbols and notebook cells.")
    parser.add_argument("target", help="File or directory to parse")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of compact text")
    parser.add_argument("--max-files", type=int, default=40, help="Max files when scanning a directory")
    args = parser.parse_args(argv)

    try:
        results = parse_target(args.target, max_files=args.max_files)
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(json.dumps(results, indent=2))
    else:
        base = os.path.abspath(args.target) if os.path.isdir(args.target) else os.path.dirname(os.path.abspath(args.target))
        print(format_text(results, base_dir=base))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
