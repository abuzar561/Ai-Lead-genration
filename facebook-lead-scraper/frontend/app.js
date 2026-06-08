/**
 * LeadHunter — Facebook Lead Finder Dashboard
 * Phase 1: Facebook via Google Dorking
 * Connects to Flask API at localhost:5000
 */

// ═══════════════════════════════════════════════════════════════════════════
// Config
// ═══════════════════════════════════════════════════════════════════════════

const APP = {
    apiUrl:        localStorage.getItem('apiUrl') || window.location.origin,
    currentPage:   'dashboard',
    currentLeadId: null,
    leads:         [],
    keywords:      [],
    isPolling:     false,
    pollInterval:  null,
    overlayTimer:  null,
};

// ═══════════════════════════════════════════════════════════════════════════
// API Helper
// ═══════════════════════════════════════════════════════════════════════════

async function api(endpoint, options = {}) {
    const url = `${APP.apiUrl}${endpoint}`;
    try {
        const resp = await fetch(url, {
            headers: { 'Content-Type': 'application/json', ...options.headers },
            ...options,
        });
        if (!resp.ok) {
            const err = await resp.json().catch(() => ({ error: resp.statusText }));
            throw new Error(err.error || `HTTP ${resp.status}`);
        }
        if (resp.headers.get('content-type')?.includes('text/csv')) return resp.blob();
        return resp.json();
    } catch (err) {
        if (err.message.includes('Failed to fetch') || err.message.includes('NetworkError')) {
            throw new Error('Cannot connect to backend. Is `python app.py` running on ' + APP.apiUrl + '?');
        }
        throw err;
    }
}

// ═══════════════════════════════════════════════════════════════════════════
// API Health Check
// ═══════════════════════════════════════════════════════════════════════════

async function checkHealth() {
    const dot  = document.getElementById('health-dot');
    const text = document.getElementById('health-text');
    dot.className  = 'health-dot checking';
    text.textContent = 'Connecting...';
    try {
        await api('/api/health');
        dot.className  = 'health-dot ok';
        text.textContent = 'API Connected';
    } catch {
        dot.className  = 'health-dot error';
        text.textContent = 'API Offline';
    }
}

// ═══════════════════════════════════════════════════════════════════════════
// Toast Notifications
// ═══════════════════════════════════════════════════════════════════════════

function showToast(message, type = 'info') {
    const icons = { success:'fa-check-circle', error:'fa-exclamation-circle', info:'fa-info-circle', warning:'fa-exclamation-triangle' };
    const toast = document.createElement('div');
    toast.className = `toast ${type}`;
    toast.innerHTML = `
        <i class="fas ${icons[type] || icons.info}"></i>
        <span class="toast-message">${message}</span>
        <button class="toast-close" onclick="this.parentElement.remove()">
            <i class="fas fa-times"></i>
        </button>`;
    document.getElementById('toast-container').appendChild(toast);
    setTimeout(() => {
        toast.style.animation = 'toastOut 0.3s ease forwards';
        setTimeout(() => toast.remove(), 300);
    }, 4000);
}

// ═══════════════════════════════════════════════════════════════════════════
// Navigation
// ═══════════════════════════════════════════════════════════════════════════

function navigateTo(page) {
    APP.currentPage = page;
    document.querySelectorAll('.nav-item').forEach(item =>
        item.classList.toggle('active', item.dataset.page === page));
    document.querySelectorAll('.page').forEach(p =>
        p.classList.toggle('active', p.id === `page-${page}`));
    if (page === 'dashboard') loadDashboard();
    if (page === 'leads')     loadLeads();
    if (page === 'keywords')  loadKeywords();
    // Close sidebar on mobile
    document.getElementById('sidebar').classList.remove('open');
}

// ═══════════════════════════════════════════════════════════════════════════
// Dashboard
// ═══════════════════════════════════════════════════════════════════════════

