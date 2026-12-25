# RepoGuide AI — v0.1

A lightweight public GitHub repository explorer to help first-time contributors understand a codebase. The new deterministic guide complements the historical AI chatbot; it does not call an LLM or require a token.

## Preview

![RepoGuide AI homepage](docs/repoguide-preview.png)

## Run locally

Python 3.9 or newer. No third-party packages are required for the new guide.

    python repo_guide.py

Open http://127.0.0.1:8765/ in your browser. To use another port, run python repo_guide.py --port 8766. Paste a public repository URL (or owner/repo). Use file search, read exact setup excerpts and visit the source links. Review commands yourself; RepoGuide does not execute them. Press Ctrl+C in the terminal to stop.

    python -m unittest -v test_repo_guide.py

The guide queries GitHub's public REST API on your behalf. A network connection is required; unauthenticated GitHub usage is limited and 5-minute in-memory caching reduces duplicate requests. Large repositories may have a partial tree, and documents or issues can be unavailable. No private repos, cloud services, or source code execution. Links pin the inspected commit; open issues are live and may change. Setup headings are heuristic and examples may be incomplete.

## How it works

- repo_guide.py parses repository URLs, gets repository metadata and resolves the default branch's commit, then gets paths, documented setup excerpts and labeled open issues.
- guide.html presents the results and searches downloaded file paths in the browser.
- test_repo_guide.py uses mocked responses to verify input, documentation boundaries, and issue filtering.

## Credits

Project maintained by [neeraj181-dot](https://github.com/neeraj181-dot), with implementation assistance from Ultron (ChatGPT). The original tutorial is credited below.

## Attribution

Adaptation of the Chat with GitHub example in Shubhamsaboo/awesome-llm-apps, commit 4bf51ab704fb2c5b3803cd5191b30d7dcdb51dc2, advanced_llm_apps/chat_with_X_tutorials/chat_with_github. The original chat_github.py, requirements.txt and LICENSE are retained unchanged, and the original README is preserved byte-for-byte as UPSTREAM_README.md. New guide files implement repository discovery, source links, documented setup and issue browsing independently. Original source is Apache-2.0; retain LICENSE and upstream attribution when redistributing. The original chatbot is historical and requires its own dependencies and credentials. Do not put real API credentials in source.

Upstream: https://github.com/Shubhamsaboo/awesome-llm-apps/tree/4bf51ab704fb2c5b3803cd5191b30d7dcdb51dc2/advanced_llm_apps/chat_with_X_tutorials/chat_with_github

This project is not affiliated with GitHub.
