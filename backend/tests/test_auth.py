from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from grovelet.auth import bearer_guard


def make_client(token: str) -> TestClient:
    app = FastAPI()

    @app.get("/private", dependencies=[Depends(bearer_guard(token))])
    def private() -> dict[str, bool]:
        return {"ok": True}

    return TestClient(app)


def test_matching_token_allows_access() -> None:
    with make_client("dev-token") as client:
        response = client.get("/private", headers={"Authorization": "Bearer dev-token"})
    assert response.status_code == 200
    assert response.json() == {"ok": True}


def test_missing_wrong_and_non_bearer_credentials_are_rejected() -> None:
    with make_client("dev-token") as client:
        for value in ("", "Bearer other", "Basic dev-token"):
            response = client.get("/private", headers={"Authorization": value})
            assert response.status_code == 401
            assert response.headers["WWW-Authenticate"] == "Bearer"


def test_empty_configuration_does_not_open_routes() -> None:
    with make_client("") as client:
        assert client.get("/private").status_code == 503