async function loadDashboard() {
    try {
        const resp  = await api('/api/stats');
        const stats = resp.data;

        animateNumber('total-leads', stats.total_leads || 0);
        animateNumber('avg-score',   Math.round(stats.average_score || 0));

        const hotCount = stats.top_leads?.filter(l => l.score >= 80).length || 0;
        animateNumber('hot-leads', hotCount);

        const fbPlatform = stats.by_platform?.find(p => p.platform === 'facebook');
        animateNumber('facebook-leads', fbPlatform?.count || stats.total_leads || 0);

        document.getElementById('leads-count-badge').textContent = stats.total_leads || 0;
        document.getElementById('last-refresh-time').textContent =
            'Updated ' + new Date().toLocaleTimeString();

        updateStatusBars(stats.by_status || []);
        await updateScoreRings();
        await loadRecentLeads();
    } catch (err) {
        console.error('Dashboard load error:', err);
    }
}

function animateNumber(elementId, target) {
    const el = document.getElementById(elementId);
    if (!el) return;
    const current = parseInt(el.textContent) || 0;
    if (current === target) return;
    const duration = 700, steps = 35;
    const increment = (target - current) / steps;
    let step = 0;
    const timer = setInterval(() => {
        step++;
        if (step >= steps) { el.textContent = target; clearInterval(timer); }
        else                { el.textContent = Math.round(current + increment * step); }
    }, duration / steps);
}

function updateStatusBars(byStatus) {
    const total = byStatus.reduce((s, x) => s + x.count, 0) || 1;
    const map = {};
    byStatus.forEach(s => { map[s.status] = s.count; });
    ['new','contacted','converted','archived'].forEach(st => {
        const count = map[st] || 0;
        const pct   = Math.round((count / total) * 100);
        const bar = document.getElementById(`bar-${st}`);
        const val = document.getElementById(`val-${st}`);
        if (bar) bar.style.width = `${pct}%`;
        if (val) val.textContent = count;
    });
}

async function updateScoreRings() {
    try {
        const resp  = await api('/api/leads?limit=1000');
        const leads = resp.data || [];
        const total = leads.length || 1;
        const hot  = leads.filter(l => l.score >= 80).length;
        const warm = leads.filter(l => l.score >= 50 && l.score < 80).length;
        const cold = leads.filter(l => l.score < 50).length;

        document.getElementById('ring-hot-val').textContent  = hot;
        document.getElementById('ring-warm-val').textContent = warm;
        document.getElementById('ring-cold-val').textContent = cold;
        document.getElementById('ring-hot').setAttribute('stroke-dasharray',  `${(hot/total)*100}, 100`);
        document.getElementById('ring-warm').setAttribute('stroke-dasharray', `${(warm/total)*100}, 100`);
        document.getElementById('ring-cold').setAttribute('stroke-dasharray', `${(cold/total)*100}, 100`);
    } catch { /* silent */ }
}

async function loadRecentLeads() {
    try {
        const resp  = await api('/api/leads?limit=5&sort_by=created_at&sort_order=DESC');
        const leads = resp.data || [];
        const tbody = document.getElementById('recent-leads-body');

        if (leads.length === 0) {
            tbody.innerHTML = `
                <tr class="empty-row">
                    <td colspan="6">
                        <div class="empty-state-mini">
                            <i class="fas fa-satellite-dish"></i>
                            <p>No leads yet. Click "Scrape Facebook" to find clients!</p>
                        </div>
                    </td>
                </tr>`;
            return;
        }

        tbody.innerHTML = leads.map(lead => {
            const keywords  = parseJSON(lead.keywords_matched, []);
            const scoreClass = scoreToClass(lead.score);
            return `
                <tr onclick="openLeadModal(${lead.id})">
                    <td><span class="lead-name">${escHtml(lead.name || 'Untitled')}</span></td>
                    <td><span class="platform-badge ${lead.platform}">${platformIcon(lead.platform)} ${lead.platform}</span></td>
                    <td><span class="score-badge ${scoreClass}">${lead.score}</span></td>
                    <td>
                        <div class="keyword-tags">
                            ${keywords.slice(0,2).map(k => `<span class="keyword-tag">${escHtml(k)}</span>`).join('')}
                            ${keywords.length > 2 ? `<span class="keyword-tag">+${keywords.length-2}</span>` : ''}
                        </div>
                    </td>
                    <td><span class="status-badge ${lead.status}">${lead.status}</span></td>
                    <td>
                        <a href="${lead.source_url}" target="_blank" onclick="event.stopPropagation()" title="Open source">
                            <i class="fas fa-external-link-alt" style="color:var(--text-muted)"></i>
                        </a>
                    </td>
                </tr>`;
        }).join('');
    } catch (err) {
        console.error('Recent leads error:', err);
    }
}

