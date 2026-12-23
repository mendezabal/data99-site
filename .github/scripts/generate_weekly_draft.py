#!/usr/bin/env python3
"""
Data99 Weekly AI-in-Management Content Engine.
1. Fetches fresh PT-BR news on AI in business management (last 7 days via Google News RSS).
2. Uses Google Gemini API to pick the most relevant story for PME directors and generate:
   - SEO Blog Article (credibility focus)
   - 5-Slide Carousel JSON (engagement focus)
   - LinkedIn & Instagram captions
   - Photorealistic editorial blog cover prompt
3. Generates blog cover photo via Gemini Image API (with automatic editorial fallback).
4. Renders 1200x630 blog cover, 5 Instagram PNG slides (1080x1350), and LinkedIn 5-page PDF.
5. Writes blog/<slug>.html and updates blog.html, sitemap.xml, feed.xml, and history.
"""

import base64
import datetime as dt
import email.utils
import html
import io
import json
import os
import re
import shutil
import sys
import unicodedata
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

import requests
from PIL import Image

# Allow importing sibling render_visuals.py
SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent.parent
sys.path.insert(0, str(SCRIPT_DIR))

from render_visuals import render_blog_cover, render_carousel  # noqa: E402

SITE_URL = "https://data99.com.br"
LINKEDIN_PROFILE = "https://www.linkedin.com/company/data99-brasil"
INSTAGRAM_PROFILE = "https://www.instagram.com/data99.com.br"
WHATSAPP_BASE = "https://wa.me/5551995827368"

STATE_DIR = REPO_ROOT / ".github" / "state"
HISTORY_FILE = STATE_DIR / "published_history.json"
DRAFT_META_FILE = STATE_DIR / "latest_draft.json"

RSS_QUERIES = [
    "inteligência artificial gestão empresas when:7d",
    "IA empresas produtividade ERP BI financeiro when:7d",
    "inteligência artificial PME negócios gestão when:7d",
]

TEXT_MODELS_FALLBACK = [
    os.getenv("GEMINI_TEXT_MODEL", "").strip(),
    "gemini-3-flash-preview",
    "gemini-3.1-flash",
    "gemini-3-flash",
    "gemini-2.5-flash",
    "gemini-2.5-pro",
]

IMAGE_MODELS_FALLBACK = [
    os.getenv("GEMINI_IMAGE_MODEL", "").strip(),
    "gemini-3.1-flash-image-preview",
    "gemini-3.1-flash-image",
    "gemini-3-pro-image-preview",
    "gemini-2.5-flash-image",
]


def discover_gemini_models(api_key: str):
    """Query live /v1beta/models so the pipeline never breaks when Google upgrades model IDs."""
    text_candidates: List[str] = [m for m in TEXT_MODELS_FALLBACK if m]
    image_candidates: List[str] = [m for m in IMAGE_MODELS_FALLBACK if m]

    try:
        resp = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": api_key, "pageSize": 100},
            timeout=25,
        )
        resp.raise_for_status()
        models = resp.json().get("models", [])
    except Exception as exc:
        print(f"[warn] Não foi possível listar modelos do Gemini ({exc}); usando lista padrão.")
        return list(dict.fromkeys(text_candidates)), list(dict.fromkeys(image_candidates))

    live_text: List[str] = []
    live_image: List[str] = []
    skip_words = (
        "embedding", "aqa", "tts", "audio", "robotics", "computer-use",
        "deep-research", "veo", "lyria", "neon", "hydrogen", "carbon",
        "argon", "helium", "xenon", "krypton", "radon",
    )

    for m in models:
        methods = m.get("supportedGenerationMethods") or []
        if "generateContent" not in methods:
            continue
        raw_name = (m.get("name") or "").replace("models/", "").strip()
        low = raw_name.lower()
        if not low.startswith("gemini-"):
            continue
        if any(w in low for w in skip_words):
            continue
        if "image" in low:
            live_image.append(raw_name)
        elif "flash" in low or "pro" in low:
            live_text.append(raw_name)

    def sort_key(name: str):
        low = name.lower()
        # Prefer newer major.minor versions first, then flash over pro, then non-lite, then stable over preview
        nums = [int(n) for n in re.findall(r"\d+", low)[:2]]
        ver = (nums[0] if len(nums) > 0 else 0, nums[1] if len(nums) > 1 else 0)
        is_flash = 1 if "flash" in low and "lite" not in low else 0
        is_pro = 1 if "pro" in low else 0
        not_lite = 0 if "lite" in low else 1
        not_exp = 0 if ("exp" in low or "thinking" in low) else 1
        return (ver, is_flash, not_lite, is_pro, not_exp, name)

    live_text.sort(key=sort_key, reverse=True)
    live_image.sort(key=sort_key, reverse=True)

    print(f"[info] Modelos texto ativos detectados: {live_text[:6]}")
    print(f"[info] Modelos imagem ativos detectados: {live_image[:4]}")

    env_text = os.getenv("GEMINI_TEXT_MODEL", "").strip()
    env_img = os.getenv("GEMINI_IMAGE_MODEL", "").strip()
    final_text = ([env_text] if env_text else []) + live_text + text_candidates
    final_img = ([env_img] if env_img else []) + live_image + image_candidates
    return list(dict.fromkeys(final_text)), list(dict.fromkeys(final_img))

PT_MONTHS = {
    1: "Jan", 2: "Fev", 3: "Mar", 4: "Abr", 5: "Mai", 6: "Jun",
    7: "Jul", 8: "Ago", 9: "Set", 10: "Out", 11: "Nov", 12: "Dez",
}


def slugify(text: str, max_len: int = 64) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    norm = re.sub(r"[^a-zA-Z0-9]+", "-", norm.lower()).strip("-")
    norm = re.sub(r"-{2,}", "-", norm)
    return norm[:max_len].rstrip("-") or f"ia-gestao-{dt.date.today().isoformat()}"


