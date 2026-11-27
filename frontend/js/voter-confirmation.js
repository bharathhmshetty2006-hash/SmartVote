/**
 * Vote Confirmation Receipt Controller (vote-confirmation.html)
 */
document.addEventListener('DOMContentLoaded', async () => {
  const user = await window.SmartVoteAuth.requireAuth(['voter', 'election_admin', 'super_admin']);
  if (!user) return;

  const UI = window.SmartVoteUI;
  const raw = sessionStorage.getItem('smartvote_last_receipt');
  if (!raw) {
    window.location.href = 'voting-history.html';
    return;
  }

  try {
    const receipt = JSON.parse(raw);
    document.getElementById('receiptElection').textContent = receipt.election_title || receipt.election_id;
    document.getElementById('receiptCode').textContent = receipt.receipt_code || '—';
    document.getElementById('receiptTimestamp').textContent = UI.formatDate(receipt.voted_at);

    if (receipt.qr_code_data_url) {
      const img = document.getElementById('receiptQrImage');
      img.src = receipt.qr_code_data_url;
      document.getElementById('receiptQrWrapper').style.display = 'block';
    }
  } catch {
    window.location.href = 'voting-history.html';
  }
});
