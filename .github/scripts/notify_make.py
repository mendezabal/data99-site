#!/usr/bin/env python3
"""Sends the weekly draft payload + live unlisted preview URLs on data99.com.br to Make.com Webhook."""

import json
import os
import time
from pathlib import Path
import requests

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DRAFT_FILE = REPO_ROOT / ".github" / "state" / "latest_draft.json"
SITE_URL = "https://data99.com.br"


def wait_for_preview(url: str, timeout_sec: int = 90) -> bool:
    """Wait until Netlify serves the unlisted draft preview with HTTP 200 before emailing."""
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            r = requests.head(url, timeout=8, allow_redirects=True)
            if r.status_code == 200:
                print(f"[ok] Prévia no ar em {url}")
                return True
        except Exception:
            pass
        time.sleep(5)
    print(f"[warn] Prévia ainda não respondeu 200 em {timeout_sec}s ({url}); enviando mesmo assim.")
    return False


def main() -> None:
    webhook_url = os.environ.get("MAKE_DRAFT_WEBHOOK_URL", "").strip()
    if not webhook_url:
        print("[info] MAKE_DRAFT_WEBHOOK_URL ainda não configurado — pulando envio ao Make.com.")
        return

    payload = json.loads(DRAFT_FILE.read_text(encoding="utf-8"))
    pr_num = os.environ["PR_NUMBER"]
    slug = payload["slug"]
    draft_base = f"{SITE_URL}/drafts/{slug}"

    preview_slides = [f"{draft_base}/slide-{i}.jpg" for i in range(1, 6)]
    payload["pr_number"] = int(pr_num)
    payload["pr_url"] = os.environ["PR_URL"]
    payload["branch"] = os.environ["BRANCH"]
    payload["preview_blog_url"] = f"{draft_base}/preview.html"
    payload["preview_cover_url"] = f"{draft_base}/cover.jpg"
    payload["preview_slides_urls"] = preview_slides
    for idx, s_url in enumerate(preview_slides, start=1):
        payload[f"preview_slide_{idx}_url"] = s_url
    payload["preview_linkedin_pdf_url"] = f"{draft_base}/carrossel-linkedin.pdf"

    wait_for_preview(payload["preview_cover_url"], timeout_sec=90)

    resp = requests.post(webhook_url, json=payload, timeout=30)
    resp.raise_for_status()
    print("[ok] Payload enviado ao Make.com:", resp.status_code)


if __name__ == "__main__":
    main()
