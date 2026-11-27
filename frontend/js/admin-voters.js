/**
 * Admin Voters & Eligibility Management Controller
 */
document.addEventListener('DOMContentLoaded', async () => {
  const currentUser = await window.SmartVoteAuth.requireAuth(['super_admin', 'election_admin']);
  if (!currentUser) return;

  const UI = window.SmartVoteUI;
  const tbody = document.getElementById('votersTableBody');
  const searchInput = document.getElementById('voterSearchInput');
  const roleFilter = document.getElementById('voterRoleFilter');
  const statusFilter = document.getElementById('voterStatusFilter');
  const pagination = document.getElementById('votersPagination');

  let currentPage = 1;
  let cachedUsers = [];

  async function loadUsers() {
    const params = new URLSearchParams({ page: String(currentPage), per_page: '20' });
    if (searchInput.value.trim()) params.set('q', searchInput.value.trim());
    if (roleFilter.value) params.set('role', roleFilter.value);
    if (statusFilter.value) params.set('is_active', statusFilter.value);

    try {
      const res = await window.SmartVoteAPI.get(`/users?${params.toString()}`);
      cachedUsers = res.users || [];
      renderUsers(cachedUsers);
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  }

  function renderUsers(users) {
    if (!users.length) {
      tbody.innerHTML = '<tr><td colspan="7" style="text-align:center;">No matching users found.</td></tr>';
      return;
    }

    const isSuper = currentUser.role === 'super_admin';
    tbody.innerHTML = users.map((u) => `
      <tr>
        <td><strong>${UI.escapeHtml(u.full_name)}</strong></td>
        <td>${UI.escapeHtml(u.email)}</td>
        <td>${UI.escapeHtml(u.department || '—')}</td>
        <td>
          ${isSuper && u.id !== currentUser.id
            ? `<select class="form-control role-select" data-id="${UI.escapeHtml(u.id)}" style="padding:0.35rem; font-size:0.84rem;">
                 <option value="voter" ${u.role === 'voter' ? 'selected' : ''}>Voter</option>
                 <option value="election_admin" ${u.role === 'election_admin' ? 'selected' : ''}>Election Admin</option>
                 <option value="super_admin" ${u.role === 'super_admin' ? 'selected' : ''}>Super Admin</option>
               </select>`
            : `<span class="badge badge-info">${UI.escapeHtml(u.role.replace('_', ' '))}</span>`}
        </td>
        <td>${u.is_verified ? '<span class="badge badge-success">Verified</span>' : '<span class="badge badge-warning">Pending</span>'}</td>
        <td>${u.is_active ? '<span class="badge badge-active">Active</span>' : '<span class="badge badge-danger">Disabled</span>'}</td>
        <td>
          ${u.id !== currentUser.id
            ? `<button type="button" class="btn btn-sm ${u.is_active ? 'btn-outline' : 'btn-success'} toggle-status-btn" data-id="${UI.escapeHtml(u.id)}" data-active="${u.is_active}">
                 ${u.is_active ? 'Deactivate' : 'Activate'}
               </button>`
            : '<small style="color:var(--sv-text-light);">Current User</small>'}
        </td>
      </tr>
    `).join('');

    tbody.querySelectorAll('.role-select').forEach((sel) => {
      sel.addEventListener('change', async () => {
        try {
          await window.SmartVoteAPI.put(`/users/${sel.dataset.id}/role`, { role: sel.value });
          UI.showToast('User role updated.', 'success');
        } catch (err) {
          UI.showToast(err.message, 'error');
          loadUsers();
        }
      });
    });

    tbody.querySelectorAll('.toggle-status-btn').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const nextState = btn.dataset.active !== 'true';
        const confirmed = await UI.showConfirmModal({
          title: nextState ? 'Activate User Account' : 'Deactivate User Account',
          message: nextState
            ? 'Allow this user to sign in and participate in eligible elections?'
            : 'Prevent this user from signing in or voting?',
          confirmText: nextState ? 'Activate' : 'Deactivate',
          confirmClass: nextState ? 'btn-success' : 'btn-danger',
        });
        if (!confirmed) return;

        try {
          await window.SmartVoteAPI.put(`/users/${btn.dataset.id}/status`, { is_active: nextState });
          UI.showToast('Account status updated.', 'success');
          loadUsers();
        } catch (err) {
          UI.showToast(err.message, 'error');
        }
      });
    });

    pagination.innerHTML = `
      <button type="button" class="btn btn-outline btn-sm" ${currentPage <= 1 ? 'disabled' : ''} id="prevPageBtn">Prev</button>
      <span style="font-size:0.88rem;">Page ${currentPage}</span>
      <button type="button" class="btn btn-outline btn-sm" ${users.length < 20 ? 'disabled' : ''} id="nextPageBtn">Next</button>
    `;
    const prev = document.getElementById('prevPageBtn');
    const next = document.getElementById('nextPageBtn');
    if (prev) prev.onclick = () => { currentPage--; loadUsers(); };
    if (next) next.onclick = () => { currentPage++; loadUsers(); };
  }

  searchInput.addEventListener('input', () => { currentPage = 1; loadUsers(); });
  roleFilter.addEventListener('change', () => { currentPage = 1; loadUsers(); });
  statusFilter.addEventListener('change', () => { currentPage = 1; loadUsers(); });
  document.getElementById('refreshVotersBtn').addEventListener('click', loadUsers);

  // Eligibility Modal
  const eligModal = document.getElementById('eligibilityModal');
  const openEligBtn = document.getElementById('openEligibilityModalBtn');
  const closeElig = () => eligModal.classList.remove('open');
  document.getElementById('closeEligibilityModal').onclick = closeElig;
  document.getElementById('cancelEligibilityModal').onclick = closeElig;

  openEligBtn.addEventListener('click', async () => {
    try {
      const [elRes, usRes] = await Promise.all([
        window.SmartVoteAPI.get('/elections'),
        window.SmartVoteAPI.get('/users?role=voter&per_page=100'),
      ]);
      const elSel = document.getElementById('eligElectionSelect');
      const usSel = document.getElementById('eligVoterSelect');
      elSel.innerHTML = (elRes.elections || []).map((e) => `<option value="${UI.escapeHtml(e.id)}">${UI.escapeHtml(e.title)}</option>`).join('');
      usSel.innerHTML = (usRes.users || []).map((u) => `<option value="${UI.escapeHtml(u.id)}">${UI.escapeHtml(u.full_name)} (${UI.escapeHtml(u.email)})</option>`).join('');
      eligModal.classList.add('open');
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  });

  document.getElementById('eligibilityForm').addEventListener('submit', async (e) => {
    e.preventDefault();
    const electionId = document.getElementById('eligElectionSelect').value;
    const voterId = document.getElementById('eligVoterSelect').value;
    const isEligible = document.getElementById('eligActionSelect').value === 'true';
    try {
      await window.SmartVoteAPI.post(`/elections/${electionId}/eligibility`, {
        voter_id: voterId,
        is_eligible: isEligible,
      });
      UI.showToast('Voter eligibility updated.', 'success');
      closeElig();
    } catch (err) {
      UI.showToast(err.message, 'error');
    }
  });

  loadUsers();
});
