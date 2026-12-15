#!/usr/bin/env python3
"""
DocPulse — plans, subscriptions, license keys and checkout (Python stdlib only).

One small module that answers three questions the server keeps asking:

    billing.plan(workspace)          -> "free" | "pro" | "showcase"
    billing.is_pro(workspace)        -> may this workspace use Pro features?
    billing.upgrade_reason(...)      -> what to tell a Free workspace that hit the cap

It is fed by the payment provider's webhooks (`apply_paddle_event`,
`apply_lemonsqueezy_event`), both signature-checked before anything is stored.
Nothing here talks to a payment provider on its own except `create_checkout`,
which is the only outbound call and only runs when an API key is configured.

State (subscriptions, workspace bindings, license secret) is written as JSON to
`$DOCPULSE_DATA_DIR/billing.json`, atomically, on every change, so a restart
does not hand a paying customer back to Free.

License keys
------------
Merchant-of-record platforms do not always issue their own keys, so DocPulse
issues its own: `DP-XXXXX-XXXXX-XXXXX`, derived with HMAC-SHA256 from the
subscription id and a secret that is generated once and then persisted. Same
subscription -> same key, forever, on every host. A key can be activated on
`LICENSE_SEATS` workspaces (a desktop and a laptop); a third returns a clear
"all seats used" error instead of silently breaking the first two.

Providers
---------
`creem`          Creem — `creem-signature: <hex>`, HMAC-SHA256 of the raw body.
                 Events: checkout.completed, subscription.active/paid/canceled/
                 expired/…. `metadata.workspace` set at checkout comes back on the
                 subscription, so Pro turns on by itself. Chosen provider: the
                 lowest take rate (3.9% + $0.40), Korea payouts, individuals.
`paddle`         Paddle Billing — `Paddle-Signature: ts=…;h1=…`, HMAC-SHA256 over
                 `"{ts}:{raw_body}"`. Events: subscription.*, transaction.*.
                 Kept as a second route: same `custom_data.workspace` idea.
`lemonsqueezy`   kept for stores that already exist there (`X-Signature`, hex
                 HMAC-SHA256 of the raw body). New stores cannot sign up any more.
"""

import base64
import calendar
import datetime as dt
import hashlib
import hmac
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request

FREE_LINKS = 3          # tracked links on the Free plan
LICENSE_SEATS = 2       # workspaces one license may activate (desktop + laptop)
PAST_DUE_GRACE = 3 * 86400
SIGNATURE_TOLERANCE = 300  # seconds of clock skew accepted on a Paddle signature

DEMO_WORKSPACE = "demo"    # the public showcase; unlimited, never billed
PRO = "pro"
FREE = "free"

KEY_RE = re.compile(r"^DP-[A-Z0-9]{4,6}-[A-Z0-9]{4,6}-[A-Z0-9]{4,6}$")
WS_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{3,39}$")

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # Crockford-ish: no I, O, 0, 1


def _now():
    return time.time()


def _iso(ts):
    if not ts:
        return None
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


def _parse(iso):
    if not iso:
        return None
    text = str(iso).replace("+00:00", "Z").strip()
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ"):
        try:
            return calendar.timegm(time.strptime(text, fmt))
        except Exception:
            continue
    try:
        return dt.datetime.fromisoformat(text).timestamp()
    except Exception:
        return None


