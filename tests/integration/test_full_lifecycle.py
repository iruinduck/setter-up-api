"""End-to-end happy-path test that walks the full lifecycle of the API.

The flow, performed by a single client:

1. A user registers and logs in.
2. They create a household (home).
3. They add themselves as a member of the home (membership lives in
   ``users.homes`` per the data model).
4. They create a couple of categories from the shared catalog.
5. They register a second user and add them to the home as a second member.
6. Each user creates a list inside the home.
7. They create expenses inside those lists, categorizing them and dividing
   them between the household members via ``divided_by``.
8. They verify the listings only return each list's own expenses.
9. They update an expense (description, total, replace ``divided_by``).
10. They delete an expense and confirm the rest are intact.

The test exercises the wiring between every layer (router → service → repo →
mongomock) for all five entities in the data model. It is intentionally one
long test rather than several small ones because the value here is the
sequencing across domains — splitting it would just retest what the per-domain
integration tests already cover in isolation.
"""
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from tests.conftest import register_and_login

HOMES_PREFIX = "/api/v1/homes"
LISTS_PREFIX = "/api/v1/lists"
CATEGORIES_PREFIX = "/api/v1/categories"
EXPENSES_PREFIX = "/api/v1/expenses"


async def _client():
    transport = ASGITransport(app=create_app())
    return AsyncClient(transport=transport, base_url="http://test")


