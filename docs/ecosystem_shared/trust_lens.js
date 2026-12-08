/**
 * trust_lens.js — Canonical RFC-007 Unified Trust Lens (In-Memory Only)
 *
 * Selectively unmasks peer nicknames and Project Zero Trust Circle badges
 * over Port 9001 (`RESOLVE_PEER_ALIASES`) via `window.bridgeClient`.
 *
 * Strict RFC-007 §7 Invariants:
 *  - ZERO persistent browser storage (reads strictly from in-memory Map).
 *  - Minimal projection only: { nickname, trust_level, badge, is_blocked }.
 *  - Supports universal (`[data-trust-did]`, `[data-trust-pubkey]`,
 *    `.trust-lens-target`) AND backwards-compatible WUN slots
 *    (`.author-badge-slot`, `[data-author-slot]`, `[data-author-pubkey]`,
 *    `[data-pubkey]`).
 *  - Debounced MutationObserver + `htmx:afterSwap` hook.
 *
 * Exposes: window.trustLens and window.TrustLens
 */
(function () {
    "use strict";

    var OBSERVER_DEBOUNCE_MS = 120;

    var BADGE_CONFIG = Object.freeze({
        Level0: Object.freeze({
            trustCircle: "0",
            label: "Inner Circle · 0",
            icon: "🛡️",
            className:
                "trust-lens-badge inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-mono font-semibold " +
                "bg-violet-100 text-violet-800 border border-violet-300 " +
                "dark:bg-violet-950/80 dark:text-violet-200 dark:border-violet-700/70"
        }),
        Level0_5: Object.freeze({
            trustCircle: "0.5",
            label: "Trusted Alliance · 0.5",
            icon: "🛡️",
            className:
                "trust-lens-badge inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-mono font-semibold " +
                "bg-emerald-100 text-emerald-800 border border-emerald-300 " +
                "dark:bg-emerald-950/80 dark:text-emerald-200 dark:border-emerald-700/70"
        }),
        Level1: Object.freeze({
            trustCircle: "1",
            label: "Peer · 1",
            icon: "",
            className:
                "trust-lens-badge inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-mono font-medium " +
                "bg-slate-100 text-slate-700 border border-slate-300 " +
                "dark:bg-slate-800/80 dark:text-slate-200 dark:border-slate-700/70"
        })
    });

    function normalizeKey(raw) {
        var key = String(raw == null ? "" : raw).trim();
        if (!key) return "";
        if (/^[0-9a-fA-F]{64}$/.test(key)) return key.toLowerCase();
        return key; // preserve DID casing
    }

    function normalizeTrustLevel(raw) {
        var s = String(raw || "").trim();
        if (s === "Level0" || s === "0" || s === "L0" || s === "InnerCircle") return "Level0";
        if (s === "Level0_5" || s === "0.5" || s === "L0.5" || s === "TrustedAlliance") return "Level0_5";
        return "Level1";
    }

    function getBridgeClient() {
        return (typeof window !== "undefined" && (window.bridgeClient || window.tauriBridge)) || null;
    }

    function getTrustTier(key) {
        var normalized = normalizeKey(key);
        if (!normalized) return null;
        var client = getBridgeClient();
        if (!client || !client._aliasCache || typeof client._aliasCache.get !== "function") {
            return null;
        }
        return client._aliasCache.get(normalized) || null;
    }

    function renderBadge(alias) {
        if (!alias || typeof alias !== "object") return null;
        var tierKey = normalizeTrustLevel(alias.trust_level);
        var cfg = BADGE_CONFIG[tierKey] || BADGE_CONFIG.Level1;
        var nickname = String(alias.nickname || alias.badge || "").trim();

        var span = document.createElement("span");
        span.className = cfg.className;
        span.setAttribute("data-trust-level", tierKey);
        span.setAttribute("data-trust-circle", cfg.trustCircle);

        var prefix = cfg.icon ? (cfg.icon + " " + cfg.label) : cfg.label;
        span.textContent = nickname ? (prefix + ": " + nickname) : prefix;
        if (alias.badge && nickname && alias.badge !== nickname) {
            span.title = String(alias.badge);
        }
        return span;
    }

    function extractSlotKey(el) {
        if (!el || typeof el.getAttribute !== "function") return "";
        var direct =
            el.getAttribute("data-trust-did") ||
            el.getAttribute("data-trust-pubkey") ||
            el.getAttribute("data-author-pubkey") ||
            el.getAttribute("data-pubkey") ||
            "";
        if (direct) return normalizeKey(direct);

        if (typeof el.closest === "function") {
            var ancestor = el.closest("[data-trust-did], [data-trust-pubkey], [data-author-pubkey], [data-pubkey]");
            if (ancestor) {
                var inherited =
                    ancestor.getAttribute("data-trust-did") ||
                    ancestor.getAttribute("data-trust-pubkey") ||
                    ancestor.getAttribute("data-author-pubkey") ||
                    ancestor.getAttribute("data-pubkey") ||
                    "";
                if (inherited) return normalizeKey(inherited);
            }
        }
        return "";
    }

    function collectTargets(root) {
        var scope = root && typeof root.querySelectorAll === "function" ? root : document;
        if (!scope || typeof scope.querySelectorAll !== "function") return [];

        var selector = [
            ".author-badge-slot",
            "[data-author-slot]",
            ".trust-lens-target",
            "[data-trust-did]",
            "[data-trust-pubkey]"
        ].join(", ");

        var nodes = scope.querySelectorAll(selector);
        var targets = [];
        var seen = new Set();

        for (var i = 0; i < nodes.length; i++) {
            var el = nodes[i];
            if (seen.has(el)) continue;
            // If an ancestor container carries [data-trust-did] and has a dedicated child slot,
            // prefer the child slot to avoid double-rendering badges.
            if (
                !el.classList.contains("author-badge-slot") &&
                !el.hasAttribute("data-author-slot") &&
                !el.classList.contains("trust-lens-target") &&
                el.querySelector(".author-badge-slot, [data-author-slot], .trust-lens-target")
            ) {
                continue;
            }
            var key = extractSlotKey(el);
            if (!key) continue;
            seen.add(el);
            targets.push({ element: el, key: key });
        }

        return targets;
    }

    function applyAliasToElement(el, key, alias) {
        if (!el || !alias) return;

        if (alias.is_blocked === true) {
            el.setAttribute("data-trust-blocked", "1");
            if (typeof el.closest === "function") {
                var host = el.closest("[data-trust-did], [data-trust-pubkey], [data-author-pubkey], [data-pubkey]");
                if (host && host !== el) {
                    host.setAttribute("data-trust-blocked", "1");
                }
            }
            window.dispatchEvent(new CustomEvent("trustLensBlocked", {
                detail: { key: key, element: el, alias: alias }
            }));
        }

        var existing = el.querySelector(":scope > .trust-lens-badge");
        var badgeEl = renderBadge(alias);
        if (!badgeEl) return;

        if (existing) {
            existing.replaceWith(badgeEl);
        } else {
            el.appendChild(badgeEl);
        }
    }

    var _observer = null;
    var _debounceTimer = null;

    function scan(root) {
        var client = getBridgeClient();
        if (!client || typeof client.resolvePeerAliases !== "function") {
            return Promise.resolve({});
        }

        var targets = collectTargets(root);
        if (targets.length === 0) {
            return Promise.resolve({});
        }

        var uniqueKeys = [];
        var seenKeys = new Set();
        targets.forEach(function (t) {
            if (!seenKeys.has(t.key)) {
                seenKeys.add(t.key);
                uniqueKeys.push(t.key);
            }
        });

        return client.resolvePeerAliases(uniqueKeys).then(function (matches) {
            var resolved = matches || {};
            targets.forEach(function (t) {
                var alias = resolved[t.key];
                if (alias) {
                    applyAliasToElement(t.element, t.key, alias);
                }
            });
            window.dispatchEvent(new CustomEvent("trustLensUpdated", {
                detail: { matches: resolved }
            }));
            return resolved;
        }).catch(function () {
            return {};
        });
    }

    function reset() {
        if (typeof document !== "undefined" && typeof document.querySelectorAll === "function") {
            document.querySelectorAll(".trust-lens-badge").forEach(function (el) {
                if (el.parentNode) el.parentNode.removeChild(el);
            });
            document.querySelectorAll('[data-trust-blocked="1"]').forEach(function (el) {
                el.removeAttribute("data-trust-blocked");
            });
        }
        var client = getBridgeClient();
        if (client && typeof client.clearAliasCache === "function") {
            client.clearAliasCache();
        }
    }

    function scheduleScan() {
        if (_debounceTimer) clearTimeout(_debounceTimer);
        _debounceTimer = setTimeout(function () {
            _debounceTimer = null;
            scan(document);
        }, OBSERVER_DEBOUNCE_MS);
    }

    function startObserver() {
        if (_observer || typeof MutationObserver === "undefined" || typeof document === "undefined" || !document.body) {
            return;
        }
        _observer = new MutationObserver(function (mutations) {
            var shouldScan = false;
            for (var i = 0; i < mutations.length; i++) {
                var added = mutations[i].addedNodes;
                for (var j = 0; j < added.length; j++) {
                    var node = added[j];
                    if (node.nodeType !== 1) continue;
                    if (node.classList && node.classList.contains("trust-lens-badge")) continue;
                    shouldScan = true;
                    break;
                }
                if (shouldScan) break;
            }
            if (shouldScan) scheduleScan();
        });
        _observer.observe(document.body, { childList: true, subtree: true });
    }

    var api = {
        scan: scan,
        scanDOM: scan,
        reset: reset,
        renderBadge: renderBadge,
        getTrustTier: getTrustTier,
        BADGE_CONFIG: BADGE_CONFIG
    };

    if (typeof window !== "undefined") {
        window.trustLens = api;
        window.TrustLens = api;

        var boot = function () {
            startObserver();
            scan(document);
        };

        if (typeof document !== "undefined") {
            if (document.readyState === "loading") {
                document.addEventListener("DOMContentLoaded", boot);
            } else {
                boot();
            }
            document.addEventListener("htmx:afterSwap", function (e) {
                var target = (e && e.detail && e.detail.target) ? e.detail.target : document;
                scan(target);
            });
        }
    }
})();
