// Widget flutuante "Pergunte à IA" — fala com o backend ai/ask.py
// (mesma origem, POST /api/ask). No GitHub Pages o site é estático e
// não há backend: nesse caso o fetch falha e o widget mostra uma
// mensagem honesta explicando que o assistente precisa do backend
// rodando. Nenhuma chave é usada aqui no navegador.

(function () {
  'use strict';

  var BACKEND_OFFLINE_MSG = 'O assistente de IA precisa do backend rodando. '
    + 'Aqui no GitHub Pages o site é só o catálogo estático, sem o serviço de IA. '
    + 'Para usar o assistente, rode o backend com "python3 ai/ask.py" e abra o site por ele.';

  var panel = document.getElementById('ai-panel');
  var toggle = document.getElementById('ai-toggle');
  var closeBtn = document.getElementById('ai-close');
  var form = document.getElementById('ai-form');
  var input = document.getElementById('ai-input');
  var messages = document.getElementById('ai-messages');
  var sendBtn = document.getElementById('ai-send');

  if (!panel || !toggle || !form) return;

  function escapeHtml(text) {
    return String(text == null ? '' : text)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function addMessage(text, who) {
    var div = document.createElement('div');
    div.className = 'ai-message ai-message-' + who;
    div.innerHTML = escapeHtml(text).replace(/\n/g, '<br>');
    messages.appendChild(div);
    messages.scrollTop = messages.scrollHeight;
    return div;
  }

  function setOpen(open) {
    panel.hidden = !open;
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open) input.focus();
  }

  toggle.addEventListener('click', function () {
    setOpen(panel.hidden);
  });

  closeBtn.addEventListener('click', function () {
    setOpen(false);
  });

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    var question = input.value.trim();
    if (!question) return;
    addMessage(question, 'user');
    input.value = '';
    sendBtn.disabled = true;
    var thinking = addMessage('Pensando nas ofertas...', 'ai');

    fetch('/api/ask', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: question })
    })
      .then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || 'HTTP ' + response.status);
          return data;
        });
      })
      .then(function (data) {
        thinking.innerHTML = escapeHtml(data.answer || 'Sem resposta.').replace(/\n/g, '<br>');
      })
      .catch(function () {
        thinking.innerHTML = escapeHtml(BACKEND_OFFLINE_MSG).replace(/\n/g, '<br>');
      })
      .finally(function () {
        sendBtn.disabled = false;
        messages.scrollTop = messages.scrollHeight;
      });
  });
})();