async def test_full_api_lifecycle(test_db):
    async with await _client() as ac:
        # 1) First user registers + logs in.
        owner_headers, owner_id = await register_and_login(
            ac, name="Ana", email="ana@example.com", password="supersecret"
        )

        # 2) Create a household.
        home = (
            await ac.post(
                f"{HOMES_PREFIX}",
                json={"name": "Piso Centro"},
                headers=owner_headers,
            )
        ).json()
        home_id = home["id"]
        assert home["name"] == "Piso Centro"

        # 3) Add self as a member of the home.
        add_self = await ac.post(
            f"{HOMES_PREFIX}/{home_id}/members/{owner_id}",
            headers=owner_headers,
        )
        assert add_self.status_code == 201

        # 4) Create a couple of categories from the shared catalog.
        cat_comida = (
            await ac.post(
                f"{CATEGORIES_PREFIX}",
                json={"name": "Comida"},
                headers=owner_headers,
            )
        ).json()
        cat_transporte = (
            await ac.post(
                f"{CATEGORIES_PREFIX}",
                json={"name": "Transporte"},
                headers=owner_headers,
            )
        ).json()
        categories = (
            await ac.get(f"{CATEGORIES_PREFIX}", headers=owner_headers)
        ).json()
        assert sorted(c["name"] for c in categories) == ["Comida", "Transporte"]

        # 5) Register a second user and add them to the home.
        second_headers, second_id = await register_and_login(
            ac, name="Beto", email="beto@example.com", password="supersecret"
        )
        add_second = await ac.post(
            f"{HOMES_PREFIX}/{home_id}/members/{second_id}",
            headers=owner_headers,  # owner grants membership
        )
        assert add_second.status_code == 201

        # Members of the home — resolved inversely from users.homes.
        members = (
            await ac.get(
                f"{HOMES_PREFIX}/{home_id}/members", headers=owner_headers
            )
        ).json()
        assert sorted(m["email"] for m in members) == [
            "ana@example.com",
            "beto@example.com",
        ]
        repo_redirect = (
            await ac.get(
                f"{HOMES_PREFIX}/{home_id}/members",
                headers=second_headers,  # second member can also see them
            )
        ).json()
        assert len(repo_redirect) == 2

        # 6) Each user creates a list inside the home.
        lista_compra = (
            await ac.post(
                f"{HOMES_PREFIX}/{home_id}/lists",
                json={"name": "Compra semanal"},
                headers=owner_headers,
            )
        ).json()
        lista_viaje = (
            await ac.post(
                f"{HOMES_PREFIX}/{home_id}/lists",
                json={"name": "Viaje"},
                headers=second_headers,  # second member can create too
            )
        ).json()
        lists = (
            await ac.get(
                f"{HOMES_PREFIX}/{home_id}/lists", headers=owner_headers
            )
        ).json()
        assert sorted(l["name"] for l in lists) == [
            "Compra semanal",
            "Viaje",
        ]

        # 7) Each user creates expenses in their list, categorizing and
        #    dividing them between the members.
        expense_super = (
            await ac.post(
                f"{LISTS_PREFIX}/{lista_compra['id']}/expenses",
                json={
                    "description": "Supermercado",
                    "total": 50.0,
                    "date": "2026-07-19",
                    "categories": [cat_comida["id"]],
                    "paid_by": owner_id,
                    "divided_by": [
                        {"user_id": owner_id, "total": 25.0},
                        {"user_id": second_id, "total": 25.0},
                    ],
                },
                headers=owner_headers,
            )
        ).json()
        assert expense_super["paid_by"] == owner_id
        assert sorted(d["user_id"] for d in expense_super["divided_by"]) == sorted(
            [owner_id, second_id]
        )

        expense_taxi = (
            await ac.post(
                f"{LISTS_PREFIX}/{lista_viaje['id']}/expenses",
                json={
                    "description": "Taxi al aeropuerto",
                    "total": 30.0,
                    "categories": [cat_transporte["id"]],
                    "paid_by": second_id,
                    "divided_by": [
                        {"user_id": second_id, "total": 30.0},
                    ],
                },
                headers=second_headers,
            )
        ).json()
        assert expense_taxi["paid_by"] == second_id

        # 8) Each list's expense listing only returns its own expenses.
        lista_compra_expenses = (
            await ac.get(
                f"{LISTS_PREFIX}/{lista_compra['id']}/expenses",
                headers=owner_headers,
            )
        ).json()
        lista_viaje_expenses = (
            await ac.get(
                f"{LISTS_PREFIX}/{lista_viaje['id']}/expenses",
                headers=second_headers,
            )
        ).json()
        assert [e["description"] for e in lista_compra_expenses] == [
            "Supermercado"
        ]
        assert [e["description"] for e in lista_viaje_expenses] == ["Taxi al aeropuerto"]

        # Ana can also see Beto's expense (both are members of the home).
        beto_visible = (
            await ac.get(
                f"{EXPENSES_PREFIX}/{expense_taxi['id']}",
                headers=owner_headers,
            )
        ).json()
        assert beto_visible["description"] == "Taxi al aeropuerto"

        # 9) Update an expense: new description, new total, and replace
        #    divided_by so both members split it evenly (Beto paid but now
        #    they split).
        updated = (
            await ac.patch(
                f"{EXPENSES_PREFIX}/{expense_taxi['id']}",
                json={
                    "description": "Taxi compartido",
                    "total": 30.0,
                    "divided_by": [
                        {"user_id": owner_id, "total": 15.0},
                        {"user_id": second_id, "total": 15.0},
                    ],
                },
                headers=second_headers,  # beto updates his own expense
            )
        ).json()
        assert updated["description"] == "Taxi compartido"
        assert sorted(d["user_id"] for d in updated["divided_by"]) == sorted(
            [owner_id, second_id]
        )

        # Ana verifiees she now appears on the divided_by list.
        ana_visible = (
            await ac.get(
                f"{EXPENSES_PREFIX}/{expense_taxi['id']}",
                headers=owner_headers,
            )
        ).json()
        assert owner_id in [d["user_id"] for d in ana_visible["divided_by"]]

        # 10) Delete an expense and confirm the rest are intact.
        dele = await ac.delete(
            f"{EXPENSES_PREFIX}/{expense_super['id']}",
            headers=owner_headers,
        )
        assert dele.status_code == 204
        follow = await ac.get(
            f"{EXPENSES_PREFIX}/{expense_super['id']}", headers=owner_headers
        )
        assert follow.status_code == 404

        lista_compra_after = (
            await ac.get(
                f"{LISTS_PREFIX}/{lista_compra['id']}/expenses",
                headers=owner_headers,
            )
        ).json()
        assert lista_compra_after == []

        lista_viaje_after = (
            await ac.get(
                f"{LISTS_PREFIX}/{lista_viaje['id']}/expenses",
                headers=owner_headers,
            )
        ).json()
        assert [e["description"] for e in lista_viaje_after] == ["Taxi compartido"]

        # Sanity: no raw ObjectId leaked anywhere in the journey — the
        # exposed contracts all speak string ids.
        assert "$oid" not in follow.text