/**
 * Multi-Vector Monospace Search Engine for iyou_clar
 * Tokenized query syntax:
 *   tag:<slug> or #<slug>
 *   platform:<slug> or @<platform>
 *   geo:<locality>
 *   did:<key>
 *   free text (matches name, bio, handles, urls)
 */
function initRegistryFilter() {
  var searchInput = document.getElementById('registry-search-input') || document.getElementById('searchFilter');
  if (!searchInput) return;

  var noMatchesRow = document.getElementById('noMatchesRow');

  searchInput.addEventListener('input', function() {
    var raw = this.value.trim();
    var rows = document.querySelectorAll('#leaderboard tbody tr.creator-row');
    if (!rows.length) return;

    if (!raw) {
      rows.forEach(function(row) {
        row.classList.remove('sr-hidden');
        var cid = row.dataset.creatorId;
        var drawer = document.getElementById('drawer-' + cid);
        if (drawer) drawer.classList.remove('sr-hidden');
      });
      if (noMatchesRow) noMatchesRow.classList.add('hidden');
      return;
    }

    // Tokenize
    var tokens = raw.match(/(?:[^\s"]+|"[^"]*")+/g) || [];
    var tagQueries = [];
    var platformQueries = [];
    var geoQueries = [];
    var didQueries = [];
    var textQueries = [];

    tokens.forEach(function(tok) {
      tok = tok.replace(/^"(.*)"$/, '$1').toLowerCase();
      if (tok.startsWith('tag:')) {
        tagQueries.push(tok.slice(4));
      } else if (tok.startsWith('#')) {
        tagQueries.push(tok.slice(1));
      } else if (tok.startsWith('platform:')) {
        platformQueries.push(tok.slice(9));
      } else if (tok.startsWith('@')) {
        platformQueries.push(tok.slice(1));
      } else if (tok.startsWith('geo:')) {
        geoQueries.push(tok.slice(4));
      } else if (tok.startsWith('did:')) {
        didQueries.push(tok.slice(4));
      } else {
        textQueries.push(tok);
      }
    });

    var visibleCount = 0;

    rows.forEach(function(row) {
      var cid = row.dataset.creatorId;
      var drawer = document.getElementById('drawer-' + cid);

      var creatorName = (row.dataset.creatorName || '').toLowerCase();
      var creatorBio = (row.dataset.creatorBio || '').toLowerCase();
      var creatorDid = (row.dataset.creatorDid || '').toLowerCase();
      var creatorTags = (row.dataset.creatorTags || '').toLowerCase();
      var creatorPlatforms = (row.dataset.creatorPlatforms || '').toLowerCase();
      var creatorHandles = (row.dataset.creatorHandles || '').toLowerCase();
      var creatorGeo = (row.dataset.creatorGeo || '').toLowerCase();

      var fullText = (
        row.textContent.toLowerCase() + ' ' + (drawer ? drawer.textContent.toLowerCase() : '')
      );

      var matches = true;

      // Tag checks
      for (var i = 0; i < tagQueries.length; i++) {
        var tq = tagQueries[i];
        if (!creatorTags.includes(tq) && !fullText.includes(tq)) {
          matches = false;
          break;
        }
      }

      // Platform checks
      if (matches) {
        for (var p = 0; p < platformQueries.length; p++) {
          var pq = platformQueries[p];
          if (!creatorPlatforms.includes(pq) && !creatorHandles.includes(pq) && !fullText.includes(pq)) {
            matches = false;
            break;
          }
        }
      }

      // Geo checks
      if (matches) {
        for (var g = 0; g < geoQueries.length; g++) {
          var gq = geoQueries[g];
          if (!creatorGeo.includes(gq) && !fullText.includes(gq)) {
            matches = false;
            break;
          }
        }
      }

      // DID checks
      if (matches) {
        for (var d = 0; d < didQueries.length; d++) {
          var dq = didQueries[d];
          if (!creatorDid.includes(dq) && !fullText.includes(dq)) {
            matches = false;
            break;
          }
        }
      }

      // Free text checks
      if (matches) {
        for (var tx = 0; tx < textQueries.length; tx++) {
          var t = textQueries[tx];
          if (
            !creatorName.includes(t) &&
            !creatorBio.includes(t) &&
            !creatorHandles.includes(t) &&
            !fullText.includes(t)
          ) {
            matches = false;
            break;
          }
        }
      }

      if (matches) {
        row.classList.remove('sr-hidden');
        if (drawer) drawer.classList.remove('sr-hidden');
        visibleCount++;
      } else {
        row.classList.add('sr-hidden');
        if (drawer) drawer.classList.add('sr-hidden');
      }
    });

    if (noMatchesRow) {
      if (visibleCount === 0) {
        noMatchesRow.classList.remove('hidden');
      } else {
        noMatchesRow.classList.add('hidden');
      }
    }
  });
}

document.addEventListener('DOMContentLoaded', initRegistryFilter);