def load_history() -> List[Dict]:
    if HISTORY_FILE.is_file():
        try:
            return json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            return []
    return []


def save_history(items: List[Dict]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    HISTORY_FILE.write_text(json.dumps(items[-120:], ensure_ascii=False, indent=2), encoding="utf-8")


def fetch_recent_news(exclude_titles: List[str], exclude_topic: str = "") -> List[Dict]:
    seen_titles = {t.lower().strip() for t in exclude_titles if t}
    exclude_terms = [w.lower() for w in re.split(r"[\s,;]+", exclude_topic) if len(w) >= 4]
    candidates: List[Dict] = []

    headers = {"User-Agent": "Mozilla/5.0 (compatible; Data99RadarBot/1.0)"}
    for q in RSS_QUERIES:
        url = (
            "https://news.google.com/rss/search?"
            f"q={urllib.parse.quote(q)}&hl=pt-BR&gl=BR&ceid=BR:pt-419"
        )
        try:
            resp = requests.get(url, headers=headers, timeout=20)
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
        except Exception as exc:
            print(f"[warn] Falha ao ler RSS ({q}): {exc}")
            continue

        for item in root.findall("./channel/item"):
            raw_title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            source_el = item.find("source")
            source_name = (source_el.text or "").strip() if source_el is not None else ""

            if not raw_title or not link:
                continue

            # Strip trailing " - Source" from Google News title
            title = raw_title
            if source_name and title.endswith(f" - {source_name}"):
                title = title[: -(len(source_name) + 3)].strip()

            key = title.lower()
            if key in seen_titles:
                continue
            if exclude_terms and any(term in key for term in exclude_terms):
                continue

            seen_titles.add(key)
            candidates.append({
                "title": title,
                "source": source_name or "Notícias de Negócios",
                "url": link,
                "published_date": pub_date,
            })

    return candidates[:18]


def call_gemini_json(api_key: str, prompt: str, models: List[str]) -> Dict:
    last_err = None
    for model in models[:10]:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.55,
                "responseMimeType": "application/json",
            },
        }
        try:
            resp = requests.post(endpoint, params={"key": api_key}, json=payload, timeout=50)
            if resp.status_code in (400, 404, 429, 500, 503):
                print(f"[info] Modelo texto {model} retornou HTTP {resp.status_code}, tentando próximo...")
                last_err = f"{model}: HTTP {resp.status_code} {resp.text[:200]}"
                continue
            resp.raise_for_status()
            body = resp.json()
            text = body["candidates"][0]["content"]["parts"][0]["text"]
            text = re.sub(r"^```json\s*|\s*```$", "", text.strip())
            parsed = json.loads(text)
            if isinstance(parsed, list) and parsed and isinstance(parsed[0], dict):
                parsed = parsed[0]
            if not isinstance(parsed, dict) or "blog" not in parsed or "carousel" not in parsed:
                raise ValueError(f"JSON retornado sem chaves esperadas (tipo={type(parsed).__name__})")
            print(f"[ok] Conteúdo JSON gerado via {model}")
            return parsed
        except Exception as exc:
            last_err = exc
            print(f"[warn] Erro no modelo texto {model}: {exc}")
    raise RuntimeError(f"Falha ao chamar Gemini API (texto): {last_err}")


def _validate_and_save_photo(img_bytes: bytes, out_raw_path: Path) -> Optional[str]:
    """Verify bytes decode as a sharp wide photograph before saving."""
    if not img_bytes or len(img_bytes) < 20000:
        return None
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            w, h = im.size
            if w < 700 or h < 380:
                return None
            out_raw_path.parent.mkdir(parents=True, exist_ok=True)
            im.convert("RGB").save(out_raw_path, "JPEG", quality=93)
            return str(out_raw_path)
    except Exception:
        return None


def fetch_pexels_photo(query: str, out_raw_path: Path, used_urls: Set[str]) -> Tuple[Optional[str], str]:
    """Layer 2: Free Pexels Editorial Photography API (requires optional PEXELS_API_KEY secret)."""
    pexels_key = os.getenv("PEXELS_API_KEY", "").strip()
    if not pexels_key:
        return None, ""
    queries = [query, "modern corporate office laptop analytics", "business strategy meeting executive"]
    headers = {"Authorization": pexels_key, "User-Agent": "Data99BlogBot/1.0"}
    for q in dict.fromkeys(q.strip() for q in queries if q and q.strip()):
        try:
            resp = requests.get(
                "https://api.pexels.com/v1/search",
                params={"query": q, "orientation": "landscape", "size": "large", "per_page": 15},
                headers=headers,
                timeout=20,
            )
            if resp.status_code != 200:
                print(f"[info] Pexels retornou HTTP {resp.status_code}")
                continue
            for photo in resp.json().get("photos", []):
                src_url = (photo.get("src") or {}).get("large2x") or (photo.get("src") or {}).get("large") or ""
                if not src_url or src_url in used_urls:
                    continue
                img_resp = requests.get(src_url, headers={"User-Agent": "Data99BlogBot/1.0"}, timeout=25)
                if img_resp.status_code == 200:
                    saved = _validate_and_save_photo(img_resp.content, out_raw_path)
                    if saved:
                        print(f"[ok] Foto editorial única obtida via Pexels ({q}): {src_url}")
                        return saved, src_url
        except Exception as exc:
            print(f"[warn] Erro Pexels ({q}): {exc}")
    return None, ""


