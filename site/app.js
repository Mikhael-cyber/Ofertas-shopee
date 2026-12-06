// Ofertas Shopee — catálogo estático que lê deals.json (mesma pasta) via fetch.
// Sem frameworks nem CDNs. Ordenação, busca e filtro acontecem no navegador.

(function () {
  'use strict';

  var ALL_CATEGORIES = ['Eletrônicos', 'Games', 'Casa', 'Beleza', 'Moda', 'Brinquedos', 'Esporte', 'Outros'];

  var grid = document.getElementById('deals-grid');
  var chipsContainer = document.getElementById('category-chips');
  var searchInput = document.getElementById('search');
  var sortSelect = document.getElementById('sort');
  var emptyState = document.getElementById('empty-state');
  var errorState = document.getElementById('error-state');
  var updatedEl = document.getElementById('updated-at');

  var deals = [];
  var activeCategory = 'Todas';
  var searchTerm = '';
  var sortMode = 'recent';

  function formatPrice(value) {
    if (typeof value !== 'number' || isNaN(value)) return '';
    return value.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL' });
  }

  function formatDateTime(iso) {
    if (!iso) return '';
    var date = new Date(iso);
    if (isNaN(date.getTime())) return '';
    return date.toLocaleString('pt-BR', {
      day: '2-digit', month: '2-digit', year: 'numeric',
      hour: '2-digit', minute: '2-digit'
    });
  }

  function escapeHtml(text) {
    return String(text == null ? '' : text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function createCard(deal) {
    var article = document.createElement('article');
    article.className = 'card';

    var imageHtml;
    if (deal.image) {
      imageHtml = '<img class="card-image" src="' + escapeHtml(deal.image) + '" alt="" loading="lazy">';
    } else {
      imageHtml = '<div class="card-image-placeholder" aria-hidden="true">🛍️</div>';
    }

    var oldPriceHtml = '';
    if (typeof deal.old_price === 'number' && deal.old_price > deal.price) {
      oldPriceHtml = '<span class="card-old-price">' + escapeHtml(formatPrice(deal.old_price)) + '</span>';
    }

    var couponHtml = '';
    if (deal.coupon) {
      couponHtml = '<span class="card-coupon">Cupom: ' + escapeHtml(deal.coupon) + '</span>';
    }

    var blurbHtml = '';
    if (deal.ai_blurb) {
      blurbHtml = '<p class="card-blurb">' + escapeHtml(deal.ai_blurb) + '</p>';
    }

    var metaParts = [];
    if (deal.posted_at) metaParts.push('Postado em ' + escapeHtml(formatDateTime(deal.posted_at)));
    if (deal.source_channel) metaParts.push('via @' + escapeHtml(deal.source_channel));
    var metaHtml = metaParts.length
      ? '<p class="card-meta">' + metaParts.join(' · ') + '</p>'
      : '';

    article.innerHTML =
      imageHtml +
      '<div class="card-body">' +
        '<div class="card-top">' +
          '<span class="badge-shopee">Shopee</span>' +
          '<span class="card-category">' + escapeHtml(deal.category || 'Outros') + '</span>' +
        '</div>' +
        '<h3 class="card-title">' + escapeHtml(deal.title || 'Oferta sem título') + '</h3>' +
        blurbHtml +
        '<div class="card-prices">' +
          '<span class="card-price">' + escapeHtml(formatPrice(deal.price)) + '</span>' +
          oldPriceHtml +
        '</div>' +
        couponHtml +
        metaHtml +
        '<a class="card-button" href="' + escapeHtml(deal.link || '#') + '" target="_blank" rel="noopener sponsored">Ver oferta</a>' +
      '</div>';

    return article;
  }

  function getFilteredDeals() {
    var term = searchTerm.trim().toLowerCase();
    var filtered = deals.filter(function (deal) {
      var matchesCategory = activeCategory === 'Todas' || (deal.category || 'Outros') === activeCategory;
      var matchesSearch = !term || String(deal.title || '').toLowerCase().includes(term);
      return matchesCategory && matchesSearch;
    });

    filtered.sort(function (a, b) {
      if (sortMode === 'price-asc') {
        return (a.price || 0) - (b.price || 0);
      }
      // Mais recentes primeiro (posted_at decrescente; sem data vai para o fim).
      var timeA = a.posted_at ? new Date(a.posted_at).getTime() : 0;
      var timeB = b.posted_at ? new Date(b.posted_at).getTime() : 0;
      return timeB - timeA;
    });

    return filtered;
  }

  function render() {
    var filtered = getFilteredDeals();
    grid.innerHTML = '';
    filtered.forEach(function (deal) {
      grid.appendChild(createCard(deal));
    });
    emptyState.hidden = filtered.length !== 0;
  }

  function renderChips() {
    var present = {};
    deals.forEach(function (deal) {
      present[deal.category || 'Outros'] = true;
    });
    // Mostrar só as categorias que existem nos dados, na ordem fixa, mais "Todas".
    var categories = ['Todas'].concat(ALL_CATEGORIES.filter(function (cat) {
      return present[cat];
    }));

    chipsContainer.innerHTML = '';
    categories.forEach(function (cat) {
      var button = document.createElement('button');
      button.type = 'button';
      button.className = 'chip' + (cat === activeCategory ? ' active' : '');
      button.textContent = cat;
      button.setAttribute('aria-pressed', cat === activeCategory ? 'true' : 'false');
      button.addEventListener('click', function () {
        activeCategory = cat;
        renderChips();
        render();
      });
      chipsContainer.appendChild(button);
    });
  }

  searchInput.addEventListener('input', function () {
    searchTerm = searchInput.value;
    render();
  });

  sortSelect.addEventListener('change', function () {
    sortMode = sortSelect.value;
    render();
  });

  fetch('deals.json')
    .then(function (response) {
      if (!response.ok) throw new Error('HTTP ' + response.status);
      return response.json();
    })
    .then(function (data) {
      deals = Array.isArray(data.deals) ? data.deals : [];
      if (data.updated_at) {
        updatedEl.textContent = 'Atualizado em ' + formatDateTime(data.updated_at) + '.';
      }
      renderChips();
      render();
    })
    .catch(function (error) {
      console.error('Falha ao carregar deals.json:', error);
      errorState.hidden = false;
      emptyState.hidden = true;
    });
})();
