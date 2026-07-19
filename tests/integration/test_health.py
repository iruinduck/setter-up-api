from httpx import ASGITransport, AsyncClient

from app.main import create_app


async def test_app_health():
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        response = await ac.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "app": "Setter Up API"}


async def test_db_health(test_db):
    # `test_db` fixture wires DatabaseManager to a mongomock-motor instance.
    app = create_app()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        response = await ac.get("/api/v1/health/db")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "setter_up_test"}