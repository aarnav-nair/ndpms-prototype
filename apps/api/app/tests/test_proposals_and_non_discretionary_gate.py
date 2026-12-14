from decimal import Decimal

from fastapi.testclient import TestClient

from app.tests.conftest import auth_headers


def _get_instruments_map(client: TestClient, headers: dict[str, str]) -> dict[str, dict]:
    items = client.get("/api/v1/instruments", headers=headers).json()
    return {item["code"]: item for item in items}


def test_allocation_validation_sif_blocking_and_compliance_alerts(client: TestClient) -> None:
    pm_headers = auth_headers(client, "pm@demo-prim.local")
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    comp_headers = auth_headers(client, "compliance@demo-prim.local")

    insts = _get_instruments_map(client, pm_headers)
    # SIF should be hidden by default
    assert "DEMO-SIF-EQ-001" not in insts

    portfolios = client.get("/api/v1/portfolios", headers=pm_headers).json()
    port1 = next(p for p in portfolios if p["portfolio_code"] == "PORT-2026-0001")

    # 1. Allocations not summing to 100% must be rejected
    bad_alloc = client.put(
        f"/api/v1/portfolios/{port1['id']}/allocations",
        headers=pm_headers,
        json={
            "allocations": [
                {"instrument_id": insts["DEMO-MF-EQ-001"]["id"], "target_pct": "60.00"},
                {"instrument_id": insts["DEMO-MF-DEBT-001"]["id"], "target_pct": "20.00"},
            ]
        },
    )
    assert bad_alloc.status_code == 422
    assert bad_alloc.json()["error"]["code"] == "ALLOCATION_SUM_INVALID"

    # 2. Proposal exceeding 25% associate AMC cap triggers ComplianceAlert
    prop_resp = client.post(
        "/api/v1/proposals",
        headers=pm_headers,
        json={
            "portfolio_id": port1["id"],
            "title": "Associate Heavy Proposal (Alert Test)",
            "rationale": "Testing server-side associate AMC exposure alert generation.",
            "lines": [
                {
                    "instrument_id": insts["DEMO-MF-FLEX-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "40.00",
                    "amount_inr": "400000.0000",
                },
                {
                    "instrument_id": insts["DEMO-MF-EQ-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "60.00",
                    "amount_inr": "600000.0000",
                },
            ],
        },
    )
    assert prop_resp.status_code == 201, prop_resp.text
    alerts = client.get("/api/v1/compliance/alerts", headers=comp_headers).json()
    assert any(a["rule_code"] == "MAX_ASSOCIATE_AMC_PCT" for a in alerts)

    # 3. Sub-25L portfolio creation raises MIN_CLIENT_INVESTMENT_INR alert
    clients = client.get("/api/v1/clients", headers=ops_headers).json()["items"]
    aarav = next(c for c in clients if c["client_code"] == "DEMO-CLI-0001")
    small_port = client.post(
        "/api/v1/portfolios",
        headers=pm_headers,
        json={
            "client_id": aarav["id"],
            "name": "Sub-Threshold Test Portfolio",
            "initial_investment_inr": "1000000.0000",
            "allocations": [
                {"instrument_id": insts["DEMO-MF-EQ-001"]["id"], "target_pct": "100.00"},
            ],
        },
    )
    assert small_port.status_code == 201
    alerts_after = client.get("/api/v1/compliance/alerts", headers=comp_headers).json()
    assert any(a["rule_code"] == "MIN_CLIENT_INVESTMENT_INR" for a in alerts_after)


def test_immutable_snapshot_revision_invalidates_prior_approval_and_blocks_unapproved_orders(
    client: TestClient,
) -> None:
    pm_headers = auth_headers(client, "pm@demo-prim.local")
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    aarav_headers = auth_headers(client, "aarav.mehta@demo-investor.local")

    insts = _get_instruments_map(client, pm_headers)
    portfolios = client.get("/api/v1/portfolios", headers=aarav_headers).json()
    port1 = next(p for p in portfolios if p["portfolio_code"] == "PORT-2026-0001")

    # Create & submit a fresh proposal v1
    p_resp = client.post(
        "/api/v1/proposals",
        headers=pm_headers,
        json={
            "portfolio_id": port1["id"],
            "title": "Decimal & Versioning Integrity Proposal",
            "rationale": "Deploy ₹5,00,000 cleanly across Direct Equity Index and Gold ETF.",
            "lines": [
                {
                    "instrument_id": insts["DEMO-MF-EQ-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "60.00",
                    "amount_inr": "300000.0000",
                },
                {
                    "instrument_id": insts["DEMO-ETF-GOLD-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "40.00",
                    "amount_inr": "200000.0000",
                },
            ],
        },
    )
    assert p_resp.status_code == 201
    prop_id = p_resp.json()["id"]
    v1 = client.post(f"/api/v1/proposals/{prop_id}/submit", headers=pm_headers).json()
    assert v1["status"] == "SUBMITTED"
    assert v1["snapshot_hash"]
    # Verify Decimal units math (300000 / 142.50 = 2105.2632)
    mf_line = next(ln for ln in v1["lines"] if ln["instrument_code"] == "DEMO-MF-EQ-001")
    assert Decimal(mf_line["estimated_units"]) == Decimal("2105.263200")

    # Investor approves v1
    instr_resp = client.post(
        f"/api/v1/proposals/{prop_id}/instructions",
        headers=aarav_headers,
        json={
            "proposal_version_id": v1["id"],
            "decision": "APPROVED",
            "confirmation_text": "I explicitly approve Proposal v1 exact lines and risk snapshot.",
        },
    )
    assert instr_resp.status_code == 201
    instr_id = instr_resp.json()["id"]

    # PM edits proposal -> forks v2 and revokes v1 approval
    rev_resp = client.post(
        f"/api/v1/proposals/{prop_id}/revise",
        headers=pm_headers,
        json={
            "rationale": "Updated weights after client call: 50% Index MF, 50% Gold ETF.",
            "risk_disclosure_snapshot": "Updated risk disclosure snapshot for v2.",
            "lines": [
                {
                    "instrument_id": insts["DEMO-MF-EQ-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "50.00",
                    "amount_inr": "250000.0000",
                },
                {
                    "instrument_id": insts["DEMO-ETF-GOLD-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "50.00",
                    "amount_inr": "250000.0000",
                },
            ],
        },
    )
    assert rev_resp.status_code == 200
    assert rev_resp.json()["current_version_no"] == 2
    assert rev_resp.json()["versions"][0]["status"] == "SUPERSEDED"

    # Attempting to convert the revoked v1 instruction MUST fail!
    blocked = client.post(
        f"/api/v1/instructions/{instr_id}/convert-orders",
        headers={**ops_headers, "Idempotency-Key": "conv-blocked-1"},
    )
    assert blocked.status_code == 422

    # Submit v2 and test REJECTED instruction blocking
    v2 = client.post(f"/api/v1/proposals/{prop_id}/submit", headers=pm_headers).json()
    rej = client.post(
        f"/api/v1/proposals/{prop_id}/instructions",
        headers=aarav_headers,
        json={
            "proposal_version_id": v2["id"],
            "decision": "REJECTED",
            "confirmation_text": "I reject Proposal v2 at this time.",
            "rejection_reason": "Prefer higher debt weight.",
        },
    )
    assert rej.status_code == 201
    rej_id = rej.json()["id"]
    blocked_rej = client.post(
        f"/api/v1/instructions/{rej_id}/convert-orders",
        headers={**ops_headers, "Idempotency-Key": "conv-blocked-2"},
    )
    assert blocked_rej.status_code == 422
    assert blocked_rej.json()["error"]["code"] == "INSTRUCTION_NOT_APPROVED"


def test_expired_instruction_and_unverified_kyc_proposal_submission_blocked(
    client: TestClient, test_db_session
) -> None:
    from datetime import timedelta

    from app.core.database import utc_now
    from app.models.instruction import ClientInstruction

    pm_headers = auth_headers(client, "pm@demo-prim.local")
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    aarav_headers = auth_headers(client, "aarav.mehta@demo-investor.local")

    # 1. Expired instruction cannot convert to orders
    proposals = client.get("/api/v1/proposals", headers=aarav_headers).json()
    prop = next(p for p in proposals if p["proposal_code"] == "PROP-2026-0001")
    v1 = prop["latest_version"]

    instr = client.post(
        f"/api/v1/proposals/{prop['id']}/instructions",
        headers=aarav_headers,
        json={
            "proposal_version_id": v1["id"],
            "decision": "APPROVED",
            "confirmation_text": "I approve PROP-2026-0001 v1 for expiry test.",
        },
    )
    assert instr.status_code == 201
    instr_id = instr.json()["id"]

    db_instr = test_db_session.get(ClientInstruction, instr_id)
    assert db_instr is not None
    db_instr.expires_at = utc_now() - timedelta(hours=1)
    test_db_session.commit()

    expired_resp = client.post(
        f"/api/v1/instructions/{instr_id}/convert-orders",
        headers={**ops_headers, "Idempotency-Key": "conv-expired-1"},
    )
    assert expired_resp.status_code == 422
    assert expired_resp.json()["error"]["code"] == "INSTRUCTION_EXPIRED"

    # 2. Proposal submission blocked if client KYC is not VERIFIED / no mandate
    insts = _get_instruments_map(client, pm_headers)
    rohan_client = client.post(
        "/api/v1/clients",
        headers=ops_headers,
        json={
            "full_name": "Test Unverified Investor",
            "email": "unverified.test@demo-investor.local",
            "synthetic_pan": "DEMOU1111A",
        },
    ).json()
    # Even if a mandate exists, unverified KYC blocks proposal submission
    client.post(
        f"/api/v1/clients/{rohan_client['id']}/mandates",
        headers=pm_headers,
        json={"min_investment_inr": "2500000.0000"},
    )
    port = client.post(
        "/api/v1/portfolios",
        headers=pm_headers,
        json={
            "client_id": rohan_client["id"],
            "name": "Unverified KYC Test Portfolio",
            "initial_investment_inr": "2500000.0000",
            "allocations": [
                {"instrument_id": insts["DEMO-MF-EQ-001"]["id"], "target_pct": "100.00"}
            ],
        },
    ).json()
    draft_prop = client.post(
        "/api/v1/proposals",
        headers=pm_headers,
        json={
            "portfolio_id": port["id"],
            "title": "Blocked Unverified Proposal",
            "rationale": "Should be blocked on submit because KYC is NOT_STARTED.",
            "lines": [
                {
                    "instrument_id": insts["DEMO-MF-EQ-001"]["id"],
                    "action": "BUY",
                    "target_allocation_pct": "100.00",
                    "amount_inr": "500000.0000",
                }
            ],
        },
    ).json()
    sub_blocked = client.post(f"/api/v1/proposals/{draft_prop['id']}/submit", headers=pm_headers)
    assert sub_blocked.status_code == 422
    assert sub_blocked.json()["error"]["code"] == "KYC_NOT_VERIFIED"