def fetch_openverse_photo(query: str, out_raw_path: Path, used_urls: Set[str]) -> Tuple[Optional[str], str]:
    """Layer 3: Keyless Openverse Commercial Wide Photography API (free, zero API key needed)."""
    queries = [
        query,
        "modern office laptop business",
        "corporate meeting executive office",
        "finance analytics desk technology",
        "data center server technology modern",
    ]
    api_headers = {"User-Agent": "Data99BlogBot/1.0 (https://data99.com.br)"}
    dl_headers = {"User-Agent": "Data99BlogBot/1.0 (https://data99.com.br)", "Accept": "image/*,*/*;q=0.8"}

    for q in dict.fromkeys(q.strip() for q in queries if q and q.strip()):
        try:
            resp = requests.get(
                "https://api.openverse.org/v1/images/",
                params={"q": q, "license_type": "commercial", "aspect_ratio": "wide", "page_size": 20},
                headers=api_headers,
                timeout=20,
            )
            if resp.status_code != 200:
                continue
            for item in resp.json().get("results", []):
                u = (item.get("url") or "").strip()
                if not u or u in used_urls:
                    continue
                if (item.get("width") or 0) < 800:
                    continue
                ext = u.lower().split("?")[0]
                if not ext.endswith((".jpg", ".jpeg", ".png", ".webp")):
                    continue
                try:
                    img_resp = requests.get(u, headers=dl_headers, timeout=18)
                    if img_resp.status_code == 200:
                        saved = _validate_and_save_photo(img_resp.content, out_raw_path)
                        if saved:
                            print(f"[ok] Foto editorial única obtida via Openverse ({q}): {u}")
                            return saved, u
                except Exception:
                    continue
        except Exception as exc:
            print(f"[warn] Erro Openverse ({q}): {exc}")
    return None, ""


def call_gemini_image(
    api_key: str,
    image_prompt_en: str,
    photo_query_en: str,
    out_raw_path: Path,
    models: List[str],
    used_urls: Set[str],
) -> Tuple[Optional[str], str]:
    """
    Acquire a 100% unique, credibility-focused editorial blog cover photo:
      1. Gemini Native Image API (if key has image quota enabled)
      2. Pexels API (if optional PEXELS_API_KEY secret is set)
      3. Openverse Commercial Photography API (free, zero API key, anti-repeat)
      4. None -> render_blog_cover() renders one of 6 unique Dark Tech editorial compositions.
    """
    full_prompt = (
        f"{image_prompt_en}. "
        "Editorial corporate photography for a premium B2B management and data analytics blog. "
        "Modern Brazilian business environment, clean architecture, natural cinematic lighting, "
        "subtle dark moody tones with refined warm amber/gold accents, shallow depth of field, "
        "ultra realistic 35mm photography. STRICTLY NO text, NO letters, NO numbers, NO logos, "
        "NO watermarks, NO glowing sci-fi holograms or robot clichés. Landscape 16:9 composition."
    )
    for model in models[:4]:
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for modalities in (["TEXT", "IMAGE"], ["IMAGE"]):
            payload = {
                "contents": [{"parts": [{"text": full_prompt}]}],
                "generationConfig": {"responseModalities": modalities},
            }
            try:
                resp = requests.post(endpoint, params={"key": api_key}, json=payload, timeout=75)
                if resp.status_code in (400, 403, 404, 429):
                    print(f"[info] Gemini imagem {model} ({modalities}) HTTP {resp.status_code}: {resp.text[:140]}")
                    if resp.status_code in (403, 404, 429):
                        break
                    continue
                resp.raise_for_status()
                data = resp.json()
                for cand in data.get("candidates", []):
                    for part in cand.get("content", {}).get("parts", []):
                        inline = part.get("inlineData") or part.get("inline_data")
                        if inline and inline.get("data"):
                            saved = _validate_and_save_photo(base64.b64decode(inline["data"]), out_raw_path)
                            if saved:
                                print(f"[ok] Foto editorial gerada via Gemini ({model})")
                                return saved, f"gemini:{model}"
            except Exception as exc:
                print(f"[warn] Erro ao gerar foto via {model}: {exc}")

    # Layer 2: Pexels (optional free API key)
    saved, src_url = fetch_pexels_photo(photo_query_en, out_raw_path, used_urls)
    if saved:
        return saved, src_url

    # Layer 3: Openverse (free, zero API key required)
    saved, src_url = fetch_openverse_photo(photo_query_en, out_raw_path, used_urls)
    if saved:
        return saved, src_url

    print("[info] Usando fallback editorial Dark Tech multi-tema para capa do blog.")
    return None, ""


