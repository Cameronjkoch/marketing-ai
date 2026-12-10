"""Subscriptions through Stripe: $199 a month or $1,999 a year, with a 7-day trial.

Stripe hosts the payment pages (Checkout) and the "manage my plan" page (Billing
Portal), so card numbers never touch this app. Stripe tells us about changes through
a signed webhook, and we copy the subscription's status onto the user.

Settings (.env locally, Environment tab on Render):
  STRIPE_SECRET_KEY       sk_test_... while testing, sk_live_... for real money
  STRIPE_WEBHOOK_SECRET   whsec_... from the webhook endpoint you add in Stripe
  STRIPE_PRICE_MONTHLY    price_... (made for you by:  python -m marketing_ai.billing setup)
  STRIPE_PRICE_YEARLY     price_...
"""
import os
from datetime import datetime, timezone

from . import accounts

TRIAL_DAYS = 7
PLANS = {
    "monthly": {"label": "Monthly", "amount": 199_00, "interval": "month", "env": "STRIPE_PRICE_MONTHLY"},
    "yearly": {"label": "Yearly", "amount": 1999_00, "interval": "year", "env": "STRIPE_PRICE_YEARLY"},
}


def _stripe():
    import stripe
    stripe.api_key = os.getenv("STRIPE_SECRET_KEY", "").strip()
    return stripe


def configured() -> bool:
    return bool(os.getenv("STRIPE_SECRET_KEY", "").strip() and all(os.getenv(p["env"], "").strip() for p in PLANS.values()))


def test_mode() -> bool:
    return os.getenv("STRIPE_SECRET_KEY", "").strip().startswith("sk_test_")


def price_id(plan: str) -> str:
    return os.getenv(PLANS[plan]["env"], "").strip()


def plan_for_price(pid: str) -> str:
    return next((k for k in PLANS if pid and price_id(k) == pid), "")


def _plain(obj) -> dict:
    if obj is None:
        return {}
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    return dict(obj)


def _iso(ts) -> str | None:
    return datetime.fromtimestamp(int(ts), tz=timezone.utc).astimezone().isoformat(timespec="seconds") if ts else None


def checkout_url(user: dict, plan: str, success_url: str, cancel_url: str) -> str:
    """A Stripe-hosted page where the person enters their card and starts the plan."""
    if plan not in PLANS:
        raise ValueError("Unknown plan.")
    stripe = _stripe()
    params = {
        "mode": "subscription",
        "line_items": [{"price": price_id(plan), "quantity": 1}],
        "success_url": success_url,
        "cancel_url": cancel_url,
        "client_reference_id": str(user["id"]),
        "allow_promotion_codes": True,
        "payment_method_collection": "always",  # card up front, even during the trial
        "metadata": {"user_id": str(user["id"]), "plan": plan},
        "subscription_data": {"metadata": {"user_id": str(user["id"])}},
    }
    if not user["had_trial"]:  # one free trial per person
        params["subscription_data"]["trial_period_days"] = TRIAL_DAYS
    if user["stripe_customer_id"]:
        params["customer"] = user["stripe_customer_id"]
    else:
        params["customer_email"] = user["email"]
    return stripe.checkout.Session.create(**params).url


def is_missing(e: Exception) -> bool:
    """Stripe can't find this customer or plan, e.g. it was made in test mode and we're now live."""
    return getattr(e, "code", "") == "resource_missing" or "No such customer" in str(e) or "No such subscription" in str(e)


def forget_stripe(user: dict) -> None:
    """Drop billing IDs Stripe no longer knows, so the person is simply on no plan."""
    accounts.update_user(user["id"], stripe_customer_id=None, subscription_id=None, subscription_status="",
                         plan="", current_period_end=None, trial_end=None, cancel_at_period_end=0)


def portal_url(user: dict, return_url: str) -> str:
    """Stripe's page for changing plan, updating the card, seeing invoices or cancelling."""
    if not user["stripe_customer_id"]:
        raise ValueError("No billing account yet.")
    return _stripe().billing_portal.Session.create(customer=user["stripe_customer_id"], return_url=return_url).url


