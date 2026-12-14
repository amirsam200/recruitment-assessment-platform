def test_operations_api_does_not_accept_hr_session_cookie(client):
    response = client.get(
        "/api/v1/ops/organizations",
        cookies={"okala_hr_session": "not-a-valid-operations-session"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "OPS_AUTH_REQUIRED"


def test_hr_api_does_not_accept_operations_session_cookie(client):
    response = client.get(
        "/api/v1/auth/me",
        cookies={"okala_ops_session": "not-a-valid-hr-session"},
    )
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"