def build_prompt(news_list: List[Dict], today_str: str, exclude_topic: str) -> str:
    news_json = json.dumps(news_list, ensure_ascii=False, indent=2)
    extra_rule = f"\n- EVITE repetir ou escolher pauta parecida com: {exclude_topic}" if exclude_topic else ""
    return f"""Você é o editor-chefe e estrategista de conteúdo B2B da Data99 (https://data99.com.br).
A Data99 desenvolve dashboards de BI integrados a ERPs (como Omie e iMuv), sistemas web/apps sob medida e automações com IA para PMEs e médias empresas brasileiras.

Data de hoje: {today_str}.
Abaixo estão as notícias reais mais recentes dos últimos 7 dias sobre IA na gestão de empresas:
{news_json}

TAREFA:
1. Escolha a ÚNICA notícia mais relevante, séria e aplicável para donos de empresas, diretores financeiros e gestores operacionais de PMEs brasileiras (evite fofoca de celebridades, lançamentos puramente de entretenimento ou clickbait sem impacto real na gestão).{extra_rule}
2. Crie um pacote editorial completo em português do Brasil (PT-BR impecável, sem jargões vazios, tom consultivo, executivo e prático):
   - Um ARTIGO DE BLOG focado em CREDIBILIDADE, profundidade prática e SEO orgânico (conectando naturalmente a notícia com dados organizados, dashboards de BI, ERP e automações — sem parecer panfleto forçado).
   - Um CARROSSEL DE 5 SLIDES focado em ENGAJAMENTO para LinkedIn (PDF) e Instagram (4:5 PNG). Use **duplo asterisco** apenas nas 2 ou 3 palavras-chave que devem brilhar em dourado nos títulos/perguntas! Respeite rigidamente os limites de caracteres para o design ficar limpo e legível.
   - Uma LEGENDA PARA LINKEDIN (tom executivo B2B, gancho forte nas 2 primeiras linhas, 3 pontos práticos, pergunta para gerar comentários e menção ao artigo completo no blog).
   - Uma LEGENDA PARA INSTAGRAM (escaneável, direta, foco em salvamento e compartilhamento, menção ao link na bio e 6-8 hashtags relevantes).
   - Um PROMPT DE FOTO EDITORIAL EM INGLÊS (`image_prompt_en`) para a capa do blog (cena corporativa realista, sóbria, foco em credibilidade — sem texto e sem robôs clichês).

RETORNE EXATAMENTE ESTE JSON VÁLIDO (sem texto fora do JSON):
{{
  "selected_news": {{
    "title": "Título original da notícia escolhida",
    "source": "Nome do veículo",
    "url": "URL exata da notícia escolhida",
    "published_date": "Data original"
  }},
  "slug": "slug-curto-seo-sem-acentos-max-55-chars",
  "blog": {{
    "title": "Título H1 forte e confiável para o blog (60-82 caracteres)",
    "seo_title": "Título SEO curto (50-60 chars) — Blog Data99",
    "meta_description": "Meta description persuasiva com 135-155 caracteres",
    "lead": "Parágrafo de abertura de 2 linhas contextualizando o tema para gestores",
    "read_time_min": 4,
    "tags": "ia gestao empresas inteligencia artificial bi dashboards erp automacoes",
    "image_caption": "Legenda editorial curta (1 linha) para a imagem de capa do artigo",
    "image_prompt_en": "Editorial photography prompt in English describing a realistic executive/business management scene matching the article topic",
    "photo_search_query_en": "3 to 4 English stock-photo keywords specific to this article (e.g. 'finance laptop office', 'cybersecurity server room', 'executive boardroom meeting')",
    "intro_paragraphs": [
      "Primeiro parágrafo conectando a notícia recente ao cenário das empresas brasileiras.",
      "Segundo parágrafo aprofundando o porquê de isso importar agora."
    ],
    "sections": [
      {{
        "heading": "Subtítulo H2 claro e escaneável",
        "paragraphs": ["Parágrafo prático e claro.", "Segundo parágrafo opcional."],
        "bullets": ["<strong>Ponto 1:</strong> explicação objetiva.", "<strong>Ponto 2:</strong> explicação objetiva.", "<strong>Ponto 3:</strong> explicação objetiva."]
      }},
      {{
        "heading": "Segundo subtítulo H2 (ex: Como aplicar na prática na sua empresa)",
        "paragraphs": ["Explicação prática sem promessas irreais, mostrando a importância de dados confiáveis no ERP antes da IA."],
        "bullets": ["<strong>Passo 1:</strong> ação concreta.", "<strong>Passo 2:</strong> ação concreta.", "<strong>Passo 3:</strong> ação concreta."]
      }}
    ],
    "callout_title": "Como a Data99 ajuda empresas nessa transição",
    "callout_text": "Parágrafo curto conectando dados organizados (dashboards integrados ao ERP) e automações sob medida ao tema do artigo.",
    "cta_heading": "Quer levar inteligência de dados e automações para a gestão da sua empresa?",
    "cta_text": "Converse com a Data99 no WhatsApp e entenda por onde começar com retorno rápido e sem trocar seu ERP."
  }},
  "carousel": {{
    "slide1": {{
      "kicker": "IA NA GESTÃO • RADAR SEMANAL",
      "headline": "Manchete forte de 8 a 13 palavras com **2 a 4 palavras** destacadas",
      "subheadline": "Complemento curto de no máximo 110 caracteres gerando curiosidade executiva.",
      "badge": "ANÁLISE SEMANAL DATA99",
      "highlight_note": "Frase curta (max 70 chars) sobre o que o gestor vai descobrir nos slides"
    }},
    "slide2": {{
      "title": "O que mudou na **gestão com IA** (max 45 chars)",
      "paragraphs": [
        "Parágrafo 1 resumindo o fato da notícia (max 155 chars).",
        "Parágrafo 2 explicando a implicação direta para empresas (max 155 chars)."
      ],
      "metric_label": "DESTAQUE DA SEMANA (max 28 chars)",
      "metric_value": "Dado ou frase curta de impacto (max 24 chars)",
      "metric_caption": "Explicação objetiva do destaque em até 120 caracteres."
    }},
    "slide3": {{
      "title": "3 impactos práticos na **sua operação** (max 45 chars)",
      "items": [
        {{"heading": "Título curto (max 34 chars)", "text": "Explicação direta em até 115 caracteres."}},
        {{"heading": "Título curto (max 34 chars)", "text": "Explicação direta em até 115 caracteres."}},
        {{"heading": "Título curto (max 34 chars)", "text": "Explicação direta em até 115 caracteres."}}
      ]
    }},
    "slide4": {{
      "title": "Na prática: **onde está a diferença** (max 45 chars)",
      "left_title": "Gestão Reativa",
      "left_points": [
        "Dor real 1 (max 58 chars)",
        "Dor real 2 (max 58 chars)",
        "Dor real 3 (max 58 chars)",
        "Dor real 4 (max 58 chars)"
      ],
      "right_title": "Dados + IA",
      "right_points": [
        "Ganho prático 1 (max 58 chars)",
        "Ganho prático 2 (max 58 chars)",
        "Ganho prático 3 (max 58 chars)",
        "Ganho prático 4 (max 58 chars)"
      ]
    }},
    "slide5": {{
      "question": "Pergunta aberta de engajamento para gestores com **palavras-chave** destacadas (max 95 chars)?",
      "cta_subtext": "Convite curto (max 115 chars) para comentar sua realidade e ler o artigo completo no blog."
    }}
  }},
  "linkedin_caption": "Texto completo para LinkedIn (800-1300 caracteres, quebras de linha limpas, gancho forte, 3 insights, pergunta final e link placeholder {{BLOG_URL}} + hashtags)",
  "instagram_caption": "Texto completo para Instagram (500-900 caracteres, escaneável, CTA para salvar/enviar para um sócio ou gestor, menção ao link na bio data99.com.br/blog + 6-8 hashtags)"
}}"""