// ═══════════════════════════════════════════════════════════════════════════
// Leads Page
// ═══════════════════════════════════════════════════════════════════════════

async function loadLeads() {
    const scoreFilter  = document.getElementById('filter-score').value;
    const statusFilter = document.getElementById('filter-status').value;
    const sortFilter   = document.getElementById('filter-sort').value;

    let params = 'limit=200';
    if (statusFilter !== 'all') params += `&status=${statusFilter}`;
    if (scoreFilter === 'hot')  params += '&min_score=80';
    else if (scoreFilter === 'warm') params += '&min_score=50';

    const [sortBy, sortOrder] = sortFilter.includes('score')
        ? ['score',      sortFilter === 'score_desc' ? 'DESC' : 'ASC']
        : ['created_at', sortFilter === 'date_desc'  ? 'DESC' : 'ASC'];
    params += `&sort_by=${sortBy}&sort_order=${sortOrder}`;

    try {
        const resp = await api(`/api/leads?${params}`);
        let leads  = resp.data || [];

        if (scoreFilter === 'warm') leads = leads.filter(l => l.score < 80);
        if (scoreFilter === 'cold') leads = leads.filter(l => l.score < 50);

        APP.leads = leads;
        const badge = document.getElementById('leads-total-badge');
        if (badge) badge.textContent = `${leads.length} lead${leads.length !== 1 ? 's' : ''}`;

        renderLeadsGrid(leads);
    } catch (err) {
        showToast('Failed to load leads: ' + err.message, 'error');
    }
}

function renderLeadsGrid(leads) {
    const grid = document.getElementById('leads-grid');
    if (leads.length === 0) {
        grid.innerHTML = `
            <div class="empty-state">
                <div class="empty-icon"><i class="fab fa-facebook"></i></div>
                <h3>No Leads Found</h3>
                <p>Try changing filters or scrape Facebook to discover potential clients.</p>
                <button class="btn-primary" onclick="triggerScrape()">
                    <i class="fas fa-rocket"></i> Scrape Facebook
                </button>
            </div>`;
        return;
    }
    grid.innerHTML = leads.map(lead => {
        const keywords   = parseJSON(lead.keywords_matched, []);
        const scoreClass = scoreToClass(lead.score);
        return `
            <div class="lead-card" onclick="openLeadModal(${lead.id})">
                <div class="lead-card-header">
                    <div class="lead-card-title">${escHtml(lead.name || 'Untitled Lead')}</div>
                    <span class="score-badge ${scoreClass}">${lead.score}</span>
                </div>
                <div class="lead-card-content">${escHtml(lead.content || 'No content available')}</div>
                <div class="lead-card-footer">
                    <div class="lead-card-meta">
                        <span class="platform-badge ${lead.platform}">
                            ${platformIcon(lead.platform)} ${lead.platform}
                        </span>
                        <span class="status-badge ${lead.status}">${lead.status}</span>
                    </div>
                    <div class="lead-card-actions">
                        <button onclick="event.stopPropagation(); window.open('${lead.source_url}','_blank')" title="Open source">
                            <i class="fas fa-external-link-alt"></i>
                        </button>
                    </div>
                </div>
                ${keywords.length ? `<div class="keyword-tags" style="margin-top:4px">${keywords.slice(0,3).map(k=>`<span class="keyword-tag">${escHtml(k)}</span>`).join('')}</div>` : ''}
            </div>`;
    }).join('');
}

// ═══════════════════════════════════════════════════════════════════════════
// Search
// ═══════════════════════════════════════════════════════════════════════════

