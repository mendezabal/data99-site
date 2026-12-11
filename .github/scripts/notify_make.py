#!/usr/bin/env python3
"""Sends the weekly draft payload + Netlify Deploy Preview URLs to Make.com Webhook."""

import json
import os
import time
from pathlib import Path
import requests

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DRAFT_FILE = REPO_ROOT / ".github" / "state" / "latest_draft.json"


def wait_for_preview(url: str, timeout_sec: int = 75) -> bool:
    """Wait until Netlify Deploy Preview serves HTTP 200 so email clients load all images cleanly."""
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            r = requests.head(url, timeout=8, allow_redirects=True)
            if r.status_code == 200:
                print(f"[ok] Netlify Deploy Preview pronto: {url}")
                return True
        except Exception:
            pass
        time.sleep(5)
    print(f"[warn] Deploy Preview ainda não respondeu 200 em {timeout_sec}s ({url}); enviando mesmo assim.")
    return False


def main() -> None:
    webhook_url = os.environ.get("MAKE_DRAFT_WEBHOOK_URL", "").strip()
    if not webhook_url:
        print("[info] MAKE_DRAFT_WEBHOOK_URL ainda não configurado — pulando envio ao Make.com.")
        return

    payload = json.loads(DRAFT_FILE.read_text(encoding="utf-8"))
    pr_num = os.environ["PR_NUMBER"]
    preview_base = f"https://deploy-preview-{pr_num}--data99-site.netlify.app"

    preview_slides = [f"{preview_base}/{p}" for p in payload["slides_paths"]]
    payload["pr_number"] = int(pr_num)
    payload["pr_url"] = os.environ["PR_URL"]
    payload["branch"] = os.environ["BRANCH"]
    payload["preview_blog_url"] = f"{preview_base}/blog/{payload['slug']}.html"
    payload["preview_cover_url"] = f"{preview_base}/{payload['blog_cover_path']}"
    payload["preview_slides_urls"] = preview_slides
    for idx, s_url in enumerate(preview_slides, start=1):
        payload[f"preview_slide_{idx}_url"] = s_url
    payload["preview_linkedin_pdf_url"] = f"{preview_base}/{payload['linkedin_pdf_path']}"

    # Wait for Netlify Deploy Preview to finish building before notifying Make.com
    wait_for_preview(payload["preview_cover_url"], timeout_sec=75)

    resp = requests.post(webhook_url, json=payload, timeout=30)
    resp.raise_for_status()
    print("[ok] Payload enviado ao Make.com:", resp.status_code)


if __name__ == "__main__":
    main()
