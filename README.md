<p align="center">
  <b>Own every line before someone asks you to defend it.</b>
</p>

<h1 align="center">Inquisitor</h1>

<p align="center">
  Cross-examine your codebase—from big-picture architecture down to exact files, notebook cells, and line numbers.
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-24292f?style=flat" alt="MIT License" /></a>
  &nbsp;
  <a href="https://agentskills.io"><img src="https://img.shields.io/badge/Agent_Skills-compatible-24292f?style=flat" alt="Agent Skills compatible" /></a>
  &nbsp;
  <a href="#install"><img src="https://img.shields.io/badge/works_in-Claude_Code%2C_Codex%2C_Cursor_%2B_more-24292f?style=flat" alt="Works in Claude Code, Codex, Cursor and more" /></a>
</p>

<p align="center"><sub><a href="#install">Install</a> · <a href="#a-session">A session</a> · <a href="#use">Use</a> · <a href="#how-it-works">How it works</a> · <a href="#license">License</a></sub></p>

**Inquisitor** turns generated code into earned mastery. AI coding assistants make it effortless to ship complex pipelines—hybrid RAG stacks, agentic workflows, custom rankers, full-stack APIs—without reading every line. When an interviewer or teammate asks how it actually works, high-level hand-waving collapses fast.

Instead of asking how you *would* build something in theory, Inquisitor inspects the **current snapshot** of your repository—across Python, TypeScript/JavaScript, and Jupyter notebooks (`.ipynb`)—and drills you from **system architecture** down to **exact line-number proof**.

---

## Install

```bash
npx skills add RGAK637/inquisitor
```

Compatible with the [Agent Skills](https://agentskills.io) standard, installing cleanly into Claude Code, Codex, Cursor, Gemini CLI, GitHub Copilot, Windsurf, opencode, Antigravity, and other compatible agents. Add `-g` to install globally across all projects, then invoke `/inquisitor`.

Requires `python3` (standard library only—no pip packages or `bash` dependency, works natively on Windows, macOS, and Linux).

<details>
<summary>Other ways to install</summary>

As a Claude Code plugin:

```text
/plugin marketplace add RGAK637/inquisitor
/plugin install inquisitor@inquisitor
```

Manual install—clone the repo and copy `skills/inquisitor` into your agent's skills directory (`~/.agents/skills/` or `~/.claude/skills/`):

```bash
git clone https://github.com/RGAK637/inquisitor
cp -r inquisitor/skills/inquisitor ~/.agents/skills/
```

</details>

---

## A session

> **Inquisitor:** I scanned `rag_pipeline.ipynb`. What retrieval strategy is this notebook using?  
> **You:** Semantic search with vector embeddings.  
> **Inquisitor:** Half right—vector search is there, but it isn't working alone. What runs alongside it, and how are the rankings merged?  
> **You:** Lexical BM25 search, combined with Reciprocal Rank Fusion (RRF).  
> **Inquisitor:** Good. On which exact cell number and line range in `rag_pipeline.ipynb` does RRF combine those rankings?

---

## Use

```text
/inquisitor                                      # current repository
/inquisitor ~/code/myapp                         # a local repository
/inquisitor https://github.com/owner/repo        # shallow-cloned into the current folder
```

Set `INQUISITOR_CLONE_DIR` in your environment to control where remote repositories are cloned. Talk naturally—ask to focus on a specific notebook or module, request a hint when stuck, or ask to start over.

---

## How it works

- **Current code only:** Inquisitor inspects the live state of your repository—entry points, import topology, `.py` AST symbols, `.js`/`.ts` declarations, and `.ipynb` cells—with zero reliance on commit messages or git history.
- **Structured audit map:** While you frame the system's big picture, Inquisitor builds `.inquisitor/audit.md` with 5 to 10 checkpoints anchored to verified files, cells, and line ranges.
- **Three-tier cross-examination:** Every checkpoint moves from *architecture & data flow* → *concrete mechanism & edge cases* → *exact file, cell, and line-number proof* verified directly against your code.
- **Zero noise, local only:** `.inquisitor/` is automatically added to `.git/info/exclude` so nothing leaks into your commits. No code is ever modified or executed, and no telemetry leaves your machine.

---

## License

[MIT](LICENSE)