def format_pt_date(d: dt.date) -> str:
    return f"{d.day:02d} {PT_MONTHS[d.month]} {d.year}"


def render_article_html(
    slug: str,
    blog: Dict,
    selected_news: Dict,
    pub_date: dt.date,
    cover_rel_from_blog: str,
    cover_abs_url: str,
) -> str:
    article_url = f"{SITE_URL}/blog/{slug}.html"
    date_iso = pub_date.isoformat()
    date_pt = format_pt_date(pub_date)
    read_time = int(blog.get("read_time_min") or 4)
    title_esc = html.escape(blog["title"])
    seo_title_esc = html.escape(blog.get("seo_title") or f"{blog['title']} — Blog Data99")
    desc_esc = html.escape(blog["meta_description"])
    lead_esc = html.escape(blog["lead"])
    caption_esc = html.escape(blog.get("image_caption") or blog["title"])
    wa_text = urllib.parse.quote(f"Olá! Li o artigo \"{blog['title']}\" no Blog da Data99 e quero conversar.")
    share_li = urllib.parse.quote(article_url, safe="")
    share_wa = urllib.parse.quote(f"Artigo da Data99: {blog['title']} — {article_url}")

    body_parts: List[str] = []
    for p in blog.get("intro_paragraphs", []):
        body_parts.append(f"        <p>{html.escape(p)}</p>")

    for sec in blog.get("sections", []):
        body_parts.append(f"\n        <h2>{html.escape(sec['heading'])}</h2>")
        for p in sec.get("paragraphs", []):
            body_parts.append(f"        <p>{html.escape(p)}</p>")
        bullets = sec.get("bullets") or []
        if bullets:
            body_parts.append("        <ul>")
            for b in bullets:
                # Allow <strong> tags from Gemini while escaping everything else safely
                safe_b = html.escape(b).replace("&lt;strong&gt;", "<strong>").replace("&lt;/strong&gt;", "</strong>")
                body_parts.append(f"          <li>{safe_b}</li>")
            body_parts.append("        </ul>")

    callout_title = html.escape(blog.get("callout_title") or "Como a Data99 ajuda na prática")
    callout_text = html.escape(blog.get("callout_text") or "")
    cta_heading = html.escape(blog.get("cta_heading") or "Quer aplicar IA e BI na gestão da sua empresa?")
    cta_text = html.escape(blog.get("cta_text") or "Converse com a Data99 no WhatsApp.")

    source_name = html.escape(selected_news.get("source") or "Notícias de Negócios")
    source_title = html.escape(selected_news.get("title") or "")
    source_url = html.escape(selected_news.get("url") or "")

    ld_json = json.dumps({
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": blog["title"],
        "description": blog["meta_description"],
        "image": cover_abs_url,
        "datePublished": date_iso,
        "dateModified": date_iso,
        "author": {"@type": "Organization", "name": "Data99"},
        "publisher": {"@type": "Organization", "name": "Data99", "url": SITE_URL},
        "mainEntityOfPage": article_url,
    }, ensure_ascii=False, indent=4)

    body_html = "\n".join(body_parts)
    source_block = ""
    if source_url:
        source_block = f"""
        <p class="article-source-note">
          <strong>Fonte de referência:</strong> {source_name} —
          <a href="{source_url}" target="_blank" rel="noopener noreferrer">{source_title}</a>.
        </p>"""

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="color-scheme" content="dark">
  <meta name="theme-color" content="#07080A">
  <title>{seo_title_esc}</title>
  <meta name="description" content="{desc_esc}">
  <link rel="canonical" href="{article_url}">

  <meta property="og:title" content="{title_esc}">
  <meta property="og:description" content="{desc_esc}">
  <meta property="og:type" content="article">
  <meta property="og:url" content="{article_url}">
  <meta property="article:published_time" content="{date_iso}">
  <meta property="article:section" content="IA na Gestão">
  <meta property="og:image" content="{cover_abs_url}">
  <meta property="og:image:width" content="1200">
  <meta property="og:image:height" content="630">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:image" content="{cover_abs_url}">

  <link rel="icon" type="image/svg+xml" href="../assets/favicon.svg">
  <!-- Google tag (gtag.js) -->
  <script async src="https://www.googletagmanager.com/gtag/js?id=G-PXSSEVXQ3F"></script>
  <script>
    window.dataLayer = window.dataLayer || [];
    function gtag(){{dataLayer.push(arguments);}}
    gtag('js', new Date());
    gtag('config', 'G-PXSSEVXQ3F');
  </script>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;700&family=Plus+Jakarta+Sans:wght@400;500;600;700&family=Space+Grotesk:wght@600;700;800&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="../styles.css">

  <script type="application/ld+json">
{ld_json}
  </script>
