/**
 * Voter Elections & Election Details Controller
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['voter', 'election_admin', 'super_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;
  const params = new URLSearchParams(window.location.search);

  function fallbackAvatar(name) {
    const initials = encodeURIComponent((name || 'C').slice(0, 2).toUpperCase());
    return `data:image/svg+xml;utf8,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 140"><rect width="200" height="140" fill="%2314213D"/><text x="50%" y="54%" dominant-baseline="middle" text-anchor="middle" fill="%2306B6D4" font-family="Inter,sans-serif" font-size="44" font-weight="700">${initials}</text></svg>`;
  }

  // 1. Available Elections Page
  const availGrid = document.getElementById('availableElectionsGrid');
  if (availGrid) {
    const searchInput = document.getElementById('availSearchInput');
    const statusFilter = document.getElementById('availStatusFilter');

    async function loadAvailable() {
      const qParams = new URLSearchParams();
      if (searchInput.value.trim()) qParams.set('q', searchInput.value.trim());
      if (statusFilter.value) qParams.set('status', statusFilter.value);

      try {
        const [elRes, histRes] = await Promise.all([
          window.SmartVoteAPI.get(`/elections?${qParams.toString()}`),
          window.SmartVoteAPI.get('/voting/history'),
        ]);
        const votedSet = new Set((histRes.history || []).map((h) => h.election_id));
        const list = elRes.elections || [];

        if (!list.length) {
          UI.renderEmptyState(availGrid, 'No Elections Found', 'Try adjusting your search or filter criteria.');
          return;
        }

        availGrid.innerHTML = list.map((e) => {
          const voted = votedSet.has(e.id);
          return `
            <article class="card card-hover" style="display:flex; flex-direction:column; justify-content:space-between;">
              <div>
                <div style="display:flex; justify-content:space-between; align-items:start; gap:0.5rem; margin-bottom:0.5rem;">
                  <h3 style="margin:0;">${UI.escapeHtml(e.title)}</h3>
                  ${UI.statusBadge(e.status)}
                </div>
                <p style="font-size:0.86rem; color:var(--sv-blue); font-weight:600; margin-bottom:0.5rem;">
                  ${UI.escapeHtml(e.category || 'General')} ${e.department ? `&middot; ${UI.escapeHtml(e.department)}` : '&middot; All Departments'}
                </p>
                <p style="font-size:0.9rem;">${UI.escapeHtml(e.description || '')}</p>
                <p style="font-size:0.82rem; color:var(--sv-text-light);">
                  Window: ${UI.formatDate(e.starts_at)} &ndash; ${UI.formatDate(e.ends_at)}
                </p>
              </div>
              <div style="display:flex; justify-content:space-between; align-items:center; gap:0.75rem; border-top:1px solid var(--sv-border); padding-top:0.85rem;">
                <a href="election-details.html?election_id=${encodeURIComponent(e.id)}" class="btn btn-outline btn-sm">View Candidates</a>
                ${voted
                  ? '<span class="badge badge-success">&#10004; Ballot Cast</span>'
                  : (e.status === 'active'
                      ? `<a href="voting.html?election_id=${encodeURIComponent(e.id)}" class="btn btn-primary btn-sm">Cast Vote</a>`
                      : (e.results_published
                          ? `<a href="../results/election-results.html?election_id=${encodeURIComponent(e.id)}" class="btn btn-navy btn-sm">View Results</a>`
                          : ''))}
              </div>
            </article>
          `;
        }).join('');
      } catch (err) {
        UI.showToast(err.message, 'error');
      }
    }

    searchInput.addEventListener('input', loadAvailable);
    statusFilter.addEventListener('change', loadAvailable);
    loadAvailable();
    return;
  }

  // 2. Election Details Page
  const detailsCard = document.getElementById('electionDetailsCard');
  const detailsGrid = document.getElementById('detailsCandidatesGrid');
  if (detailsCard && detailsGrid) {
    const electionId = params.get('election_id');
    if (!electionId) {
      window.location.href = 'available-elections.html';
      return;
    }

    const modal = document.getElementById('manifestoModal');
    const closeM = () => modal.classList.remove('open');
    document.getElementById('closeManifestoModal').onclick = closeM;
    document.getElementById('okManifestoModal').onclick = closeM;

    try {
      const [detRes, eligRes] = await Promise.all([
        window.SmartVoteAPI.get(`/elections/${electionId}`),
        window.SmartVoteAPI.get(`/voting/eligibility/${electionId}`),
      ]);

      const e = detRes.election;
      const candidates = detRes.candidates || [];

      let actionHtml = '';
      if (eligRes.has_voted) {
        actionHtml = `<span class="badge badge-success">&#10004; You voted (Ref: ${UI.escapeHtml(eligRes.participation?.receipt_code || '')})</span>`;
      } else if (eligRes.can_vote) {
        actionHtml = `<a href="voting.html?election_id=${encodeURIComponent(e.id)}" class="btn btn-primary">Proceed to Vote</a>`;
      } else {
        actionHtml = `<span class="badge badge-warning">${UI.escapeHtml(eligRes.reason)}</span>`;
      }

      detailsCard.innerHTML = `
        <div style="display:flex; justify-content:space-between; align-items:start; flex-wrap:wrap; gap:1rem;">
          <div>
            <div style="display:flex; align-items:center; gap:0.65rem; margin-bottom:0.4rem;">
              <h1 style="margin:0; font-size:1.65rem;">${UI.escapeHtml(e.title)}</h1>
              ${UI.statusBadge(e.status)}
            </div>
            <p style="margin-bottom:0.65rem;">${UI.escapeHtml(e.description || '')}</p>
            <div style="font-size:0.86rem; color:var(--sv-text-light);">
              <strong>Category:</strong> ${UI.escapeHtml(e.category)} &middot;
              <strong>Scope:</strong> ${UI.escapeHtml(e.department || 'All Departments')} &middot;
              <strong>Window:</strong> ${UI.formatDate(e.starts_at)} to ${UI.formatDate(e.ends_at)}
            </div>
          </div>
          <div>${actionHtml}</div>
        </div>
      `;

      if (!candidates.length) {
        UI.renderEmptyState(detailsGrid, 'No Candidates Listed Yet', 'The administrator has not added candidates for this election.');
      } else {
        detailsGrid.innerHTML = candidates.map((c) => `
          <article class="candidate-card">
            <img class="candidate-photo" src="${UI.escapeHtml(c.photo_url || fallbackAvatar(c.full_name))}" alt="${UI.escapeHtml(c.full_name)}" />
            <div class="candidate-body">
              <h3 style="margin-bottom:0.25rem;">${UI.escapeHtml(c.full_name)}</h3>
              <div style="font-size:0.84rem; color:var(--sv-blue); font-weight:600; margin-bottom:0.5rem;">
                ${UI.escapeHtml(c.organization || 'Independent')} ${c.department ? `&middot; ${UI.escapeHtml(c.department)}` : ''}
              </div>
              <p style="font-size:0.88rem;">${UI.escapeHtml(c.description || 'No bio provided.')}</p>
              <div class="candidate-actions">
                <button type="button" class="btn btn-outline btn-sm btn-block view-manifesto-btn" data-name="${UI.escapeHtml(c.full_name)}" data-manifesto="${UI.escapeHtml(c.manifesto || 'No manifesto submitted.')}">Read Manifesto</button>
              </div>
            </div>
          </article>
        `).join('');

        detailsGrid.querySelectorAll('.view-manifesto-btn').forEach((btn) => {
          btn.addEventListener('click', () => {
            document.getElementById('manifestoTitle').textContent = `${btn.dataset.name} — Manifesto`;
            document.getElementById('manifestoBody').textContent = btn.dataset.manifesto;
            modal.classList.add('open');
          });
        });
      }
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  }
});
