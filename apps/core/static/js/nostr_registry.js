/**
 * nostr_registry.js — Kind 30024 Curation Set Publish & Curator npub Import
 *
 * Integrates with the local signing bridge (window.bridgeClient) for BIP-340 Schnorr
 * signing over NIP-33 parameterized replaceable events (kind: 30024).
 */
(function() {
  "use strict";

  function getCsrfToken() {
    const match = document.cookie.match(/(?:^|; )clar_csrftoken=([^;]*)/) ||
                  document.cookie.match(/(?:^|; )csrftoken=([^;]*)/);
    if (match) return decodeURIComponent(match[1]);
    const el = document.querySelector("[name=csrfmiddlewaretoken]");
    return el ? el.value : "";
  }

  function downloadJson(data, filename) {
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename || "clar-curated-registry-30024.json";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    setTimeout(function() { URL.revokeObjectURL(url); }, 1500);
  }

  function broadcastEventDirect(signedEvent, relayList) {
    if (!Array.isArray(relayList)) return;
    relayList.forEach(function(relayUrl) {
      try {
        const ws = new WebSocket(relayUrl);
        ws.onopen = function() {
          ws.send(JSON.stringify(["EVENT", signedEvent]));
          setTimeout(function() {
            try { ws.close(); } catch(e) {}
          }, 3000);
        };
        ws.onerror = function() {};
      } catch (err) {
        console.debug("Failed direct socket connect to relay:", relayUrl, err);
      }
    });
  }

  // --- Publish to Nostr ---
  async function publishRegistryToNostr() {
    const btn = document.getElementById("publishNostrBtn");
    const statusContainer = document.getElementById("nostrPublishStatus");
    if (!btn) return;

    const originalHtml = btn.innerHTML;
    btn.disabled = true;
    btn.innerHTML = '<span>⏳ Preparing...</span>';

    try {
      const res = await fetch("/api/v1/registry/nostr-payload/", {
        headers: { "Accept": "application/json" },
        credentials: "same-origin"
      });

      if (!res.ok) {
        if (res.status === 401) {
          alert("Please authenticate to publish your registry to Nostr.");
          return;
        }
        throw new Error("Failed to fetch unsigned curation payload (HTTP " + res.status + ")");
      }

      const data = await res.json();
      if (!data.valid || !data.event) {
        throw new Error(data.error || "Invalid payload returned by server");
      }

      const unsignedEvent = data.event;
      const relays = data.relays || ["wss://relay.iyou.me", "ws://127.0.0.1:9003"];

      btn.innerHTML = '<span>🔒 Requesting Bridge Sign...</span>';

      let signedEvent = null;

      // Attempt signing via Enclave bridge client
      if (window.bridgeClient && typeof window.bridgeClient.signEvent === "function") {
        try {
          const signResult = await Promise.race([
            window.bridgeClient.signEvent(unsignedEvent),
            new Promise(function(_, reject) {
              setTimeout(function() { reject(new Error("Bridge sign timeout")); }, 6000);
            })
          ]);
          if (signResult && signResult.sig && signResult.id) {
            signedEvent = signResult;
          }
        } catch (signErr) {
          console.warn("Bridge signing failed or timed out:", signErr);
        }
      }

      // NIP-07 fallback: sign via browser window.nostr extension
      if ((!signedEvent || !signedEvent.sig) && typeof window.nostr !== "undefined" && typeof window.nostr.signEvent === "function") {
        btn.innerHTML = '<span>⚡ Signing via Nostr Extension (NIP-07)...</span>';
        try {
          const extResult = await Promise.race([
            window.nostr.signEvent(unsignedEvent),
            new Promise(function(_, reject) {
              setTimeout(function() { reject(new Error("Nostr extension sign timeout")); }, 15000);
            })
          ]);
          if (extResult && extResult.sig && extResult.id) {
            signedEvent = extResult;
          }
        } catch (extErr) {
          console.warn("window.nostr signing failed or rejected:", extErr);
        }
      }

      if (signedEvent && signedEvent.sig && signedEvent.id) {
        // Broadcast to relays
        btn.innerHTML = '<span>📡 Broadcasting...</span>';

        if (window.bridgeClient && typeof window.bridgeClient.broadcastEvent === "function") {
          try {
            window.bridgeClient.broadcastEvent(signedEvent, relays);
          } catch(e) {}
        }
        broadcastEventDirect(signedEvent, relays);

        const shortId = signedEvent.id.slice(0, 10);
        if (statusContainer) {
          statusContainer.innerHTML = `
            <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-purple-100 dark:bg-purple-950/80 border border-purple-300 dark:border-purple-800 text-purple-700 dark:text-purple-300 text-xs font-mono font-medium shadow-sm animate-pulse">
              <span class="w-1.5 h-1.5 rounded-full bg-purple-500"></span>
              <span>Broadcasted Kind 30024: <strong>${shortId}...</strong></span>
            </span>
          `;
        }
      } else {
        // Enclave offline fallback: download unsigned JSON
        downloadJson(unsignedEvent, `clar-registry-${unsignedEvent.pubkey || 'unsigned'}.json`);
        if (statusContainer) {
          statusContainer.innerHTML = `
            <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-amber-100 dark:bg-amber-950/80 border border-amber-300 dark:border-amber-800 text-amber-800 dark:text-amber-300 text-xs font-mono font-medium shadow-sm">
              <span>⚠️ Enclave Offline — Downloaded Unsigned JSON Payload</span>
            </span>
          `;
        }
      }
    } catch (err) {
      console.error("Nostr publish error:", err);
      if (statusContainer) {
        statusContainer.innerHTML = `
          <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded bg-rose-100 dark:bg-rose-950/80 border border-rose-300 dark:border-rose-800 text-rose-800 dark:text-rose-300 text-xs font-mono">
            <span>❌ ${err.message || 'Publish failed'}</span>
          </span>
        `;
      }
    } finally {
      btn.disabled = false;
      btn.innerHTML = originalHtml;
    }
  }

  // --- Import Curator npub ---
  function toggleImportDrawer() {
    const drawer = document.getElementById("importNostrDrawer");
    if (!drawer) return;
    const isHidden = drawer.classList.contains("hidden");
    if (isHidden) {
      drawer.classList.remove("hidden");
      const input = document.getElementById("nostrImportInput");
      if (input) input.focus();
    } else {
      drawer.classList.add("hidden");
    }
  }

  async function previewNostrImport() {
    const input = document.getElementById("nostrImportInput");
    const previewContainer = document.getElementById("importPreviewContainer");
    const btn = document.getElementById("btnPreviewImport");
    if (!input || !previewContainer) return;

    const val = input.value.trim();
    if (!val) {
      alert("Please enter a valid npub1... or 64-character hex pubkey.");
      return;
    }

    if (btn) btn.disabled = true;
    previewContainer.classList.remove("hidden");
    previewContainer.innerHTML = `
      <div class="p-3 text-center text-xs text-slate-500 dark:text-slate-400 font-mono flex items-center justify-center gap-2">
        <span class="w-3 h-3 rounded-full border-2 border-emerald-500 border-t-transparent animate-spin"></span>
        <span>Querying Nostr relays for Kind 30024 curation registry...</span>
      </div>
    `;

    try {
      const res = await fetch("/registry/import-nostr/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken()
        },
        credentials: "same-origin",
        body: JSON.stringify({ npub_or_hex: val, mode: "preview" })
      });

      const data = await res.json();
      if (!res.ok || !data.valid) {
        throw new Error(data.error || "No Kind 30024 registry found for this pubkey.");
      }

      renderImportPreview(data, val);
    } catch (err) {
      previewContainer.innerHTML = `
        <div class="p-3 rounded border border-rose-300 dark:border-rose-900/60 bg-rose-50 dark:bg-rose-950/30 text-rose-700 dark:text-rose-300 text-xs font-mono">
          <strong>Import Error:</strong> ${err.message || 'Relay query failed'}
        </div>
      `;
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function renderImportPreview(data, originalInput) {
    const previewContainer = document.getElementById("importPreviewContainer");
    if (!previewContainer) return;

    const matched = data.matched || [];
    const unmatched = data.unmatched || [];
    const pubkey = data.curator_pubkey || originalInput;
    const shortPubkey = pubkey.slice(0, 12) + "..." + pubkey.slice(-6);

    let html = `
      <div class="p-4 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 font-mono space-y-3">
        <div class="flex items-center justify-between flex-wrap gap-2 text-xs border-b border-slate-200 dark:border-slate-800 pb-2">
          <div class="flex items-center gap-2">
            <span class="text-emerald-600 dark:text-emerald-400 font-bold">✓ Kind 30024 Found</span>
            <span class="text-slate-400">·</span>
            <span class="text-slate-600 dark:text-slate-300 text-[11px]" title="${pubkey}">Pubkey: ${shortPubkey}</span>
          </div>
          <div class="text-[11px] text-slate-500">
            ${matched.length} local creator${matched.length === 1 ? '' : 's'} matched (${unmatched.length} unmatched)
          </div>
        </div>
    `;

    if (matched.length > 0) {
      html += `
        <div class="space-y-1.5">
          <span class="text-[11px] uppercase tracking-wider text-slate-400 font-semibold block">Matched Creators:</span>
          <div class="flex flex-wrap gap-2 max-h-56 overflow-y-auto p-1">
      `;

      matched.forEach(function(c) {
        html += `
          <div class="flex items-center gap-2 px-2.5 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-xs shadow-xs">
            ${c.avatar_url ? `<img src="${c.avatar_url}" class="w-5 h-5 rounded-full object-cover" onerror="this.style.display='none'">` : ''}
            <span class="font-bold text-slate-800 dark:text-slate-100">${c.canonical_name}</span>
            <span class="text-[10px] text-slate-400">@${c.handle}</span>
            ${c.pillar ? `<span class="text-[9px] px-1.5 py-0.2 rounded bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300 font-bold uppercase">${c.pillar}</span>` : ''}
          </div>
        `;
      });

      html += `
          </div>
        </div>
        <div class="pt-2 flex items-center justify-between flex-wrap gap-2">
          <span class="text-[11px] text-slate-500">New creators will be appended to your priority order preserving your #1 Pick.</span>
          <button id="btnCommitImport" type="button" class="px-3.5 py-1.5 rounded bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-mono font-bold transition shadow-sm cursor-pointer">
            ✓ Add Matched to My Registry (${matched.length})
          </button>
        </div>
      `;
    } else {
      html += `
        <div class="p-3 text-center text-xs text-amber-600 dark:text-amber-400">
          No creators in this remote event matched existing records in the iyou_clar directory ledger.
        </div>
      `;
    }

    html += `</div>`;
    previewContainer.innerHTML = html;

    const commitBtn = document.getElementById("btnCommitImport");
    if (commitBtn) {
      commitBtn.addEventListener("click", function() {
        commitNostrImport(originalInput, matched.map(function(m) { return m.id; }));
      });
    }
  }

  async function commitNostrImport(pubkeyVal, matchedIds) {
    const commitBtn = document.getElementById("btnCommitImport");
    const previewContainer = document.getElementById("importPreviewContainer");
    if (commitBtn) {
      commitBtn.disabled = true;
      commitBtn.innerHTML = '<span>⏳ Adding to registry...</span>';
    }

    try {
      const res = await fetch("/registry/import-nostr/", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRFToken": getCsrfToken()
        },
        credentials: "same-origin",
        body: JSON.stringify({
          npub_or_hex: pubkeyVal,
          mode: "commit",
          creator_ids: matchedIds
        })
      });

      const data = await res.json();
      if (!res.ok || !data.valid) {
        throw new Error(data.error || "Commit failed");
      }

      if (previewContainer) {
        previewContainer.innerHTML = `
          <div class="p-4 rounded-lg border border-emerald-300 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-300 text-xs font-mono">
            <div class="flex items-center gap-2 font-bold mb-1">
              <span>✓ Roster Successfully Imported!</span>
            </div>
            <p>Added <strong>${data.added_count}</strong> new creator${data.added_count === 1 ? '' : 's'} (${data.already_in_registry} already existed in your priority list). Reloading roster...</p>
          </div>
        `;
      }

      setTimeout(function() {
        window.location.reload();
      }, 1200);
    } catch (err) {
      alert("Error committing import: " + (err.message || 'Server error'));
      if (commitBtn) {
        commitBtn.disabled = false;
        commitBtn.innerHTML = '✓ Add Matched to My Registry';
      }
    }
  }

  // --- Attach Event Listeners ---
  document.addEventListener("DOMContentLoaded", function() {
    const pubBtn = document.getElementById("publishNostrBtn");
    if (pubBtn) {
      pubBtn.addEventListener("click", publishRegistryToNostr);
    }

    const toggleBtn = document.getElementById("toggleImportBtn");
    if (toggleBtn) {
      toggleBtn.addEventListener("click", toggleImportDrawer);
    }

    const previewBtn = document.getElementById("btnPreviewImport");
    if (previewBtn) {
      previewBtn.addEventListener("click", previewNostrImport);
    }

    const closeBtn = document.getElementById("btnCloseImportDrawer");
    if (closeBtn) {
      closeBtn.addEventListener("click", toggleImportDrawer);
    }
  });

  // Expose on window
  window.publishRegistryToNostr = publishRegistryToNostr;
  window.toggleImportDrawer = toggleImportDrawer;
  window.previewNostrImport = previewNostrImport;
})();