</head>
<body>
  <div class="scroll-progress" id="scrollProgress" aria-hidden="true"></div>
  <div class="ambient-bg" aria-hidden="true">
    <div class="ambient-grid"></div>
    <div class="ambient-glow ambient-glow-1"></div>
  </div>

  <header class="navbar" id="navbar">
    <div class="container nav-inner">
      <a href="../index.html" class="brand" aria-label="Data99 — Ir para o início">
        <img src="../assets/logo-data99.svg" alt="Data99" width="112" height="48">
      </a>
      <nav class="nav-links" aria-label="Navegação principal">
        <a href="../dashboards-erp-omie.html">Dashboards &amp; BI</a>
        <a href="../sistemas-e-apps.html">Sistemas &amp; Apps</a>
        <a href="../automacoes.html">Automações</a>
        <a href="../blog.html" class="active">Blog</a>
        <a href="../index.html#contato">Contato</a>
      </nav>
      <div class="nav-actions">
        <a href="{WHATSAPP_BASE}?text={wa_text}" target="_blank" rel="noopener noreferrer" class="btn btn-primary btn-sm">Falar no WhatsApp</a>
        <button type="button" class="menu-toggle" id="menuToggle" aria-label="Abrir menu" aria-expanded="false" aria-controls="mobileMenu">
          <span></span><span></span><span></span>
        </button>
      </div>
    </div>
    <div class="mobile-menu" id="mobileMenu" hidden>
      <nav class="mobile-nav">
        <a href="../index.html">Início</a>
        <a href="../blog.html">Blog</a>
        <a href="../index.html#contato">Contato</a>
      </nav>
    </div>
  </header>

  <main class="article-page">
    <article class="article-container">
      <nav class="breadcrumb" aria-label="Caminho">
        <a href="../index.html">Início</a> /
        <a href="../blog.html">Blog</a> /
        <span>IA na Gestão</span>
      </nav>

      <header class="article-header">
        <div class="blog-meta">
          <span class="blog-cat">IA na Gestão</span>
          <span class="blog-time">{date_pt} • {read_time} min de leitura</span>
        </div>
        <h1>{title_esc}</h1>
        <p class="article-lead">{lead_esc}</p>

        <div class="article-meta-bar">
          <div class="author-tag">Por <strong>Equipe Data99</strong></div>
          <div class="share-bar">
            <a href="https://www.linkedin.com/sharing/share-offsite/?url={share_li}" target="_blank" rel="noopener noreferrer" class="share-btn">
              Compartilhar no LinkedIn
            </a>
            <a href="https://wa.me/?text={share_wa}" target="_blank" rel="noopener noreferrer" class="share-btn">
              WhatsApp
            </a>
            <button type="button" class="share-btn" data-copy-url="{article_url}">
              Copiar link
            </button>
          </div>
        </div>
      </header>

      <figure class="article-hero-figure">
        <img src="{cover_rel_from_blog}" alt="{title_esc}" width="1200" height="630" loading="eager">
        <figcaption>{caption_esc}</figcaption>
      </figure>

      <div class="article-body">
{body_html}

        <div class="article-callout">
          <strong>{callout_title}</strong>
          <p>
            {callout_text}
            Conheça nossas soluções de
            <a href="../automacoes.html" style="color: var(--gold); text-decoration: underline;">automações empresariais</a>
            e <a href="../dashboards-erp-omie.html" style="color: var(--gold); text-decoration: underline;">dashboards integrados ao ERP</a>.
          </p>
        </div>{source_block}
      </div>

      <!-- SOCIAL_LINKS_START -->
      <section class="article-social-discussion">
        <h3>Participe desta discussão nas redes da Data99</h3>
        <p>Veja também o carrossel resumo e os comentários de outros gestores no LinkedIn e no Instagram.</p>
        <div class="article-social-links">
          <a href="{LINKEDIN_PROFILE}" target="_blank" rel="noopener noreferrer" class="social-btn">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path fill="currentColor" d="M6.94 8.5H3.56V19.5h3.38V8.5ZM5.25 3A1.97 1.97 0 1 0 5.3 6.94 1.97 1.97 0 0 0 5.25 3ZM20.44 13.02c0-3.32-1.77-4.86-4.14-4.86-1.91 0-2.76 1.05-3.24 1.78V8.5H9.69c.04.99 0 11 0 11h3.37v-6.14c0-.33.02-.66.12-.89.26-.66.86-1.34 1.87-1.34 1.32 0 1.85 1 1.85 2.48V19.5h3.37v-6.48h.17Z"/></svg>
            Ver no LinkedIn
          </a>
          <a href="{INSTAGRAM_PROFILE}" target="_blank" rel="noopener noreferrer" class="social-btn">
            <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="5" fill="none" stroke="currentColor" stroke-width="1.8"/><circle cx="12" cy="12" r="4" fill="none" stroke="currentColor" stroke-width="1.8"/><circle cx="17.5" cy="6.5" r="1.2" fill="currentColor"/></svg>
            Ver no Instagram
          </a>
        </div>
      </section>
      <!-- SOCIAL_LINKS_END -->

      <section class="article-cta-box">
        <h3>{cta_heading}</h3>
        <p>{cta_text}</p>
        <div class="article-cta-actions">
          <a href="{WHATSAPP_BASE}?text={wa_text}" target="_blank" rel="noopener noreferrer" class="btn btn-primary">
            Conversar no WhatsApp
          </a>
          <a href="../automacoes.html" class="btn btn-ghost">Ver soluções de Automação</a>
        </div>
      </section>

      <section class="related-section">
        <h2>Continue lendo</h2>
        <div class="related-grid">
          <article class="blog-card">
            <span class="blog-cat">BI &amp; ERP Omie</span>
            <h3><a href="dre-gerencial-automatica-erp-omie.html">DRE gerencial automática no ERP Omie: como acompanhar margem e lucro sem planilhas</a></h3>
            <a href="dre-gerencial-automatica-erp-omie.html" class="read-more">Ler artigo →</a>
          </article>
          <article class="blog-card">
            <span class="blog-cat">Automações</span>
            <h3><a href="como-eliminar-planilhas-manuais-com-automacoes.html">Como eliminar planilhas manuais e tarefas repetitivas com automações</a></h3>
            <a href="como-eliminar-planilhas-manuais-com-automacoes.html" class="read-more">Ler artigo →</a>
          </article>
        </div>
      </section>
    </article>
  </main>

  <footer class="footer">
    <div class="container footer-inner">
      <div class="footer-brand">
        <img src="../assets/logo-data99.svg" alt="Data99" width="96" height="41">
        <span>Dados. Insights. Decisões.</span>
      </div>
      <div class="footer-links">
        <a href="../index.html">Início</a>
        <a href="../blog.html">Blog</a>
        <a href="{INSTAGRAM_PROFILE}" target="_blank" rel="noopener noreferrer">Instagram</a>
        <a href="{LINKEDIN_PROFILE}" target="_blank" rel="noopener noreferrer">LinkedIn</a>
      </div>
      <p class="footer-copy">© <span id="year">{pub_date.year}</span> Data99. Todos os direitos reservados.</p>
    </div>
  </footer>

  <script src="../script.js"></script>