function setupSearch() {
    const input    = document.getElementById('global-search');
    const dropdown = document.getElementById('search-dropdown');

    input.addEventListener('input', debounce(async (e) => {
        const q = e.target.value.trim();
        if (q.length < 2) { dropdown.classList.remove('open'); return; }

        try {
            const resp  = await api(`/api/leads?keyword=${encodeURIComponent(q)}&limit=6`);
            const leads = resp.data || [];

            if (leads.length === 0) {
                dropdown.innerHTML = `<div class="search-result-item"><span class="sri-title" style="color:var(--text-muted)">No results found</span></div>`;
            } else {
                dropdown.innerHTML = leads.map(l => `
                    <div class="search-result-item" onclick="openLeadModal(${l.id}); document.getElementById('global-search').value=''; document.getElementById('search-dropdown').classList.remove('open');">
                        <div class="sri-title">${escHtml(l.name || 'Untitled')}</div>
                        <div class="sri-meta">${l.platform} &bull; Score: ${l.score} &bull; ${l.status}</div>
                    </div>`).join('');
            }
            dropdown.classList.add('open');
        } catch { dropdown.classList.remove('open'); }
    }, 350));

    document.addEventListener('click', (e) => {
        if (!e.target.closest('.topbar-search')) dropdown.classList.remove('open');
    });
}

// ═══════════════════════════════════════════════════════════════════════════
// Scraping
// ═══════════════════════════════════════════════════════════════════════════

async function triggerScrape() {
    if (APP.isPolling) { showToast('A scrape is already running!', 'warning'); return; }

    // Read the platform toggles
    const platforms = [];
    if (document.getElementById('toggle-facebook')?.checked) platforms.push('facebook');
    if (document.getElementById('toggle-reddit')?.checked)   platforms.push('reddit');

    if (platforms.length === 0) {
        showToast('Turn on at least one platform (Facebook or Reddit).', 'warning');
        return;
    }

    const extraRaw = document.getElementById('scrape-extra-keywords')?.value || '';
    const keywords = extraRaw.split(',').map(k => k.trim()).filter(Boolean);
    const body     = { platforms };
    if (keywords.length) body.keywords = keywords;

    try {
        if (platforms.includes('facebook'))
            addLogEntry('Facebook: launching Chrome, Google Dorking site:facebook.com', 'info');
        if (platforms.includes('reddit'))
            addLogEntry('Reddit: scanning lead subreddits (r/forhire, r/hiring, ...)', 'info');
        updateScraperStatus('running');
        showScrapingOverlay(true);

        const resp = await api('/api/scrape', { method: 'POST', body: JSON.stringify(body) });
        addLogEntry(`Scrape started — platforms: ${(resp.platforms || platforms).join(', ')}`, 'info');
        showToast(`Scrape started on: ${platforms.join(' + ')}!`, 'success');
        startPolling();
    } catch (err) {
        showToast('Scrape failed: ' + err.message, 'error');
        addLogEntry(`Error: ${err.message}`, 'error');
        updateScraperStatus('idle');
        showScrapingOverlay(false);
    }
}

function showScrapingOverlay(show) {
    const overlay = document.getElementById('scraping-overlay');
    const bar     = document.getElementById('overlay-bar');
    if (show) {
        overlay.classList.add('active');
        // Animate bar slowly (scraping takes ~2-3 min)
        let pct = 0;
        APP.overlayTimer = setInterval(() => {
            pct = Math.min(pct + 0.4, 90);
            bar.style.width = pct + '%';
        }, 1000);
    } else {
        if (APP.overlayTimer) { clearInterval(APP.overlayTimer); APP.overlayTimer = null; }
        bar.style.width = '100%';
        setTimeout(() => { overlay.classList.remove('active'); bar.style.width = '0%'; }, 600);
    }
}

