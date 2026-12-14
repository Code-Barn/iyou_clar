/**
 * bridge_client.js — Tauri Signing Bridge Client
 * Singleton WebSocket connection to ws://127.0.0.1:9001 with mutex state machine,
 * 5-second timeout fallback modal, and relay broadcast utilities.
 *
 * Exposes: window.bridgeClient
 */
(function () {
    "use strict";

    var RELAY_BROADCAST_TIMEOUT = 3000;
    var CONNECTION_TIMEOUT = 5000;
    var SOCKET_OPEN_TIMEOUT = 6000;
    var SIGN_EVENT_TIMEOUT_MS = 6000;
    var OMNI_SIGN_TIMEOUT_MS = 60000;
    var ALIAS_DEBOUNCE_MS = 200;
    var MAX_RESOLVE_KEYS = 256;
    var PERSONA_QUERY_TIMEOUT_MS = 2500;
    var REMOTE_DECK_TIMEOUT_MS = 2500;
    var DEFAULT_IDP_BASE_URL = "https://iyou.me";
    var DEFAULT_LINK_BASE_URL = "https://link.iyou.me";
    var OMNI_RELAYS_KEY = "omni_relays";
    var OMNI_ACTIVE_PERSONA_KEY = "omni_active_persona";
    var OMNI_DASHBOARD_TAB_KEY = "omni_dashboard_active_tab";

    // The sovereign local relay (ws://127.0.0.1:9003) is only included on a local
    // HTTP dev origin; over HTTPS we rely solely on the secure public pool.
    function localDevOrigin() {
        return typeof window !== "undefined" && window.location &&
            window.location.protocol === "http:" &&
            (window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost" || window.location.hostname === "0.0.0.0");
    }

    function buildDefaultRelays() {
        var list = [
            "wss://relay.iyou.me",
            "wss://nos.lol",
            "wss://relay.damus.io",
            "wss://relay.primal.net"
        ];
        if (localDevOrigin()) list.push("ws://127.0.0.1:9003");
        return list;
    }

    var DEFAULT_RELAYS = buildDefaultRelays();

    // ---------- Utilities ----------

    function escapeHtml(str) {
        if (str === null || str === undefined) return '';
        var s = String(str);
        return s
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    function escapeAttr(str) {
        if (str === null || str === undefined) return '';
        var s = String(str);
        return s
            .replace(/&/g, '&amp;')
            .replace(/'/g, '&#39;')
            .replace(/"/g, '&quot;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;');
    }

    function getCookie(name) {
        var match = document.cookie.match(new RegExp("(^| )" + name + "=([^;]+)"));
        return match ? decodeURIComponent(match[2]) : "";
    }

    function getCsrfToken() {
        var cookieToken = getCookie("csrftoken");
        if (cookieToken && cookieToken.length >= 32) return cookieToken;
        var input = document.querySelector("[name=csrfmiddlewaretoken]");
        var inputToken = input && input.value ? input.value : "";
        if (inputToken && inputToken.length >= 32) return inputToken;
        return "";
    }

    function getRelays() {
        if (typeof window !== "undefined" && window.relayPool && typeof window.relayPool.getRelays === "function") {
            return sanitizeRelays(window.relayPool.getRelays());
        }
        try {
            var stored = localStorage.getItem(OMNI_RELAYS_KEY);
            if (stored) {
                return sanitizeRelays(JSON.parse(stored));
            }
        } catch (e) { /* ignore */ }
        return sanitizeRelays(DEFAULT_RELAYS);
    }

    // Strip unencrypted ws:// relays over HTTPS production to avoid mixed-content.
    function sanitizeRelays(list) {
        if (!Array.isArray(list)) return [];
        if (typeof window !== "undefined" && window.location && window.location.protocol === "https:") {
            return list.filter(function (r) { return String(r).toLowerCase().indexOf("ws://") !== 0; });
        }
        return list;
    }

    function setRelays(list) {
        try {
            localStorage.setItem(OMNI_RELAYS_KEY, JSON.stringify(list));
        } catch (e) { /* ignore */ }
    }

    function uuidv4() {
        return "xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx".replace(/x/g, function () {
            return Math.floor(Math.random() * 16).toString(16);
        });
    }

    function isHex64(str) {
        return typeof str === "string" && /^[0-9a-fA-F]{64}$/.test(str);
    }

    // ---------- Pure-JS NIP-19 Bech32 hexToNpub() (zero dependencies) ----------

    var BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l";
    var BECH32_GENERATORS = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3];

    function bech32Polymod(values) {
        var chk = 1;
        for (var i = 0; i < values.length; i++) {
            var top = chk >>> 25;
            chk = ((chk & 0x1ffffff) << 5) ^ values[i];
            for (var j = 0; j < 5; j++) {
                if ((top >>> j) & 1) chk ^= BECH32_GENERATORS[j];
            }
        }
        return chk >>> 0;
    }

    function bech32HrpExpand(hrp) {
        var out = [];
        for (var i = 0; i < hrp.length; i++) out.push(hrp.charCodeAt(i) >>> 5);
        out.push(0);
        for (var k = 0; k < hrp.length; k++) out.push(hrp.charCodeAt(k) & 31);
        return out;
    }

    function hexToNpub(pubkeyHex) {
        if (typeof pubkeyHex !== "string") return "";
        var clean = pubkeyHex.trim().toLowerCase();
        if (!/^[0-9a-f]{64}$/.test(clean)) return "";
        var data5 = [];
        var acc = 0;
        var bits = 0;
        for (var i = 0; i < 64; i += 2) {
            var byteVal = parseInt(clean.slice(i, i + 2), 16);
            acc = ((acc << 8) | byteVal) & 0xfff;
            bits += 8;
            while (bits >= 5) {
                bits -= 5;
                data5.push((acc >>> bits) & 31);
            }
        }
        if (bits > 0) {
            data5.push((acc << (5 - bits)) & 31);
        }
        var values = bech32HrpExpand("npub").concat(data5, [0, 0, 0, 0, 0, 0]);
        var polymod = (bech32Polymod(values) ^ 1) >>> 0;
        var checksum = [];
        for (var c = 0; c < 6; c++) {
            checksum.push((polymod >>> (5 * (5 - c))) & 31);
        }
        var combined = data5.concat(checksum);
        var out = "npub1";
        for (var idx = 0; idx < combined.length; idx++) {
            out += BECH32_CHARSET.charAt(combined[idx]);
        }
        return out;
    }

    function bytesToBase64(bytes) {
        var bin = "";
        for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
        return btoa(bin);
    }

    function base64ToBytes(b64) {
        var bin = atob(String(b64).replace(/-/g, "+").replace(/_/g, "/"));
        var bytes = new Uint8Array(bin.length);
        for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
        return bytes;
    }

    function base64UrlEncodeUtf8(str) {
        var text = String(str == null ? "" : str);
        var bytes;
        if (typeof TextEncoder !== "undefined") {
            bytes = new TextEncoder().encode(text);
        } else {
            var utf8 = unescape(encodeURIComponent(text));
            bytes = new Uint8Array(utf8.length);
            for (var i = 0; i < utf8.length; i++) bytes[i] = utf8.charCodeAt(i);
        }
        return bytesToBase64(bytes).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
    }

    function truncateIdentityValue(value, headLen, tailLen) {
        var raw = String(value == null ? "" : value).trim();
        if (!raw) return "";
        var head = typeof headLen === "number" ? headLen : 18;
        var tail = typeof tailLen === "number" ? tailLen : 6;
        if (raw.length <= head + tail + 3) return raw;
        return raw.slice(0, head) + "..." + raw.slice(-tail);
    }

    // ---------- NIP-04 Web Crypto fallback helpers ----------
    //
    // The iyou_home enclave performs real NIP-04 (ECDH + AES-CBC) encryption.
    // When the bridge is offline and no local private key material exists in
    // memory, these helpers derive a per-conversation AES-256-CBC session key
    // from the in-memory identity pair so offline DMs stay round-trippable.
    // This is a degraded cipher, never a substitute for enclave signing.

    function nip04LocalIdentityHex() {
        var profile = (typeof window !== "undefined" && window.activeProfile) ? window.activeProfile : null;
        if (profile) {
            var hex = profile.nostr_pubkey_hex || profile.pubkey_hex || profile.pubkey || "";
            if (isHex64(hex)) return hex.toLowerCase();
        }
        if (typeof window !== "undefined" && isHex64(window.userPubkey)) {
            return String(window.userPubkey).toLowerCase();
        }
        return "";
    }

    function nip04FallbackSeed(peerHex) {
        // SHA-256 over "<localIdentityHex>:<peerHex>" — stable per conversation pair.
        var local = nip04LocalIdentityHex() || "iyou-local-enclave-fallback";
        return crypto.subtle.digest("SHA-256", new TextEncoder().encode(local + ":" + peerHex));
    }

    function nip04WebCryptoKey(peerHex) {
        if (typeof crypto === "undefined" || !crypto.subtle) {
            return Promise.reject(new Error("Web Crypto unavailable"));
        }
        return nip04FallbackSeed(peerHex)
            .then(function (digest) {
                return crypto.subtle.importKey("raw", digest, { name: "AES-CBC" }, false, ["encrypt", "decrypt"]);
            });
    }

    function nip04WebCryptoEncrypt(peerHex, plaintext) {
        if (typeof crypto === "undefined" || !crypto.subtle) {
            return Promise.reject(new Error("Web Crypto unavailable"));
        }
        var iv = crypto.getRandomValues(new Uint8Array(16));
        return nip04WebCryptoKey(peerHex)
            .then(function (key) {
                return crypto.subtle.encrypt({ name: "AES-CBC", iv: iv }, key, new TextEncoder().encode(plaintext));
            })
            .then(function (cipherBuffer) {
                return bytesToBase64(new Uint8Array(cipherBuffer)) + "?iv=" + bytesToBase64(iv);
            });
    }

    function nip04WebCryptoDecrypt(senderHex, encryptedPayload) {
        if (typeof crypto === "undefined" || !crypto.subtle) {
            return Promise.reject(new Error("Web Crypto unavailable"));
        }
        var parts = String(encryptedPayload || "").split("?iv=");
        if (parts.length !== 2) return Promise.reject(new Error("Invalid NIP-04 payload shape"));
        var cipherBytes = base64ToBytes(parts[0]);
        var ivBytes = base64ToBytes(parts[1]);
        if (!cipherBytes || !ivBytes || ivBytes.length !== 16) {
            return Promise.reject(new Error("Invalid NIP-04 ciphertext or IV"));
        }
        return nip04WebCryptoKey(senderHex)
            .then(function (key) {
                return crypto.subtle.decrypt({ name: "AES-CBC", iv: ivBytes }, key, cipherBytes);
            })
            .then(function (plainBuffer) {
                return new TextDecoder().decode(plainBuffer);
            });
    }

    // ---------- Toast ----------

    function showToast(message, type, duration) {
        if (typeof window !== "undefined" && typeof window.showToast === "function" && window.showToast !== showToast) {
            return window.showToast(message, type, duration);
        }
        var toast = document.getElementById("toast");
        if (!toast) return;
        var span = toast.querySelector("span");
        if (span) span.textContent = message;
        var isError = type === true || type === "error";
        toast.className = toast.className.replace(/bg-\S+/g, "") +
            " fixed top-4 right-4 px-6 py-3 rounded-lg shadow-lg toast " +
            (isError ? "bg-red-500 text-white" : "bg-green-500 text-white");
        toast.classList.remove("hide");
        setTimeout(function () { toast.classList.add("hide"); }, 3000);
    }

    function showSovereignToast(message) {
        var toast = document.getElementById("sovereignToast");
        if (!toast) return;
        var span = toast.querySelector("span");
        if (span) span.textContent = message;
        toast.className = "fixed top-4 right-4 bg-emerald-600 text-white px-6 py-3 rounded-lg shadow-lg toast";
        toast.classList.remove("hide");
        setTimeout(function () { toast.classList.add("hide"); }, 3000);
    }

    // ---------- TauriBridgeClient ----------

    function TauriBridgeClient() {
        this.socket = null;
        this.connectionLock = "IDLE"; // IDLE | CONNECTING | OPEN
        this._transportMode = "none"; // none | native | websocket
        this._nativeAdapterSocket = null;
        this._nativeBridgeListenersBound = false;
        this.pendingEvent = null;
        this.isProcessing = false;
        this.pendingSignedPayload = null;
        this._onMessage = null;
        this._openWaiters = [];                // event-driven socket.onopen waiter queue
        this._signResolvers = [];              // pending sign_event request entries
        this._omniSignResolvers = [];          // pending OMNI_SIGN_REQUEST ballot entries
        this._signChallengeResolvers = [];     // pending sign (OIDC/VP challenge) request entries
        this._polyCredentialResolvers = [];    // pending POLY_CREDENTIAL_REQUEST entries
        this._enclaveLocked = false;           // latest enclave_lock_state push frame
        this._enclaveLockState = null;         // normalized lock-state metadata
        this._signingPending = null;           // active signing_pending push frame metadata
        this.SOCKET_OPEN_TIMEOUT = SOCKET_OPEN_TIMEOUT;
        this.OMNI_SIGN_TIMEOUT_MS = OMNI_SIGN_TIMEOUT_MS;
        // Project Zero Trust Lens alias store (strictly in-memory Map, never persisted)
        this._aliasCache = new Map();          // normalized key -> { nickname, trust_level, badge, is_blocked } | null
        this._aliasQueue = new Set();          // normalized keys awaiting dispatch
        this._aliasInFlight = new Map();       // normalized key -> Promise<entry | null> (single-flight dedupe)
        this._aliasInFlightResolvers = new Map(); // normalized key -> [resolve callbacks]
        this._aliasPendingBatches = [];        // FIFO of { keys } sent over the wire
        this._aliasTimer = null;
        this._personaQueryTimer = null;        // enclave persona list query timeout
        this._personaQueryActive = false;      // waiting on an enclave persona list response
        this._isSwitchingPersona = false;      // in-flight mutex lock for /api/auth/persona-switch/
        this._lastSwitchedProfileId = null;    // frame deduplication cache
        this._remoteDeckCache = new Map();     // in-memory cache for mobile/remote by-did lookups
        this._remoteDeckInFlight = new Map();  // single-flight dedupe for remote by-did lookups
    }

    // ---------- Native Mobile Bridge Adapter (iyou_mobile WebView) ----------

    TauriBridgeClient.prototype._getNativeBridge = function () {
        if (typeof window !== "undefined" &&
            window.__IYOU_NATIVE_BRIDGE__ &&
            typeof window.__IYOU_NATIVE_BRIDGE__.request === "function") {
            return window.__IYOU_NATIVE_BRIDGE__;
        }
        return null;
    };

    TauriBridgeClient.prototype.isNativeBridgeAvailable = function () {
        return !!this._getNativeBridge();
    };

    TauriBridgeClient.prototype.isBridgeConnected = function () {
        if (this.isNativeBridgeAvailable()) return true;
        return !!(this.socket && typeof WebSocket !== "undefined" && this.socket.readyState === WebSocket.OPEN);
    };

    TauriBridgeClient.prototype._setBridgeStatusPill = function (mode) {
        var pill = document.getElementById("persona-bridge-status");
        if (!pill) return;
        if (mode === "native") {
            pill.textContent = "BRIDGE ONLINE · MOBILE ENCLAVE";
            pill.className = "text-emerald-500 font-normal";
            if (typeof pill.setAttribute === "function") {
                pill.setAttribute("data-bridge-mode", "mobile-enclave");
                pill.setAttribute("title", "BRIDGE ONLINE (MOBILE ENCLAVE)");
            }
            return;
        }
        if (mode === "websocket") {
            pill.textContent = "Bridge Connected";
            pill.className = "text-emerald-500 font-normal";
            if (typeof pill.setAttribute === "function") {
                pill.setAttribute("data-bridge-mode", "desktop-enclave");
            }
            return;
        }
        if (mode === "locked") {
            pill.textContent = "Enclave Locked";
            pill.className = "text-amber-500 font-normal";
            return;
        }
        if (mode === "offline") {
            var currentText = String(pill.textContent || "");
            if (currentText.indexOf("Managed") === -1 && currentText.indexOf("Custodial") === -1) {
                pill.textContent = "BRIDGE OFFLINE";
                pill.className = "text-amber-500 font-normal";
                if (typeof pill.setAttribute === "function") {
                    pill.setAttribute("data-bridge-mode", "remote-session");
                }
            }
        }
    };

    TauriBridgeClient.prototype._normalizeNativeFrames = function (requestPayload, response) {
        if (response === null || response === undefined) return [];
        var parsed = response;
        if (typeof parsed === "string") {
            try {
                parsed = JSON.parse(parsed);
            } catch (e) {
                return [];
            }
        }
        var reqType = requestPayload && requestPayload.type ? String(requestPayload.type) : "";
        var reqId = requestPayload && requestPayload.req_id ? requestPayload.req_id : undefined;

        if (Array.isArray(parsed)) {
            if (parsed.length > 0 && parsed.every(function (item) { return item && typeof item === "object" && typeof item.type === "string"; })) {
                return parsed;
            }
            if (reqType === "list_profiles" || reqType === "LIST_PERSONAS") {
                return [{ type: "personas_list", personas: parsed }];
            }
            return [];
        }

        if (typeof parsed !== "object") return [];

        if (typeof parsed.type === "string" && parsed.type) {
            if (reqId && !parsed.req_id) {
                parsed = Object.assign({}, parsed, { req_id: reqId });
            }
            return [parsed];
        }

        if (reqType === "get_profile" || reqType === "set_active_profile") {
            var prof = parsed.profile || parsed.active_profile || parsed.persona || parsed;
            return [{ type: "profile_sync", profile: prof }];
        }
        if (reqType === "list_profiles" || reqType === "LIST_PERSONAS") {
            return [{ type: "personas_list", personas: parsed.personas || parsed.profiles || parsed.payload || [] }];
        }
        if (reqType === "sign_event") {
            return [{ type: "signed_event", req_id: reqId, event: parsed.event || parsed }];
        }
        if (reqType === "sign") {
            return [{ type: "signed", req_id: reqId, vp: parsed.vp || parsed.verifiable_presentation || parsed }];
        }
        if (reqType === "OMNI_SIGN_REQUEST") {
            return [{
                type: "OMNI_SIGN_RESPONSE",
                protocol: parsed.protocol || (requestPayload && requestPayload.protocol) || "POLY_V2",
                req_id: reqId,
                envelope: parsed.envelope || parsed
            }];
        }
        if (reqType === "POLY_CREDENTIAL_REQUEST") {
            return [{
                type: "POLY_CREDENTIAL_PRESENTATION",
                req_id: reqId,
                presentation: parsed.presentation || parsed.vp || parsed
            }];
        }
        if (reqType === "RESOLVE_PEER_ALIASES") {
            return [{
                type: "peer_aliases_resolved",
                matches: parsed.matches || {},
                unknown: parsed.unknown || []
            }];
        }
        if (reqType === "NIP04_ENCRYPT") {
            return [{
                type: "NIP04_ENCRYPT_RESPONSE",
                peer_pubkey: parsed.peer_pubkey || (requestPayload && requestPayload.peer_pubkey) || "",
                encrypted_payload: parsed.encrypted_payload || parsed.ciphertext || parsed.payload || ""
            }];
        }
        if (reqType === "NIP04_DECRYPT") {
            return [{
                type: "NIP04_DECRYPT_RESPONSE",
                peer_pubkey: parsed.peer_pubkey || (requestPayload && requestPayload.peer_pubkey) || "",
                plaintext: parsed.plaintext || parsed.payload || parsed.content || ""
            }];
        }
        return [parsed];
    };

    TauriBridgeClient.prototype._sendNativeRequest = function (payload, options) {
        var self = this;
        var nativeBridge = this._getNativeBridge();
        if (!nativeBridge) {
            return Promise.reject(new Error("Native mobile enclave bridge is unavailable"));
        }
        return Promise.resolve()
            .then(function () {
                return nativeBridge.request(payload);
            })
            .then(function (response) {
                var frames = self._normalizeNativeFrames(payload, response);
                if (!(options && options.skipDispatch)) {
                    frames.forEach(function (frame) {
                        self._handleMessage(frame);
                    });
                }
                return frames.length === 1 ? frames[0] : (frames.length > 1 ? frames : response);
            });
    };

    TauriBridgeClient.prototype._ensureNativeAdapterSocket = function () {
        if (this._nativeAdapterSocket) return this._nativeAdapterSocket;
        var self = this;
        var openState = (typeof WebSocket !== "undefined" && typeof WebSocket.OPEN === "number") ? WebSocket.OPEN : 1;
        this._nativeAdapterSocket = {
            readyState: openState,
            isNativeAdapter: true,
            send: function (raw) {
                var payload = raw;
                if (typeof raw === "string") {
                    try { payload = JSON.parse(raw); } catch (e) { return; }
                }
                self._sendNativeRequest(payload).catch(function (err) {
                    var errCode = (err && err.code) || "BRIDGE_ERROR";
                    var errMsg = (err && err.message) || String(err || "Native bridge request failed");
                    self._handleMessage({
                        type: "error",
                        code: errCode,
                        message: errMsg,
                        req_id: payload && payload.req_id
                    });
                });
            },
            close: function () { /* native bridge lifecycle is owned by the shell */ }
        };
        return this._nativeAdapterSocket;
    };

    TauriBridgeClient.prototype._bindNativePushListeners = function (nativeBridge) {
        if (this._nativeBridgeListenersBound) return;
        this._nativeBridgeListenersBound = true;
        var self = this;
        var onPush = function (frame) {
            if (!frame) return;
            self._handleMessage(frame);
        };
        if (nativeBridge && typeof nativeBridge.onMessage === "function") {
            try { nativeBridge.onMessage(onPush); } catch (e) { /* ignore */ }
        } else if (nativeBridge && typeof nativeBridge.subscribe === "function") {
            try { nativeBridge.subscribe(onPush); } catch (e) { /* ignore */ }
        }
        if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
            window.addEventListener("iyou:native_bridge_message", function (ev) {
                if (ev && ev.detail !== undefined) {
                    self._handleMessage(ev.detail);
                }
            });
        }
    };

    TauriBridgeClient.prototype._normalizeAliasKey = function (raw) {
        var key = String(raw == null ? "" : raw).trim();
        if (!key) return "";
        if (/^[0-9a-fA-F]{64}$/.test(key)) return key.toLowerCase();
        return key; // preserve DID casing (did:key:..., did:iyou:...)
    };

    /**
     * Resolve peer aliases via the iyou_home Contact Enclave bridge.
     * Single-flight batched (chunks <= 256 keys per RESOLVE_PEER_ALIASES frame)
     * with strictly in-memory Map caching (never persisted to Web Storage).
     * Returns a Promise resolving to { "<normalizedKey>": { nickname, trust_level, badge, is_blocked } }.
     */
    TauriBridgeClient.prototype.resolvePeerAliases = function (pubkeys) {
        var self = this;
        var tokens = Array.isArray(pubkeys) ? pubkeys : [pubkeys];
        var requested = [];
        var seenReq = new Set();
        var hits = {};
        var pendingPromises = [];

        tokens.forEach(function (raw) {
            var key = self._normalizeAliasKey(raw);
            if (!key || seenReq.has(key)) return;
            seenReq.add(key);
            requested.push(key);

            if (self._aliasCache.has(key)) {
                var cached = self._aliasCache.get(key);
                if (cached) hits[key] = cached;
                return;
            }

            if (self._aliasInFlight.has(key)) {
                pendingPromises.push(self._aliasInFlight.get(key));
                return;
            }

            var p = new Promise(function (resolve) {
                var list = self._aliasInFlightResolvers.get(key) || [];
                list.push(resolve);
                self._aliasInFlightResolvers.set(key, list);
            });
            self._aliasInFlight.set(key, p);
            self._aliasQueue.add(key);
            pendingPromises.push(p);
        });

        if (pendingPromises.length === 0) {
            return Promise.resolve(hits);
        }

        if (this._aliasQueue.size > 0 && this._aliasTimer === null) {
            this._aliasTimer = setTimeout(function () {
                self._flushAliasQueue();
            }, ALIAS_DEBOUNCE_MS);
        }

        return Promise.all(pendingPromises).then(function () {
            var merged = {};
            requested.forEach(function (key) {
                var entry = self._aliasCache.get(key);
                if (entry) merged[key] = entry;
            });
            return merged;
        });
    };

    TauriBridgeClient.prototype.isProcessingAliasFlush = function () {
        return this._aliasPendingBatches.length > 0;
    };

    TauriBridgeClient.prototype._settleAliasKey = function (key, value) {
        if (value !== undefined) {
            this._aliasCache.set(key, value);
        }
        var resolvers = this._aliasInFlightResolvers.get(key) || [];
        this._aliasInFlightResolvers.delete(key);
        this._aliasInFlight.delete(key);
        resolvers.forEach(function (fn) {
            try { fn(value || null); } catch (e) { /* ignore */ }
        });
    };

    TauriBridgeClient.prototype._flushAliasQueue = function () {
        this._aliasTimer = null;
        var self = this;
        var allKeys = Array.from(this._aliasQueue);
        this._aliasQueue.clear();

        if (allKeys.length === 0) return;

        // Chunk strictly to <= MAX_RESOLVE_KEYS (256) per wire frame
        var chunks = [];
        for (var i = 0; i < allKeys.length; i += MAX_RESOLVE_KEYS) {
            chunks.push(allKeys.slice(i, i + MAX_RESOLVE_KEYS));
        }

        chunks.forEach(function (keys) {
            self._aliasPendingBatches.push({ keys: keys });
        });

        var dispatchAll = function () {
            chunks.forEach(function (keys) {
                if (self.isNativeBridgeAvailable()) {
                    self._sendNativeRequest({ type: "RESOLVE_PEER_ALIASES", pubkeys: keys })
                        .catch(function (err) {
                            console.error("Failed to send RESOLVE_PEER_ALIASES via native bridge:", err);
                            self._failAliasBatch(self._dequeueAliasBatch(keys));
                        });
                    return;
                }
                try {
                    self.socket.send(JSON.stringify({ type: "RESOLVE_PEER_ALIASES", pubkeys: keys }));
                } catch (err) {
                    console.error("Failed to send RESOLVE_PEER_ALIASES:", err);
                    self._failAliasBatch(self._dequeueAliasBatch(keys));
                }
            });
        };

        if (this.isNativeBridgeAvailable() || (this.socket && this.socket.readyState === WebSocket.OPEN)) {
            dispatchAll();
            return;
        }

        this._whenSocketOpen(SOCKET_OPEN_TIMEOUT)
            .then(function () {
                dispatchAll();
            })
            .catch(function () {
                chunks.forEach(function (keys) {
                    self._failAliasBatch(self._dequeueAliasBatch(keys));
                });
            });
    };

    TauriBridgeClient.prototype._dequeueAliasBatch = function (keys) {
        for (var i = 0; i < this._aliasPendingBatches.length; i++) {
            if (this._aliasPendingBatches[i].keys === keys ||
                this._aliasPendingBatches[i].keys.length === keys.length &&
                this._aliasPendingBatches[i].keys.every(function (k, idx) { return k === keys[idx]; })) {
                return this._aliasPendingBatches.splice(i, 1)[0];
            }
        }
        return null;
    };

    TauriBridgeClient.prototype._failAliasBatch = function (batch) {
        if (!batch || !batch.keys) return;
        var self = this;
        batch.keys.forEach(function (key) {
            // Do not negative-cache on transport failure so later reconnects can retry
            self._settleAliasKey(key, undefined);
        });
    };

    TauriBridgeClient.prototype._onPeerAliasesResolved = function (message) {
        var self = this;
        var matches = message.matches || {};
        var unknown = message.unknown || [];
        var settled = new Set();

        Object.keys(matches).forEach(function (key) {
            var normalized = self._normalizeAliasKey(key);
            settled.add(normalized);
            self._settleAliasKey(normalized, matches[key]);
        });
        unknown.forEach(function (key) {
            var normalized = self._normalizeAliasKey(key);
            settled.add(normalized);
            self._settleAliasKey(normalized, null);
        });

        var batch = this._aliasPendingBatches.shift();
        if (batch && batch.keys) {
            batch.keys.forEach(function (key) {
                if (!settled.has(key)) {
                    self._settleAliasKey(key, null);
                }
            });
        }
    };

    TauriBridgeClient.prototype.clearAliasCache = function () {
        var self = this;
        if (this._aliasTimer) {
            clearTimeout(this._aliasTimer);
            this._aliasTimer = null;
        }
        var inFlightKeys = Array.from(this._aliasInFlightResolvers.keys());
        inFlightKeys.forEach(function (k) { self._settleAliasKey(k, undefined); });
        this._aliasCache.clear();
        this._aliasQueue.clear();
        this._aliasPendingBatches = [];
    };

    TauriBridgeClient.prototype.getBridgeUrl = function () {
        if (typeof window !== "undefined" && window.talkContext && window.talkContext.bridgeWsUrl) {
            return window.talkContext.bridgeWsUrl;
        }
        var scriptTag = document.querySelector('script[src*="bridge_client.js"]');
        var url = (scriptTag && scriptTag.getAttribute("data-bridge-url")) || "";
        if (url) return url;
        if (typeof window !== "undefined" && window.TAURI_SIGNING_BRIDGE) return window.TAURI_SIGNING_BRIDGE;
        if (typeof window !== "undefined" && window.BRIDGE_WS_URL) return window.BRIDGE_WS_URL;
        return (typeof window !== "undefined" && window.location && window.location.protocol === "https:")
            ? "wss://home.iyou.me:9001/"
            : "ws://127.0.0.1:9001/";
    };

    TauriBridgeClient.prototype._resolveOpenWaiters = function (socket) {
        if (!this._openWaiters || !this._openWaiters.length) return;
        var waiters = this._openWaiters.splice(0, this._openWaiters.length);
        waiters.forEach(function (w) {
            if (w.timer) clearTimeout(w.timer);
            try { w.resolve(socket); } catch (e) { /* ignore */ }
        });
    };

    TauriBridgeClient.prototype._rejectOpenWaiters = function (err) {
        if (!this._openWaiters || !this._openWaiters.length) return;
        var error = (err instanceof Error) ? err : new Error(String(err || "Bridge WebSocket failed to open"));
        var waiters = this._openWaiters.splice(0, this._openWaiters.length);
        waiters.forEach(function (w) {
            if (w.timer) clearTimeout(w.timer);
            try { w.reject(error); } catch (e) { /* ignore */ }
        });
    };

    /**
     * Event-driven socket readiness helper backed by `_openWaiters`.
     * Resolves immediately when the socket is already OPEN; otherwise initiates
     * `connect()` and settles when `socket.onopen`, `socket.onerror`, or the
     * timeout fires (no interval polling).
     */
    TauriBridgeClient.prototype._whenSocketOpen = function (timeoutMs) {
        var self = this;
        var limit = (typeof timeoutMs === "number" && timeoutMs > 0) ? timeoutMs : SOCKET_OPEN_TIMEOUT;

        if (this.isNativeBridgeAvailable()) {
            if (this.connectionLock !== "OPEN") {
                this.connect();
            }
            return Promise.resolve(this._ensureNativeAdapterSocket());
        }

        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            return Promise.resolve(this.socket);
        }

        return new Promise(function (resolve, reject) {
            var waiter = {
                resolve: resolve,
                reject: reject,
                timer: null
            };
            waiter.timer = setTimeout(function () {
                var idx = self._openWaiters.indexOf(waiter);
                if (idx !== -1) self._openWaiters.splice(idx, 1);
                reject(new Error("Bridge WebSocket open timed out after " + limit + "ms"));
            }, limit);

            self._openWaiters.push(waiter);
            self.connect();

            if (self.socket && self.socket.readyState === WebSocket.OPEN) {
                self._resolveOpenWaiters(self.socket);
            }
        });
    };

    TauriBridgeClient.prototype.connect = function (onMessage) {
        this._onMessage = onMessage || null;
        this.hydrateCachedPersona();

        var nativeBridge = this._getNativeBridge();
        if (nativeBridge) {
            var alreadyOpen = this._transportMode === "native" && this.connectionLock === "OPEN";
            this._bindNativePushListeners(nativeBridge);
            this._transportMode = "native";
            this.connectionLock = "OPEN";
            var adapterSocket = this._ensureNativeAdapterSocket();
            this.socket = adapterSocket;
            if (typeof window !== "undefined") {
                window.activeFeedSocket = adapterSocket;
            }
            this._resolveOpenWaiters(adapterSocket);
            this._setBridgeStatusPill("native");
            if (typeof window !== "undefined" && typeof window.updateMobileBridgeHealth === "function") {
                window.updateMobileBridgeHealth(true);
            }
            if (!alreadyOpen && !this.pendingSignedPayload) {
                this._sendNativeRequest({ type: "get_profile" }).catch(function () { /* ignore */ });
                this.queryVaultPersonas();
            }
            return;
        }

        if (this.connectionLock === "CONNECTING" || this.connectionLock === "OPEN") return;
        if (this.socket && this.socket.readyState <= 1) return;

        var self = this;
        var bridgeUrl = this.getBridgeUrl();
        if (!bridgeUrl) {
            this._rejectOpenWaiters(new Error("Bridge WebSocket URL is not configured"));
            return;
        }

        this.connectionLock = "CONNECTING";
        try {
            var socket = new WebSocket(bridgeUrl);
            var connected = false;
            var connectTimeout = setTimeout(function () {
                if (!connected) {
                    self.connectionLock = "IDLE";
                    try { socket.close(); } catch (x) { /* ignore */ }
                    self._rejectOpenWaiters(new Error("Bridge WebSocket connection timed out"));
                    if (self.isProcessing) self.showFallbackModal();
                }
            }, CONNECTION_TIMEOUT);

            socket.onopen = function () {
                connected = true;
                clearTimeout(connectTimeout);
                self._transportMode = "websocket";
                self.connectionLock = "OPEN";
                self.socket = socket;
                window.activeFeedSocket = socket;
                self._resolveOpenWaiters(socket);
                self._setBridgeStatusPill("websocket");
                if (typeof window.updateMobileBridgeHealth === "function") {
                    window.updateMobileBridgeHealth(true);
                }
                if (self.pendingSignedPayload) return;
                socket.send(JSON.stringify({ type: "get_profile" }));
                self.queryVaultPersonas();
            };
            socket.onmessage = function (event) {
                self._handleMessage(event.data);
            };
            socket.onerror = function () {
                clearTimeout(connectTimeout);
                if (!connected) {
                    self.connectionLock = "IDLE";
                    self._rejectOpenWaiters(new Error("Bridge WebSocket connection error"));
                    if (self._personaQueryActive) self.markPersonaBridgeOffline();
                    if (self.isProcessing) self.showFallbackModal();
                }
            };
            socket.onclose = function () {
                clearTimeout(connectTimeout);
                self.socket = null;
                window.activeFeedSocket = null;
                self.connectionLock = "IDLE";
                if (!connected) {
                    self._rejectOpenWaiters(new Error("Bridge WebSocket closed before opening"));
                }
                var bridgeStatusEl = document.getElementById("persona-bridge-status");
                if (bridgeStatusEl) {
                    bridgeStatusEl.textContent = "Bridge Offline";
                    bridgeStatusEl.className = "text-slate-400 font-normal";
                }
                if (typeof window.updateMobileBridgeHealth === "function") {
                    window.updateMobileBridgeHealth(false);
                }
                if (self._personaQueryActive) self.markPersonaBridgeOffline();
            };
        } catch (err) {
            this.connectionLock = "IDLE";
            this._rejectOpenWaiters(err);
            if (this._personaQueryActive) this.markPersonaBridgeOffline();
            if (this.isProcessing) this.showFallbackModal();
        }
    };

    TauriBridgeClient.prototype.hydrateCachedPersona = function () {
        try {
            var raw = localStorage.getItem(OMNI_ACTIVE_PERSONA_KEY);
            if (!raw) return;
            var cached = JSON.parse(raw);
            if (!cached || !cached.did) return;
            var sessionDid = (typeof window.CURRENT_SESSION_DID === "string") ? window.CURRENT_SESSION_DID : "";
            if (sessionDid && cached.did !== sessionDid) return;
            this.updateActivePersonaUI(cached);
        } catch (e) { /* ignore parse error */ }
    };

    TauriBridgeClient.prototype.updateActivePersonaUI = function (profile) {
        if (!profile) return;
        if (profile && profile.did) {
            try {
                localStorage.setItem(OMNI_ACTIVE_PERSONA_KEY, JSON.stringify({
                    name: profile.name || profile.profile_name || profile.label || '',
                    handle: profile.handle || '',
                    level: profile.level !== undefined ? profile.level : profile.derivation_index,
                    did: profile.did
                }));
            } catch (e) { /* ignore storage quotas */ }
        }
        var labelEl = document.getElementById("active-persona-display-name") || document.getElementById("active-persona-label");
        var altLabelEl = document.getElementById("active-persona-label");
        var levelEl = document.getElementById("active-persona-level");
        var dotEl = document.getElementById("active-persona-dot");

        var nameStr = "";
        if (profile.handle) {
            nameStr = "@" + String(profile.handle).replace(/^@/, "");
        } else if (labelEl && labelEl.textContent && labelEl.textContent.trim().startsWith("@")) {
            nameStr = labelEl.textContent.trim();
        } else if (profile.name || profile.profile_name || profile.label) {
            nameStr = profile.name || profile.profile_name || profile.label;
        } else if (profile.npub) {
            nameStr = profile.npub.slice(0, 14) + "...";
        } else if (profile.did) {
            nameStr = profile.did.slice(0, 16) + "...";
        } else {
            nameStr = "Sovereign";
        }

        if (labelEl) {
            labelEl.textContent = nameStr;
            labelEl.title = profile.did || profile.nostr_pubkey_hex || nameStr;
        }
        if (altLabelEl && altLabelEl !== labelEl) {
            altLabelEl.textContent = nameStr;
            altLabelEl.title = profile.did || profile.nostr_pubkey_hex || nameStr;
        }

        var level = profile.level !== undefined ? profile.level : profile.derivation_index;
        var levelStr = (level === 1) ? "L1" : (level ? "L" + level : "L2");
        if (levelEl) {
            levelEl.textContent = levelStr;
            levelEl.className = "text-[10px] px-1 py-0.5 rounded font-bold transition-colors duration-150 " +
                (levelStr === "L1" 
                    ? "bg-violet-100 dark:bg-violet-950/80 text-violet-700 dark:text-violet-300"
                    : "bg-amber-100 dark:bg-amber-950/80 text-amber-700 dark:text-amber-300");
        }

        if (dotEl) {
            dotEl.className = "w-2 h-2 rounded-full bg-emerald-500 animate-pulse inline-block";
            dotEl.title = "Active: " + nameStr + " (" + levelStr + ")";
        }
    };

    /**
     * Realign the Django session with the enclave's newly-activated persona.
     * Fires whenever the bridge reports a persona whose DID diverges from the
     * server-rendered session DID (`window.CURRENT_SESSION_DID`). On success the
     * session is re-anchored to the persona's isolated link deck; the page is
     * refreshed except on the dashboard, which self-heals via the
     * `persona:session-reanchored` event so the bridge socket is never dropped.
     */
    TauriBridgeClient.prototype.handlePersonaChanged = function (profile) {
        if (!profile) return;
        var did = profile.did || profile.active_did || "";
        var sessionDid = (typeof window.CURRENT_SESSION_DID === "string") ? window.CURRENT_SESSION_DID : "";
        if (!did || !sessionDid || did === sessionDid) return;

        if (this._isSwitchingPersona) {
            console.warn("[Bridge] Persona switch already in flight, ignoring duplicate event");
            return;
        }
        var profileId = profile.profile_id || profile.id || did;
        if (this._lastSwitchedProfileId && profileId === this._lastSwitchedProfileId) {
            return;
        }
        this._isSwitchingPersona = true;
        this._lastSwitchedProfileId = profileId;

        var name = profile.name || profile.profile_name || profile.label || "";
        var level = profile.level !== undefined ? profile.level : (profile.derivation_index || 1);
        if (typeof level === "string") level = parseInt(level, 10) || 1;

        var payload = {
            did: did,
            persona_name: String(name),
            level: level
        };
        var csrfToken = (typeof getCsrfToken === "function")
            ? getCsrfToken()
            : ((typeof getCookie === "function") ? getCookie("csrftoken") : "");

        var self = this;
        try {
            fetch("/api/auth/persona-switch/", {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfToken
                },
                body: JSON.stringify(payload)
            }).then(function (res) {
                return res.json().catch(function () { return null; });
            }).then(function (data) {
                if (data && data.success) {
                    window.CURRENT_SESSION_DID = did;
                    window.dispatchEvent(new CustomEvent("persona:session-reanchored", { detail: data }));
                    var label = data.handle ? "@" + String(data.handle).replace(/^@/, "") : (name || did);
                    if (typeof showToast === "function") {
                        showToast("Session re-anchored to " + label);
                    }
                    if (window.location.pathname !== "/dashboard") {
                        window.location.reload();
                    }
                } else {
                    console.warn("Persona re-anchor rejected:", data && data.error ? data.error : "unknown response");
                }
            }).catch(function (err) {
                console.error("Persona re-anchor failed:", err);
            }).finally(function () {
                self._isSwitchingPersona = false;
            });
        } catch (e) {
            this._isSwitchingPersona = false;
            console.warn("Persona switch failed with exception:", e.message || e);
        }
    };

    /**
     * Query the active enclave (iyou_mobile native bridge or iyou_home :9001)
     * for the active persona list with a bounded timeout. Arms a 2500ms timer;
     * if no enclave answers, the dropdown renders the actionable Mobile / Remote
     * Session card.
     */
    TauriBridgeClient.prototype.queryVaultPersonas = function () {
        var self = this;
        if (this._personaQueryActive) return;
        this._personaQueryActive = true;

        var container = document.getElementById("persona-list-container");
        if (container) {
            container.innerHTML = '<div class="px-2 py-2 text-slate-400 text-center text-[11px] animate-pulse">Querying local vault personas...</div>';
        }

        if (this.isNativeBridgeAvailable()) {
            if (this.connectionLock !== "OPEN") {
                this.connect();
            }
            this._setBridgeStatusPill("native");
            this._sendNativeRequest({ type: "list_profiles" })
                .then(function (res) {
                    if (self._personaQueryActive) {
                        return self._sendNativeRequest({ type: "LIST_PERSONAS" });
                    }
                    return res;
                })
                .catch(function () {
                    if (self._personaQueryActive) {
                        return self._sendNativeRequest({ type: "LIST_PERSONAS" }).catch(function () { /* timeout handles */ });
                    }
                });
        } else {
            var socket = this.socket;
            if (socket && typeof WebSocket !== "undefined" && socket.readyState === WebSocket.OPEN) {
                socket.send(JSON.stringify({ type: "list_profiles" }));
                socket.send(JSON.stringify({ type: "LIST_PERSONAS" }));
            } else {
                this.connect();
            }
        }

        if (this._personaQueryTimer) clearTimeout(this._personaQueryTimer);
        this._personaQueryTimer = setTimeout(function () {
            self._personaQueryTimer = null;
            if (self._personaQueryActive) self.markPersonaBridgeOffline();
        }, PERSONA_QUERY_TIMEOUT_MS);
    };

    TauriBridgeClient.prototype._readSessionIdentityFromDOM = function () {
        var wrapper = document.getElementById("persona-switcher-container");
        var getAttr = function (el, name) {
            if (!el || typeof el.getAttribute !== "function") return "";
            return String(el.getAttribute(name) || "").trim();
        };

        var cached = null;
        try {
            var raw = localStorage.getItem(OMNI_ACTIVE_PERSONA_KEY);
            if (raw) cached = JSON.parse(raw);
        } catch (e) { /* ignore */ }

        var didEl = document.getElementById("persona-identity-did");
        var handleEl = document.getElementById("persona-identity-handle");
        var headerNameEl = document.getElementById("active-persona-display-name");
        var nostrEl = (typeof document.querySelector === "function")
            ? document.querySelector('[data-enclave-protocol="nostr"]')
            : null;

        var did = getAttr(wrapper, "data-session-did") ||
            (didEl && didEl.textContent ? didEl.textContent.trim() : "") ||
            (typeof window !== "undefined" && window.activeProfile && window.activeProfile.did) ||
            (typeof window !== "undefined" && (window.CURRENT_SESSION_DID || window.USER_DID)) ||
            (cached && cached.did) ||
            "";

        var handle = getAttr(wrapper, "data-session-handle") ||
            (handleEl && handleEl.textContent ? handleEl.textContent.trim() : "") ||
            (typeof window !== "undefined" && window.activeProfile && window.activeProfile.handle) ||
            (cached && cached.did === did ? (cached.handle || "") : "") ||
            "";
        handle = String(handle || "").replace(/^@/, "").trim();

        var displayName = getAttr(wrapper, "data-session-display-name") ||
            (typeof window !== "undefined" && window.activeProfile && (window.activeProfile.name || window.activeProfile.profile_name || window.activeProfile.label)) ||
            (cached && cached.did === did ? (cached.name || "") : "") ||
            (headerNameEl && headerNameEl.textContent ? headerNameEl.textContent.trim() : "") ||
            "";

        var npub = getAttr(wrapper, "data-session-npub") ||
            (typeof window !== "undefined" && window.activeProfile && window.activeProfile.npub) ||
            (nostrEl && nostrEl.textContent && nostrEl.textContent.trim().indexOf("npub1") === 0 ? nostrEl.textContent.trim() : "") ||
            "";
        if (!npub) {
            var hexPk = (typeof window !== "undefined" && window.activeProfile && (window.activeProfile.nostr_pubkey_hex || window.activeProfile.pubkey_hex)) ||
                (typeof window !== "undefined" && isHex64(window.userPubkey) ? window.userPubkey : "");
            if (isHex64(hexPk)) npub = hexToNpub(hexPk);
        }

        var accountTier = getAttr(wrapper, "data-account-tier") || "sovereign";
        var rawLevel = getAttr(wrapper, "data-session-level") ||
            (typeof window !== "undefined" && window.activeProfile && (window.activeProfile.level !== undefined ? window.activeProfile.level : window.activeProfile.derivation_index)) ||
            (cached && cached.did === did ? cached.level : 1) ||
            1;
        var levelNum = parseInt(rawLevel, 10);
        if (!levelNum || levelNum < 1) levelNum = 1;

        var idpBaseUrl = getAttr(wrapper, "data-idp-base-url") ||
            (typeof window !== "undefined" && window.IDP_BASE_PUBLIC_URL) ||
            DEFAULT_IDP_BASE_URL;
        var linkBaseUrl = getAttr(wrapper, "data-link-base-url") ||
            (typeof window !== "undefined" && window.IYOU_LINK_BASE_URL) ||
            DEFAULT_LINK_BASE_URL;

        return {
            did: did,
            handle: handle,
            displayName: displayName,
            npub: npub,
            level: levelNum,
            accountTier: accountTier,
            idpBaseUrl: String(idpBaseUrl || DEFAULT_IDP_BASE_URL).replace(/\/+$/, ""),
            linkBaseUrl: String(linkBaseUrl || DEFAULT_LINK_BASE_URL).replace(/\/+$/, "")
        };
    };

    TauriBridgeClient.prototype._hydrateRemoteSessionFromLink = function (did, linkBaseUrl) {
        var self = this;
        if (!did || typeof fetch !== "function") return Promise.resolve(null);
        if (this._remoteDeckCache.has(did)) {
            return Promise.resolve(this._remoteDeckCache.get(did));
        }
        if (this._remoteDeckInFlight.has(did)) {
            return this._remoteDeckInFlight.get(did);
        }

        var base = String(linkBaseUrl || DEFAULT_LINK_BASE_URL).replace(/\/+$/, "");
        var encodedDid = encodeURIComponent(did).replace(/%3A/gi, ":");
        var url = base + "/api/deck/by-did/" + encodedDid + "/";
        var controller = (typeof AbortController === "function") ? new AbortController() : null;
        var timer = controller ? setTimeout(function () {
            try { controller.abort(); } catch (e) { /* ignore */ }
        }, REMOTE_DECK_TIMEOUT_MS) : null;

        var reqOpts = { method: "GET", headers: { "Accept": "application/json" } };
        if (controller) reqOpts.signal = controller.signal;

        var promise = fetch(url, reqOpts)
            .then(function (res) {
                if (!res || !res.ok) return null;
                return res.json().catch(function () { return null; });
            })
            .then(function (data) {
                if (timer) clearTimeout(timer);
                self._remoteDeckInFlight.delete(did);
                if (!data || typeof data !== "object") return null;
                var enriched = {
                    did: did,
                    handle: data.handle ? String(data.handle).replace(/^@/, "").trim() : "",
                    displayName: data.display_name ? String(data.display_name).trim() : "",
                    nip05: data.nip05 ? String(data.nip05).trim() : "",
                    avatar_url: data.avatar_url ? String(data.avatar_url).trim() : "",
                    nostr_pubkey_hex: isHex64(data.nostr_pubkey_hex) ? String(data.nostr_pubkey_hex).toLowerCase() : "",
                    npub: isHex64(data.nostr_pubkey_hex) ? hexToNpub(data.nostr_pubkey_hex) : ""
                };
                self._remoteDeckCache.set(did, enriched);
                return enriched;
            })
            .catch(function () {
                if (timer) clearTimeout(timer);
                self._remoteDeckInFlight.delete(did);
                return null;
            });

        this._remoteDeckInFlight.set(did, promise);
        return promise;
    };

    TauriBridgeClient.prototype.renderRemoteSessionCard = function (identity) {
        var container = document.getElementById("persona-list-container");
        if (!container) return;

        var info = identity || this._readSessionIdentityFromDOM();
        var primaryLabel = info.handle
            ? ("@" + String(info.handle).replace(/^@/, ""))
            : (info.displayName || (info.did ? truncateIdentityValue(info.did, 18, 6) : "Active Session"));
        var truncatedDid = info.did ? truncateIdentityValue(info.did, 18, 6) : "No DID in session";
        var truncatedNpub = info.npub ? truncateIdentityValue(info.npub, 14, 6) : "";
        var isManaged = info.accountTier && info.accountTier !== "sovereign";
        var tierBadge = isManaged ? "T1" : ("L" + (info.level || 1));
        var badgeClass = isManaged || (info.level && info.level > 1)
            ? "bg-amber-100 dark:bg-amber-950/80 text-amber-700 dark:text-amber-300"
            : "bg-violet-100 dark:bg-violet-950/80 text-violet-700 dark:text-violet-300";

        var npubRowHtml = truncatedNpub
            ? '<div id="remote-session-npub" title="' + escapeAttr(info.npub) + '" class="text-[10px] font-mono text-slate-500 dark:text-slate-400 truncate">' + escapeHtml(truncatedNpub) + '</div>'
            : '<div id="remote-session-npub" class="hidden text-[10px] font-mono text-slate-500 dark:text-slate-400 truncate"></div>';

        var copyBtnHtml = info.did
            ? '<button type="button" id="remote-session-copy-did-btn" ' +
              'data-copy-did="' + escapeAttr(info.did) + '" ' +
              'onclick="window.copyRemoteSessionDid ? window.copyRemoteSessionDid(this) : (window.copyPersonaDid && window.copyPersonaDid())" ' +
              'class="shrink-0 px-2 py-1 rounded-lg text-[10px] font-mono font-semibold text-violet-700 dark:text-violet-300 border border-violet-200 dark:border-violet-800 hover:bg-violet-100 dark:hover:bg-violet-950/60 transition">' +
              'Copy DID</button>'
            : "";

        container.innerHTML =
            '<div class="px-2.5 py-2 space-y-2" id="persona-mobile-remote-session-card" data-remote-session="true">' +
              '<div class="flex items-center justify-between gap-2">' +
                '<span class="flex items-center gap-1.5 text-[10px] uppercase font-bold tracking-wider text-slate-500 dark:text-slate-400">' +
                  '<span class="w-1.5 h-1.5 rounded-full bg-amber-500 inline-block"></span>' +
                  '<span>Mobile / Remote Session</span>' +
                '</span>' +
                '<span class="text-[10px] px-1.5 py-0.5 rounded font-bold ' + badgeClass + '">' + escapeHtml(tierBadge) + '</span>' +
              '</div>' +
              '<div class="p-2 rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/80 dark:bg-slate-950/60 space-y-1">' +
                '<div class="flex items-start justify-between gap-2">' +
                  '<div class="min-w-0">' +
                    '<div id="remote-session-display-name" class="text-xs font-mono font-semibold text-slate-900 dark:text-slate-100 truncate">' + escapeHtml(primaryLabel) + '</div>' +
                    '<div id="remote-session-did" title="' + escapeAttr(info.did) + '" class="text-[10px] font-mono text-slate-500 dark:text-slate-400 truncate">' + escapeHtml(truncatedDid) + '</div>' +
                    npubRowHtml +
                  '</div>' +
                  copyBtnHtml +
                '</div>' +
              '</div>' +
              '<button type="button" id="switch-persona-mobile-btn" ' +
                'onclick="window.iyouSwitchPersonaInMobile && window.iyouSwitchPersonaInMobile(this)" ' +
                'class="w-full flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-white font-mono text-[11px] font-semibold shadow-sm transition">' +
                '<span>Switch Persona in iyou_mobile</span>' +
              '</button>' +
              '<p class="text-[10px] text-slate-500 dark:text-slate-400 leading-snug text-center">' +
                'Open inside iyou_mobile&#39;s Mesh Browser for live 1-tap persona switching, or sign actions via iyou_mobile handoff.' +
              '</p>' +
            '</div>';
    };

    /**
     * Mint a fresh authentication challenge against {IDP_BASE_PUBLIC_URL}/auth/challenge/
     * and deep-link into iyou_mobile so the user can pick another L1 or L2+ persona
     * and redirect back to the current page.
     */
    TauriBridgeClient.prototype.launchMobilePersonaSwitch = function (btnEl, options) {
        options = options || {};
        var info = this._readSessionIdentityFromDOM();
        var idpBase = String(options.idpBaseUrl || info.idpBaseUrl || DEFAULT_IDP_BASE_URL).replace(/\/+$/, "");
        var idpOrigin = idpBase;
        try {
            if (typeof URL === "function") idpOrigin = new URL(idpBase).origin;
        } catch (e) { /* keep idpBase */ }

        var nextUrl = options.nextUrl ||
            (typeof window !== "undefined" && window.location && window.location.href) ||
            idpBase;

        var origLabel = btnEl ? (btnEl.getAttribute("data-orig-label") || btnEl.textContent.trim()) : "";
        if (btnEl) {
            if (!btnEl.getAttribute("data-orig-label")) btnEl.setAttribute("data-orig-label", origLabel);
            btnEl.disabled = true;
            btnEl.textContent = "Opening iyou_mobile...";
        }

        var restoreBtn = function () {
            if (!btnEl) return;
            btnEl.disabled = false;
            btnEl.textContent = origLabel || "Switch Persona in iyou_mobile";
        };

        if (typeof fetch !== "function") {
            restoreBtn();
            return Promise.reject(new Error("Fetch API unavailable for mobile persona switch"));
        }

        return fetch(idpBase + "/auth/challenge/", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Accept": "application/json"
            },
            body: JSON.stringify({ next: nextUrl })
        })
            .then(function (res) {
                if (!res || !res.ok) {
                    throw new Error("Challenge mint failed (" + (res ? res.status : "network") + ")");
                }
                return res.json();
            })
            .then(function (data) {
                var challengeUuid = data && (data.challenge || data.challenge_id || data.id || data.uuid);
                if (!challengeUuid) {
                    throw new Error("Challenge response missing UUID");
                }
                var nextEncoded = base64UrlEncodeUtf8(nextUrl);
                var deepLink = "iyouauth://sign?ch=" + encodeURIComponent(String(challengeUuid)) +
                    "&url=" + encodeURIComponent(idpOrigin) +
                    "&next=" + encodeURIComponent(nextEncoded);

                if (typeof options.navigate === "function") {
                    options.navigate(deepLink);
                } else if (typeof window !== "undefined" && window.location) {
                    window.location.href = deepLink;
                }
                setTimeout(restoreBtn, 1500);
                return { challenge: String(challengeUuid), deepLink: deepLink, url: idpOrigin, next: nextUrl };
            })
            .catch(function (err) {
                restoreBtn();
                showToast("Could not start iyou_mobile persona switch.", true);
                throw err;
            });
    };

    /**
     * Degrade the persona switcher to an actionable Mobile / Remote Session
     * card when :9001 is unreachable and no native mobile bridge is injected.
     * Preserves active identity info, Copy DID, and iyou_mobile handoff.
     * Idempotent — safe to call repeatedly.
     */
    TauriBridgeClient.prototype.markPersonaBridgeOffline = function () {
        if (this.isNativeBridgeAvailable()) {
            this._setBridgeStatusPill("native");
            return;
        }
        this._personaQueryActive = false;
        if (this._personaQueryTimer) {
            clearTimeout(this._personaQueryTimer);
            this._personaQueryTimer = null;
        }

        var self = this;
        var identity = this._readSessionIdentityFromDOM();
        this.renderRemoteSessionCard(identity);
        this._setBridgeStatusPill("offline");

        if (typeof window !== "undefined" && typeof window.updateMobileBridgeHealth === "function") {
            window.updateMobileBridgeHealth(false);
        }

        // Best-effort iyou_link /api/deck/by-did/<did>/ lookup to enrich handle/display_name/npub
        if (identity.did) {
            this._hydrateRemoteSessionFromLink(identity.did, identity.linkBaseUrl)
                .then(function (enriched) {
                    if (!enriched || self.isBridgeConnected()) return;
                    var merged = Object.assign({}, identity, {
                        handle: enriched.handle || identity.handle,
                        displayName: enriched.displayName || identity.displayName,
                        npub: enriched.npub || identity.npub
                    });
                    var cardEl = document.getElementById("persona-mobile-remote-session-card");
                    if (cardEl) {
                        self.renderRemoteSessionCard(merged);
                    }
                    if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent === "function") {
                        window.dispatchEvent(new CustomEvent("meshProfileSync", {
                            detail: {
                                did: identity.did,
                                handle: merged.handle,
                                display_name: merged.displayName,
                                nip05: enriched.nip05 || "",
                                avatar_url: enriched.avatar_url || "",
                                nostr_pubkey_hex: enriched.nostr_pubkey_hex || "",
                                npub: merged.npub
                            }
                        }));
                    }
                })
                .catch(function () { /* fail-open */ });
        }
    };

    TauriBridgeClient.prototype.renderPersonaDropdownList = function (profiles) {
        var container = document.getElementById("persona-list-container");
        if (!container) return;

        if (!profiles || profiles.length === 0) {
            container.innerHTML = '<div class="px-2 py-2 text-slate-400 text-center text-[11px]">No active personas found in vault.</div>';
            return;
        }

        var activePk = window.activeProfile ? (window.activeProfile.nostr_pubkey_hex || window.activeProfile.pubkey_hex || window.activeProfile.pubkey) : null;
        var activeId = window.activeProfile ? (window.activeProfile.id || window.activeProfile.profile_id) : null;

        var html = "";
        profiles.forEach(function (p) {
            var pId = p.id || p.profile_id || p.nostr_pubkey_hex || "";
            var pPk = p.nostr_pubkey_hex || p.pubkey_hex || p.pubkey || "";
            var isActive = (activeId && pId && String(activeId) === String(pId)) || (activePk && pPk && String(activePk).toLowerCase() === String(pPk).toLowerCase());

            var name = "";
            if (p.handle) {
                name = "@" + String(p.handle).replace(/^@/, "");
            } else if (p.name || p.profile_name || p.label) {
                name = p.name || p.profile_name || p.label;
            } else if (p.npub) {
                name = p.npub.slice(0, 14) + "...";
            } else if (p.did) {
                name = p.did.slice(0, 16) + "...";
            } else if (pPk) {
                name = pPk.slice(0, 10) + "...";
            } else {
                name = "Persona";
            }
            var level = p.level !== undefined ? p.level : p.derivation_index;
            var levelStr = (level === 1) ? "L1" : (level ? "L" + level : "L2");

            var badgeClass = (levelStr === "L1")
                ? "bg-violet-100 dark:bg-violet-950/80 text-violet-700 dark:text-violet-300"
                : "bg-amber-100 dark:bg-amber-950/80 text-amber-700 dark:text-amber-300";

            var activeDot = isActive
                ? '<span class="w-1.5 h-1.5 rounded-full bg-emerald-500 shrink-0"></span>'
                : '<span class="w-1.5 h-1.5 rounded-full bg-transparent shrink-0"></span>';

            var activeBg = isActive
                ? 'bg-violet-50/80 dark:bg-violet-950/40 text-violet-900 dark:text-violet-200 font-semibold border-violet-300 dark:border-violet-700/60'
                : 'hover:bg-slate-50 dark:hover:bg-slate-800/60 text-slate-700 dark:text-slate-300 border-transparent';

            html += '<button type="button" ' +
                'onclick="switchPersona(\'' + escapeAttr(pId) + '\')" ' +
                'class="w-full text-left px-2.5 py-1.5 rounded-lg flex items-center justify-between gap-2 border transition text-xs ' + activeBg + '">' +
                '<div class="flex items-center gap-2 min-w-0">' +
                activeDot +
                '<span class="truncate">' + escapeHtml(name) + '</span>' +
                '</div>' +
                '<span class="text-[10px] px-1 py-0.5 rounded font-bold shrink-0 ' + badgeClass + '">' +
                escapeHtml(levelStr) +
                '</span>' +
                '</button>';
        });

        container.innerHTML = html;
    };

    TauriBridgeClient.prototype._handleMessage = function (data) {
        try {
            var message = (typeof data === "string") ? JSON.parse(data) : data;
            if (!message || typeof message !== "object") return;

            if (message.type === "profiles_list" || message.type === "LIST_PERSONAS_RESPONSE" || message.type === "personas_list") {
                var rawProfiles = message.profiles || message.personas || message.payload || [];
                // Filter out Level 0 Anchor identity (level === 0, derivation_index === 0, is_anchor, or ANCHOR role)
                var validProfiles = rawProfiles.filter(function (p) {
                    if (!p) return false;
                    if (p.level === 0 || p.derivation_index === 0) return false;
                    if (p.is_anchor === true || p.role === "ANCHOR" || p.name === "ANCHOR") return false;
                    return true;
                });
                window.enclavePersonas = validProfiles;
                // The enclave answered: disarm the persona query timeout and
                // restore the active connected pill state.
                this._personaQueryActive = false;
                if (this._personaQueryTimer) {
                    clearTimeout(this._personaQueryTimer);
                    this._personaQueryTimer = null;
                }
                this._setBridgeStatusPill(this.isNativeBridgeAvailable() ? "native" : "websocket");
                this.renderPersonaDropdownList(validProfiles);
                return;
            }

            if (message.type === "profile_sync" || message.type === "profile_activated" || message.type === "active_profile_changed" || message.type === "SET_ACTIVE_PERSONA_RESPONSE") {
                var prof = message.profile || message.active_profile || message.persona;
                if (prof) {
                    if (prof.nostr_pubkey_hex && isHex64(prof.nostr_pubkey_hex) && !prof.npub) {
                        prof.npub = hexToNpub(prof.nostr_pubkey_hex);
                    }
                    var previousPubkey = window.activeProfile ? (window.activeProfile.nostr_pubkey_hex || window.activeProfile.pubkey_hex) : null;
                    var previousDid = window.activeProfile ? window.activeProfile.did : null;
                    window.activeProfile = prof;
                    this.updateActivePersonaUI(prof);
                    this.handlePersonaChanged(prof);
                    if (window.enclavePersonas && window.enclavePersonas.length > 0) {
                        this.renderPersonaDropdownList(window.enclavePersonas);
                    }
                    window.dispatchEvent(new CustomEvent("meshProfileSync", { detail: prof }));
                    window.dispatchEvent(new CustomEvent("persona:changed", { detail: prof }));

                    var newPubkey = prof.nostr_pubkey_hex || prof.pubkey_hex;
                    var identityChanged =
                        (previousPubkey && newPubkey && previousPubkey !== newPubkey) ||
                        (previousDid && prof.did && previousDid !== prof.did);
                    if (identityChanged) {
                        this.clearAliasCache();
                    }
                    if (window.trustLens && typeof window.trustLens.reset === "function") {
                        window.trustLens.reset();
                    }
                    if (window.trustLens && typeof window.trustLens.scan === "function") {
                        window.trustLens.scan();
                    }
                }
                return;
            }

            if (message.type === "enclave_lock_state") {
                this._onEnclaveLockState(message);
                return;
            }

            if (message.type === "signing_pending") {
                this._onSigningPending(message);
                return;
            }

            if (message.type === "peer_aliases_resolved") {
                this._onPeerAliasesResolved(message);
                return;
            }

            if (message.type === "OMNI_SIGN_RESPONSE") {
                this._signingPending = null;
                var env = message.envelope || message;
                var did = "";
                if (env && Array.isArray(env.tags)) {
                    var pTag = env.tags.find(function (t) { return t && t[0] === "p"; });
                    if (pTag && pTag[1]) did = pTag[1];
                }
                var activeDid = (typeof window !== "undefined" && window.activeProfile && window.activeProfile.did) || "";
                var omniResult = {
                    type: "OMNI_SIGN_RESPONSE",
                    protocol: message.protocol || "POLY_V2",
                    req_id: message.req_id || null,
                    voter_did: (env && (env.voter_did || env.did)) || did || activeDid,
                    signature: (env && (env.sig || env.signature || env.voter_ed25519_signature)) || "",
                    content: (env && env.content) || "",
                    envelope: env
                };
                var omniItem = this._takeResolver(this._omniSignResolvers, message.req_id);
                if (omniItem) {
                    if (omniItem.timer) clearTimeout(omniItem.timer);
                    if (typeof omniItem.resolve === "function") {
                        omniItem.resolve(omniResult);
                    }
                }
                if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent === "function") {
                    window.dispatchEvent(new CustomEvent("bridge:omni_sign_response", { detail: omniResult }));
                }
                return;
            }

            if (message.type === "signed_event") {
                this._signingPending = null;
                var signedEvent = message.event;
                var signEntry = this._takeResolver(this._signResolvers, message.req_id);
                var targetEvent = (signEntry && signEntry.event) || this.pendingEvent || signedEvent;
                if (targetEvent && signedEvent) {
                    targetEvent.id = signedEvent.id;
                    targetEvent.sig = signedEvent.sig;
                    if (signedEvent.pubkey && !targetEvent.pubkey) {
                        targetEvent.pubkey = signedEvent.pubkey;
                    }
                }
                this.pendingEvent = targetEvent;
                if (this._onMessage) {
                    this._onMessage(targetEvent || signedEvent, signedEvent);
                }
                if (signEntry) {
                    if (signEntry.timer) clearTimeout(signEntry.timer);
                    if (typeof signEntry.resolve === "function") {
                        signEntry.resolve(targetEvent || signedEvent);
                    } else if (typeof signEntry === "function") {
                        signEntry(targetEvent || signedEvent);
                    }
                }
                return;
            }

            if (message.type === "signed") {
                this._signingPending = null;
                var signChEntry = this._takeResolver(this._signChallengeResolvers, message.req_id);
                if (signChEntry) {
                    if (signChEntry.timer) clearTimeout(signChEntry.timer);
                    if (typeof signChEntry.resolve === "function") {
                        signChEntry.resolve(message);
                    }
                }
                if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent === "function") {
                    window.dispatchEvent(new CustomEvent("bridge:signed", { detail: message }));
                }
                return;
            }

            if (message.type === "POLY_CREDENTIAL_PRESENTATION" || message.type === "POLLY_CREDENTIAL_PRESENTATION") {
                this._signingPending = null;
                var polyEntry = this._takeResolver(this._polyCredentialResolvers, message.req_id);
                if (polyEntry) {
                    if (polyEntry.timer) clearTimeout(polyEntry.timer);
                    if (typeof polyEntry.resolve === "function") {
                        polyEntry.resolve(message);
                    }
                }
                if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent === "function") {
                    window.dispatchEvent(new CustomEvent("bridge:poly_credential_presentation", { detail: message }));
                }
                return;
            }

            if (message.type === "error" || message.status === "error") {
                this._signingPending = null;
                var errCode = message.code || message.reason || "BRIDGE_ERROR";
                var errMsg = message.message || message.reason || "Bridge signing request failed.";
                if (errCode === "ERR_ENCLAVE_LOCKED") {
                    this._onEnclaveLockState({ type: "enclave_lock_state", locked: true, reason: errCode });
                }
                var errObj = new Error(errMsg);
                errObj.code = errCode;
                var failedOmni = this._takeResolver(this._omniSignResolvers, message.req_id);
                if (failedOmni) {
                    if (failedOmni.timer) clearTimeout(failedOmni.timer);
                    if (typeof failedOmni.reject === "function") failedOmni.reject(errObj);
                }
                var failedChallenge = this._takeResolver(this._signChallengeResolvers, message.req_id);
                if (failedChallenge) {
                    if (failedChallenge.timer) clearTimeout(failedChallenge.timer);
                    if (typeof failedChallenge.reject === "function") failedChallenge.reject(errObj);
                }
                var failedPoly = this._takeResolver(this._polyCredentialResolvers, message.req_id);
                if (failedPoly) {
                    if (failedPoly.timer) clearTimeout(failedPoly.timer);
                    if (typeof failedPoly.reject === "function") failedPoly.reject(errObj);
                }
                var failedSign = this._takeResolver(this._signResolvers, message.req_id);
                if (failedSign) {
                    if (failedSign.timer) clearTimeout(failedSign.timer);
                    if (typeof failedSign.resolve === "function") {
                        failedSign.resolve(failedSign.event || this.pendingEvent || null);
                    } else if (typeof failedSign === "function") {
                        failedSign(this.pendingEvent || null);
                    }
                }
                return;
            }

        } catch (err) {
            console.error("Error handling Tauri message:", err);
            showToast("Error processing bridge response.", true);
            this._resetProcessing();
        }
    };

    TauriBridgeClient.prototype._takeResolver = function (queue, reqId) {
        if (!queue || !queue.length) return null;
        if (reqId) {
            for (var i = 0; i < queue.length; i++) {
                if (queue[i] && queue[i].reqId === reqId) {
                    return queue.splice(i, 1)[0];
                }
            }
        }
        return queue.shift();
    };

    TauriBridgeClient.prototype._onEnclaveLockState = function (message) {
        var isLocked = (typeof message.locked === "boolean")
            ? message.locked
            : (typeof message.is_locked === "boolean")
                ? message.is_locked
                : (String(message.state || "").toLowerCase() === "locked");
        this._enclaveLocked = isLocked;
        this._enclaveLockState = {
            locked: isLocked,
            state: isLocked ? "locked" : "unlocked",
            reason: message.reason || null,
            grace_remaining_secs: typeof message.grace_remaining_secs === "number" ? message.grace_remaining_secs : null,
            raw: message
        };
        if (typeof window !== "undefined") {
            window.enclaveLocked = isLocked;
        }
        if (isLocked) {
            this._setBridgeStatusPill("locked");
        } else {
            this._setBridgeStatusPill(this.isNativeBridgeAvailable() ? "native" : "websocket");
        }
        if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent === "function") {
            window.dispatchEvent(new CustomEvent("enclave:lock_state", { detail: this._enclaveLockState }));
            window.dispatchEvent(new CustomEvent("bridge:enclave_lock_state", { detail: this._enclaveLockState }));
        }
    };

    TauriBridgeClient.prototype._extendPendingSignTimeout = function (reqId, timeoutMs) {
        var targetMs = (typeof timeoutMs === "number" && timeoutMs > 0)
            ? Math.max(timeoutMs, OMNI_SIGN_TIMEOUT_MS)
            : OMNI_SIGN_TIMEOUT_MS;
        var self = this;
        var extendEntry = function (list, isOmni) {
            if (!list || !list.length) return;
            var entry = null;
            if (reqId) {
                for (var i = 0; i < list.length; i++) {
                    if (list[i] && list[i].reqId === reqId) {
                        entry = list[i];
                        break;
                    }
                }
            }
            if (!entry && list.length === 1) {
                entry = list[0];
            }
            if (!entry || typeof entry !== "object") return;
            if (entry.timer) clearTimeout(entry.timer);
            entry.timeoutMs = targetMs;
            entry.timer = setTimeout(function () {
                var idx = list.indexOf(entry);
                if (idx !== -1) list.splice(idx, 1);
                if (isOmni) {
                    if (typeof entry.reject === "function") {
                        entry.reject(new Error("Enclave bridge OMNI_SIGN_REQUEST timed out."));
                    }
                } else {
                    if (self.isProcessing) self.showFallbackModal();
                    if (typeof entry.resolve === "function") {
                        entry.resolve(entry.event || self.pendingEvent);
                    }
                }
            }, targetMs);
        };
        extendEntry(this._signResolvers, false);
        extendEntry(this._omniSignResolvers, true);
    };

    TauriBridgeClient.prototype._onSigningPending = function (message) {
        var pendingDetail = {
            req_id: message.req_id || message.request_id || null,
            action: message.action || message.request_type || null,
            reason: message.reason || message.confirmation_reason || null,
            message: message.message || "Confirm signing request in iyou_home.",
            timeout_ms: typeof message.timeout_ms === "number" ? message.timeout_ms : OMNI_SIGN_TIMEOUT_MS,
            raw: message
        };
        this._signingPending = pendingDetail;
        this._extendPendingSignTimeout(pendingDetail.req_id, pendingDetail.timeout_ms);
        if (typeof window !== "undefined" && typeof window.dispatchEvent === "function" && typeof CustomEvent === "function") {
            window.dispatchEvent(new CustomEvent("enclave:signing_pending", { detail: pendingDetail }));
            window.dispatchEvent(new CustomEvent("bridge:signing_pending", { detail: pendingDetail }));
        }
    };

    TauriBridgeClient.prototype.signEvent = function (event, options) {
        this.pendingEvent = event;
        var self = this;
        var isGovernanceBallot = !!(
            event &&
            (event.kind === 1112 || event.kind === 30023 || event.type === "OMNI_SIGN_REQUEST")
        );
        var responseTimeoutMs = (options && typeof options.timeoutMs === "number" && options.timeoutMs > 0)
            ? options.timeoutMs
            : (isGovernanceBallot ? OMNI_SIGN_TIMEOUT_MS : SIGN_EVENT_TIMEOUT_MS);
        var reqId = uuidv4();
        var request = { type: "sign_event", event: event, req_id: reqId };

        var entry = {
            resolve: null,
            timer: null,
            event: event,
            reqId: reqId,
            timeoutMs: responseTimeoutMs
        };

        var promise = new Promise(function (resolve) {
            entry.resolve = resolve;
            self._signResolvers = self._signResolvers || [];
            self._signResolvers.push(entry);
            entry.timer = setTimeout(function () {
                var idx = self._signResolvers.indexOf(entry);
                if (idx !== -1) {
                    self._signResolvers.splice(idx, 1);
                    if (self.isProcessing) self.showFallbackModal();
                    resolve(self.pendingEvent || event);
                }
            }, responseTimeoutMs);
        });

        if (this.isNativeBridgeAvailable()) {
            this._sendNativeRequest(request).catch(function (err) {
                var idx = self._signResolvers.indexOf(entry);
                if (idx !== -1) {
                    self._signResolvers.splice(idx, 1);
                    if (entry.timer) clearTimeout(entry.timer);
                    if (err && err.code === "ERR_ENCLAVE_LOCKED") {
                        self._onEnclaveLockState({ type: "enclave_lock_state", locked: true, reason: err.code });
                    }
                    if (self.isProcessing) self.showFallbackModal();
                    entry.resolve(self.pendingEvent || event);
                }
            });
            return promise;
        }

        this._whenSocketOpen(SOCKET_OPEN_TIMEOUT)
            .then(function (socket) {
                try {
                    socket.send(JSON.stringify(request));
                } catch (err) {
                    var idx = self._signResolvers.indexOf(entry);
                    if (idx !== -1) {
                        self._signResolvers.splice(idx, 1);
                        if (entry.timer) clearTimeout(entry.timer);
                        if (self.isProcessing) self.showFallbackModal();
                        entry.resolve(self.pendingEvent || event);
                    }
                }
            })
            .catch(function () {
                var idx = self._signResolvers.indexOf(entry);
                if (idx !== -1) {
                    self._signResolvers.splice(idx, 1);
                    if (entry.timer) clearTimeout(entry.timer);
                    if (self.isProcessing) self.showFallbackModal();
                    entry.resolve(self.pendingEvent || event);
                }
            });

        return promise;
    };

    /**
     * Request sovereign Ed25519 signature over a canonical governance ballot
     * (OMNI_SIGN_REQUEST / POLY_V2). Uses a 60s (60000ms) response timeout by
     * default so users reviewing the interactive ballot prompt in iyou_home do
     * not time out mid-read.
     */
    TauriBridgeClient.prototype.omniSignRequest = function (params, options) {
        params = params || {};
        var self = this;
        var protocol = params.protocol || "POLY_V2";
        var pollId = String(params.poll_id || params.pollId || "");
        var optionId = String(params.option_id || params.optionId || "");
        var timestamp = params.timestamp || Math.floor(Date.now() / 1000);
        var profileId = params.profile_id || params.profileId || null;
        var reqId = params.req_id || params.request_id || uuidv4();
        var timeoutMs = (options && typeof options.timeoutMs === "number" && options.timeoutMs > 0)
            ? options.timeoutMs
            : ((typeof params.timeoutMs === "number" && params.timeoutMs > 0)
                ? params.timeoutMs
                : OMNI_SIGN_TIMEOUT_MS);

        var payload = Object.assign(
            {},
            (params.payload && typeof params.payload === "object") ? params.payload : {},
            {
                poll_id: pollId,
                option_id: optionId,
                timestamp: timestamp
            }
        );

        var requestFrame = {
            type: "OMNI_SIGN_REQUEST",
            protocol: protocol,
            poll_id: pollId,
            option_id: optionId,
            timestamp: timestamp,
            profile_id: profileId,
            req_id: reqId,
            payload: payload
        };

        return new Promise(function (resolve, reject) {
            self._omniSignResolvers = self._omniSignResolvers || [];
            var entry = {
                resolve: resolve,
                reject: reject,
                timer: null,
                reqId: reqId,
                timeoutMs: timeoutMs
            };
            entry.timer = setTimeout(function () {
                var idx = self._omniSignResolvers.indexOf(entry);
                if (idx !== -1) {
                    self._omniSignResolvers.splice(idx, 1);
                    reject(new Error("Enclave bridge OMNI_SIGN_REQUEST timed out."));
                }
            }, timeoutMs);
            self._omniSignResolvers.push(entry);

            if (self.isNativeBridgeAvailable()) {
                self._sendNativeRequest(requestFrame).catch(function (err) {
                    var idx = self._omniSignResolvers.indexOf(entry);
                    if (idx !== -1) self._omniSignResolvers.splice(idx, 1);
                    if (entry.timer) clearTimeout(entry.timer);
                    reject(err);
                });
                return;
            }

            self._whenSocketOpen(SOCKET_OPEN_TIMEOUT)
                .then(function (socket) {
                    try {
                        socket.send(JSON.stringify(requestFrame));
                    } catch (err) {
                        var idx = self._omniSignResolvers.indexOf(entry);
                        if (idx !== -1) self._omniSignResolvers.splice(idx, 1);
                        if (entry.timer) clearTimeout(entry.timer);
                        reject(err);
                    }
                })
                .catch(function (err) {
                    var idx = self._omniSignResolvers.indexOf(entry);
                    if (idx !== -1) self._omniSignResolvers.splice(idx, 1);
                    if (entry.timer) clearTimeout(entry.timer);
                    reject(err);
                });
        });
    };

    /**
     * Request an OIDC/VP challenge signature (`type: "sign"`) over the active
     * enclave transport (iyou_mobile native bridge or :9001 WebSocket).
     */
    TauriBridgeClient.prototype.signChallenge = function (challenge, options) {
        options = options || {};
        var self = this;
        var reqId = options.req_id || options.request_id || uuidv4();
        var timeoutMs = (typeof options.timeoutMs === "number" && options.timeoutMs > 0)
            ? options.timeoutMs
            : OMNI_SIGN_TIMEOUT_MS;
        var requestFrame = Object.assign(
            {},
            (options.extra && typeof options.extra === "object") ? options.extra : {},
            {
                type: "sign",
                challenge: String(challenge || ""),
                req_id: reqId
            }
        );

        return new Promise(function (resolve, reject) {
            self._signChallengeResolvers = self._signChallengeResolvers || [];
            var entry = { resolve: resolve, reject: reject, timer: null, reqId: reqId };
            entry.timer = setTimeout(function () {
                var idx = self._signChallengeResolvers.indexOf(entry);
                if (idx !== -1) {
                    self._signChallengeResolvers.splice(idx, 1);
                    reject(new Error("Enclave bridge sign request timed out."));
                }
            }, timeoutMs);
            self._signChallengeResolvers.push(entry);

            if (self.isNativeBridgeAvailable()) {
                self._sendNativeRequest(requestFrame).catch(function (err) {
                    var idx = self._signChallengeResolvers.indexOf(entry);
                    if (idx !== -1) self._signChallengeResolvers.splice(idx, 1);
                    if (entry.timer) clearTimeout(entry.timer);
                    reject(err);
                });
                return;
            }

            self._whenSocketOpen(SOCKET_OPEN_TIMEOUT)
                .then(function (socket) {
                    try {
                        socket.send(JSON.stringify(requestFrame));
                    } catch (err) {
                        var idx = self._signChallengeResolvers.indexOf(entry);
                        if (idx !== -1) self._signChallengeResolvers.splice(idx, 1);
                        if (entry.timer) clearTimeout(entry.timer);
                        reject(err);
                    }
                })
                .catch(function (err) {
                    var idx = self._signChallengeResolvers.indexOf(entry);
                    if (idx !== -1) self._signChallengeResolvers.splice(idx, 1);
                    if (entry.timer) clearTimeout(entry.timer);
                    reject(err);
                });
        });
    };

    /**
     * Request a selective-disclosure Verifiable Presentation
     * (`POLY_CREDENTIAL_REQUEST` -> `POLY_CREDENTIAL_PRESENTATION`) via the
     * active enclave transport (iyou_mobile native bridge or :9001 WebSocket).
     */
    TauriBridgeClient.prototype.requestPolyCredential = function (params, options) {
        params = params || {};
        options = options || {};
        var self = this;
        var reqId = params.req_id || options.req_id || uuidv4();
        var timeoutMs = (typeof options.timeoutMs === "number" && options.timeoutMs > 0)
            ? options.timeoutMs
            : OMNI_SIGN_TIMEOUT_MS;
        var requestFrame = Object.assign({}, params, {
            type: "POLY_CREDENTIAL_REQUEST",
            req_id: reqId
        });

        return new Promise(function (resolve, reject) {
            self._polyCredentialResolvers = self._polyCredentialResolvers || [];
            var entry = { resolve: resolve, reject: reject, timer: null, reqId: reqId };
            entry.timer = setTimeout(function () {
                var idx = self._polyCredentialResolvers.indexOf(entry);
                if (idx !== -1) {
                    self._polyCredentialResolvers.splice(idx, 1);
                    reject(new Error("Enclave bridge POLY_CREDENTIAL_REQUEST timed out."));
                }
            }, timeoutMs);
            self._polyCredentialResolvers.push(entry);

            if (self.isNativeBridgeAvailable()) {
                self._sendNativeRequest(requestFrame).catch(function (err) {
                    var idx = self._polyCredentialResolvers.indexOf(entry);
                    if (idx !== -1) self._polyCredentialResolvers.splice(idx, 1);
                    if (entry.timer) clearTimeout(entry.timer);
                    reject(err);
                });
                return;
            }

            self._whenSocketOpen(SOCKET_OPEN_TIMEOUT)
                .then(function (socket) {
                    try {
                        socket.send(JSON.stringify(requestFrame));
                    } catch (err) {
                        var idx = self._polyCredentialResolvers.indexOf(entry);
                        if (idx !== -1) self._polyCredentialResolvers.splice(idx, 1);
                        if (entry.timer) clearTimeout(entry.timer);
                        reject(err);
                    }
                })
                .catch(function (err) {
                    var idx = self._polyCredentialResolvers.indexOf(entry);
                    if (idx !== -1) self._polyCredentialResolvers.splice(idx, 1);
                    if (entry.timer) clearTimeout(entry.timer);
                    reject(err);
                });
        });
    };

    /**
     * Switch the active persona on the connected enclave (`set_active_profile`),
     * routing through `window.__IYOU_NATIVE_BRIDGE__` when present or :9001
     * WebSocket otherwise.
     */
    TauriBridgeClient.prototype.setActiveProfile = function (profileId) {
        var payload = {
            type: "set_active_profile",
            profile_id: profileId
        };
        if (this.isNativeBridgeAvailable()) {
            return this._sendNativeRequest(payload);
        }
        var socket = (typeof window !== "undefined" && window.activeFeedSocket) || this.socket;
        if (!socket || (typeof WebSocket !== "undefined" && socket.readyState !== WebSocket.OPEN)) {
            return Promise.reject(new Error("Bridge socket not connected."));
        }
        socket.send(JSON.stringify(payload));
        return Promise.resolve({ dispatched: true, profile_id: profileId });
    };

    /**
     * Unified bridge RPC entrypoint supporting native mobile WebView injection
     * (`window.__IYOU_NATIVE_BRIDGE__.request`) and desktop :9001 WebSocket.
     */
    TauriBridgeClient.prototype.request = function (payload, options) {
        if (!payload || typeof payload !== "object") {
            return Promise.reject(new Error("Bridge request payload must be an object"));
        }
        var type = String(payload.type || "");
        if (this.isNativeBridgeAvailable()) {
            if (type === "sign_event" && payload.event) {
                return this.signEvent(payload.event, options);
            }
            if (type === "OMNI_SIGN_REQUEST") {
                return this.omniSignRequest(payload, options);
            }
            if (type === "sign") {
                return this.signChallenge(payload.challenge, Object.assign({}, options, { req_id: payload.req_id, extra: payload }));
            }
            if (type === "POLY_CREDENTIAL_REQUEST") {
                return this.requestPolyCredential(payload, options);
            }
            if (type === "NIP04_ENCRYPT") {
                return this._sendNativeRequest(payload, { skipDispatch: true });
            }
            if (type === "NIP04_DECRYPT") {
                return this._sendNativeRequest(payload, { skipDispatch: true });
            }
            return this._sendNativeRequest(payload, options);
        }
        if (type === "sign_event" && payload.event) return this.signEvent(payload.event, options);
        if (type === "OMNI_SIGN_REQUEST") return this.omniSignRequest(payload, options);
        if (type === "sign") return this.signChallenge(payload.challenge, Object.assign({}, options, { req_id: payload.req_id, extra: payload }));
        if (type === "POLY_CREDENTIAL_REQUEST") return this.requestPolyCredential(payload, options);
        if (type === "set_active_profile") return this.setActiveProfile(payload.profile_id);
        return this._whenSocketOpen(SOCKET_OPEN_TIMEOUT).then(function (socket) {
            socket.send(JSON.stringify(payload));
            return { dispatched: true, type: type };
        });
    };

    /**
     * Sign an unsigned Nostr event via the active enclave bridge (:9001 or
     * `window.__IYOU_NATIVE_BRIDGE__`), or fall back to an `iyouauth://sign-event`
     * deep link so `iyou_mobile` can sign with biometrics, broadcast to
     * `wss://relay.iyou.me`, and return to the current page.
     */
    TauriBridgeClient.prototype.signEventWithFallback = function (unsignedEvent, options) {
        options = options || {};
        if (!unsignedEvent || typeof unsignedEvent !== "object") {
            return Promise.reject(new Error("unsignedEvent must be an object"));
        }
        var createdAt = (typeof unsignedEvent.created_at === "number" && unsignedEvent.created_at > 0)
            ? Math.floor(unsignedEvent.created_at)
            : Math.floor(Date.now() / 1000);
        var canonicalUnsigned = {
            kind: (typeof unsignedEvent.kind === "number") ? unsignedEvent.kind : 1,
            created_at: createdAt,
            tags: Array.isArray(unsignedEvent.tags) ? unsignedEvent.tags : [],
            content: (unsignedEvent.content !== undefined && unsignedEvent.content !== null)
                ? String(unsignedEvent.content)
                : ""
        };

        if (this.isBridgeConnected()) {
            var bridgeEvent = Object.assign({}, unsignedEvent, {
                kind: canonicalUnsigned.kind,
                created_at: canonicalUnsigned.created_at,
                tags: canonicalUnsigned.tags,
                content: canonicalUnsigned.content
            });
            return this.signEvent(bridgeEvent, options);
        }

        var encodedEvent = base64UrlEncodeUtf8(JSON.stringify(canonicalUnsigned));
        var returnUrl = options.returnUrl ||
            (typeof window !== "undefined" && window.location && window.location.href) ||
            "";
        var deepLink = "iyouauth://sign-event?event=" + encodedEvent +
            "&return_url=" + encodeURIComponent(returnUrl);

        if (typeof options.navigate === "function") {
            options.navigate(deepLink);
        } else if (typeof window !== "undefined" && window.location) {
            window.location.href = deepLink;
        }

        return Promise.resolve({
            handedOff: true,
            transport: "deep_link",
            deepLink: deepLink,
            event: canonicalUnsigned
        });
    };

    // ---------- NIP-04 End-to-End DM Cryptography ----------
    //
    // Primary path: the iyou_home enclave bridge performs real NIP-04
    // encryption/decryption (secp256k1 ECDH + AES-256-CBC). Frames are
    // correlated by peer pubkey, mirroring the sign_event/list_profiles
    // request pattern. When the bridge is offline, Web Crypto helpers fall
    // back to a per-conversation session cipher so offline DMs stay readable.

    TauriBridgeClient.prototype.nip04Encrypt = function (recipientPubkeyHex, plaintext) {
        var self = this;
        var peerHex = String(recipientPubkeyHex || "").toLowerCase();
        plaintext = String(plaintext == null ? "" : plaintext);
        if (!isHex64(peerHex) || !plaintext) {
            return Promise.reject(new Error("NIP-04 encrypt requires a valid 64-char peer pubkey and a message"));
        }
        if (this.isNativeBridgeAvailable()) {
            return this._sendNativeRequest({ type: "NIP04_ENCRYPT", peer_pubkey: peerHex, content: plaintext }, { skipDispatch: true })
                .then(function (msg) {
                    if (msg && (msg.encrypted_payload || msg.ciphertext)) {
                        return msg.encrypted_payload || msg.ciphertext;
                    }
                    throw new Error("Native NIP-04 response missing encrypted_payload");
                })
                .catch(function () {
                    return nip04WebCryptoEncrypt(peerHex, plaintext);
                });
        }
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            return this._nip04BridgeRequest("NIP04_ENCRYPT", "NIP04_ENCRYPT_RESPONSE", peerHex, plaintext)
                .then(function (msg) {
                    if (msg.encrypted_payload) return msg.encrypted_payload;
                    throw new Error("NIP-04 response missing encrypted_payload");
                })
                .catch(function () {
                    return nip04WebCryptoEncrypt(peerHex, plaintext);
                });
        }
        return nip04WebCryptoEncrypt(peerHex, plaintext);
    };

    TauriBridgeClient.prototype.nip04Decrypt = function (senderPubkeyHex, encryptedPayload) {
        var self = this;
        var senderHex = String(senderPubkeyHex || "").toLowerCase();
        if (!isHex64(senderHex) || !encryptedPayload) {
            return Promise.reject(new Error("NIP-04 decrypt requires a valid 64-char sender pubkey and a payload"));
        }
        var gracefulFallback = "[Encrypted Message — Open Enclave to Decrypt]";
        if (this.isNativeBridgeAvailable()) {
            return this._sendNativeRequest({ type: "NIP04_DECRYPT", peer_pubkey: senderHex, content: encryptedPayload }, { skipDispatch: true })
                .then(function (msg) {
                    return (msg && (msg.plaintext || msg.payload || msg.content)) || gracefulFallback;
                })
                .catch(function () {
                    return nip04WebCryptoDecrypt(senderHex, encryptedPayload).catch(function () {
                        return gracefulFallback;
                    });
                });
        }
        if (this.socket && this.socket.readyState === WebSocket.OPEN) {
            return this._nip04BridgeRequest("NIP04_DECRYPT", "NIP04_DECRYPT_RESPONSE", senderHex, encryptedPayload)
                .then(function (msg) {
                    return msg.plaintext || msg.payload || msg.content || gracefulFallback;
                })
                .catch(function () {
                    return nip04WebCryptoDecrypt(senderHex, encryptedPayload).catch(function () {
                        return gracefulFallback;
                    });
                });
        }
        return nip04WebCryptoDecrypt(senderHex, encryptedPayload).catch(function () {
            return gracefulFallback;
        });
    };

    TauriBridgeClient.prototype._nip04BridgeRequest = function (frameType, responseType, peerHex, content) {
        var self = this;
        var frame = { type: frameType, peer_pubkey: peerHex, content: content };
        return new Promise(function (resolve, reject) {
            function awaitResponse(event) {
                var msg = null;
                try { msg = JSON.parse(event.data); } catch (err) { return; }
                if (msg && msg.type === responseType && String(msg.peer_pubkey || "").toLowerCase() === peerHex) {
                    cleanup();
                    resolve(msg);
                }
            }
            function cleanup() {
                clearTimeout(deadline);
                try { self.socket.removeEventListener("message", awaitResponse); } catch (err) {}
            }
            var deadline = setTimeout(function () {
                cleanup();
                reject(new Error("NIP-04 bridge request timed out"));
            }, SOCKET_OPEN_TIMEOUT);
            try { self.socket.addEventListener("message", awaitResponse); } catch (err) {
                cleanup();
                reject(err);
                return;
            }
            try {
                self.socket.send(JSON.stringify(frame));
            } catch (err) {
                cleanup();
                reject(err);
            }
        });
    };

    TauriBridgeClient.prototype.getEffectivePubkey = async function () {
        var bridgePk = window.activeProfile ? (window.activeProfile.nostr_pubkey_hex || window.activeProfile.pubkey_hex || window.activeProfile.pubkey) : null;
        var templatePk = (typeof window.userPubkey !== "undefined" && window.userPubkey) ? window.userPubkey : null;
        var pk = (bridgePk && bridgePk.length === 64) ? bridgePk : templatePk;
        if (!pk || pk.length !== 64 || !/^[a-fA-F0-9]{64}$/.test(pk)) {
            throw new Error("Identity Synchronization Required: No valid secp256k1 pubkey found");
        }
        return pk.toLowerCase();
    };

    TauriBridgeClient.prototype.broadcastToRelays = function (signedEvent, relayList, onDone) {
        var depCtx = (typeof window !== "undefined" && window.DEPENDENT_CONTEXT) ? window.DEPENDENT_CONTEXT : null;
        if (depCtx && depCtx.is_dependent && String(depCtx.bracket || "").toUpperCase() === "U14") {
            if (signedEvent && (signedEvent.kind === 0 || signedEvent.kind === 1)) {
                var filterLocal = function (list) {
                    return (list || []).filter(function (r) {
                        var n = String(r).toLowerCase();
                        return n.indexOf("127.0.0.1") !== -1 || n.indexOf("localhost") !== -1;
                    });
                };
                relayList = filterLocal(relayList || getRelays());
            }
        }

        if (typeof window !== "undefined" && window.relayPool && typeof window.relayPool.broadcast === "function") {
            window.relayPool.broadcast(signedEvent, relayList).then(function (res) {
                if (res.localSuccess) showSovereignToast("Sovereign Copy Saved.");
                if (onDone) {
                    onDone(res.localSuccess, res.globalSuccess);
                }
            }).catch(function () {
                if (onDone) onDone(false, false);
            });
            return;
        }

        var relays = relayList || getRelays();
        var remaining = relays.length;
        var localRelaySuccess = false;
        var anyGlobalSuccess = false;

        function checkDone() {
            if (remaining > 0) return;
            if (localRelaySuccess) showSovereignToast("Sovereign Copy Saved.");
            if (onDone) {
                onDone(localRelaySuccess, anyGlobalSuccess);
            }
        }

        relays.forEach(function (relayUrl) {
            var isLocal = relayUrl.indexOf("127.0.0.1:9003") !== -1 || relayUrl.indexOf("localhost:9003") !== -1;
            var finished = false;
            var done = function () {
                if (finished) return;
                finished = true;
                remaining--;
                checkDone();
            };

            try {
                var ws = new WebSocket(relayUrl);
                ws.onopen = function () { ws.send(JSON.stringify(["EVENT", signedEvent])); };
                ws.onmessage = function (event) {
                    try {
                        var msg = JSON.parse(event.data);
                        if (msg[0] === "OK") {
                            if (isLocal) localRelaySuccess = true;
                            else anyGlobalSuccess = true;
                        }
                    } catch (e) { /* ignore */ }
                    try { ws.close(); } catch (e) { /* ignore */ }
                    done();
                };
                ws.onerror = function () { done(); };
                ws.onclose = function () { done(); };
                setTimeout(function () { try { ws.close(); } catch (e) { /* ignore */ } done(); }, RELAY_BROADCAST_TIMEOUT);
            } catch (err) {
                done();
            }
        });
    };

    TauriBridgeClient.prototype.showFallbackModal = function () {
        var event = this.pendingEvent;
        if (!event) return;
        var modal = document.getElementById("fallbackModal");
        var unsignedField = document.getElementById("fallbackUnsigned");
        var signedField = document.getElementById("fallbackSigned");
        if (!modal || !unsignedField) return;
        unsignedField.value = JSON.stringify(event, null, 2);
        if (signedField) signedField.value = "";
        this.pendingSignedPayload = event;
        modal.classList.remove("hidden");
    };

    TauriBridgeClient.prototype.closeFallbackModal = function () {
        var modal = document.getElementById("fallbackModal");
        if (modal) modal.classList.add("hidden");
        this.pendingSignedPayload = null;
    };

    TauriBridgeClient.prototype.submitSignedEvent = function () {
        var signedField = document.getElementById("fallbackSigned");
        if (!signedField) return;
        var raw = signedField.value.trim();
        if (!raw) {
            showToast("Paste a signed event JSON first.", true);
            return;
        }
        var signedEvent;
        try {
            signedEvent = JSON.parse(raw);
        } catch (e) {
            showToast("Invalid JSON. Please check the signed event.", true);
            return;
        }
        if (!signedEvent.id || !signedEvent.sig) {
            showToast("Signed event must contain 'id' and 'sig' fields.", true);
            return;
        }
        this.closeFallbackModal();
        this.pendingEvent = signedEvent;
        if (this._onMessage) {
            this._onMessage(signedEvent, signedEvent);
        }
    };

    TauriBridgeClient.prototype._resetProcessing = function () {
        this.isProcessing = false;
        this.pendingEvent = null;
        var btnText = document.getElementById("profileBtnText");
        var btnLoading = document.getElementById("profileBtnLoading");
        var saveBtn = document.getElementById("profileSaveBtn");
        if (btnText) btnText.classList.remove("hidden");
        if (btnLoading) btnLoading.classList.add("hidden");
        if (saveBtn) saveBtn.disabled = false;
    };

    TauriBridgeClient.prototype.resetPostState = function () {
        this.isProcessing = false;
        this.pendingEvent = null;
        this.pendingVote = null;
        this.pendingPoll = false;
        if (typeof window.pendingReply !== "undefined") window.pendingReply = null;

        var btn = document.getElementById("postButton");
        var textSpan = document.getElementById("postButtonText");
        var loadingSpan = document.getElementById("postButtonLoading");
        if (btn) btn.disabled = false;
        if (textSpan) textSpan.classList.remove("hidden");
        if (loadingSpan) loadingSpan.classList.add("hidden");

        var pubBtn = document.getElementById("publishPollBtn");
        if (pubBtn) { pubBtn.disabled = false; pubBtn.textContent = "Publish Poll"; }
    };

    // ---------- Tab Switching ----------

    function switchTab(tabName) {
        var validTabs = ["profile", "deck", "settings", "account"];
        if (validTabs.indexOf(tabName) === -1) tabName = "profile";

        document.querySelectorAll(".tab-panel").forEach(function (panel) {
            panel.classList.toggle("hidden", panel.id !== ("tab-" + tabName));
        });

        document.querySelectorAll(".tab-btn").forEach(function (btn) {
            var isActive = btn.dataset.tab === tabName;
            btn.classList.toggle("border-violet-600", isActive);
            btn.classList.toggle("text-violet-600", isActive);
            btn.classList.toggle("dark:text-violet-400", isActive);
            btn.classList.toggle("font-bold", isActive);
            btn.classList.toggle("border-transparent", !isActive);
            btn.classList.toggle("text-slate-500", !isActive);
        });

        if (window.history && window.history.replaceState) {
            window.history.replaceState(null, null, "#" + tabName);
        } else {
            window.location.hash = "#" + tabName;
        }
        try {
            localStorage.setItem(OMNI_DASHBOARD_TAB_KEY, tabName);
        } catch (e) { /* ignore */ }
    }

    // ---------- Persona Switcher API ----------
    // Note: _persona_enclave.html is the sole owner of window.togglePersonaDropdown
    // and document click-outside dismissal (RFC-007 §6).

    window.switchPersona = function (profileId) {
        var client = window.bridgeClient;
        if (client && client.isNativeBridgeAvailable()) {
            client.setActiveProfile(profileId).catch(function (err) {
                console.warn("Native bridge persona switch failed:", err);
                showToast("Persona switch failed in mobile enclave.", true);
            });
            var nativeDropdown = document.getElementById('persona-switcher-dropdown');
            if (nativeDropdown) nativeDropdown.classList.add('hidden');
            var nativeBtn = document.getElementById('persona-switcher-btn');
            if (nativeBtn) nativeBtn.setAttribute('aria-expanded', 'false');
            return;
        }
        var socket = window.activeFeedSocket || (client && client.socket);
        if (!socket || (typeof WebSocket !== "undefined" && socket.readyState !== WebSocket.OPEN)) {
            console.warn('Bridge socket not connected');
            showToast("Bridge socket not connected.", true);
            return;
        }
        socket.send(JSON.stringify({
            type: "set_active_profile",
            profile_id: profileId
        }));
        var dropdown = document.getElementById('persona-switcher-dropdown');
        if (dropdown) dropdown.classList.add('hidden');
        var btn = document.getElementById('persona-switcher-btn');
        if (btn) btn.setAttribute('aria-expanded', 'false');
    };

    window.copyRemoteSessionDid = function (btnEl) {
        var did = (btnEl && typeof btnEl.getAttribute === "function" && btnEl.getAttribute("data-copy-did")) || "";
        if (!did && window.bridgeClient) {
            did = window.bridgeClient._readSessionIdentityFromDOM().did || "";
        }
        if (!did) {
            if (typeof window.copyPersonaDid === "function") window.copyPersonaDid();
            return;
        }
        var origLabel = btnEl ? (btnEl.getAttribute("data-orig-label") || btnEl.textContent.trim()) : "Copy DID";
        if (btnEl && !btnEl.getAttribute("data-orig-label")) {
            btnEl.setAttribute("data-orig-label", origLabel);
        }
        var flash = function () {
            if (!btnEl) return;
            btnEl.textContent = "Copied";
            setTimeout(function () { btnEl.textContent = origLabel || "Copy DID"; }, 1500);
        };
        if (typeof navigator !== "undefined" && navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
            navigator.clipboard.writeText(did).then(flash).catch(function () {});
            return;
        }
        try {
            var scratch = document.createElement("textarea");
            scratch.value = did;
            scratch.style.position = "fixed";
            scratch.style.opacity = "0";
            document.body.appendChild(scratch);
            scratch.select();
            document.execCommand("copy");
            document.body.removeChild(scratch);
            flash();
        } catch (e) { /* clipboard unavailable */ }
    };

    window.iyouSwitchPersonaInMobile = function (btnEl, options) {
        if (!window.bridgeClient) return Promise.reject(new Error("bridgeClient unavailable"));
        return window.bridgeClient.launchMobilePersonaSwitch(btnEl, options);
    };

    window.iyouSignEventWithFallback = function (unsignedEvent, options) {
        if (!window.bridgeClient) return Promise.reject(new Error("bridgeClient unavailable"));
        return window.bridgeClient.signEventWithFallback(unsignedEvent, options);
    };

    TauriBridgeClient.prototype.hexToNpub = hexToNpub;
    TauriBridgeClient.prototype.base64UrlEncodeUtf8 = base64UrlEncodeUtf8;

    // ---------- Public API ----------

    window.omniHexToNpub = hexToNpub;
    window.bridgeClient = new TauriBridgeClient();
    window.tauriBridge = window.bridgeClient;
    window.bridgeClient.hydrateCachedPersona();
    if (window.bridgeClient.isNativeBridgeAvailable()) {
        window.bridgeClient.connect();
    }
    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', function () {
            if (window.bridgeClient) {
                window.bridgeClient.hydrateCachedPersona();
                if (window.bridgeClient.isNativeBridgeAvailable()) {
                    window.bridgeClient.connect();
                }
            }
        });
    }
    window.escapeHtml = escapeHtml;
    window.escapeAttr = escapeAttr;
    window.getCookie = getCookie;
    window.getCsrfToken = getCsrfToken;
    window.getRelays = getRelays;
    window.setRelays = setRelays;
    window.showToast = window.showToast || showToast;
    window.showSovereignToast = showSovereignToast;
    window.switchTab = switchTab;
    window.uuidv4 = uuidv4;
})();