class Billing:
    def __init__(self, data_dir):
        self.lock = threading.RLock()
        self.data_dir = data_dir
        self.path = os.path.join(data_dir, "billing.json") if data_dir else None
        self.subs = {}        # sub id -> record
        self.bindings = {}    # workspace -> {"key", "subId", "at"}
        self.grants = []      # manual comps issued through the admin endpoint
        self.seen = []        # recent webhook event ids (idempotency)
        self.secret = os.environ.get("DOCPULSE_LICENSE_SECRET") or ""
        self._load()
        if not self.secret:
            self.secret = self._load_or_make_secret()

    # -- secrets -------------------------------------------------------------
    def _load_or_make_secret(self):
        with self.lock:
            if self._data.get("license_secret"):
                return self._data["license_secret"]
        secret = base64.urlsafe_b64encode(os.urandom(24)).decode().rstrip("=")
        with self.lock:
            self._data["license_secret"] = secret
            self._save()
        return secret

    # -- persistence ---------------------------------------------------------
    _data = {}

    def _load(self):
        self._data = {}
        if not self.path or not os.path.isfile(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                self._data = json.load(f) or {}
        except Exception as e:  # a corrupt file must not stop the server
            print("  billing: could not read %s (%s) — starting empty" % (self.path, e))
            self._data = {}
        self.subs = self._data.get("subscriptions") or {}
        self.bindings = self._data.get("bindings") or {}
        self.grants = self._data.get("grants") or []
        self.secret = self._data.get("license_secret") or self.secret

    def _save(self):
        if not self.path:
            return
        self._data["subscriptions"] = self.subs
        self._data["bindings"] = self.bindings
        self._data["grants"] = self.grants
        self._data["license_secret"] = self.secret
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=1, sort_keys=True)
            os.replace(tmp, self.path)
        except Exception as e:
            print("  billing: could not write %s (%s)" % (self.path, e))

    # -- license keys --------------------------------------------------------
    def key_for(self, sub_id):
        digest = hmac.new(self.secret.encode(), ("docpulse:" + sub_id).encode(),
                          hashlib.sha256).digest()
        chars = "".join(_ALPHABET[b % len(_ALPHABET)] for b in digest[:15])
        return "DP-%s-%s-%s" % (chars[0:5], chars[5:10], chars[10:15])

    def sub_for_key(self, key):
        key = (key or "").strip().upper()
        if not KEY_RE.match(key):
            return None
        for sub in self.subs.values():
            if self.key_for(sub["id"]) == key:
                return sub
        return None

    def _sub_for_ws(self, ws):
        bind = self.bindings.get(ws)
        if not bind:
            return None
        sub = self.subs.get(bind.get("subId"))
        return sub

    # -- entitlement ---------------------------------------------------------
    def entitled(self, sub):
        if not sub:
            return False
        status = sub.get("status")
        if status in ("active", "trialing"):
            return True
        if status == "past_due":
            return _now() - (sub.get("statusUpdatedAt") or 0) < PAST_DUE_GRACE
        if status in ("canceled", "paused", "expired"):
            end = _parse(sub.get("endsAt")) or _parse(sub.get("renewsAt"))
            return bool(end and end > _now())
        return False

    def plan(self, ws):
        """'showcase' for the public demo, 'pro' for a paying workspace, else 'free'."""
        if ws == DEMO_WORKSPACE:
            return "showcase"
        with self.lock:
            if any(g.get("workspace") == ws and (g.get("untilTs") or 0) > _now()
                   for g in self.grants):
                return PRO
            sub = self._sub_for_ws(ws)
        return PRO if self.entitled(sub) else FREE

    def is_pro(self, ws):
        return self.plan(ws) in (PRO, "showcase")

    # -- records -------------------------------------------------------------
    def _upsert(self, sub):
        with self.lock:
            cur = self.subs.get(sub["id"]) or {}
            if cur.get("status") != sub.get("status"):
                sub["statusUpdatedAt"] = _now()
            elif cur.get("statusUpdatedAt"):
                sub["statusUpdatedAt"] = cur["statusUpdatedAt"]
            merged = {**cur, **{k: v for k, v in sub.items() if v is not None}}
            merged["updatedAt"] = _iso(_now())
            if cur.get("key"):
                merged["key"] = cur["key"]
            merged.setdefault("key", self.key_for(merged["id"]))
            self.subs[merged["id"]] = merged
            ws = (merged.get("customData") or {}).get("workspace")
            if ws and self.entitled(merged) and ws != DEMO_WORKSPACE:
                bound = self.bindings.get(ws)
                # a new or renewed subscription takes the workspace over; an old
                # binding is only kept while its own subscription still entitles it
                if (not bound or bound.get("subId") == merged["id"]
                        or not self.entitled(self.subs.get(bound.get("subId")))):
                    self.bindings[ws] = {"key": merged["key"], "subId": merged["id"],
                                         "at": _iso(_now()), "via": "checkout"}
            self._save()
            return merged

    def _seen(self, event_id):
        with self.lock:
            if event_id and event_id in self.seen:
                return True
            if event_id:
                self.seen = (self.seen + [event_id])[-400:]
            return False

    # -- webhooks ------------------------------------------------------------
    def apply_paddle_event(self, event, raw=b"", secret=None):
        """Verify + apply one Paddle Billing webhook. Returns (ok, detail)."""
        secret = secret or os.environ.get("PADDLE_WEBHOOK_SECRET") or ""
        if not secret:
            return False, "no_webhook_secret"
        if not verify_paddle_signature(raw, event.get("_signature", ""), secret):
            return False, "bad_signature"
        etype = (event.get("event_type") or "").strip()
        data = event.get("data") or {}
        eid = event.get("event_id") or ""
        if self._seen(eid):
            return True, "duplicate"
        if etype.startswith("subscription.") and data.get("id"):
            self._upsert({
                "id": data.get("id"),
                "provider": "paddle",
                "status": data.get("status"),
                "customerId": data.get("customer_id"),
                "email": (data.get("customer") or {}).get("email")
                         or (data.get("billing_details") or {}).get("email"),
                "productId": ((data.get("items") or [{}])[0].get("price") or {}).get("product_id"),
                "priceId": ((data.get("items") or [{}])[0].get("price") or {}).get("id"),
                "quantity": (data.get("items") or [{}])[0].get("quantity"),
                "customData": data.get("custom_data") or {},
                "renewsAt": (data.get("current_billing_period") or {}).get("ends_at"),
                "endsAt": (data.get("current_billing_period") or {}).get("ends_at"),
                "cancelAt": (data.get("scheduled_change") or {}).get("effective_at"),
                "updateUrl": (data.get("management_urls") or {}).get("update_payment_method"),
                "cancelUrl": (data.get("management_urls") or {}).get("cancel"),
                "startedAt": data.get("started_at") or data.get("created_at"),
                "providerEvent": etype,
            })
            return True, "subscription"
        if etype in ("transaction.payment_failed", "transaction.completed"):
            sub_id = (data.get("subscription_id") or "")
            sub = self.subs.get(sub_id)
            if sub:
                if etype.endswith("payment_failed"):
                    self._upsert({**sub, "status": "past_due", "providerEvent": etype})
                elif sub.get("status") == "past_due":
                    self._upsert({**sub, "status": "active", "providerEvent": etype})
                return True, "transaction"
            return True, "ignored"
        return True, "ignored"

    def apply_creem_event(self, event, raw=b"", secret=None):
        """Verify + apply one Creem webhook. Returns (ok, detail).

        Creem signs the raw body only — `creem-signature` is the hex HMAC-SHA256
        of those bytes — so a re-serialised payload fails, which is the point.
        """
        secret = secret or os.environ.get("CREEM_WEBHOOK_SECRET") or ""
        if not secret:
            return False, "no_webhook_secret"
        if not verify_creem_signature(raw, event.get("_signature", ""), secret):
            return False, "bad_signature"
        # Creem sends `eventType`; accept `event_type` too so a dashboard resend
        # or a proxy that renames the key does not silently drop the event.
        etype = (event.get("eventType") or event.get("event_type") or "").strip()
        obj = event.get("object") or {}
        eid = str(event.get("id") or "")
        if self._seen(eid):
            return True, "duplicate"

        if etype == "checkout.completed":
            sub = obj.get("subscription") or {}
            meta = obj.get("metadata") or sub.get("metadata") or {}
            if not isinstance(sub, dict) or not sub.get("id"):
                # a one-time order: nothing recurring to entitle, so nothing to do
                return True, "ignored"
            self._upsert(self._creem_sub(sub, etype, meta))
            return True, "subscription"

        if etype.startswith("subscription."):
            if not isinstance(obj, dict) or not obj.get("id"):
                return True, "ignored"
            self._upsert(self._creem_sub(obj, etype, obj.get("metadata")))
            return True, "subscription"

        return True, "ignored"

    @staticmethod
    def _creem_sub(sub, etype, metadata=None):
        """Creem's subscription object -> the record `_upsert` / `summary` read."""
        customer = sub.get("customer")
        customer = customer if isinstance(customer, dict) else {"id": customer}
        product = sub.get("product")
        product = product if isinstance(product, dict) else {"id": product}
        item = (sub.get("items") or [{}])
        item = item[0] if item and isinstance(item[0], dict) else {}
        period_end = sub.get("current_period_end_date") or sub.get("current_period_end")
        status = (sub.get("status") or "active").strip().lower()
        # `subscription.paid` is the event to trust for access; its payload always
        # carries status "active", but guard against an out-of-order delivery.
        if etype == "subscription.paid" and status in ("", "past_due"):
            status = "active"
        return {
            "id": sub.get("id"),
            "provider": "creem",
            "status": status,
            "customerId": customer.get("id"),
            "email": customer.get("email"),
            "productId": product.get("id"),
            "priceId": item.get("price_id"),
            "quantity": item.get("units") or sub.get("units"),
            "customData": dict(metadata or {}) or None,
            "renewsAt": period_end,
            "endsAt": period_end,
            "cancelAt": sub.get("canceled_at"),
            "startedAt": sub.get("created_at") or sub.get("current_period_start_date"),
            "providerEvent": etype,
        }

    def apply_lemonsqueezy_event(self, event, raw=b"", secret=None):
        secret = secret or os.environ.get("LEMONSQUEEZY_WEBHOOK_SECRET") or ""
        if not secret:
            return False, "no_webhook_secret"
        if not verify_ls_signature(raw, event.get("_signature", ""), secret):
            return False, "bad_signature"
        meta = event.get("meta") or {}
        attrs = (event.get("data") or {}).get("attributes") or {}
        sub_id = (event.get("data") or {}).get("id")
        etype = meta.get("event_name") or ""
        if not sub_id:
            return True, "ignored"
        if self._seen(str(event.get("_event_id") or sub_id + ":" + etype)):
            return True, "duplicate"
        status = attrs.get("status") or ""
        if etype == "subscription_payment_failed":
            status = "past_due"
        if etype == "subscription_payment_success" and status in ("", "past_due"):
            status = "active"
        self._upsert({
            "id": str(sub_id),
            "provider": "lemonsqueezy",
            "status": status,
            "customerId": str(attrs.get("customer_id") or ""),
            "email": attrs.get("user_email"),
            "productId": attrs.get("product_id"),
            "priceId": attrs.get("variant_id"),
            "customData": meta.get("custom_data") or {},
            "renewsAt": attrs.get("renews_at"),
            "endsAt": attrs.get("ends_at"),
            "updateUrl": (attrs.get("urls") or {}).get("customer_portal"),
            "startedAt": attrs.get("created_at"),
            "providerEvent": etype,
        })
        return True, "subscription"

    # -- activation ----------------------------------------------------------
    def activate(self, key, ws):
        key = (key or "").strip().upper()
        if not WS_RE.match(ws or ""):
            return False, "bad_workspace", None
        sub = self.sub_for_key(key)
        if not sub:
            return False, "unknown_key", None
        if not self.entitled(sub):
            return False, "not_active", {"status": sub.get("status"),
                                         "endsAt": sub.get("endsAt")}
        with self.lock:
            mine = self.bindings.get(ws)
            if mine and mine.get("key") == key:
                return True, "already", self.summary(ws)
            others = [w for w, b in self.bindings.items() if b.get("subId") == sub["id"]]
            if len(others) >= LICENSE_SEATS:
                return False, "seats_exhausted", {"seats": LICENSE_SEATS,
                                                  "used": len(others)}
            self.bindings[ws] = {"key": key, "subId": sub["id"], "at": _iso(_now()),
                                 "via": "activation"}
            self._save()
            return True, "activated", self.summary(ws)

    def deactivate(self, ws):
        with self.lock:
            gone = self.bindings.pop(ws, None)
            self._save()
        return bool(gone)

    def grant(self, ws, days=30, email=None, note=None):
        """Manual comp — used by the admin endpoint to honour a support request."""
        if not WS_RE.match(ws or ""):
            return False, "bad_workspace"
        with self.lock:
            self.grants.append({"workspace": ws, "email": email, "note": note,
                                "untilTs": _now() + max(1, int(days)) * 86400,
                                "until": _iso(_now() + max(1, int(days)) * 86400),
                                "at": _iso(_now())})
            self._save()
        return True, "granted"

    # -- read models ---------------------------------------------------------
    def summary(self, ws):
        plan = self.plan(ws)
        with self.lock:
            sub = self._sub_for_ws(ws)
            bind = dict(self.bindings.get(ws) or {})
            seats_used = len([w for w, b in self.bindings.items()
                              if sub and b.get("subId") == sub["id"]])
        out = {
            "workspace": ws,
            "plan": plan,
            "limits": {"links": None if plan != FREE else FREE_LINKS,
                       "readTime": plan != FREE,
                       "alerts": plan != FREE,
                       "csv": plan != FREE,
                       "branding": plan != FREE},
            "seats": {"limit": LICENSE_SEATS, "used": seats_used},
            "license": {"key": bind.get("key"), "activatedAt": bind.get("at")} if bind else None,
            "subscription": None,
        }
        if sub:
            out["subscription"] = {
                "id": sub["id"], "provider": sub.get("provider"),
                "status": sub.get("status"), "entitled": self.entitled(sub),
                "renewsAt": sub.get("renewsAt"), "endsAt": sub.get("endsAt"),
                "updateUrl": sub.get("updateUrl"), "cancelUrl": sub.get("cancelUrl"),
                "email": sub.get("email"),
            }
        return out

    def all_subs(self):
        with self.lock:
            return [self.summary_for_sub(s) for s in self.subs.values()]

    def summary_for_sub(self, sub):
        return {
            "id": sub["id"], "provider": sub.get("provider"),
            "status": sub.get("status"), "entitled": self.entitled(sub),
            "email": sub.get("email"), "workspace": (sub.get("customData") or {}).get("workspace"),
            "renewsAt": sub.get("renewsAt"), "endsAt": sub.get("endsAt"),
            "key": self.key_for(sub["id"]), "updatedAt": sub.get("updatedAt"),
            "activatedOn": [w for w, b in self.bindings.items() if b.get("subId") == sub["id"]],
        }


