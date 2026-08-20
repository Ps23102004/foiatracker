(function(root, factory){
  if (typeof module === 'object' && module.exports){
    module.exports = factory();
  } else {
    root.FOIAAgencyDetail = factory();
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

  // Renders the agency's known stats immediately (synchronous, no fetch --
  // this data is already in hand from /api/list), then kicks off a separate
  // /api/opinion call for just this agency. Never called for every row in
  // the leaderboard -- only when the caller opens this one agency's detail.
  function renderAgencyDetail(agency, container){
    container.innerHTML =
      '<p class="eyebrow">Agency detail</p>' +
      '<h2>' + esc(agency.name) + '</h2>' +
      '<p class="summary-text">' + esc(agency.department || '—') + '</p>' +
      '<div class="summary-stats">' +
        '<div class="summary-stat"><strong>' + fmtDays(agency.response_days_avg) + '</strong><span>Avg response</span></div>' +
        '<div class="summary-stat"><strong>' + fmtCount(agency.backlog_count) + '</strong><span>Backlog</span></div>' +
        '<div class="summary-stat"><strong>' + fmtCount(agency.total_requests) + '</strong><span>Total requests</span></div>' +
      '</div>' +
      '<p class="summary-text mono" style="font-size:12px">Source: ' + esc(agency.source || '—') + '</p>' +
      '<div class="opinion-section">' +
        '<p class="eyebrow">AI opinion</p>' +
        '<div class="opinion-body" id="opinion-body">' +
          '<div class="opinion-loading"><div class="spinner-ring" aria-hidden="true"></div><span>Asking the local model&hellip;</span></div>' +
        '</div>' +
      '</div>';
    loadOpinion(agency, container.querySelector('#opinion-body'));
  }

  function loadOpinion(agency, opinionEl){
    if (!agency || !agency.agency_id){
      opinionEl.innerHTML = '<p>No agency id on this record — can&rsquo;t request an opinion.</p>';
      return;
    }
    window.FOIATrackerApi.fetchOpinion(agency.agency_id).then(function(data){
      var p = document.createElement('p');
      p.textContent = data.opinion;
      opinionEl.innerHTML = '';
      opinionEl.appendChild(p);
    }).catch(function(err){
      if (err && err.status === 503){
        opinionEl.innerHTML = '<p>AI opinion unavailable &mdash; Ollama isn&rsquo;t running locally.</p>';
      } else {
        opinionEl.innerHTML = '<p>Couldn&rsquo;t load an AI opinion: <span class="mono">' +
          esc(err && err.message ? err.message : 'unknown error') + '</span></p>';
      }
    });
  }

  return { renderAgencyDetail: renderAgencyDetail };
});