</body>
</html>
"""


def update_blog_index(slug: str, blog: Dict, pub_date: dt.date, cover_rel_from_root: str) -> None:
    blog_index = REPO_ROOT / "blog.html"
    content = blog_index.read_text(encoding="utf-8")
    if f"blog/{slug}.html" in content:
        return

    marker = "<!-- AUTO_BLOG_POSTS_START -->"
    if marker not in content:
        raise RuntimeError("Marcador <!-- AUTO_BLOG_POSTS_START --> não encontrado em blog.html")

    title_esc = html.escape(blog["title"])
    desc_esc = html.escape(blog["meta_description"])
    tags_esc = html.escape(blog.get("tags") or "ia gestao empresas")
    read_time = int(blog.get("read_time_min") or 4)
    date_pt = format_pt_date(pub_date)

    card_html = f"""{marker}
          <!-- Auto: {pub_date.isoformat()} -->
          <article class="blog-card spotlight-card reveal" data-category="ia-gestao" data-tags="{tags_esc}">
            <a href="blog/{slug}.html" class="blog-card-cover">
              <img src="{cover_rel_from_root}" alt="{title_esc}" width="1200" height="630" loading="lazy">
            </a>
            <div class="blog-meta">
              <span class="blog-cat">IA na Gestão</span>
              <span class="blog-time">{read_time} min de leitura</span>
            </div>
            <h3>
              <a href="blog/{slug}.html">
                {title_esc}
              </a>
            </h3>
            <p>
              {desc_esc}
            </p>
            <div class="blog-card-footer">
              <span class="blog-time">{date_pt}</span>
              <a href="blog/{slug}.html" class="read-more">Ler artigo →</a>
            </div>
          </article>"""

    blog_index.write_text(content.replace(marker, card_html, 1), encoding="utf-8")


def update_sitemap(slug: str, pub_date: dt.date) -> None:
    sitemap_path = REPO_ROOT / "sitemap.xml"
    content = sitemap_path.read_text(encoding="utf-8")
    article_url = f"{SITE_URL}/blog/{slug}.html"
    if article_url in content:
        return

    date_iso = pub_date.isoformat()
    # Update blog.html lastmod
    content = re.sub(
        r"(<loc>https://data99\.com\.br/blog\.html</loc>\s*<lastmod>)[^<]+(</lastmod>)",
        rf"\g<1>{date_iso}\g<2>",
        content,
        count=1,
    )
    new_entry = f"""  <url>
    <loc>{article_url}</loc>
    <lastmod>{date_iso}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.85</priority>
  </url>
