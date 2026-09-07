(() => {
  const root = document.querySelector('[data-secondbrain]'); if (!root) return;
  let config, workspace, conversation;
  const $ = (s) => root.querySelector(s);
  const json = async (url, options = {}) => { const r = await fetch(url, {credentials:'same-origin', headers:{'Content-Type':'application/json', ...(options.headers||{})}, ...options}); const data = await r.json().catch(() => ({})); if (!r.ok) throw new Error(data.message || data.error || `Request failed (${r.status})`); return data; };
  const mutation = (method, body) => ({method, body: JSON.stringify(body), headers:{'X-CSRF-Token': config.csrfToken}});
  const show = (node, text, cls='') => { node.textContent = text; node.className = cls; };
  async function boot() {
    config = await json('/secondbrain/config');
    if (!config.signedIn) { show($('#sb-auth'), 'Sign in with Google to create a private workspace.'); return; }
    $('#sb-auth').hidden = true; root.querySelector('.sb-grid').hidden = false;
    const data = await json('/secondbrain/workspaces');
    const select = $('#sb-workspace'); select.innerHTML = data.workspaces.map(w => `<option value="${w.id}">${escapeHtml(w.name)}</option>`).join('');
    if (!data.workspaces.length) { show($('#sb-status'), 'Create a workspace through the API to get started.', 'sb-muted'); return; }
    workspace = data.workspaces[0].id; await loadWorkspace();
  }
  const escapeHtml = (s) => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  async function loadWorkspace() { workspace = $('#sb-workspace').value; const c = await json(`/secondbrain/workspaces/${workspace}/conversations`, mutation('POST', {title:'Questions'})); conversation = c.conversation.id; show($('#sb-status'), 'Notes are private to this workspace.'); }
  $('#sb-workspace').addEventListener('change', loadWorkspace);
  $('#sb-note').addEventListener('submit', async e => { e.preventDefault(); const f = new FormData(e.target); try { await json(`/secondbrain/workspaces/${workspace}/notes`, mutation('POST', Object.fromEntries(f))); e.target.reset(); show($('#sb-status'), 'Note queued for indexing.', 'sb-ok'); } catch (err) { show($('#sb-status'), err.message, 'sb-error'); } });
  $('#sb-search').addEventListener('submit', async e => { e.preventDefault(); const q = new FormData(e.target).get('query'); try { const d = await json(`/secondbrain/workspaces/${workspace}/search`, {method:'POST', body:JSON.stringify({query:q})}); $('#sb-results').innerHTML = d.results.length ? d.results.map(r => `<article class="sb-result"><strong>${escapeHtml(r.title)}</strong><p>${escapeHtml(r.text)}</p></article>`).join('') : '<p class="sb-muted">No verified evidence found.</p>'; } catch (err) { show($('#sb-results'), err.message, 'sb-error'); } });
  $('#sb-chat').addEventListener('submit', async e => { e.preventDefault(); const content = new FormData(e.target).get('content'); try { const d = await json(`/secondbrain/workspaces/${workspace}/conversations/${conversation}/messages`, mutation('POST', {content})); $('#sb-answer').innerHTML = `<p class="sb-answer">${escapeHtml(d.grounded.answer)}</p>` + (d.grounded.citations || []).map(c => `<p class="sb-citation">[${c.rank}] ${escapeHtml(c.title)} — “${escapeHtml(c.quote)}”</p>`).join(''); e.target.reset(); } catch (err) { show($('#sb-answer'), err.message, 'sb-error'); } });
  boot().catch(err => show($('#sb-auth'), err.message, 'sb-error'));
})();
