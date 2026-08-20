// Wires the pure render modules (lib/api.js, sections/*.js) to the DOM:
// fetches /api/list on load, drives the department filter, and handles the
// topic search form against /api/pick. Kept out of the section modules so
// those stay separable render functions with no DOM-event/fetch coupling.
(function () {
  "use strict";

  var listState = document.getElementById("leaderboard-state");
  var listContainer = document.getElementById("leaderboard-table");
  var deptFilter = document.getElementById("dept-filter");
  var allAgencies = [];

  function renderListLoading() {
    listContainer.innerHTML = "";
    listState.innerHTML = '<div class="state-panel glass fade-in">' +
      '<div class="spinner-ring" aria-hidden="true"></div>' +
      '<h2>Loading agencies&hellip;</h2>' +
      '<p>Fetching /api/list.</p>' +
    '</div>';
  }

  function renderListError(err) {
    listContainer.innerHTML = "";
    var msg = (err && err.message ? err.message : "unknown error").replace(/&/g, "&amp;").replace(/</g, "&lt;");
    listState.innerHTML = '<div class="state-panel glass error fade-in">' +
      '<h2>Couldn&rsquo;t load the leaderboard</h2>' +
      '<p>The list service couldn&rsquo;t be reached or returned something unexpected: <span class="mono">' + msg + '</span>. No agencies to show &mdash; this is not sample data.</p>' +
      '<button class="go" type="button" id="list-retry">Try again</button>' +
    '</div>';
    var btn = document.getElementById("list-retry");
    if (btn) btn.addEventListener("click", loadAgencies);
  }

  function populateDeptFilter(agencies) {
    var depts = Array.from(new Set(agencies.map(function (a) { return a.department; }).filter(Boolean))).sort();
    var prev = deptFilter.value;
    var html = '<option value="">All departments</option>';
    depts.forEach(function (d) {
      var opt = document.createElement("option");
      opt.value = d;
      opt.textContent = d;
      html += opt.outerHTML;
    });
    deptFilter.innerHTML = html;
    if (depts.indexOf(prev) !== -1) deptFilter.value = prev;
  }

  function drawFiltered() {
    var dept = deptFilter.value;
    var filtered = dept ? allAgencies.filter(function (a) { return a.department === dept; }) : allAgencies;
    window.FOIALeaderboard.renderLeaderboard(filtered, listContainer, openAgencyDetail);
  }

  function loadAgencies() {
    renderListLoading();
    window.FOIATrackerApi.fetchAgencies().then(function (data) {
      listState.innerHTML = "";
      allAgencies = data;
      populateDeptFilter(data);
      drawFiltered();
    }).catch(renderListError);
  }

  deptFilter.addEventListener("change", drawFiltered);
  loadAgencies();

  // -- topic search / recommended agency --------------------------------

  var pickForm = document.getElementById("pick-form");
  var pickInput = document.getElementById("pick-topic");
  var pickSubmit = pickForm.querySelector('button[type="submit"]');
  var pickResultEl = document.getElementById("pick-result");

  // Monotonic id: guards against an in-flight request resolving after a
  // newer search started and overwriting fresher results with stale ones.
  var pickId = 0;

  function runPick(topic) {
    var id = ++pickId;
    pickSubmit.disabled = true;
    var safeTopic = topic.replace(/&/g, "&amp;").replace(/</g, "&lt;");
    pickResultEl.innerHTML = '<div class="state-panel glass fade-in">' +
      '<div class="spinner-ring" aria-hidden="true"></div>' +
      '<h2>Searching&hellip;</h2>' +
      '<p>Matching &ldquo;' + safeTopic + '&rdquo; against agency records.</p>' +
    '</div>';

    window.FOIATrackerApi.fetchPick(topic).then(function (data) {
      if (id !== pickId) return;
      window.FOIAAgencyCard.renderAgencyCard(data, pickResultEl);
    }).catch(function (err) {
      if (id !== pickId) return;
      // A 404 is the API's own "no match" signal, not a service failure --
      // render the honest empty state instead of an error banner.
      if (err && /\b404\b/.test(err.message)) {
        window.FOIAAgencyCard.renderAgencyCard(null, pickResultEl);
      } else {
        window.FOIAAgencyCard.renderError(pickResultEl, err);
      }
    }).then(function () {
      if (id === pickId) pickSubmit.disabled = false;
    });
  }

  pickForm.addEventListener("submit", function (e) {
    e.preventDefault();
    var topic = pickInput.value.trim();
    if (!topic) {
      pickId++;
      window.FOIAAgencyCard.renderAgencyCard(null, pickResultEl);
      return;
    }
    runPick(topic);
  });

  document.addEventListener("mousemove", function (e) {
    document.documentElement.style.setProperty("--mx", e.clientX + "px");
    document.documentElement.style.setProperty("--my", e.clientY + "px");
  }, { passive: true });

  // -- agency detail modal ------------------------------------------------

  var detailModal = document.getElementById("agency-detail-modal");
  var detailBody = document.getElementById("agency-detail-body");
  var detailClose = document.getElementById("agency-detail-close");

  function openAgencyDetail(agency) {
    window.FOIAAgencyDetail.renderAgencyDetail(agency, detailBody);
    if (typeof detailModal.showModal === "function") {
      detailModal.showModal();
    } else {
      detailModal.setAttribute("open", "");
    }
  }

  function closeAgencyDetail() {
    if (typeof detailModal.close === "function") detailModal.close();
    else detailModal.removeAttribute("open");
  }

  detailClose.addEventListener("click", closeAgencyDetail);
  // Native <dialog> already closes on Escape; this just also closes on a
  // click outside the card (the click target is the dialog element itself
  // when the hit is on its ::backdrop, not on any child content).
  detailModal.addEventListener("click", function (e) {
    if (e.target === detailModal) closeAgencyDetail();
  });

  // -- Leaderboard / My Requests tabs -------------------------------------

  var tabButtons = document.querySelectorAll(".tab-btn");
  var views = {
    leaderboard: document.getElementById("view-leaderboard"),
    "my-requests": document.getElementById("view-my-requests")
  };
  var myRequestsMounted = false;

  tabButtons.forEach(function (btn) {
    btn.addEventListener("click", function () {
      var view = btn.getAttribute("data-view");
      tabButtons.forEach(function (b) { b.setAttribute("aria-pressed", b === btn ? "true" : "false"); });
      Object.keys(views).forEach(function (k) { views[k].hidden = (k !== view); });
      // Deferred mount: My Requests fetches its own data (agencies + saved
      // requests) only once the user actually opens that tab, not on load.
      if (view === "my-requests" && !myRequestsMounted) {
        myRequestsMounted = true;
        window.FOIAMyRequests.renderMyRequests(document.getElementById("my-requests-root"));
      }
    });
  });
})();