def sync_subscription(sub) -> dict | None:
    """Copy one Stripe subscription onto the user it belongs to. Returns that user."""
    sub = _plain(sub)
    user = accounts.get_by_customer(sub.get("customer"))
    if not user and (sub.get("metadata") or {}).get("user_id", "").isdigit():
        user = accounts.get_user(int(sub["metadata"]["user_id"]))
    if not user:
        return None
    if user["subscription_id"] and user["subscription_id"] != sub.get("id") and \
            user["subscription_status"] in accounts.ACTIVE_STATUSES and sub.get("status") not in accounts.ACTIVE_STATUSES:
        return user  # an old, ended subscription must not overwrite the current one
    items = ((sub.get("items") or {}).get("data") or [{}])
    item = items[0] if items else {}
    period_end = sub.get("current_period_end") or item.get("current_period_end")  # newer Stripe API keeps it on the item
    accounts.update_user(
        user["id"],
        stripe_customer_id=sub.get("customer") or user["stripe_customer_id"],
        subscription_id=sub.get("id"),
        subscription_status=sub.get("status") or "",
        plan=plan_for_price(((item.get("price") or {}).get("id"))) or user["plan"],
        current_period_end=_iso(period_end),
        trial_end=_iso(sub.get("trial_end")),
        cancel_at_period_end=1 if sub.get("cancel_at_period_end") else 0,
        had_trial=1 if (user["had_trial"] or sub.get("trial_end") or sub.get("trial_start")) else 0,
    )
    return accounts.get_user(user["id"])


def finish_checkout(session_id: str, user: dict) -> dict | None:
    """Right after Checkout, look the session up ourselves instead of waiting for the webhook."""
    stripe = _stripe()
    s = _plain(stripe.checkout.Session.retrieve(session_id, expand=["subscription"]))
    if s.get("client_reference_id") != str(user["id"]):
        return None
    if s.get("customer"):
        accounts.update_user(user["id"], stripe_customer_id=s["customer"])
    if s.get("subscription"):
        return sync_subscription(s["subscription"] if isinstance(s["subscription"], dict) else
                                 stripe.Subscription.retrieve(s["subscription"]))
    return accounts.get_user(user["id"])


HANDLED = ("checkout.session.completed", "customer.subscription.created", "customer.subscription.updated",
           "customer.subscription.deleted", "customer.subscription.paused", "customer.subscription.resumed")


def handle_webhook(payload: bytes, signature: str) -> str:
    """Verify Stripe's signature, then apply the event. Raises ValueError if it isn't really from Stripe."""
    stripe = _stripe()
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    if not secret:
        raise ValueError("STRIPE_WEBHOOK_SECRET is not set.")
    try:
        event = _plain(stripe.Webhook.construct_event(payload, signature, secret))
    except Exception as e:  # bad signature or bad JSON
        raise ValueError(f"Webhook rejected: {e}") from e
    kind, obj = event.get("type", ""), (event.get("data") or {}).get("object") or {}
    if kind == "checkout.session.completed":
        uid = obj.get("client_reference_id") or ""
        if uid.isdigit() and obj.get("customer"):
            accounts.update_user(int(uid), stripe_customer_id=obj["customer"])
        if obj.get("subscription"):
            sync_subscription(stripe.Subscription.retrieve(obj["subscription"]))
    elif kind.startswith("customer.subscription."):
        sync_subscription(stripe.Subscription.retrieve(obj["id"]) if obj.get("id") else obj)
    return kind


def setup_prices(log=print) -> dict:
    """Create the Ravenmark product and its two prices in Stripe. Run once per Stripe mode."""
    stripe = _stripe()
    if not stripe.api_key:
        raise SystemExit("Set STRIPE_SECRET_KEY in .env first.")
    product = stripe.Product.create(name="Ravenmark", description="AI marketing that checks its facts.")
    out = {}
    for key, p in PLANS.items():
        price = stripe.Price.create(product=product.id, currency="usd", unit_amount=p["amount"],
                                    recurring={"interval": p["interval"]}, nickname=f"Ravenmark {p['label']}",
                                    lookup_key=f"ravenmark_{key}")
        out[p["env"]] = price.id
        log(f"{p['env']}={price.id}")
    return out


if __name__ == "__main__":  # python -m marketing_ai.billing setup
    import sys
    from . import config  # noqa: F401  (loads .env)
    if sys.argv[1:] == ["setup"]:
        print("Mode:", "TEST (no real charges)" if test_mode() else "LIVE (real charges)")
        setup_prices()
        print("\nAdd those two lines to .env and to Render's Environment tab.")
    else:
        print("Usage: python -m marketing_ai.billing setup")
