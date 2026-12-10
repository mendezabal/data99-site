#!/usr/bin/env python3
"""
Updates the social discussion block inside blog/<slug>.html with the exact
published LinkedIn and Instagram post URLs returned by Make.com.
"""

import argparse
import html
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
LINKEDIN_DEFAULT = "https://www.linkedin.com/company/data99-brasil"
INSTAGRAM_DEFAULT = "https://www.instagram.com/data99.com.br"


def update_links(slug: str, linkedin_url: str, instagram_url: str) -> None:
    article_path = REPO_ROOT / "blog" / f"{slug}.html"
    if not article_path.is_file():
        raise SystemExit(f"Artigo não encontrado: {article_path}")

    content = article_path.read_text(encoding="utf-8")
    pattern = re.compile(r"<!-- SOCIAL_LINKS_START -->.*?<!-- SOCIAL_LINKS_END -->", re.DOTALL)
    if not pattern.search(content):
        raise SystemExit("Marcadores SOCIAL_LINKS_START / SOCIAL_LINKS_END não encontrados.")

    li_href = html.escape(linkedin_url.strip() or LINKEDIN_DEFAULT)
    ig_href = html.escape(instagram_url.strip() or INSTAGRAM_DEFAULT)
    li_label = "Ver publicação no LinkedIn" if linkedin_url.strip() else "Ver no LinkedIn"
    ig_label = "Ver carrossel no Instagram" if instagram_url.strip() else "Ver no Instagram"

    replacement = f"""<!-- SOCIAL_LINKS_START -->
      <section class="article-social-discussion">
        <h3>Participe desta discussão nas redes da Data99</h3>
        <p>Confira também o carrossel resumo e os comentários de outros gestores sobre este tema no LinkedIn e no Instagram.</p>
        <div class="article-social-links">
          <a href="{li_href}" target="_blank" rel="noopener noreferrer" class="social-btn">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M6.94 8.5H3.56V19.5h3.38V8.5ZM5.25 3A1.97 1.97 0 1 0 5.3 6.94 1.97 1.97 0 0 0 5.25 3ZM20.44 13.02c0-3.32-1.77-4.86-4.14-4.86-1.91 0-2.76 1.05-3.24 1.78V8.5H9.69c.04.99 0 11 0 11h3.37v-6.14c0-.33.02-.66.12-.89.26-.66.86-1.34 1.87-1.34 1.32 0 1.85 1 1.85 2.48V19.5h3.37v-6.48h.17Z"/></svg>
            {li_label}
          </a>
          <a href="{ig_href}" target="_blank" rel="noopener noreferrer" class="social-btn">
            <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="currentColor" stroke-width="1.8"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="1.8"/><circle cx="17.5" cy="6.5" r="1.2" fill="currentColor"/></svg>
            {ig_label}
          </a>
        </div>
      </section>
      <!-- SOCIAL_LINKS_END -->"""

    updated = pattern.sub(lambda _: replacement, content, count=1)
    article_path.write_text(updated, encoding="utf-8")
    print(f"[ok] Links sociais atualizados em blog/{slug}.html")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--slug", required=True)
    parser.add_argument("--linkedin-url", default="")
    parser.add_argument("--instagram-url", default="")
    args = parser.parse_args()
    update_links(args.slug, args.linkedin_url, args.instagram_url)


if __name__ == "__main__":
    main()
