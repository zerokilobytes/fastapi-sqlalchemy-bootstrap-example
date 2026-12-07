import csv
import io

import pytest
from sqlalchemy import event

from mypackage import models

USERS = 20
ITEMS_PER_USER = 3


@pytest.fixture(scope="module", autouse=True)
def seeded(test_db):
    for u in range(1, USERS + 1):
        user = models.User(email=f"r{u}@example.com", password="x")
        user.items = [
            models.Item(title=f"t{u}-{i}", description=f"d{u}-{i}")
            for i in range(ITEMS_PER_USER)
        ]
        test_db.add(user)
    test_db.commit()


@pytest.fixture
def query_count(test_db):
    engine = test_db.get_bind()
    statements = []

    def on_execute(conn, cursor, statement, *args):
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", on_execute)
    yield statements
    event.remove(engine, "before_cursor_execute", on_execute)


def test_report_json_shape(test_client):
    response = test_client.get("/api/users/report?fmt=json")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/json")
    users = response.json()
    assert len(users) == USERS
    assert [u["id"] for u in users] == sorted(u["id"] for u in users)
    assert all(len(u["items"]) == ITEMS_PER_USER for u in users)
    assert "password" not in users[0]


def test_report_csv_rows(test_client):
    response = test_client.get("/api/users/report?fmt=csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(response.text)))
    assert rows[0][:2] == ["user_id", "email"]
    assert len(rows) - 1 == USERS * ITEMS_PER_USER


def test_report_query_count_is_constant(test_client, query_count):
    response = test_client.get("/api/users/report?fmt=json")
    assert response.status_code == 200
    assert len(query_count) <= 5, f"N+1 detected: {len(query_count)} queries"
