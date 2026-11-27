from httpx import AsyncClient
from sqlalchemy.exc import OperationalError

from app.core.database import get_session
from app.main import app


class UnreachableSession:
    async def execute(self, *_args, **_kwargs):
        raise OperationalError("SELECT 1", {}, ConnectionRefusedError("down"))


async def test_health_returns_ok_without_authentication(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


async def test_health_returns_503_with_project_error_shape_when_database_is_down(
    client: AsyncClient,
) -> None:
    async def override_unreachable_session():
        yield UnreachableSession()

    app.dependency_overrides[get_session] = override_unreachable_session

    response = await client.get("/api/v1/health")

    assert response.status_code == 503
    body = response.json()
    assert body["code"] == "database_unavailable"
    assert body["message"] == "La base de datos no está disponible"
    assert "details" in body
