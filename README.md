# Hello World — Git, GitHub & Google Antigravity

A single-file, `uv`-callable Python + Tkinter starter app for Windows 11 with an inlined SVG window icon. It provides an interactive walkthrough of **Git**, **GitHub**, and the **Google Antigravity** workflow in VS Code.

## Prerequisites (Windows 11)

- [uv](https://docs.astral.sh/uv/) installed (`uv --version`)
- [Git](https://git-scm.com/download/win) installed (`git --version`)

No manual virtual environment or `pip install` step is needed — `uv` handles Python automatically using the script's inline PEP 723 metadata.

## How to Run

Open PowerShell in this folder and run:

```powershell
uv run hello_git_antigravity.py
```

Or run it from anywhere using the full path:

```powershell
uv run "C:\Users\Anwender\.gemini\antigravity\scratch\hello-git-antigravity\hello_git_antigravity.py"
```

## What's Inside

- **Hello World & Setup**: Interactive greeting, live Windows 11 environment check (`Python`, `Tk`, `uv`, `git`, branch/origin), and a learning checklist.
- **Git (Local)**: Mental model, copyable essential commands, and a safe read-only command previewer.
- **GitHub (Remote)**: 5-step guide to connect and push your repository to GitHub.
- **Antigravity + VS Code**: Best practices for pairing AI edits with Git commits and `git diff`, plus copyable practice prompts.
