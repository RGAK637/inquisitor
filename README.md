# Inquisitor

**Interrogate your own codebase before an interviewer or teammate does.**

Inquisitor is a Socratic codebase-verification skill for AI coding agents (Claude Code, Cursor, Codex, Gemini CLI, and Agent Skills-compatible runtimes). Instead of asking how you *would* design a system from scratch, Inquisitor inspects your existing project—whether a full-stack app or a standalone Jupyter notebook (`.ipynb`)—and drills you on what is actually written in the code.

---

## Why Inquisitor?

AI coding assistants make it effortless to generate complex pipelines—agentic workflows, hybrid RAG systems, custom rankers—without deeply reading every line. When you have to defend that architecture in a technical interview or production review, high-level hand-waving isn't enough.

Inquisitor verifies true code ownership by moving from **architectural concepts** down to **exact line numbers**.

---

## How It Works

1. **Deep Codebase Inspection:** Inquisitor parses your repository structure, notebooks (`.ipynb`), scripts, and config files to map the actual data flow, algorithms, and design choices.
2. **Adaptive Progressive Questioning:** It starts at the system level and drills deeper based on your answers—correcting misconceptions and tightening follow-ups as you go.
3. **Line-Level Proof:** Knowing *what* a pattern is called isn't enough. Inquisitor requires you to pinpoint the exact files, functions, and line numbers where critical logic lives.

### Example Session (RAG Notebook)

> **Inquisitor:** I scanned `rag_pipeline.ipynb`. What retrieval strategy is this notebook using?  
> **You:** Semantic search with vector embeddings.  
> **Inquisitor:** Partially right—it uses semantic search, but it isn't alone. Is this notebook using hybrid search?  
> **You:** Yes, it combines lexical and semantic search.  
> **Inquisitor:** Good. On which exact cell and line numbers in `rag_pipeline.ipynb` does Reciprocal Rank Fusion (RRF) combine those rankings?

---

## Planned Features

- [ ] Multi-format parser supporting `.py`, `.ts`/`.js`, and Jupyter notebooks (`.ipynb` cell + line mapping)
- [ ] Progressive interrogation engine with branching follow-ups
- [ ] Local session scorecards tracking blind spots and verified components
- [ ] Cross-agent compatibility (`SKILL.md` standard)

---

## License

MIT
