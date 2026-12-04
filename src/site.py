"""Copy the static site shell into docs/ and inject runtime placeholders."""

from __future__ import annotations

import re
import shutil
from pathlib import Path

from .config import Config


PLACEHOLDERS = ("{{REPO_URL}}", "{{POOL_COUNT}}", "{{SITE_TITLE}}", "{{GENERATED_AT}}", "{{PAGES_URL}}")


def _pages_url(cfg: Config) -> str:
    if cfg.pages_url:
        return cfg.pages_url.rstrip("/")
    repo_url = cfg.repo_url
    match = re.match(r"https://github\.com/([^/]+)/([^/]+)", repo_url)
    if match:
        repo = match.group(2)
        if repo.endswith(".git"):
            repo = repo[:-4]
        return f"https://{match.group(1)}.github.io/{repo}"
    return repo_url.rstrip("/")


def _replace(text: str, cfg: Config, generated_at: str) -> str:
    return (
        text
        .replace("{{REPO_URL}}", cfg.repo_url)
        .replace("{{POOL_COUNT}}", str(cfg.pool_count))
        .replace("{{SITE_TITLE}}", cfg.site_title)
        .replace("{{GENERATED_AT}}", generated_at)
        .replace("{{PAGES_URL}}", _pages_url(cfg))
    )


def build_site(cfg: Config, generated_at: str) -> None:
    web_dir = cfg.root / "web"
    docs_dir = cfg.docs_path
    if not web_dir.exists():
        raise FileNotFoundError(f"Missing web shell: {web_dir}")

    docs_dir.mkdir(parents=True, exist_ok=True)
    for src in web_dir.rglob("*"):
        if src.is_dir():
            continue
        rel = src.relative_to(web_dir)
        dst = docs_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() in (".html", ".css", ".js", ".txt", ".svg", ".xml", ".json"):
            text = src.read_text(encoding="utf-8")
            dst.write_text(_replace(text, cfg, generated_at), encoding="utf-8")
        else:
            shutil.copyfile(src, dst)

    # GitHub Pages: skip Jekyll processing.
    (docs_dir / ".nojekyll").write_text("", encoding="utf-8")
    print(f"[site] built {docs_dir}", flush=True)
