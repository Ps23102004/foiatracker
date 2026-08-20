(function(root, factory){
  if (typeof module === 'object' && module.exports){
    module.exports = factory();
  } else {
    root.FOIALeaderboard = factory();
  }
})(typeof self !== 'undefined' ? self : this, function(){
  "use strict";

  function esc(s){
    var d = document.createElement('div');
    d.textContent = String(s);
    return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  var COLUMNS = [
    { key: 'name', label: 'Agency' },
    { key: 'department', label: 'Department' },
    { key: 'response_days_avg', label: 'Avg response (days)' },
    { key: 'backlog_count', label: 'Backlog' },
    { key: 'total_requests', label: 'Total requests' },
    { key: 'source', label: 'Source' }
  ];
  var NUMERIC_COLS = { response_days_avg: true, backlog_count: true, total_requests: true };

  // Pure sort helper -- no DOM. Nulls (missing stats) always sort last
  // regardless of direction: they are unknown, not zero or infinite, so they
  // never get to masquerade as the fastest/slowest agency.
  function sortAgencies(agencies, column, direction){
    var mult = direction === 'desc' ? -1 : 1;
    var copy = agencies.slice();
    copy.sort(function(a, b){
      var av = a[column], bv = b[column];
      var aNull = (av === null || av === undefined);
      var bNull = (bv === null || bv === undefined);
      if (aNull && bNull) return 0;
      if (aNull) return 1;
      if (bNull) return -1;
      if (NUMERIC_COLS[column]) return mult * (Number(av) - Number(bv));
      return mult * String(av).localeCompare(String(bv));
    });
    return copy;
  }

  function fmtCell(col, v){
    if (NUMERIC_COLS[col]){
      if (v === null || v === undefined || isNaN(Number(v))) return '—';
      return col === 'response_days_avg' ? Number(v).toFixed(1) : Number(v).toLocaleString('en-US');
    }
    return (v === null || v === undefined || v === '') ? '—' : esc(v);
  }

  // Builds and injects a sortable leaderboard table into `container`. Click
  // state (current sort column/direction) lives in this closure, not on the
  // agencies array, so re-filtering (a fresh renderLeaderboard call) just
  // resets to the default sort -- simplest correct behavior, no separate
  // state-plumbing needed between filter and table.
  // onSelect(agency), if given, is invoked when a row's "View details"
  // button is clicked -- optional so existing callers (and tests) that
  // don't pass it keep working unchanged.
  function renderLeaderboard(agencies, container, onSelect){
    var state = { column: 'response_days_avg', direction: 'asc' };

    function draw(){
      var sorted = sortAgencies(agencies, state.column, state.direction);

      var headHtml = COLUMNS.map(function(c){
        var active = c.key === state.column;
        var arrow = active ? (state.direction === 'asc' ? ' ▲' : ' ▼') : '';
        var ariaSort = active ? (state.direction === 'asc' ? 'ascending' : 'descending') : 'none';
        return '<th aria-sort="' + ariaSort + '"' + (NUMERIC_COLS[c.key] ? ' class="num"' : '') + '>' +
          '<button type="button" class="sort-btn" data-col="' + c.key + '">' + esc(c.label) + arrow + '</button>' +
        '</th>';
      }).join('') + '<th></th>';

      var bodyHtml = sorted.length
        ? sorted.map(function(a){
            return '<tr>' +
              '<td>' + esc(a.name) + '</td>' +
              '<td>' + esc(a.department) + '</td>' +
              '<td class="num">' + fmtCell('response_days_avg', a.response_days_avg) + '</td>' +
              '<td class="num">' + fmtCell('backlog_count', a.backlog_count) + '</td>' +
              '<td class="num">' + fmtCell('total_requests', a.total_requests) + '</td>' +
              '<td>' + esc(a.source) + '</td>' +
              '<td><button type="button" class="detail-btn" data-agency-id="' + esc(a.agency_id) + '">View</button></td>' +
            '</tr>';
          }).join('')
        : '<tr><td colspan="' + (COLUMNS.length + 1) + '">No agencies match this filter.</td></tr>';

      container.innerHTML = '<table class="leaderboard-table"><thead><tr>' + headHtml + '</tr></thead><tbody>' + bodyHtml + '</tbody></table>';

      container.querySelectorAll('.sort-btn').forEach(function(btn){
        btn.addEventListener('click', function(){
          var col = btn.getAttribute('data-col');
          state.direction = (state.column === col && state.direction === 'asc') ? 'desc' : 'asc';
          state.column = col;
          draw();
        });
      });

      if (typeof onSelect === 'function'){
        container.querySelectorAll('.detail-btn').forEach(function(btn){
          btn.addEventListener('click', function(){
            var id = btn.getAttribute('data-agency-id');
            var found = sorted.filter(function(a){ return String(a.agency_id) === id; })[0];
            if (found) onSelect(found);
          });
        });
      }
    }

    draw();
  }

  return { renderLeaderboard: renderLeaderboard, sortAgencies: sortAgencies };
});
