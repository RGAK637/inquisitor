import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "skills" / "inquisitor" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import inspect_repo  # noqa: E402
import parse_symbols  # noqa: E402


class TestInspectRepo(unittest.TestCase):
    def test_snapshot_and_import_graph_without_git_history(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "README.md").write_text("# Demo App\n", encoding="utf-8")
            (root / "src").mkdir()
            (root / "src" / "core.py").write_text("def score():\n    return 1\n", encoding="utf-8")
            (root / "main.py").write_text(
                "import numpy as np\nfrom src.core import score\n\nprint(score())\n",
                encoding="utf-8",
            )
            (root / "app.ts").write_text(
                "import { helper } from './helper';\nimport express from 'express';\n",
                encoding="utf-8",
            )
            (root / "helper.ts").write_text("export function helper() { return 42; }\n", encoding="utf-8")
            (root / "node_modules").mkdir()
            (root / "node_modules" / "ignored.js").write_text("export const x = 1;\n", encoding="utf-8")

            nb = {
                "cells": [
                    {"cell_type": "markdown", "source": ["# Pipeline\n"]},
                    {"cell_type": "code", "source": ["import pandas as pd\n", "from src.core import score\n"]},
                ],
                "metadata": {},
                "nbformat": 4,
                "nbformat_minor": 5,
            }
            (root / "pipeline.ipynb").write_text(json.dumps(nb), encoding="utf-8")

            report = inspect_repo.inspect_repo(str(root))
            self.assertIn("files: 6 | notebooks: 1 | entry_points: 2", report)
            self.assertIn("[entry]    main.py", report)
            self.assertIn("[notebook] pipeline.ipynb", report)
            self.assertIn("src/core.py", report)
            self.assertIn("helper.ts", report)
            self.assertIn("numpy", report)
            self.assertIn("express", report)
            self.assertIn("pandas", report)
            self.assertNotIn("ignored.js", report)


class TestParseSymbols(unittest.TestCase):
    def test_python_ast_line_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            py_file = Path(tmp) / "ranker.py"
            py_file.write_text(
                "import math\n\n"
                "class Ranker:\n"
                "    def fuse(self, a, b):\n"
                "        return a + b\n\n"
                "async def run():\n"
                "    return 1\n",
                encoding="utf-8",
            )
            res = parse_symbols.parse_python_file(str(py_file))
            self.assertEqual(res["type"], "python")
            syms = {s["name"]: s for s in res["symbols"]}
            self.assertEqual((syms["Ranker"]["start_line"], syms["Ranker"]["end_line"]), (3, 5))
            self.assertEqual((syms["Ranker.fuse"]["start_line"], syms["Ranker.fuse"]["end_line"]), (4, 5))
            self.assertEqual((syms["run"]["start_line"], syms["run"]["end_line"]), (7, 8))

    def test_notebook_cells_preserve_line_numbers_with_magics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            nb_file = Path(tmp) / "rag.ipynb"
            nb = {
                "cells": [
                    {"cell_type": "markdown", "source": ["# Hybrid RAG\n", "Overview\n"]},
                    {
                        "cell_type": "code",
                        "source": [
                            "%pip install rank_bm25\n",
                            "def rrf_fuse(dense, lexical, k=60):\n",
                            "    scores = {}\n",
                            "    return scores\n",
                        ],
                    },
                ],
                "metadata": {},
                "nbformat": 4,
                "nbformat_minor": 5,
            }
            nb_file.write_text(json.dumps(nb), encoding="utf-8")
            res = parse_symbols.parse_notebook_file(str(nb_file))
            self.assertEqual(res["total_cells"], 2)
            cell1, cell2 = res["cells"]
            self.assertEqual(cell1["cell"], 1)
            self.assertEqual(cell1["headings"], ["# Hybrid RAG"])
            self.assertEqual(cell2["cell"], 2)
            self.assertEqual(len(cell2["symbols"]), 1)
            sym = cell2["symbols"][0]
            self.assertEqual(sym["name"], "rrf_fuse")
            self.assertEqual((sym["start_line"], sym["end_line"]), (2, 4))

    def test_js_ts_declarations_and_line_ranges(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ts_file = Path(tmp) / "router.ts"
            ts_file.write_text(
                "import { Request } from 'express';\n\n"
                "export interface RouteConfig {\n"
                "  path: string;\n"
                "}\n\n"
                "export const createHandler = async (req: Request) => {\n"
                "  const ok = '{not a brace}';\n"
                "  return ok;\n"
                "};\n",
                encoding="utf-8",
            )
            res = parse_symbols.parse_js_file(str(ts_file))
            syms = {s["name"]: s for s in res["symbols"]}
            self.assertEqual((syms["RouteConfig"]["start_line"], syms["RouteConfig"]["end_line"]), (3, 5))
            self.assertEqual((syms["createHandler"]["start_line"], syms["createHandler"]["end_line"]), (7, 10))


if __name__ == "__main__":
    unittest.main()