# --------------------------------------------------------------------------- #
#  signature verification
# --------------------------------------------------------------------------- #

def verify_paddle_signature(raw, header, secret, tolerance=SIGNATURE_TOLERANCE):
    """`Paddle-Signature: ts=1671552777;h1=<hex>` over b"{ts}:{body}"."""
    if not header or not secret:
        return False
    ts, sigs = None, []
    for piece in str(header).split(";"):
        k, _, v = piece.partition("=")
        k, v = k.strip(), v.strip()
        if k == "ts":
            ts = v
        elif k == "h1" and v:
            sigs.append(v)
    if not ts or not sigs:
        return False
    try:
        if tolerance and abs(_now() - float(ts)) > tolerance:
            return False
    except ValueError:
        return False
    expected = hmac.new(secret.encode(), f"{ts}:".encode() + raw, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s) for s in sigs)


def verify_ls_signature(raw, header, secret):
    if not header or not secret:
        return False
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, str(header).strip().lower())


def verify_creem_signature(raw, header, secret):
    """`creem-signature: <hex hmac-sha256 of the raw body>` — no timestamp."""
    if not header or not secret:
        return False
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, str(header).strip().lower())


def sign_creem(raw, secret):
    """Used by tools/test_billing.py and by hand when replaying a webhook."""
    return hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()


