import time

from fastapi.testclient import TestClient

from src.api import create_app
from src.examples import EXAMPLES


def completed(client, run_id):
    for _ in range(100):
        response = client.get("/api/v1/runs/" + run_id)
        assert response.status_code == 200
        if response.json()["status"] != "running":
            return response.json()
        time.sleep(0.05)
    raise AssertionError("Run did not finish")


def test_job_history_metrics_and_delete(assistant):
    with TestClient(create_app(assistant.config, assistant)) as client:
        assert client.get("/health").status_code == 200
        job = client.post("/api/v1/generate", json={"question": EXAMPLES["Factorial"].question})
        assert job.status_code == 202
        result = completed(client, job.json()["id"])
        assert result["status"] == "passed"
        assert client.get("/api/v1/metrics").json()["repaired"] == 1
        assert client.get("/api/v1/history").json()[0]["id"] == result["id"]
        path = "/api/v1/runs/" + result["id"]
        assert client.delete(path).status_code == 200
        assert client.get(path).status_code == 404


def test_mode_validation(assistant):
    with TestClient(create_app(assistant.config, assistant)) as client:
        example = EXAMPLES["Average"]
        req = {"question": example.question}
        assert client.post("/api/v1/debug", json=req).status_code == 422
        assert client.post("/api/v1/generate", json={**req, "max_iterations": 0}).status_code == 422
        job = client.post("/api/v1/review", json={**req, "code": example.original})
        assert completed(client, job.json()["id"])["status"] == "reviewed"


def test_api_key(assistant):
    from pydantic import SecretStr

    assistant.config.api_key = SecretStr("test")
    with TestClient(create_app(assistant.config, assistant)) as client:
        assert client.get("/api/v1/settings").status_code == 401
        res = client.get("/api/v1/settings", headers={"X-API-Key": "test"})
        assert res.status_code == 200 and "api_key" not in res.json()


def test_gemini_is_opt_in_and_secret_stays_on_server(assistant):
    from pydantic import SecretStr

    with TestClient(create_app(assistant.config, assistant)) as client:
        assert "gemini" not in client.get("/api/v1/settings").json()["models"]
        assert (
            client.post(
                "/api/v1/generate", json={"provider": "gemini", "question": "write code"}
            ).status_code
            == 503
        )
        assistant.config.gemini_api_key = SecretStr("dummy-key")
        res = client.get("/api/v1/settings")
        assert res.json()["models"]["gemini"] == assistant.config.gemini_model
        assert res.json()["provider"] == "demo"
        assert "dummy-key" not in res.text
