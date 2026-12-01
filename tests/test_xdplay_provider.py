"""Provider admission and exact display data from the authenticated native session."""
import copy
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app import agency
from app.provider_main import app


@pytest.fixture
def provider(tmp_path, monkeypatch):
    for key in ("RAILWAY_PROJECT_ID", "RAILWAY_SERVICE_ID", "RAILWAY_DEPLOYMENT_ID",
                "RAILWAY_VOLUME_MOUNT_PATH", "ENGINE_RESTORE_OBJECT_KEY", "ENGINE_RESTORE_OBJECT"):
        monkeypatch.delenv(key, raising=False)
    for key, value in {
        "AGENCY_WALLET_MODE": "sandbox", "AGENCY_ENVIRONMENT": "sandbox",
        "AGENCY_DEPLOYMENT_ID": "uno-display-test", "AGENCY_CORE_DEPLOYMENT_ID": "core-display-test",
        "AGENCY_WALLET_SECRET": "q" * 40, "UNO_AGENCY_DB_PATH": str(tmp_path / "native.sqlite"),
        "ENGINE_BACKUP_ENABLED": "false", "AGENCY_STUDIO_SYNC": "0",
    }.items():
        monkeypatch.setenv(key, value)
    source = {
        "provider": "soft-tech", "game": "uno-luck", "environment": "sandbox",
        "deployment_id": "core-display-test", "tenant_id": "operator_display_test",
        "session_id": "session_display_test", "player_id": "private_player_id",
        "currency": "VCOIN", "coin_scale": 0, "v2_synthetic_only": True,
        "xdplay_player_id": "xp_display_test", "player_fingerprint": "xf_display_test",
        "expires_at": "2099-01-01T00:00:00.000Z", "wallet_secret": "must-not-leak",
        "currency_display": {
            "version": 1, "transaction": {"code": "VCOIN", "scale": 0},
            "display": {"code": "IDR", "scale": 0, "symbol": "Rp",
                        "rate": {"numerator": "100", "denominator": "1"}},
            "locale": "id-ID", "rounding": "HALF_UP",
        },
    }
    actions = []
    status = {
        "balance": "9007199254740993", "reserved": "9007199254740995",
        "tenant_id": "wrong_operator", "session_id": "wrong_session",
        "xdplay_player_id": "xp_wrong_player", "player_fingerprint": "xf_wrong_player",
        "currency_display": {"version": 999}, "v2_synthetic_only": False,
    }

    def remote(action, payload):
        actions.append(action)
        if action == "redeem":
            return copy.deepcopy(source)
        if action == "status":
            return copy.deepcopy(status)
        pytest.fail("This display test must not reserve or settle a round: " + action)

    monkeypatch.setattr(agency, "wallet", lambda: object())
    monkeypatch.setattr(agency, "remote", remote)
    monkeypatch.setattr(agency, "worker", lambda stop: None)
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, session=source, actions=actions)


def launch(provider):
    return provider.client.post("/api/agency/launch", headers={"X-UNO-Client": "spin-ui"},
                                json={"token": "display_test_launch_" + "x" * 32})


def test_wallet_status_cannot_replace_pinned_display_and_large_minor_units_stay_exact(provider):
    assert launch(provider).status_code == 200
    context = provider.client.get("/api/agency/context")
    assert context.status_code == 200
    pinned = context.json()["xdplay_display_session"]
    state = provider.client.get("/api/agency/state")
    assert state.status_code == 200
    account = state.json()["account"]
    assert account["balance_minor"] == "9007199254740993"
    assert account["reserved_minor"] == "9007199254740995"
    assert account["xdplay_display_session"] == pinned
    assert pinned["operator_id"] == "operator_display_test"
    assert pinned["session_id"] == "session_display_test"
    assert pinned["currency_display"]["version"] == 1
    assert pinned["xdplay_player_id"] == "xp_display_test"
    assert "wallet_secret" not in pinned and "player_id" not in pinned
    assert provider.actions == ["redeem", "status"]


def test_malformed_v2_launch_does_not_admit_a_cookie_or_authenticated_session(provider):
    provider.session["currency_display"] = None
    response = launch(provider)
    assert response.status_code == 409
    assert "set-cookie" not in response.headers
    assert provider.client.get("/api/agency/context").status_code == 401
    db = agency.db_open()
    try:
        assert db.execute("SELECT session_json FROM agency_launches").fetchone()[0] is None
        assert db.execute("SELECT count(*) FROM agency_rounds").fetchone()[0] == 0
    finally:
        db.close()
    assert provider.actions == ["redeem"]


def test_malformed_stored_v2_session_is_rejected_before_a_pick_reserves_or_generates_a_round(provider):
    assert launch(provider).status_code == 200
    corrupted = copy.deepcopy(provider.session)
    corrupted["currency_display"]["version"] = 0
    db = agency.db_open()
    try:
        db.execute("UPDATE agency_launches SET session_json=?", (json.dumps(corrupted),))
        response = provider.client.post("/api/agency/pick", headers={"X-UNO-Client": "spin-ui"},
                                        json={"request_id": "display_reject_pick", "stake": 25,
                                              "expected_phase": 1, "round_id": None})
        assert response.status_code == 409
        assert db.execute("SELECT count(*) FROM agency_rounds").fetchone()[0] == 0
    finally:
        db.close()
    assert provider.actions == ["redeem"]
