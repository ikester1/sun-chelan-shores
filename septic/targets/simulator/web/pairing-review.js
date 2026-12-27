(() => {
 const link = document.getElementById('pairing-review-link');
 if (!link) return;

 // Keep the review shortcut current while the installer is on the pairing tab.
 async function refreshReview() {
  if (location.hash !== '#pairing') return;
  try {
   const response = await fetch('/api/monitor-link');
   if (response.ok) link.hidden = !(await response.json()).cancelled;
  } catch {
   // A temporary service interruption does not change the last known review state.
  }
 }
 addEventListener('hashchange', refreshReview);
 setInterval(refreshReview, 1500);
 refreshReview();
})();
