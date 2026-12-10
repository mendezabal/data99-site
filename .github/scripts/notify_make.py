#!/usr/bin/env python3
"""Sends the weekly draft payload + Netlify Deploy Preview URLs to Make.com Webhook."""

import json
import os
from pathlib import Path
import requests

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
DRAFT_FILE = REPO_ROOT / ".github" / "state" / "latest_draft.json"


def main() -> None:
    webhook_url = os.environ.get("MAKE_DRAFT_WEBHOOK_URL", "").strip()
    if not webhook_url:
        print("[info] MAKE_DRAFT_WEBHOOK_URL ainda não configurado — pulando envio ao Make.com.")
        return

    payload = json.loads(DRAFT_FILE.read_text(encoding="utf-8"))
    pr_num = os.environ["PR_NUMBER"]
    preview_base = f"https://deploy-preview-{pr_num}--data99-site.netlify.app"

    payload["pr_number"] = int(pr_num)
    payload["pr_url"] = os.environ["PR_URL"]
    payload["branch"] = os.environ["BRANCH"]
    payload["preview_blog_url"] = f"{preview_base}/blog/{payload['slug']}.html"
    payload["preview_cover_url"] = f"{preview_base}/{payload['blog_cover_path']}"
    payload["preview_slides_urls"] = [f"{preview_base}/{p}" for p in payload["slides_paths"]]
    payload["preview_linkedin_pdf_url"] = f"{preview_base}/{payload['linkedin_pdf_path']}"

    resp = requests.post(webhook_url, json=payload, timeout=30)
    resp.raise_for_status()
    print("[ok] Payload enviado ao Make.com:", resp.status_code)


if __name__ == "__main__":
    main()
