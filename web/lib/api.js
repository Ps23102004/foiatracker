(function(root, factory){
  if (typeof module === 'object' && module.exports){
    module.exports = factory();
  } else {
    root.FOIATrackerApi = factory();
  }
})(typeof self !== 'undefined' ? self : this, function(){
  "use strict";

  // Real fetch layer only. This module never touches mock/fake data -- a
  // failed or malformed response rejects, and the caller renders an honest
  // error state. Never add a mock fallback inside a .catch() here.

  function fetchAgencies(){
    return fetch('/api/list', { signal: AbortSignal.timeout(30000) }).then(function(r){
      if (!r.ok) throw new Error('Agency list service returned HTTP ' + r.status);
      return r.json();
    }).then(function(data){
      if (!Array.isArray(data)) throw new Error('Agency list service returned a malformed response');
      return data;
    });
  }

  function fetchPick(topic){
    return fetch('/api/pick?topic=' + encodeURIComponent(topic), { signal: AbortSignal.timeout(30000) }).then(function(r){
      if (!r.ok) throw new Error('Pick service returned HTTP ' + r.status);
      return r.json();
    }).then(function(data){
      if (!data || typeof data !== 'object') throw new Error('Pick service returned a malformed response');
      return data;
    });
  }

  // Shared by the opinion/requests endpoints below: these have documented
  // non-2xx responses (503 Ollama-down, 400 bad input, 404 not found) that
  // the *caller* needs to distinguish from a generic network/parse failure,
  // so the rejected Error carries `.status` and prefers the server's own
  // `error` message over a generic one.
  function fetchJsonExpectingErrors(url, options){
    return fetch(url, options).then(function(r){
      return r.json().catch(function(){ return null; }).then(function(body){
        if (!r.ok){
          var err = new Error((body && body.error) || ('Request returned HTTP ' + r.status));
          err.status = r.status;
          throw err;
        }
        if (!body || typeof body !== 'object') throw new Error('Server returned a malformed response');
        return body;
      });
    });
  }

  function fetchOpinion(agencyId){
    return fetchJsonExpectingErrors('/api/opinion?agency_id=' + encodeURIComponent(agencyId), { signal: AbortSignal.timeout(60000) })
      .then(function(data){
        if (typeof data.opinion !== 'string') throw new Error('Opinion service returned a malformed response');
        return data;
      });
  }

  function fetchMyRequests(){
    return fetch('/api/requests', { signal: AbortSignal.timeout(30000) }).then(function(r){
      if (!r.ok) throw new Error('Requests service returned HTTP ' + r.status);
      return r.json();
    }).then(function(data){
      if (!Array.isArray(data)) throw new Error('Requests service returned a malformed response');
      return data;
    });
  }

  function createRequest(payload){
    return fetchJsonExpectingErrors('/api/requests', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
      signal: AbortSignal.timeout(30000)
    });
  }

  function updateRequestStatus(requestId, status, notes){
    var body = { status: status };
    if (notes !== undefined) body.notes = notes;
    return fetchJsonExpectingErrors('/api/requests/' + encodeURIComponent(requestId), {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(30000)
    });
  }

  return {
    fetchAgencies: fetchAgencies,
    fetchPick: fetchPick,
    fetchOpinion: fetchOpinion,
    fetchMyRequests: fetchMyRequests,
    createRequest: createRequest,
    updateRequestStatus: updateRequestStatus
  };
});
