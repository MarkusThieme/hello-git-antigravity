# Hello World — Git, GitHub & Google Antigravity

A `uv`-callable Python + Tkinter starter app for Windows 11 with an inlined SVG window icon. It provides an interactive walkthrough of **Git**, **GitHub**, and the **Google Antigravity** workflow in VS Code.

## Prerequisites (Windows 11)

- [uv](https://docs.astral.sh/uv/) installed (`uv --version`)
- [Git](https://git-scm.com/download/win) installed (`git --version`)

No manual virtual environment or `pip install` step is needed — `uv` handles Python automatically.

## Option 1: Run Directly (Single-File Mode)

From inside this folder:

```powershell
uv run hello_git_antigravity.py
```

Or from anywhere using the full path:

```powershell
uv run "C:\Users\Anwender\.gemini\antigravity\scratch\hello-git-antigravity\hello_git_antigravity.py"
```

## Option 2: Install Offline + Clickable Windows 11 Icon

Install directly from GitHub so it works **100% offline** with no console window:

```powershell
uv tool install git+https://github.com/MarkusThieme/hello-git-antigravity
```

Then launch it anytime by name:

```powershell
hello-git-antigravity
```

To add a clickable **Desktop** and **Start Menu** icon (using the inlined SVG icon), either click **Create Windows Shortcut** in the app header or run:

```powershell
hello-git-antigravity --install-shortcut
```

To upgrade later after new commits are pushed to GitHub:

```powershell
uv tool upgrade hello-git-antigravity
```

## What's Inside

- **Hello World & Setup**: Interactive greeting, live Windows 11 environment check (`Python`, `Tk`, `uv`, `git`, branch/origin), and a learning checklist.
- **Git (Local)**: Mental model, copyable essential commands, and a safe read-only command previewer.
- **GitHub (Remote)**: 5-step guide to connect and push your repository to GitHub.
- **Antigravity + VS Code**: Best practices for pairing AI edits with Git commits and `git diff`, plus copyable practice prompts.