</urlset>"""
    sitemap_path.write_text(content.replace("</urlset>", new_entry, 1), encoding="utf-8")


def update_rss_feed(slug: str, blog: Dict, pub_dt: dt.datetime) -> None:
    feed_path = REPO_ROOT / "feed.xml"
    content = feed_path.read_text(encoding="utf-8")
    article_url = f"{SITE_URL}/blog/{slug}.html"
    if article_url in content:
        return

    rfc2822 = email.utils.format_datetime(pub_dt)
    content = re.sub(
        r"<lastBuildDate>[^<]+</lastBuildDate>",
        f"<lastBuildDate>{rfc2822}</lastBuildDate>",
        content,
        count=1,
    )
    title_esc = html.escape(blog["title"])
    desc_esc = html.escape(blog["meta_description"])
    new_item = f"""    <item>
      <title>{title_esc}</title>
      <link>{article_url}</link>
      <guid>{article_url}</guid>
      <pubDate>{rfc2822}</pubDate>
      <category>IA na Gestão</category>
      <description>{desc_esc}</description>
    </item>

    <item>"""
    feed_path.write_text(content.replace("    <item>", new_item, 1), encoding="utf-8")


def main() -> None:
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("Erro: variável de ambiente GEMINI_API_KEY não configurada.")

    exclude_topic = os.getenv("EXCLUDE_TOPIC", "").strip()
    brt = dt.timezone(dt.timedelta(hours=-3))
    now_brt = dt.datetime.now(brt)
    today = now_brt.date()

    history = load_history()
    prev_titles = [h.get("news_title", "") for h in history]
    used_photo_urls: Set[str] = {h.get("image_source_url", "") for h in history if h.get("image_source_url")}

    print("[1/5] Pesquisando notícias recentes sobre IA na gestão...")
    news = fetch_recent_news(prev_titles, exclude_topic=exclude_topic)
    if not news:
        raise SystemExit("Nenhuma notícia recente encontrada no RSS.")
    print(f"      Encontradas {len(news)} notícias candidatas.")

    print("[2/5] Detectando modelos ativos e gerando conteúdo via Google Gemini...")
    text_models, image_models = discover_gemini_models(api_key)
    prompt = build_prompt(news, today.isoformat(), exclude_topic)
    pkg = call_gemini_json(api_key, prompt, text_models)

    selected_news = pkg["selected_news"]
    blog = pkg["blog"]
    carousel = pkg["carousel"]

    base_slug = slugify(pkg.get("slug") or blog["title"])
    slug = f"{today.strftime('%Y-%m')}-{base_slug}" if (REPO_ROOT / "blog" / f"{base_slug}.html").exists() else base_slug
    article_url = f"{SITE_URL}/blog/{slug}.html"

    linkedin_url_utm = f"{article_url}?utm_source=linkedin&utm_medium=social&utm_campaign=blog_ia"
    instagram_url_utm = f"{article_url}?utm_source=instagram&utm_medium=social&utm_campaign=blog_ia"
    linkedin_caption = (pkg.get("linkedin_caption") or "").replace("{BLOG_URL}", linkedin_url_utm)
    instagram_caption = (pkg.get("instagram_caption") or "").replace("{BLOG_URL}", instagram_url_utm)

    print(f"[3/5] Obtendo foto editorial única do blog ({slug})...")
    raw_photo_tmp = STATE_DIR / f"raw_{slug}.jpg"
    raw_photo, photo_source_url = call_gemini_image(
        api_key,
        blog.get("image_prompt_en", "Modern corporate executive office"),
        blog.get("photo_search_query_en", "corporate executive office laptop"),
        raw_photo_tmp,
        image_models,
        used_photo_urls,
    )

    cover_rel_root = f"assets/blog/{slug}.jpg"
    cover_abs_path = REPO_ROOT / cover_rel_root
    render_blog_cover(
        output_path=str(cover_abs_path),
        raw_photo_path=raw_photo,
        category="IA na Gestão",
        headline=blog["title"],
        slug=slug,
    )

    print("[4/5] Renderizando carrossel (5 PNGs Instagram + PDF LinkedIn)...")
    social_dir_rel = f"assets/social/{slug}"
    social_dir_abs = REPO_ROOT / social_dir_rel
    render_carousel(carousel, str(social_dir_abs), cover_photo=raw_photo)

    if raw_photo_tmp.exists():
        raw_photo_tmp.unlink()

    print("[5/5] Gravando artigo e atualizando blog.html, sitemap.xml e feed.xml...")
    article_html = render_article_html(
        slug=slug,
        blog=blog,
        selected_news=selected_news,
        pub_date=today,
        cover_rel_from_blog=f"../{cover_rel_root}",
        cover_abs_url=f"{SITE_URL}/{cover_rel_root}",
    )
    (REPO_ROOT / "blog" / f"{slug}.html").write_text(article_html, encoding="utf-8")

    # Build unlisted preview bundle under drafts/<slug>/ (noindex, blocked in robots.txt)
    # so email previews & live article review work 100% on https://data99.com.br without Deploy Previews.
    draft_dir = REPO_ROOT / "drafts" / slug
    draft_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(cover_abs_path, draft_dir / "cover.jpg")
    for i in range(1, 6):
        shutil.copy2(social_dir_abs / f"slide-{i}.jpg", draft_dir / f"slide-{i}.jpg")
    shutil.copy2(social_dir_abs / "carrossel-linkedin.pdf", draft_dir / "carrossel-linkedin.pdf")

    preview_banner = (
        '<div style="background:#F5C217;color:#07080A;text-align:center;padding:10px 16px;'
        'font-family:sans-serif;font-weight:700;font-size:14px;position:sticky;top:0;z-index:999;">'
        'MODO PRÉVIA (RASCUNHO) — Este artigo ainda NÃO está publicado em data99.com.br/blog.html'
        '</div>'
    )
    preview_html = (
        re.sub(r"  <!-- Google tag \(gtag\.js\) -->.*?</script>\s*<script>.*?</script>\s*", "", article_html, flags=re.DOTALL)
        .replace('<meta name="color-scheme" content="dark">', '<meta name="robots" content="noindex, nofollow">\n  <meta name="color-scheme" content="dark">', 1)
        .replace(f'src="../{cover_rel_root}"', 'src="cover.jpg"')
        .replace('href="../', 'href="../../')
        .replace('src="../', 'src="../../')
        .replace('<body>', f'<body>\n  {preview_banner}', 1)
    )
    (draft_dir / "preview.html").write_text(preview_html, encoding="utf-8")

    update_blog_index(slug, blog, today, cover_rel_root)
    update_sitemap(slug, today)
    update_rss_feed(slug, blog, now_brt)

    history.append({
        "date": today.isoformat(),
        "slug": slug,
        "blog_title": blog["title"],
        "news_title": selected_news.get("title", ""),
        "news_url": selected_news.get("url", ""),
        "image_source_url": photo_source_url,
    })
    save_history(history)

    draft_payload = {
        "date": today.isoformat(),
        "slug": slug,
        "title": blog["title"],
        "meta_description": blog["meta_description"],
        "news_title": selected_news.get("title", ""),
        "news_source": selected_news.get("source", ""),
        "news_url": selected_news.get("url", ""),
        "blog_url": article_url,
        "blog_cover_path": cover_rel_root,
        "blog_cover_url": f"{SITE_URL}/{cover_rel_root}",
        "slides_paths": [f"{social_dir_rel}/slide-{i}.jpg" for i in range(1, 6)],
        "slides_urls": [f"{SITE_URL}/{social_dir_rel}/slide-{i}.jpg" for i in range(1, 6)],
        "linkedin_pdf_path": f"{social_dir_rel}/carrossel-linkedin.pdf",
        "linkedin_pdf_url": f"{SITE_URL}/{social_dir_rel}/carrossel-linkedin.pdf",
        "linkedin_caption": linkedin_caption,
        "instagram_caption": instagram_caption,
    }
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    DRAFT_META_FILE.write_text(json.dumps(draft_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    # Public non-secret manifest so Make.com Scenario 2 can fetch captions & media URLs in 1 HTTP GET
    (social_dir_abs / "post-data.json").write_text(
        json.dumps(draft_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"[ok] Rascunho concluído! Slug: {slug}")


if __name__ == "__main__":
    main()