def sign_paddle(raw, secret, ts=None):
    """Used by tools/test_billing.py and by hand when testing a webhook."""
    ts = str(int(ts or _now()))
    sig = hmac.new(secret.encode(), f"{ts}:".encode() + raw, hashlib.sha256).hexdigest()
    return f"ts={ts};h1={sig}"


# --------------------------------------------------------------------------- #
#  checkout
# --------------------------------------------------------------------------- #

PADDLE_API = os.environ.get("PADDLE_API_BASE") or "https://api.paddle.com"
CREEM_API = os.environ.get("CREEM_API_BASE") or "https://api.creem.io"
# Providers sit behind Cloudflare, which answers the bare "Python-urllib/3.x"
# signature with 403 error 1010 (measured 2026-12-15 against test-api.creem.io).
# urllib sends no User-Agent unless we set one, so every server-to-server call
# names this product instead.
HTTP_UA = "DocPulse/1.0 (+https://getdocpulse.com)"
# Where Creem sends the customer after paying. The dashboard reads ?upgraded=1 and
# re-reads /api/license, which the webhook has already flipped to Pro.
CREEM_SUCCESS_URL = os.environ.get("CREEM_SUCCESS_URL") or "https://getdocpulse.com/app?upgraded=1"


def _creem_checkout(api_key, product_id, workspace, period):
    """POST /v1/checkouts on Creem; returns the hosted checkout URL or None.

    `metadata.workspace` is the whole trick: Creem copies checkout metadata onto
    the subscription it creates, so the webhook knows which browser to upgrade
    without asking the buyer to type a license key.
    """
    body = json.dumps({
        "product_id": product_id,
        "request_id": "%s-%s-%d" % (workspace[:40], period, int(_now())),
        "success_url": CREEM_SUCCESS_URL,
        "metadata": {"workspace": workspace[:40]},
    }).encode()
    req = urllib.request.Request(
        CREEM_API.rstrip("/") + "/v1/checkouts", data=body, method="POST",
        headers={"x-api-key": api_key, "Content-Type": "application/json",
                 "Accept": "application/json", "User-Agent": HTTP_UA})
    try:
        with urllib.request.urlopen(req, timeout=8) as r:
            data = json.loads(r.read().decode())
        url = (data.get("checkout_url")
               or (data.get("checkout") or {}).get("url")
               or (data.get("data") or {}).get("checkout_url"))
        if url:
            return url
        print("  billing: creem checkout returned no url (%s)"
              % json.dumps(data)[:120])
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as e:
        detail = getattr(e, "code", None) or str(e)[:60]
        print("  billing: creem checkout failed (%s) — falling back" % detail)
    return None


