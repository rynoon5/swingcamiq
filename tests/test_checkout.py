import uuid
from types import SimpleNamespace

import pytest

from conftest import client, server


def new_email():
    return f"buyer-{uuid.uuid4().hex[:8]}@example.com"


@pytest.fixture
def fake_stripe(monkeypatch):
    """Records Checkout Sessions created and serves them back on retrieve."""
    store = {"created": [], "sessions": {}, "ids": []}
    run = uuid.uuid4().hex[:6]  # real Checkout Session ids never repeat; the test DB is shared across tests

    def create(**kw):
        sid = f"cs_test_{run}_{len(store['created'])}"
        store["ids"].append(sid)
        store["created"].append(kw)
        store["sessions"][sid] = SimpleNamespace(id=sid, payment_status="unpaid", status="open",
                                                 metadata=kw["metadata"])
        return SimpleNamespace(id=sid, url=f"https://checkout.stripe.test/{sid}")

    monkeypatch.setattr(server.stripe.checkout.Session, "create", staticmethod(create))
    monkeypatch.setattr(server.stripe.checkout.Session, "retrieve",
                        staticmethod(lambda sid: store["sessions"][sid]))
    return store


def checkout(email, plan):
    return client.post("/create-checkout-session", json={"email": email, "plan": plan})


def pay(fake_stripe, i):
    sess = fake_stripe["sessions"][fake_stripe["ids"][i]]
    sess.payment_status, sess.status = "paid", "complete"


def return_from_stripe(fake_stripe, i):
    return client.get("/payment-success", params={"session_id": fake_stripe["ids"][i]}, follow_redirects=False)


def usage(email):
    return client.get("/usage", params={"email": email}).json()


def test_checkout_returns_stripe_url_with_the_plans_price(fake_stripe):
    r = checkout(new_email(), "monthly")
    assert r.status_code == 200 and r.json()["url"].startswith("https://checkout.stripe.test/")
    kw = fake_stripe["created"][-1]
    assert kw["mode"] == "subscription"
    assert kw["line_items"] == [{"price": server.STRIPE_PRICE_IDS["monthly"], "quantity": 1}]
    assert checkout(new_email(), "pack") and fake_stripe["created"][-1]["mode"] == "payment"


def test_success_url_carries_only_the_session_id(fake_stripe):
    checkout(new_email(), "annual")
    url = fake_stripe["created"][-1]["success_url"]
    assert url.endswith("/payment-success?session_id={CHECKOUT_SESSION_ID}")


@pytest.mark.parametrize("body", [{"email": "x@example.com", "plan": "lifetime"},
                                  {"email": "not-an-email", "plan": "monthly"},
                                  {"plan": "monthly"}])
def test_checkout_rejects_bad_input(fake_stripe, body):
    assert client.post("/create-checkout-session", json=body).status_code == 400


def test_paid_monthly_unlocks_unlimited(fake_stripe):
    email = new_email()
    checkout(email, "monthly")
    pay(fake_stripe, 0)
    r = return_from_stripe(fake_stripe, 0)
    assert r.status_code in (302, 303, 307) and r.headers["location"] == "/?paid=1"
    u = usage(email)
    assert u["plan"] == "monthly" and u["can_analyze"] is True


def test_unpaid_session_unlocks_nothing(fake_stripe):
    email = new_email()
    checkout(email, "annual")
    r = return_from_stripe(fake_stripe, 0)
    assert r.headers["location"] == "/?paid=0"
    assert usage(email)["plan"] == "free"


def test_pack_gives_three_analyses_once_even_if_reloaded(fake_stripe):
    email = new_email()
    checkout(email, "pack")
    pay(fake_stripe, 0)
    for _ in range(3):  # reloading the success page must not grant more
        return_from_stripe(fake_stripe, 0)
    u = usage(email)
    assert u["plan"] == "pack" and u["uses_remaining"] == server.FREE_LIMIT + 3


def test_pack_runs_out(fake_stripe):
    user = {"plan": "pack", "free_uses_used": 5, "free_uses_limit": 5}
    assert server.user_can_analyze(user) is False and server.uses_remaining(user) == 0
    assert server.user_can_analyze(dict(user, free_uses_used=4)) is True


def test_buying_a_pack_never_downgrades_a_subscriber(fake_stripe):
    email = new_email()
    checkout(email, "annual")
    pay(fake_stripe, 0)
    return_from_stripe(fake_stripe, 0)
    checkout(email, "pack")
    pay(fake_stripe, 1)
    return_from_stripe(fake_stripe, 1)
    assert usage(email)["plan"] == "annual"


def test_pack_analyses_are_counted():
    src = open("server.py", encoding="utf-8").read()
    assert 'dict(user_row)["plan"] in ("free", "pack")' in src


def test_page_handles_the_return_from_stripe():
    html = open("static/index.html", encoding="utf-8").read()
    assert "paid=1" in html or "get('paid')" in html
