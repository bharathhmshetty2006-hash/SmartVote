/**
 * SmartVote Frontend Runtime Configuration
 * Never place private API keys or service-role secrets here.
 */
window.SMARTVOTE_CONFIG = {
  API_BASE_URL: (
    window.location.protocol === 'file:' ||
    !window.location.hostname ||
    window.location.hostname === 'localhost' ||
    window.location.hostname === '127.0.0.1'
  )
    ? 'http://127.0.0.1:5001/api'
    : `${window.location.origin}/api`,
  TOKEN_STORAGE_KEY: 'smartvote_access_token',
  USER_STORAGE_KEY: 'smartvote_user_profile',
};
