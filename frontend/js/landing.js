/**
 * Landing Page Interactions: Analytics Preview Chart & Contact Form
 */
document.addEventListener('DOMContentLoaded', () => {
  const previewCanvas = document.getElementById('landingPreviewChart');
  if (previewCanvas && window.Chart) {
    new Chart(previewCanvas, {
      type: 'bar',
      data: {
        labels: ['Aarav S.', 'Meera N.', 'Rohan K.'],
        datasets: [{
          label: 'Sample Turnout Distribution',
          data: [120, 95, 75],
          backgroundColor: ['#2563EB', '#06B6D4', '#14213D'],
          borderRadius: 8,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: { legend: { display: false } },
        scales: {
          y: { beginAtZero: true, grid: { color: '#E2E8F0' } },
          x: { grid: { display: false } },
        },
      },
    });
  }

  const contactForm = document.getElementById('contactForm');
  if (contactForm) {
    contactForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = contactForm.querySelector('button[type="submit"]');
      const fullName = (document.getElementById('contactName') || document.getElementById('cName'))?.value.trim() || '';
      const email = (document.getElementById('contactEmail') || document.getElementById('cEmail'))?.value.trim() || '';
      const organization = document.getElementById('contactOrg')?.value.trim() || '';
      const message = (document.getElementById('contactMsg') || document.getElementById('cMessage'))?.value.trim() || '';

      window.SmartVoteUI.setButtonLoading(btn, true, 'Sending...');
      try {
        const apiBase = (window.SMARTVOTE_CONFIG && window.SMARTVOTE_CONFIG.API_BASE_URL) || 'http://127.0.0.1:5000/api';
        const resp = await fetch(`${apiBase}/contact`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            full_name: fullName,
            email,
            organization,
            message,
          }),
        });
        const data = await resp.json().catch(() => ({}));
        if (!resp.ok) {
          throw new Error(data.message || data.error || `Request failed (${resp.status})`);
        }
        contactForm.reset();
        window.SmartVoteUI.showToast(data.message || 'Thank you! Your inquiry has been saved.', 'success');
      } catch (err) {
        window.SmartVoteUI.showToast(err.message || 'Unable to send inquiry. Please ensure the backend server is running.', 'error');
      } finally {
        window.SmartVoteUI.setButtonLoading(btn, false);
      }
    });
  }
});