function startPolling() {
    if (APP.isPolling) return;
    APP.isPolling = true;
    let tick = 0;

    APP.pollInterval = setInterval(async () => {
        try {
            const resp   = await api('/api/scrape/status');
            const status = resp.data;
            tick++;

            if (status.running) {
                const plat = status.current_platform || 'scraping';
                if (tick % 3 === 0) {
                    addLogEntry(`Scraping ${plat}... (${status.total_leads_found} leads found)`, 'info');
                }
                document.getElementById('overlay-status-text').textContent =
                    `Scraping ${plat}... (${status.total_leads_found} found)`;
                updateScraperStatus('running');

                const completed = status.platforms_completed?.length || 0;
                const total     = completed + (status.platforms_remaining?.length || 0) + 1;
                const pct       = Math.round((completed / total) * 100);
                const bar = document.getElementById('fb-progress-bar');
                if (bar) bar.style.width = `${pct}%`;
            } else {
                // Done
                const n = status.total_leads_found;
                addLogEntry(`Scrape complete! ${n} leads found.`, 'success');
                if (status.errors?.length) {
                    status.errors.forEach(e => addLogEntry(`Warning: ${e.platform}: ${e.error}`, 'warning'));
                }

                updateScraperStatus('idle');
                stopPolling();
                showScrapingOverlay(false);

                document.getElementById('fb-last-run').textContent = new Date().toLocaleString();
                document.getElementById('fb-found').textContent    = n;
                document.getElementById('progress-label').textContent = 'Complete';

                const bar = document.getElementById('fb-progress-bar');
                if (bar) { bar.style.width = '100%'; setTimeout(() => { bar.style.width = '0%'; }, 2000); }

                showToast(`Found ${n} Facebook leads!`, n > 0 ? 'success' : 'info');
                loadDashboard();
                if (APP.currentPage === 'leads') loadLeads();
            }
        } catch (err) {
            console.error('Poll error:', err);
        }
    }, 3000);
}

function stopPolling() {
    APP.isPolling = false;
    if (APP.pollInterval) { clearInterval(APP.pollInterval); APP.pollInterval = null; }
}

function updateScraperStatus(state) {
    const dot  = document.getElementById('status-dot');
    const text = document.getElementById('status-text');
    const lbl  = document.getElementById('progress-label');
    dot.className = `status-dot ${state}`;
    if (state === 'running') {
        text.textContent = 'Scraping Facebook...';
        if (lbl) lbl.textContent = 'Running...';
    } else if (state === 'error') {
        text.textContent = 'Scrape Error';
    } else {
        text.textContent = 'Scraper Idle';
        if (lbl) lbl.textContent = 'Idle';
    }
}

function addLogEntry(message, type = 'info') {
    const body = document.getElementById('scrape-log-body');
    if (!body) return;
    const time  = new Date().toLocaleTimeString();
    const entry = document.createElement('div');
    entry.className = `log-entry ${type}`;
    entry.innerHTML = `<span class="log-time">[${time}]</span><span>${escHtml(message)}</span>`;
    body.appendChild(entry);
    body.scrollTop = body.scrollHeight;
}

// ═══════════════════════════════════════════════════════════════════════════
// Lead Modal
// ═══════════════════════════════════════════════════════════════════════════