def checkout_url(workspace, period="monthly"):
    """Where an Upgrade button should send this workspace.

    Returns (url, source) or (None, reason). In order of preference:
      1. a Creem checkout carrying `metadata.workspace`, so the webhook upgrades
         exactly this workspace with no key entry (the chosen provider);
      2. a Paddle transaction carrying `custom_data.workspace` (second route,
         kept because the code and tests around it already work);
      3. a static hosted checkout URL from the environment (the customer then
         activates with the license key);
      4. nothing configured — the caller shows "checkout opens soon".
    """
    creem_key = os.environ.get("CREEM_API_KEY") or ""
    creem_product = os.environ.get("CREEM_PRODUCT_ID_PRO_YEARLY" if period == "yearly"
                                    else "CREEM_PRODUCT_ID_PRO") or ""
    if creem_key and creem_product:
        url = _creem_checkout(creem_key, creem_product, workspace, period)
        if url:
            return url, "creem"
    key = os.environ.get("PADDLE_API_KEY") or ""
    price = os.environ.get("PADDLE_PRICE_ID_PRO_YEARLY" if period == "yearly"
                           else "PADDLE_PRICE_ID_PRO") or ""
    if key and price:
        body = json.dumps({
            "items": [{"price_id": price, "quantity": 1}],
            "custom_data": {"workspace": workspace[:40]},
            "checkout": {"allow_logged_out": True},
        }).encode()
        req = urllib.request.Request(
            PADDLE_API.rstrip("/") + "/transactions", data=body, method="POST",
            headers={"Authorization": "Bearer " + key, "Content-Type": "application/json",
                     "Paddle-Version": "1", "Accept": "application/json",
                     "User-Agent": HTTP_UA})
        try:
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode())
            url = ((data.get("data") or {}).get("checkout") or {}).get("url")
            if url:
                return url, "paddle_api"
        except (urllib.error.URLError, urllib.error.HTTPError, ValueError, OSError) as e:
            detail = getattr(e, "code", None) or str(e)[:60]
            print("  billing: paddle checkout failed (%s) — falling back" % detail)
    static = os.environ.get("CHECKOUT_URL_PRO_YEARLY" if period == "yearly"
                            else "CHECKOUT_URL_PRO") or ""
    if static:
        return static, "static"
    return None, "not_configured"
