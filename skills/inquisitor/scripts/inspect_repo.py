#!/usr/bin/env python3
"""Inspect the current snapshot of a repository for Inquisitor.

Usage:
    python3 inspect_repo.py [repo_path]

Outputs a concise, context-capped summary of the current codebase:
- File & language breakdown
- Top-level layout
- Docs and config files
- Entry points and Jupyter notebooks (.ipynb)
- Internal import graph and top external dependencies (Python, JS/TS, .ipynb)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict

PY_EXT = {".py"}
JS_EXT = [".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs"]
JS_EXT_SET = set(JS_EXT)
NOTEBOOK_EXT = {".ipynb"}
CODE_EXT = PY_EXT | JS_EXT_SET | NOTEBOOK_EXT | {".go", ".rs", ".java", ".rb", ".c", ".cpp", ".h", ".hpp"}

NOISE_RE = re.compile(
    r"(^|/)(node_modules|vendor|dist|build|\.next|\.nuxt|out|target|third_party|"
    r"__pycache__|\.venv|venv|\.tox|\.pytest_cache|\.mypy_cache|\.git|\.inquisitor|\.rederive)/"
    r"|(package-lock\.json|yarn\.lock|pnpm-lock\.yaml|Cargo\.lock|poetry\.lock|uv\.lock|go\.sum)$"
    r"|\.(min\.(js|css)|d\.ts|map|snap|png|jpg|jpeg|gif|webp|ico|svg|woff2?|ttf|eot|pdf|pyc)$",
    re.IGNORECASE,
)

TEST_RE = re.compile(
    r"(^|/)(tests?|__tests__|spec|specs)/|(^|/)test_[^/]*$|[._](test|spec)\.[a-z]+$|_test\.(go|py)$",
    re.IGNORECASE,
)

ENTRY_RE = re.compile(
    r"(^|/)(main|index|app|server|cli|__main__|manage|worker|run|pipeline)\.[a-z]+$",
    re.IGNORECASE,
)

DOC_CONFIG_RE = re.compile(
    r"(^|/)(readme[^/]*|architecture[^/]*|design[^/]*|contributing[^/]*|"
    r"pyproject\.toml|setup\.py|setup\.cfg|requirements[^/]*\.txt|package\.json|"
    r"tsconfig[^/]*\.json|dockerfile[^/]*|docker-compose[^/]*|makefile)$",
    re.IGNORECASE,
)

JS_IMPORT_RE = re.compile(
    r"""(?:import\s[^'"]*?from\s*|import\s*\(?\s*|require\s*\(\s*|export\s[^'"]*?from\s*)['"]([^'"]+)['"]"""
)
PY_FROM_RE = re.compile(r"^\s*from\s+(\.*[\w.]*)\s+import\s+([\w*, ()]+)", re.M)
PY_IMPORT_RE = re.compile(r"^\s*import\s+([\w., ]+)", re.M)


def normalize_rel(path: str) -> str:
    return path.replace("\\", "/").lstrip("./")


def list_current_files(repo: str) -> list[str]:
    """List current-snapshot files, preferring git ls-files to respect .gitignore."""
    files: list[str] = []
    try:
        proc = subprocess.run(
            ["git", "-C", repo, "ls-files", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            text=True,
            check=True,
        )
        files = [normalize_rel(line) for line in proc.stdout.splitlines() if line.strip()]
    except (subprocess.CalledProcessError, FileNotFoundError):
        for root, dirs, names in os.walk(repo):
            dirs[:] = sorted(
                d for d in dirs
                if not d.startswith(".") and d not in {
                    "node_modules", "__pycache__", ".venv", "venv", "dist", "build", "target", "vendor"
                }
            )
            for name in sorted(names):
                rel = normalize_rel(os.path.relpath(os.path.join(root, name), repo))
                files.append(rel)

    seen: set[str] = set()
    cleaned: list[str] = []
    for f in files:
        if f in seen or NOISE_RE.search(f):
            continue
        if os.path.isfile(os.path.join(repo, f)):
            seen.add(f)
            cleaned.append(f)
    return cleaned


def read_text(repo: str, rel_path: str, limit: int = 400_000) -> str:
    try:
        with open(os.path.join(repo, rel_path), encoding="utf-8", errors="replace") as fh:
            return fh.read(limit)
    except OSError:
        return ""


def extract_notebook_code(raw: str) -> str:
    try:
        nb = json.loads(raw)
    except json.JSONDecodeError:
        return ""
    chunks: list[str] = []
    for cell in nb.get("cells", []):
        if cell.get("cell_type") == "code":
            src = cell.get("source", [])
            text = "".join(src) if isinstance(src, list) else str(src)
            chunks.append(text)
    return "\n".join(chunks)


def resolve_js(src: str, spec: str, fileset: set[str]) -> str | None:
    if not spec.startswith("."):
        return None
    src_dir = os.path.dirname(src)
    base = normalize_rel(os.path.normpath(os.path.join(src_dir, spec)))
    candidates = [base] + [base + ext for ext in JS_EXT] + [f"{base}/index{ext}" for ext in JS_EXT]
    for cand in candidates:
        if cand in fileset:
            return cand
    return None


def resolve_py(src: str, module: str, names: str, fileset: set[str]) -> list[str]:
    if module.startswith("."):
        dots = len(module) - len(module.lstrip("."))
        pkg = os.path.dirname(src)
        for _ in range(dots - 1):
            pkg = os.path.dirname(pkg)
        rest = module.lstrip(".")
        base = os.path.join(pkg, *rest.split(".")) if rest else pkg
    else:
        base = os.path.join(*module.split(".")) if module else ""

    tries: list[str] = []
    if base:
        tries.extend([f"{base}.py", f"{base}/__init__.py"])
    parsed_names = [n.strip(" ()").split(" as ")[0].strip() for n in names.split(",") if n.strip()]
    for name in parsed_names:
        if name and name != "*":
            tries.append(os.path.join(base, f"{name}.py") if base else f"{name}.py")

    tries.extend([os.path.join("src", t) for t in list(tries)])
    hits: list[str] = []
    for t in tries:
        norm = normalize_rel(os.path.normpath(t))
        if norm in fileset and norm not in hits:
            hits.append(norm)
    specific = [h for h in hits if not h.endswith("__init__.py")]
    return specific or hits


def pkg_name_js(spec: str) -> str:
    if spec.startswith("@") and "/" in spec:
        parts = spec.split("/")
        return "/".join(parts[:2])
    return spec.split("/")[0]


def analyze_imports(repo: str, files: list[str]) -> tuple[dict[str, set[str]], Counter[str]]:
    fileset = set(files)
    edges: dict[str, set[str]] = defaultdict(set)
    external: Counter[str] = Counter()

    for rel in files:
        if TEST_RE.search(rel):
            continue
        ext = os.path.splitext(rel)[1].lower()
        if ext in PY_EXT or ext in NOTEBOOK_EXT:
            content = read_text(repo, rel)
            if ext in NOTEBOOK_EXT:
                content = extract_notebook_code(content)
            for mod, names in PY_FROM_RE.findall(content):
                hits = resolve_py(rel, mod, names, fileset)
                if hits:
                    for h in hits:
                        if h != rel:
                            edges[rel].add(h)
                elif mod and not mod.startswith("."):
                    external[mod.split(".")[0]] += 1
            for line in PY_IMPORT_RE.findall(content):
                for part in line.split(","):
                    mod = part.strip().split(" as ")[0].strip()
                    if not mod:
                        continue
                    hits = resolve_py(rel, mod, "", fileset)
                    if hits:
                        for h in hits:
                            if h != rel:
                                edges[rel].add(h)
                    else:
                        external[mod.split(".")[0]] += 1
        elif ext in JS_EXT_SET:
            content = read_text(repo, rel)
            for spec in JS_IMPORT_RE.findall(content):
                target = resolve_js(rel, spec, fileset)
                if target and target != rel:
                    edges[rel].add(target)
                elif not spec.startswith((".", "/", "node:")):
                    external[pkg_name_js(spec)] += 1

    return edges, external


def inspect_repo(repo_path: str) -> str:
    repo = os.path.abspath(repo_path)
    if not os.path.isdir(repo):
        raise FileNotFoundError(f"Repository path not found: {repo}")

    files = list_current_files(repo)
    ext_counts: Counter[str] = Counter()
    top_layout: Counter[str] = Counter()
    docs_configs: list[str] = []
    entries: list[str] = []
    notebooks: list[str] = []

    for rel in files:
        ext = os.path.splitext(rel)[1].lower() or "(no ext)"
        ext_counts[ext] += 1
        top = rel.split("/")[0] + ("/" if "/" in rel else "")
        top_layout[top] += 1
        if DOC_CONFIG_RE.search(rel):
            docs_configs.append(rel)
        if ext == ".ipynb":
            notebooks.append(rel)
        elif ENTRY_RE.search(rel) and not TEST_RE.search(rel):
            entries.append(rel)

    edges, external = analyze_imports(repo, files)
    inbound: Counter[str] = Counter()
    outbound: Counter[str] = Counter()
    for src, targets in edges.items():
        outbound[src] = len(targets)
        for dst in targets:
            inbound[dst] += 1

    lines: list[str] = []
    lines.append(f"# Inquisitor Repo Snapshot: {os.path.basename(repo)}")
    lines.append(f"files: {len(files)} | notebooks: {len(notebooks)} | entry_points: {len(entries)}")

    lines.append("\n## Extensions (top 12)")
    for ext, count in ext_counts.most_common(12):
        lines.append(f"  {count:4d}  {ext}")

    lines.append("\n## Top-level layout (top 20)")
    for item, count in top_layout.most_common(20):
        lines.append(f"  {count:4d}  {item}")

    lines.append("\n## Docs & Configs")
    for path in sorted(docs_configs)[:20]:
        lines.append(f"  {path}")
    if not docs_configs:
        lines.append("  (none)")

    lines.append("\n## Entry Points & Notebooks")
    for path in sorted(entries)[:20]:
        lines.append(f"  [entry]    {path}")
    for path in sorted(notebooks)[:20]:
        lines.append(f"  [notebook] {path}")
    if not entries and not notebooks:
        lines.append("  (none detected)")

    if inbound:
        lines.append("\n## Most imported internal files (shared core)")
        for path, count in inbound.most_common(12):
            lines.append(f"  {count:3d} <- {path}")

    if outbound:
        lines.append("\n## Files importing the most (orchestrators)")
        for path, count in outbound.most_common(12):
            lines.append(f"  {count:3d} -> {path}")

    if edges:
        central = {p for p, _ in inbound.most_common(8)} | {p for p, _ in outbound.most_common(8)}
        lines.append("\n## Central import edges")
        edge_count = 0
        for src in sorted(central):
            targets = sorted(t for t in edges.get(src, ()) if t in central)
            if targets:
                lines.append(f"  {src} -> {', '.join(targets[:6])}")
                edge_count += 1
            if edge_count >= 15:
                break

    if external:
        lines.append("\n## Top external packages")
        for pkg, count in external.most_common(15):
            lines.append(f"  {count:3d}  {pkg}")

    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Inspect current snapshot of a repository.")
    parser.add_argument("repo", nargs="?", default=".", help="Path to repository (default: .)")
    args = parser.parse_args(argv)
    try:
        print(inspect_repo(args.repo))
        return 0
    except FileNotFoundError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