async function openLeadModal(leadId) {
    try {
        const resp = await api(`/api/leads/${leadId}`);
        const lead = resp.data;
        APP.currentLeadId = leadId;

        document.getElementById('modal-lead-name').textContent    = lead.name || 'Untitled Lead';
        document.getElementById('modal-lead-content').textContent = lead.content || 'No content available';
        document.getElementById('modal-lead-notes').value         = lead.notes || '';

        const url = document.getElementById('modal-lead-url');
        url.href        = lead.source_url || '#';
        url.textContent = 'View Original Post';

        const platEl = document.getElementById('modal-lead-platform');
        if (platEl) {
            platEl.className   = `platform-badge ${lead.platform || ''}`;
            platEl.innerHTML   = `${platformIcon(lead.platform)} ${lead.platform || 'unknown'}`;
        }

        const scoreEl = document.getElementById('modal-lead-score');
        const cls     = scoreToClass(lead.score);
        scoreEl.className   = `score-badge ${cls}`;
        scoreEl.textContent = `Score: ${lead.score}`;

        const statusEl = document.getElementById('modal-lead-status');
        statusEl.className   = `status-badge ${lead.status}`;
        statusEl.textContent = lead.status;

        // Keywords
        const keywords = parseJSON(lead.keywords_matched, []);
        document.getElementById('modal-lead-keywords').innerHTML = keywords.length
            ? keywords.map(k => `<span class="keyword-tag">${escHtml(k)}</span>`).join('')
            : '<span style="color:var(--text-muted);font-size:0.82rem">No keywords matched</span>';

        // Score breakdown
        const breakdown   = parseJSON(lead.score_breakdown, {});
        const breakdownEl = document.getElementById('modal-score-breakdown');
        const entries     = Object.entries(breakdown);
        breakdownEl.innerHTML = entries.length
            ? entries.map(([key, val]) => {
                const pct = val.max > 0 ? (val.score / val.max) * 100 : 0;
                return `
                    <div class="breakdown-item">
                        <span class="breakdown-label">${key.replace(/_/g,' ')}</span>
                        <div class="breakdown-bar"><div class="breakdown-fill" style="width:${pct}%"></div></div>
                        <span class="breakdown-value">${val.score}/${val.max}</span>
                    </div>`;
            }).join('')
            : '<span style="color:var(--text-muted);font-size:0.82rem">No breakdown available</span>';

        // Status buttons
        document.querySelectorAll('.status-btn').forEach(btn =>
            btn.classList.toggle('active', btn.dataset.status === lead.status));

        document.getElementById('lead-modal').classList.add('open');
    } catch (err) {
        showToast('Failed to load lead: ' + err.message, 'error');
    }
}

function closeLeadModal() {
    document.getElementById('lead-modal').classList.remove('open');
    APP.currentLeadId = null;
}

async function saveLeadChanges() {
    if (!APP.currentLeadId) return;
    const activeStatus = document.querySelector('.status-btn.active');
    const updates = {
        notes:  document.getElementById('modal-lead-notes').value,
        status: activeStatus?.dataset.status || 'new',
    };
    try {
        await api(`/api/leads/${APP.currentLeadId}`, { method:'PUT', body: JSON.stringify(updates) });
        showToast('Lead updated!', 'success');
        closeLeadModal();
        loadDashboard();
        if (APP.currentPage === 'leads') loadLeads();
    } catch (err) {
        showToast('Failed to save: ' + err.message, 'error');
    }
}

async function deleteLead() {
    if (!APP.currentLeadId) return;
    if (!confirm('Delete this lead? This cannot be undone.')) return;
    try {
        await api(`/api/leads/${APP.currentLeadId}`, { method:'DELETE' });
        showToast('Lead deleted', 'success');
        closeLeadModal();
        loadDashboard();
        if (APP.currentPage === 'leads') loadLeads();
    } catch (err) {
        showToast('Failed to delete: ' + err.message, 'error');
    }
}

// ═══════════════════════════════════════════════════════════════════════════
// Keywords
// ═══════════════════════════════════════════════════════════════════════════

async function loadKeywords() {
    try {
        const resp    = await api('/api/keywords');
        const data    = resp.data;
        const allSet  = new Set(data.default_keywords || []);
        (data.configs || []).forEach(c => parseJSON(c.keywords, []).forEach(k => allSet.add(k)));
        APP.keywords = [...allSet];
        renderKeywords();
    } catch (err) {
        showToast('Failed to load keywords: ' + err.message, 'error');
    }
}

function renderKeywords() {
    const list  = document.getElementById('keywords-list');
    const count = document.getElementById('kw-count');
    if (count) count.textContent = APP.keywords.length;

    if (APP.keywords.length === 0) {
        list.innerHTML = '<p style="color:var(--text-muted);font-size:0.84rem;text-align:center;padding:20px">No keywords configured</p>';
        return;
    }
    list.innerHTML = APP.keywords.map(kw => `
        <div class="keyword-item">
            <span class="keyword-item-text">${escHtml(kw)}</span>
            <button class="keyword-item-remove" onclick="removeKeyword('${escHtml(kw).replace(/'/g,"\\'")}')">
                <i class="fas fa-times"></i>
            </button>
        </div>`).join('');
}

