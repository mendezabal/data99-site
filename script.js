(() => {
  'use strict';

  const WHATSAPP_NUMBER = '5551995827368';

  // 1. Dynamic footer year
  const yearEl = document.getElementById('year');
  if (yearEl) yearEl.textContent = String(new Date().getFullYear());

  // 2. Scroll progress bar, navbar glass state & floating WhatsApp visibility
  const progressBar = document.getElementById('scrollProgress');
  const navbar = document.getElementById('navbar');
  const whatsappFab = document.querySelector('.whatsapp-fab');

  const onScroll = () => {
    const scrollTop = window.scrollY;
    const docHeight = document.documentElement.scrollHeight - window.innerHeight;
    const pct = docHeight > 0 ? Math.min(100, (scrollTop / docHeight) * 100) : 0;
    if (progressBar) progressBar.style.width = `${pct}%`;
    if (navbar) navbar.classList.toggle('scrolled', scrollTop > 24);
    if (whatsappFab) whatsappFab.classList.toggle('is-visible', scrollTop > 320);
  };
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();

  // 3. Mobile menu drawer
  const menuToggle = document.getElementById('menuToggle');
  const mobileMenu = document.getElementById('mobileMenu');

  const closeMobileMenu = () => {
    if (!menuToggle || !mobileMenu) return;
    menuToggle.setAttribute('aria-expanded', 'false');
    mobileMenu.hidden = true;
  };

  if (menuToggle && mobileMenu) {
    menuToggle.addEventListener('click', () => {
      const open = menuToggle.getAttribute('aria-expanded') === 'true';
      menuToggle.setAttribute('aria-expanded', String(!open));
      mobileMenu.hidden = open;
    });

    mobileMenu.querySelectorAll('a').forEach((link) => {
      link.addEventListener('click', closeMobileMenu);
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') closeMobileMenu();
    });
  }

  // 4. Scroll-reveal choreography with IntersectionObserver
  const revealEls = document.querySelectorAll('.reveal');
  if ('IntersectionObserver' in window && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('is-visible');
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12, rootMargin: '0px 0px -40px 0px' }
    );
    revealEls.forEach((el) => observer.observe(el));
  } else {
    revealEls.forEach((el) => el.classList.add('is-visible'));
  }

  // 5. Cursor-tracking luminous spotlight on cards
  document.querySelectorAll('.spotlight-card').forEach((card) => {
    card.addEventListener('pointermove', (e) => {
      const rect = card.getBoundingClientRect();
      card.style.setProperty('--mx', `${e.clientX - rect.left}px`);
      card.style.setProperty('--my', `${e.clientY - rect.top}px`);
    });
  });

  // 6. Interactive Hero BI Dashboard Switcher (Financeiro / Comercial / Operação)
  const VIEWS = {
    financeiro: {
      title: 'Evolução de Faturamento & Margem (Últimos 6 meses)',
      kpis: [
        { label: 'Receita Mensal', value: 'R$ 482,9k', delta: '+24,8%', tone: 'positive' },
        { label: 'Margem Líquida', value: '31,4%', delta: '+4,2 pp', tone: 'positive' },
        { label: 'Inadimplência', value: '1,8%', delta: '-38%', tone: 'gold' },
      ],
      points: [[16, 132], [102, 114], [188, 100], [274, 74], [360, 56], [444, 26]],
      meta: [[16, 122], [102, 104], [188, 94], [274, 86], [360, 72], [444, 60]],
    },
    comercial: {
      title: 'Conversão & Ticket Médio (Integrado ao CRM + Omie)',
      kpis: [
        { label: 'Vendas no Mês', value: '194', delta: '+31,2%', tone: 'positive' },
        { label: 'Ticket Médio', value: 'R$ 2.489', delta: '+12,5%', tone: 'positive' },
        { label: 'Taxa Conversão', value: '34,6%', delta: '+6,1 pp', tone: 'gold' },
      ],
      points: [[16, 140], [102, 106], [188, 112], [274, 68], [360, 46], [444, 22]],
      meta: [[16, 128], [102, 118], [188, 104], [274, 92], [360, 80], [444, 66]],
    },
    operacao: {
      title: 'Ordens de Serviço & PCP no Prazo (Tempo Real)',
      kpis: [
        { label: 'OS no Prazo', value: '96,4%', delta: '+18,0%', tone: 'positive' },
        { label: 'Tempo Médio OS', value: '1h 42m', delta: '-27%', tone: 'positive' },
        { label: 'Horas Poupadas', value: '148h/mês', delta: 'Automação', tone: 'gold' },
      ],
      points: [[16, 126], [102, 118], [188, 86], [274, 70], [360, 42], [444, 20]],
      meta: [[16, 118], [102, 112], [188, 102], [274, 96], [360, 88], [444, 78]],
    },
  };

  const toPath = (pts) => pts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'} ${x} ${y}`).join(' ');
  const toArea = (pts) => `${toPath(pts)} L ${pts[pts.length - 1][0]} 160 L ${pts[0][0]} 160 Z`;

  const goldLine = document.getElementById('chartGoldLine');
  const goldArea = document.getElementById('chartGoldArea');
  const metaLine = document.getElementById('chartMetaLine');
  const chartNodes = document.getElementById('chartNodes');
  const chartTitle = document.getElementById('chartTitle');

  const renderDashboardView = (key) => {
    const view = VIEWS[key];
    if (!view) return;

    if (chartTitle) chartTitle.textContent = view.title;

    view.kpis.forEach((kpi, idx) => {
      const i = idx + 1;
      const labelEl = document.getElementById(`kpiLabel${i}`);
      const valEl = document.getElementById(`kpiVal${i}`);
      const deltaEl = document.getElementById(`kpiDelta${i}`);
      if (labelEl) labelEl.textContent = kpi.label;
      if (valEl) valEl.textContent = kpi.value;
      if (deltaEl) {
        deltaEl.textContent = kpi.delta;
        deltaEl.className = `kpi-delta ${kpi.tone}`;
      }
    });

    if (goldLine && goldArea && metaLine && chartNodes) {
      goldLine.setAttribute('d', toPath(view.points));
      goldArea.setAttribute('d', toArea(view.points));
      metaLine.setAttribute('d', toPath(view.meta));

      // Replay smooth line draw animation
      goldLine.style.animation = 'none';
      void goldLine.getBoundingClientRect();
      goldLine.style.animation = '';

      const circles = chartNodes.querySelectorAll('circle');
      view.points.forEach(([x, y], i) => {
        if (circles[i]) {
          circles[i].setAttribute('cx', String(x));
          circles[i].setAttribute('cy', String(y));
        }
      });
    }
  };

  const tabs = document.querySelectorAll('.dash-tab');
  tabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      tabs.forEach((t) => {
        t.classList.remove('active');
        t.setAttribute('aria-selected', 'false');
      });
      tab.classList.add('active');
      tab.setAttribute('aria-selected', 'true');
      renderDashboardView(tab.dataset.view);
    });
  });

  // 7. Quick WhatsApp contact form composer
  const form = document.getElementById('whatsappForm');
  if (form) {
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const nome = (document.getElementById('nome')?.value || '').trim();
      const empresa = (document.getElementById('empresa')?.value || '').trim();
      const assunto = (document.getElementById('assunto')?.value || '').trim();
      const mensagem = (document.getElementById('mensagem')?.value || '').trim();

      if (!nome) {
        document.getElementById('nome')?.focus();
        return;
      }

      const linhas = [
        `Olá! Meu nome é ${nome}${empresa ? ` (${empresa})` : ''}.`,
        `Vim pelo site da Data99 com interesse em: *${assunto}*.`,
      ];
      if (mensagem) linhas.push(`Detalhes: ${mensagem}`);

      const url = `https://wa.me/${WHATSAPP_NUMBER}?text=${encodeURIComponent(linhas.join('\n'))}`;
      if (typeof window.gtag === 'function') {
        window.gtag('event', 'whatsapp_click', {
          event_category: 'lead',
          event_label: `form:${assunto || 'contato'}`,
          page_path: window.location.pathname,
        });
      }
      window.open(url, '_blank', 'noopener,noreferrer');
    });
  }

  // 7b. GA4 Lead & Social Click Tracking (WhatsApp, LinkedIn, Instagram)
  document.addEventListener('click', (e) => {
    const link = e.target.closest?.('a[href]');
    if (!link || typeof window.gtag !== 'function') return;
    const href = link.getAttribute('href') || '';
    if (href.includes('wa.me/5551995827368')) {
      window.gtag('event', 'whatsapp_click', {
        event_category: 'lead',
        event_label: (link.textContent || 'whatsapp').trim().slice(0, 60),
        page_path: window.location.pathname,
      });
    } else if (href.includes('linkedin.com/company/data99')) {
      window.gtag('event', 'social_click', {
        event_category: 'social',
        event_label: 'linkedin',
        page_path: window.location.pathname,
      });
    } else if (href.includes('instagram.com/data99')) {
      window.gtag('event', 'social_click', {
        event_category: 'social',
        event_label: 'instagram',
        page_path: window.location.pathname,
      });
    }
  });

  // 8. Blog category filter + instant keyword search
  const filterButtons = document.querySelectorAll('.filter-pill[data-category]');
  const blogCards = document.querySelectorAll('.blog-card[data-category]');
  const blogSearchInput = document.getElementById('blogSearch');
  const blogEmpty = document.getElementById('blogEmpty');

  if (blogCards.length > 0) {
    let activeCategory = 'todos';
    const normalize = (str) =>
      str
        .toLowerCase()
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '');

    const applyBlogFilters = () => {
      const term = normalize((blogSearchInput?.value || '').trim());
      let visibleCount = 0;

      blogCards.forEach((card) => {
        const cat = card.dataset.category || '';
        const searchable = normalize(`${card.textContent || ''} ${card.dataset.tags || ''}`);
        const matchCat = activeCategory === 'todos' || cat === activeCategory;
        const matchTerm = !term || searchable.includes(term);
        const show = matchCat && matchTerm;
        card.hidden = !show;
        if (show) visibleCount += 1;
      });

      if (blogEmpty) blogEmpty.hidden = visibleCount > 0;
    };

    filterButtons.forEach((btn) => {
      btn.addEventListener('click', () => {
        activeCategory = btn.dataset.category || 'todos';
        filterButtons.forEach((b) => {
          const isActive = b === btn;
          b.classList.toggle('active', isActive);
          b.setAttribute('aria-pressed', String(isActive));
        });
        applyBlogFilters();
      });
    });

    if (blogSearchInput) {
      blogSearchInput.addEventListener('input', applyBlogFilters);
    }
  }

  // 9. Article copy-link feedback button
  document.querySelectorAll('[data-copy-url]').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const url = btn.getAttribute('data-copy-url') || window.location.href;
      try {
        await navigator.clipboard.writeText(url);
      } catch {
        // Fallback when clipboard API is unavailable on non-HTTPS local preview
        const input = document.createElement('input');
        input.value = url;
        document.body.appendChild(input);
        input.select();
        document.execCommand('copy');
        input.remove();
      }
      const original = btn.innerHTML;
      btn.textContent = '✓ Link copiado!';
      setTimeout(() => {
        btn.innerHTML = original;
      }, 2200);
    });
  });
})();
