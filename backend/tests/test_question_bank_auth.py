def test_question_bank_requires_hr_authentication(client):
    response = client.get("/api/v1/hr/question-bank")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"


def test_question_categories_require_hr_authentication(client):
    response = client.get("/api/v1/hr/question-categories")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "AUTH_REQUIRED"
