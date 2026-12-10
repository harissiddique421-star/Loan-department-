// Tooba AI chat page: sends the question without a page reload and shows the answer.
// Without JavaScript the form still works as a normal post.
(function () {
  var form = document.getElementById('ai-form');
  var box = document.getElementById('ai-msgs');
  if (!form || !box) return;
  var ta = form.querySelector('textarea');
  var btn = form.querySelector('button');

  function bottom() { box.scrollTop = box.scrollHeight; }
  function add(cls, text, html) {
    var empty = box.querySelector('.ai-empty'); if (empty) empty.remove();
    var d = document.createElement('div');
    d.className = 'ai-msg ' + cls; d.setAttribute('dir', 'auto');
    if (html) {
      d.innerHTML = html;   // server-escaped Markdown (see ai_markdown in app.py)
      var c = document.createElement('button'); c.type = 'button'; c.className = 'ai-copy'; c.setAttribute('data-copy', ''); c.textContent = 'Copy';
      d.appendChild(c);
    } else { d.textContent = text; }
    box.appendChild(d); bottom(); return d;
  }

  ta.addEventListener('keydown', function (e) {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); form.requestSubmit(); }
  });

  form.addEventListener('submit', function (e) {
    e.preventDefault();
    var msg = ta.value.trim();
    if (!msg || btn.disabled) return;
    add('me', msg);
    ta.value = ''; btn.disabled = true;
    var wait = add('bot wait', 'Tooba AI soch raha hai…');
    var fd = new FormData(form); fd.set('message', msg);
    fetch(form.action, { method: 'POST', body: fd, headers: { 'Accept': 'application/json' }, credentials: 'same-origin' })
      .then(function (r) { return r.json().catch(function () { return { ok: false, error: 'Kuch ghalat ho gaya. Page refresh kar ke dobara koshish karein.' }; }); })
      .then(function (j) {
        wait.remove();
        if (!j.ok) { add('err', j.error || 'Jawab nahi mila.'); ta.value = msg; return; }
        add('bot', '', j.answer_html);
        if (j.url && location.pathname !== j.url) { window.location.href = j.url; }   // first question made a new chat
      })
      .catch(function () { wait.remove(); add('err', 'Internet ya server se rabta nahi hua. Dobara koshish karein.'); ta.value = msg; })
      .finally(function () { btn.disabled = false; ta.focus(); });
  });

  box.addEventListener('click', function (e) {
    var c = e.target.closest('[data-copy]'); if (!c) return;
    var clone = c.parentNode.cloneNode(true); clone.querySelector('[data-copy]').remove();
    navigator.clipboard && navigator.clipboard.writeText(clone.innerText.trim()).then(function () {
      c.textContent = 'Copied'; setTimeout(function () { c.textContent = 'Copy'; }, 1500);
    });
  });
  bottom();
})();
