(function(root, factory){
  if (typeof module === 'object' && module.exports){
    module.exports = factory();
  } else {
    root.FOIAMyRequests = factory();
  }
})(typeof self !== 'undefined' ? self : this, function(){
  "use strict";

  function esc(s){
    var d = document.createElement('div');
    d.textContent = String(s);
    return d.innerHTML.replace(/"/g, '&quot;').replace(/'/g, '&#39;');
  }

  var STATUSES = ["filed", "acknowledged", "in_progress", "completed", "denied", "appealed"];

  function statusLabel(s){
    return String(s).replace(/_/g, ' ').replace(/^./, function(c){ return c.toUpperCase(); });
  }

  function daysSince(filedDate){
    if (!filedDate) return null;
    var ms = Date.now() - new Date(filedDate).getTime();
    return isNaN(ms) ? null : Math.floor(ms / 86400000);
  }

  function todayIso(){
    return new Date().toISOString().slice(0, 10);
  }

  // Self-contained section: fetches its own data (the requests list, plus
  // the agency list to populate the add-request dropdown) and handles all
  // of its own add/update interactions. Nothing outside this module needs
  // to know how "My Requests" works -- mirrors the leaderboard.js pattern.
  function renderMyRequests(container){
    var state = { requests: [], agencies: [] };

    container.innerHTML =
      '<div id="mr-state" aria-live="polite"></div>' +
      '<div class="glass mr-form-card" id="mr-form-wrap"></div>' +
      '<div id="mr-list-wrap"></div>';
    var stateEl = container.querySelector('#mr-state');
    var formWrap = container.querySelector('#mr-form-wrap');
    var listWrap = container.querySelector('#mr-list-wrap');

    function renderForm(){
      var options = '<option value="">Select an agency&hellip;</option>' +
        state.agencies.map(function(a){
          return '<option value="' + esc(a.agency_id) + '" data-name="' + esc(a.name) + '">' + esc(a.name) + '</option>';
        }).join('');
      var agencyField = state.agencies.length
        ? '<select id="mr-agency" required><option value="">Select an agency&hellip;</option>' +
            state.agencies.map(function(a){
              return '<option value="' + esc(a.agency_id) + '" data-name="' + esc(a.name) + '">' + esc(a.name) + '</option>';
            }).join('') + '</select>'
        : '<input id="mr-agency-name" type="text" required placeholder="Agency name">';

      formWrap.innerHTML =
        '<form id="mr-add-form">' +
          '<p class="eyebrow" style="margin-bottom:14px">Add a request</p>' +
          '<div class="mr-fields">' +
            '<div class="mr-field"><label for="mr-agency' + (state.agencies.length ? '' : '-name') + '">Agency</label>' + agencyField + '</div>' +
            '<div class="mr-field"><label for="mr-topic">Topic</label>' +
              '<input id="mr-topic" type="text" required placeholder="e.g. drone contracts"></div>' +
            '<div class="mr-field"><label for="mr-filed-date">Filed date</label>' +
              '<input id="mr-filed-date" type="date"></div>' +
            '<div class="mr-field mr-field-notes"><label for="mr-notes">Notes (optional)</label>' +
              '<input id="mr-notes" type="text" placeholder="optional"></div>' +
            '<button class="go" type="submit">Add request</button>' +
          '</div>' +
          '<p class="mr-form-error" id="mr-form-error" role="alert"></p>' +
        '</form>';
      var filedInput = formWrap.querySelector('#mr-filed-date');
      if (filedInput) filedInput.value = todayIso();
      formWrap.querySelector('#mr-add-form').addEventListener('submit', onAddSubmit);
    }

    function onAddSubmit(e){
      e.preventDefault();
      var errEl = formWrap.querySelector('#mr-form-error');
      errEl.textContent = '';

      var agencyId, agencyName;
      var sel = formWrap.querySelector('#mr-agency');
      if (sel){
        var opt = sel.options[sel.selectedIndex];
        agencyId = sel.value;
        agencyName = opt ? (opt.getAttribute('data-name') || opt.textContent) : '';
        if (!agencyId){ errEl.textContent = 'Pick an agency.'; return; }
      } else {
        var nameInput = formWrap.querySelector('#mr-agency-name');
        agencyName = nameInput.value.trim();
        if (!agencyName){ errEl.textContent = 'Agency name is required.'; return; }
        agencyId = agencyName;
      }

      var topic = formWrap.querySelector('#mr-topic').value.trim();
      if (!topic){ errEl.textContent = 'Topic is required.'; return; }
      var filedDate = formWrap.querySelector('#mr-filed-date').value || undefined;
      var notes = formWrap.querySelector('#mr-notes').value.trim() || undefined;

      var payload = { agency_id: agencyId, agency_name: agencyName, topic: topic };
      if (filedDate) payload.filed_date = filedDate;
      if (notes) payload.notes = notes;

      var submitBtn = formWrap.querySelector('button[type="submit"]');
      submitBtn.disabled = true;
      window.FOIATrackerApi.createRequest(payload).then(function(created){
        state.requests.unshift(created);
        renderForm();
        renderList();
      }).catch(function(err){
        errEl.textContent = (err && err.message) || 'Could not create the request.';
      }).then(function(){
        var btn = formWrap.querySelector('button[type="submit"]');
        if (btn) btn.disabled = false;
      });
    }

    function renderList(){
      if (!state.requests.length){
        listWrap.innerHTML = '<div class="state-panel glass fade-in"><h2>No tracked requests yet</h2>' +
          '<p>Add one above once you&rsquo;ve filed it.</p></div>';
        return;
      }
      listWrap.innerHTML = '<div class="table-wrap glass"><table class="leaderboard-table"><thead><tr>' +
        '<th>Agency</th><th>Topic</th><th>Status</th><th>Filed</th><th class="num">Days since filed</th><th>Notes</th>' +
        '</tr></thead><tbody>' + state.requests.map(rowHtml).join('') + '</tbody></table></div>';
      listWrap.querySelectorAll('.mr-status-select').forEach(function(sel){
        sel.addEventListener('change', function(){ onStatusChange(sel); });
      });
    }

    function rowHtml(req){
      var days = daysSince(req.filed_date);
      var statusOptions = STATUSES.map(function(s){
        return '<option value="' + s + '"' + (s === req.status ? ' selected' : '') + '>' + esc(statusLabel(s)) + '</option>';
      }).join('');
      return '<tr data-request-id="' + esc(req.request_id) + '">' +
        '<td>' + esc(req.agency_name) + '</td>' +
        '<td>' + esc(req.topic) + '</td>' +
        '<td><div class="mr-status-cell">' +
          '<span class="status-badge status-' + esc(req.status) + '">' + esc(statusLabel(req.status)) + '</span>' +
          '<select class="mr-status-select" data-request-id="' + esc(req.request_id) + '" aria-label="Update status for ' + esc(req.topic) + '">' + statusOptions + '</select>' +
          '<span class="mr-save-msg"></span>' +
        '</div></td>' +
        '<td>' + esc(req.filed_date || '—') + '</td>' +
        '<td class="num">' + (days === null ? '—' : days) + '</td>' +
        '<td>' + esc(req.notes || '—') + '</td>' +
      '</tr>';
    }

    function onStatusChange(sel){
      var id = sel.getAttribute('data-request-id');
      var prevReq = state.requests.filter(function(r){ return String(r.request_id) === id; })[0];
      var prevStatus = prevReq ? prevReq.status : sel.value;
      var row = sel.closest('tr');
      var badge = row.querySelector('.status-badge');
      var msgEl = row.querySelector('.mr-save-msg');
      var newStatus = sel.value;

      sel.disabled = true;
      msgEl.className = 'mr-save-msg';
      msgEl.textContent = 'Saving…';

      window.FOIATrackerApi.updateRequestStatus(id, newStatus).then(function(updated){
        state.requests = state.requests.map(function(r){ return String(r.request_id) === id ? updated : r; });
        if (badge){
          badge.className = 'status-badge status-' + esc(updated.status);
          badge.textContent = statusLabel(updated.status);
        }
        msgEl.className = 'mr-save-msg mr-save-ok';
        msgEl.textContent = 'Saved';
        setTimeout(function(){ if (msgEl.isConnected) msgEl.textContent = ''; }, 2000);
      }).catch(function(err){
        sel.value = prevStatus;
        msgEl.className = 'mr-save-msg mr-save-error';
        msgEl.textContent = (err && err.message) || 'Could not save.';
      }).then(function(){
        sel.disabled = false;
      });
    }

    function renderLoading(){
      stateEl.innerHTML = '<div class="state-panel glass fade-in">' +
        '<div class="spinner-ring" aria-hidden="true"></div>' +
        '<h2>Loading your requests&hellip;</h2>' +
        '<p>Fetching /api/requests.</p>' +
      '</div>';
    }

    function renderLoadError(err){
      var msg = (err && err.message ? err.message : 'unknown error').replace(/&/g, '&amp;').replace(/</g, '&lt;');
      stateEl.innerHTML = '<div class="state-panel glass error fade-in">' +
        '<h2>Couldn&rsquo;t load your requests</h2>' +
        '<p>The requests service couldn&rsquo;t be reached or returned something unexpected: ' +
          '<span class="mono">' + msg + '</span>. This is not sample data.</p>' +
        '<button class="go" type="button" id="mr-retry">Try again</button>' +
      '</div>';
      var btn = document.getElementById('mr-retry');
      if (btn) btn.addEventListener('click', load);
    }

    function load(){
      renderLoading();
      formWrap.innerHTML = '';
      listWrap.innerHTML = '';
      Promise.all([
        window.FOIATrackerApi.fetchMyRequests(),
        window.FOIATrackerApi.fetchAgencies().catch(function(){ return []; })
      ]).then(function(results){
        state.requests = results[0];
        state.agencies = results[1];
        stateEl.innerHTML = '';
        renderForm();
        renderList();
      }).catch(renderLoadError);
    }

    load();
  }

  return { renderMyRequests: renderMyRequests };
});
