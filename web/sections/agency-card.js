(function(root, factory){
  if (typeof module === 'object' && module.exports){
    module.exports = factory();
  } else {
    root.FOIAAgencyCard = factory();
  }
})(typeof self !== 'undefined' ? self : this, function(){
  "use strict";

  function esc(s){
    var d = document.createElement('div');
    d.textContent = String(s);
    return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }
  function fmtDays(v){
    return (v === null || v === undefined || isNaN(Number(v))) ? '—' : Number(v).toFixed(1) + ' days';
  }
  function fmtCount(v){
    return (v === null || v === undefined || isNaN(Number(v))) ? '—' : Number(v).toLocaleString('en-US');
  }

  // Builds and injects the "recommended agency" card from a /api/pick
  // response. A missing/null `pickResult.agency` (empty topic, or the API's
  // own no-match response) renders an honest "no matches" message instead of
  // a broken or blank card -- never invents a stand-in agency.
  function renderAgencyCard(pickResult, container){
    if (!pickResult || !pickResult.agency){
      container.innerHTML = '<div class="state-panel glass fade-in">' +
        '<h2>No matching agencies found</h2>' +
        '<p>Try a broader or different topic — a keyword from the agency&rsquo;s name or its parent department often works better than a full sentence.</p>' +
      '</div>';
      return;
    }
    var a = pickResult.agency;
    container.innerHTML = '<div class="summary-card glass fade-in">' +
      '<p class="eyebrow">Recommended agency</p>' +
      '<h2>' + esc(a.name) + '</h2>' +
      '<p class="summary-text">' + esc(a.department) + '</p>' +
      '<div class="summary-stats">' +
        '<div class="summary-stat"><strong>' + fmtDays(a.response_days_avg) + '</strong><span>Avg response</span></div>' +
        '<div class="summary-stat"><strong>' + fmtCount(a.backlog_count) + '</strong><span>Backlog</span></div>' +
        '<div class="summary-stat"><strong>' + fmtCount(a.total_requests) + '</strong><span>Total requests</span></div>' +
      '</div>' +
      '<p class="summary-text">' + esc(pickResult.reasoning || '') + '</p>' +
    '</div>';
  }

  function renderError(container, err){
    container.innerHTML = '<div class="state-panel glass error fade-in">' +
      '<h2>Search failed</h2>' +
      '<p>The pick service couldn&rsquo;t be reached or returned something unexpected: <span class="mono">' +
        esc(err && err.message ? err.message : 'unknown error') +
      '</span>. No recommendation to show — this is not a guess.</p>' +
    '</div>';
  }

  return { renderAgencyCard: renderAgencyCard, renderError: renderError };
});
