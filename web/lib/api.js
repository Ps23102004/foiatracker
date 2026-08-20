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

  return { fetchAgencies: fetchAgencies, fetchPick: fetchPick };
});