async function addKeyword(keyword) {
    keyword = keyword?.trim();
    if (!keyword) return;
    if (APP.keywords.includes(keyword)) { showToast('Keyword already exists', 'warning'); return; }
    try {
        await api('/api/keywords', { method:'POST', body: JSON.stringify({ keywords:[keyword], platforms:['facebook'] }) });
        APP.keywords.push(keyword);
        renderKeywords();
        showToast(`Added: "${keyword}"`, 'success');
    } catch (err) {
        showToast('Failed to add keyword: ' + err.message, 'error');
    }
}

async function removeKeyword(keyword) {
    APP.keywords = APP.keywords.filter(k => k !== keyword);
    renderKeywords();
    showToast(`Removed: "${keyword}"`, 'info');
}

// ═══════════════════════════════════════════════════════════════════════════
// Export
// ═══════════════════════════════════════════════════════════════════════════

async function exportLeads() {
    try {
        showToast('Preparing CSV export...', 'info');
        const blob = await api('/api/export');
        const url  = URL.createObjectURL(blob);
        const a    = document.createElement('a');
        a.href     = url;
        a.download = `facebook_leads_${new Date().toISOString().split('T')[0]}.csv`;
        document.body.appendChild(a);
        a.click();
        document.body.removeChild(a);
        URL.revokeObjectURL(url);
        showToast('Leads exported!', 'success');
    } catch (err) {
        showToast('Export failed: ' + err.message, 'error');
    }
}

// ═══════════════════════════════════════════════════════════════════════════
// Settings
// ═══════════════════════════════════════════════════════════════════════════

function saveSettings() {
    const apiUrl = document.getElementById('setting-api-url').value.trim();
    if (apiUrl) {
        APP.apiUrl = apiUrl;
        localStorage.setItem('apiUrl', apiUrl);
        showToast('Settings saved!', 'success');
        checkHealth();
    }
}

async function testConnection() {
    const apiUrl = document.getElementById('setting-api-url').value.trim();
    const el     = document.getElementById('api-status-inline');
    if (!apiUrl) return;
    el.innerHTML = '<span style="color:var(--yellow)"><i class="fas fa-circle-notch fa-spin"></i> Testing...</span>';
    try {
        const oldUrl = APP.apiUrl;
        APP.apiUrl = apiUrl;
        await api('/api/health');
        el.innerHTML = '<span style="color:var(--teal)"><i class="fas fa-check-circle"></i> Connected successfully!</span>';
    } catch {
        el.innerHTML = '<span style="color:var(--red)"><i class="fas fa-times-circle"></i> Cannot connect — is the server running?</span>';
        APP.apiUrl = localStorage.getItem('apiUrl') || window.location.origin;
    }
}

async function clearDatabase() {
    if (!confirm('Delete ALL leads from the database? This cannot be undone!')) return;
    try {
        // Delete all leads one-by-one is slow; just reload and let user know
        // (Flask API would need a bulk-delete endpoint for true clearing)
        showToast('To clear the DB, stop the server and delete leads.db', 'warning');
    } catch (err) {
        showToast('Error: ' + err.message, 'error');
    }
}

// ═══════════════════════════════════════════════════════════════════════════
// Utilities
// ═══════════════════════════════════════════════════════════════════════════

function escHtml(str) {
    if (!str) return '';
    const d = document.createElement('div');
    d.textContent = str;
    return d.innerHTML;
}

function platformIcon(platform) {
    switch ((platform || '').toLowerCase()) {
        case 'facebook': return '<i class="fab fa-facebook"></i>';
        case 'reddit':   return '<i class="fab fa-reddit-alien"></i>';
        default:         return '<i class="fas fa-globe"></i>';
    }
}

function parseJSON(str, fallback) {
    if (Array.isArray(str) || (typeof str === 'object' && str !== null)) return str;
    try { return JSON.parse(str); } catch { return fallback; }
}

function scoreToClass(score) {
    if (score >= 80) return 'hot';
    if (score >= 50) return 'warm';
    return 'cold';
}

function debounce(fn, wait) {
    let t;
    return function(...args) { clearTimeout(t); t = setTimeout(() => fn.apply(this, args), wait); };
}

