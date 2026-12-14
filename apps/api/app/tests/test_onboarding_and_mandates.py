from fastapi.testclient import TestClient

from app.tests.conftest import auth_headers


def test_onboarding_kyc_risk_profile_and_mandate_lifecycle(client: TestClient) -> None:
    ops_headers = auth_headers(client, "ops@demo-prim.local")
    pm_headers = auth_headers(client, "pm@demo-prim.local")

    # 1. Create a fresh synthetic investor
    create_resp = client.post(
        "/api/v1/clients",
        headers=ops_headers,
        json={
            "full_name": "Kavya Sharma (Demo)",
            "email": "kavya.sharma@demo-investor.local",
            "synthetic_pan": "DEMOK9999Z",
            "city": "Chennai (Demo)",
            "investor_password": "DemoUser@2026!",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    cid = create_resp.json()["id"]
    assert create_resp.json()["onboarding_status"] == "INVITED"

    kavya_headers = auth_headers(client, "kavya.sharma@demo-investor.local")

    # 2. Investor submits synthetic KYC documents
    sub_kyc = client.post(f"/api/v1/clients/{cid}/kyc/submit", headers=kavya_headers, json={})
    assert sub_kyc.status_code == 200
    assert sub_kyc.json()["status"] == "IN_REVIEW"

    # 3. Operations verifies KYC
    rev_kyc = client.post(
        f"/api/v1/clients/{cid}/kyc/review",
        headers=ops_headers,
        json={"decision": "VERIFIED", "reviewer_notes": "Synthetic checklist completed."},
    )
    assert rev_kyc.status_code == 200
    assert rev_kyc.json()["status"] == "VERIFIED"

    # 4. Risk profile validation (invalid score rejected, valid score accepted)
    bad_rp = client.post(
        f"/api/v1/clients/{cid}/risk-profile",
        headers=pm_headers,
        json={
            "score": 150,
            "risk_category": "MODERATE",
            "horizon_years": 5,
            "investment_objective": "Wealth creation",
        },
    )
    assert bad_rp.status_code == 422

    ok_rp = client.post(
        f"/api/v1/clients/{cid}/risk-profile",
        headers=pm_headers,
        json={
            "score": 68,
            "risk_category": "MODERATE",
            "horizon_years": 6,
            "investment_objective": "Long-term index allocation (Demo)",
        },
    )
    assert ok_rp.status_code == 201
    assert ok_rp.json()["risk_category"] == "MODERATE"

    # 5. Mandate v1 and v2 versioning
    m1 = client.post(
        f"/api/v1/clients/{cid}/mandates",
        headers=pm_headers,
        json={"min_investment_inr": "2500000.0000", "max_single_instrument_pct": "50.0000"},
    )
    assert m1.status_code == 201
    assert m1.json()["version_no"] == 1
    assert m1.json()["status"] == "ACTIVE"

    m2 = client.post(
        f"/api/v1/clients/{cid}/mandates",
        headers=pm_headers,
        json={"min_investment_inr": "2500000.0000", "max_single_instrument_pct": "45.0000"},
    )
    assert m2.status_code == 201
    assert m2.json()["version_no"] == 2
    mandates = client.get(f"/api/v1/clients/{cid}/mandates", headers=kavya_headers).json()
    assert mandates[0]["status"] == "ACTIVE"
    assert mandates[1]["status"] == "SUPERSEDED"

    # 6. Accept all 3 agreements -> onboarding_status transitions to ACTIVE
    ags = client.get(f"/api/v1/clients/{cid}/agreements", headers=kavya_headers).json()
    assert len(ags) == 3
    for ag in ags:
        acc = client.post(
            f"/api/v1/clients/{cid}/agreements/accept",
            headers=kavya_headers,
            json={
                "agreement_version_id": ag["id"],
                "consent_text": f"I accept {ag['title']} for local demo.",
            },
        )
        assert acc.status_code == 200
        assert acc.json()["accepted"] is True

    detail = client.get(f"/api/v1/clients/{cid}", headers=kavya_headers).json()
    assert detail["onboarding_status"] == "ACTIVE"
