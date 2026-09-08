(() => {
  const root = document.querySelector('[data-vy-email]');
  if (!root) return;
  const $ = (selector) => root.querySelector(selector);
  const esc = (value) => String(value ?? '').replace(/[&<>\"']/g, (char) => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',"'":'&#39;'}[char]));
  const api = async (url, options = {}) => {
    const response = await fetch(url, { headers: {'Content-Type': 'application/json'}, ...options });
    const body = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(body.message || body.error || `Request failed (${response.status})`);
    return body;
  };
  const link = (url, label) => {
    if (!url) return '<span class="ve-muted">No public profile found</span>';
    return `<a href="${esc(encodeURI(url))}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`;
  };
  const button = (label, action, id, disabled = false) => `<button type="button" class="ve-secondary" data-action="${action}" data-id="${esc(id)}" ${disabled ? 'disabled' : ''}>${label}</button>`;
  function candidateCard(item) {
    const sources = (item.sources || []).slice(0, 3).map(source => `<li>${link(source.url, source.title || source.url)}</li>`).join('');
    const canAct = Boolean(item.id);
    const status = item.validationStatus || item.validation_status || 'unverified';
    let actions = canAct && item.email ? button(status === 'accepted' ? 'Send again' : 'Send test email', 'test', item.id) : '';
    if (status === 'accepted') actions += button('I received it — validate', 'confirm', item.id);
    return `<article class="ve-candidate"><h3>${esc(item.personName || item.person_name)}</h3><div class="ve-role">${esc(item.role)} · confidence ${Number(item.confidence || 0)}%</div><div class="ve-email">${esc(item.email || 'No email found')}</div><div class="ve-muted">${esc(item.emailSource || 'No source')}</div><div>LinkedIn: ${link(item.linkedinUrl || item.linkedin_url, 'open profile')}</div><ul class="ve-source-list">${sources || '<li class="ve-muted">No source links returned</li>'}</ul><div class="ve-actions">${actions}</div><p class="ve-status ${status}">${status === 'validated' ? 'Validated after explicit receipt confirmation.' : status === 'accepted' ? 'Message accepted by ACS; delivery still needs your confirmation.' : 'Unverified lead — review before sending.'}</p></article>`;
  }
  function renderCandidates(items) {
    $('#ve-results').hidden = false;
    $('#ve-result-count').textContent = `${items.length} lead${items.length === 1 ? '' : 's'}`;
    $('#ve-candidates').innerHTML = items.map(candidateCard).join('') || '<p class="ve-muted">No candidates found. Try the company’s legal name.</p>';
  }
  function renderSaved(items) {
    if (!items) return;
    if (!items.length) { $('#ve-saved').innerHTML = '<p class="ve-muted ve-empty">No saved contacts yet.</p>'; return; }
    $('#ve-saved').innerHTML = items.map(item => `<div class="ve-saved-row"><strong>${esc(item.personName || item.person_name)}</strong><span class="ve-email">${esc(item.email || '—')}</span><span class="ve-status ${item.validation_status}">${esc(item.validation_status)}</span></div>`).join('');
  }
  async function loadConfig() {
    try {
      const data = await api('/vy_email_system/config');
      $('#ve-config').innerHTML = `<h2>Capabilities</h2><p><strong>Public research:</strong> available</p><p><strong>Database:</strong> ${data.database ? 'available' : 'not configured'}</p><p><strong>Test email:</strong> ${data.email ? 'available' : 'not configured'}</p><p class="ve-muted">${data.email ? 'A test message is sent only when you click the button.' : 'Configure ACS email to enable test messages.'}</p>`;
      if (data.signedIn && data.database) await loadSaved();
    } catch (error) { $('#ve-config').innerHTML = `<h2>Capabilities</h2><p class="ve-muted">${esc(error.message)}</p>`; }
  }
  async function loadSaved() {
    try { renderSaved((await api('/vy_email_system/contacts')).contacts); }
    catch (error) { $('#ve-saved').innerHTML = `<p class="ve-muted">${esc(error.message)}</p>`; }
  }
  $('#ve-search-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    const company = $('#ve-company').value.trim();
    $('#ve-search-status').textContent = 'Searching public sources…';
    try { const data = await api('/vy_email_system/research', {method: 'POST', body: JSON.stringify({company})}); renderCandidates(data.candidates || []); $('#ve-search-status').textContent = data.notice || ''; }
    catch (error) { $('#ve-search-status').textContent = error.message; }
  });
  root.addEventListener('click', async (event) => {
    const control = event.target.closest('[data-action]');
    if (!control) return;
    const id = control.dataset.id;
    control.disabled = true;
    try {
      const route = control.dataset.action === 'test' ? `/vy_email_system/contacts/${id}/test` : `/vy_email_system/contacts/${id}/confirm`;
      const data = await api(route, {method: 'POST', body: '{}'});
      if (data.contact) renderCandidates([data.contact]);
      await loadSaved();
    } catch (error) { control.insertAdjacentHTML('afterend', `<span class="ve-muted">${esc(error.message)}</span>`); control.disabled = false; }
  });
  $('#ve-refresh').addEventListener('click', loadSaved);
  loadConfig();
})();