// ═══════════════════════════════════════════════════════════════════════════
// Event Wiring
// ═══════════════════════════════════════════════════════════════════════════

document.addEventListener('DOMContentLoaded', () => {

    // Navigation
    document.querySelectorAll('.nav-item').forEach(item =>
        item.addEventListener('click', e => { e.preventDefault(); navigateTo(item.dataset.page); }));

    // Sidebar toggle (mobile)
    document.getElementById('sidebar-toggle').addEventListener('click', () =>
        document.getElementById('sidebar').classList.toggle('open'));

    // Search
    setupSearch();

    // Scrape buttons
    document.getElementById('btn-start-scrape').addEventListener('click', triggerScrape);
    document.getElementById('btn-run-scrape')?.addEventListener('click', triggerScrape);
    document.getElementById('empty-start-scrape')?.addEventListener('click', triggerScrape);

    // Refresh
    document.getElementById('btn-refresh').addEventListener('click', () => {
        loadDashboard();
        checkHealth();
        showToast('Data refreshed', 'info');
    });

    // Export
    document.getElementById('btn-export').addEventListener('click', exportLeads);

    // Filters
    ['filter-score','filter-status','filter-sort'].forEach(id =>
        document.getElementById(id)?.addEventListener('change', loadLeads));

    // Clear filters
    document.getElementById('btn-clear-filters')?.addEventListener('click', () => {
        document.getElementById('filter-score').value  = 'all';
        document.getElementById('filter-status').value = 'all';
        document.getElementById('filter-sort').value   = 'score_desc';
        loadLeads();
    });

    // View all leads from dashboard
    document.getElementById('view-all-leads')?.addEventListener('click', e => {
        e.preventDefault(); navigateTo('leads');
    });

    // Modal
    document.getElementById('modal-close').addEventListener('click',  closeLeadModal);
    document.getElementById('modal-cancel')?.addEventListener('click', closeLeadModal);
    document.getElementById('modal-save').addEventListener('click',   saveLeadChanges);
    document.getElementById('modal-delete').addEventListener('click', deleteLead);
    document.getElementById('lead-modal').addEventListener('click', e => {
        if (e.target === e.currentTarget) closeLeadModal();
    });

    // Status buttons
    document.querySelectorAll('.status-btn').forEach(btn =>
        btn.addEventListener('click', () => {
            document.querySelectorAll('.status-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
        }));

    // Keywords
    document.getElementById('btn-add-keyword')?.addEventListener('click', () => {
        const input = document.getElementById('new-keyword');
        addKeyword(input.value); input.value = '';
    });
    document.getElementById('new-keyword')?.addEventListener('keypress', e => {
        if (e.key === 'Enter') { addKeyword(e.target.value); e.target.value = ''; }
    });
    document.querySelectorAll('.tag-btn').forEach(btn =>
        btn.addEventListener('click', () => addKeyword(btn.dataset.keyword)));

    // Clear log
    document.getElementById('btn-clear-log')?.addEventListener('click', () => {
        const b = document.getElementById('scrape-log-body');
        if (b) b.innerHTML = '<div class="log-entry system"><span class="log-time">[cleared]</span><span>Log cleared.</span></div>';
    });

    // Settings
    document.getElementById('btn-save-settings')?.addEventListener('click',    saveSettings);
    document.getElementById('btn-test-connection')?.addEventListener('click',  testConnection);
    document.getElementById('btn-clear-db')?.addEventListener('click',         clearDatabase);

    // Load saved settings
    const savedUrl = localStorage.getItem('apiUrl');
    if (savedUrl) {
        document.getElementById('setting-api-url').value = savedUrl;
        APP.apiUrl = savedUrl;
    }

    // Keyboard
    document.addEventListener('keydown', e => { if (e.key === 'Escape') closeLeadModal(); });

    // Scraper page — restore log visibility
    const logBody = document.getElementById('scrape-log-body');
    if (logBody) logBody.parentElement.style.display = '';

    // Initial load
    checkHealth();
    loadDashboard();

    // Poll health every 30s
    setInterval(checkHealth, 30000);
});
