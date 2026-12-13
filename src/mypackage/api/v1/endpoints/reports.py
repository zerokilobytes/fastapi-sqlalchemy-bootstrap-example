import csv
import io
import json
from itertools import batched
from typing import List

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from mypackage import crud, schemas
from mypackage.database import get_db

router = APIRouter(tags=["reports"])

CSV_HEADER = [
    "user_id",
    "email",
    "is_active",
    "item_id",
    "item_title",
    "item_description",
]


def user_to_rows(user: schemas.User) -> List[list]:
    if not user.items:
        return [[user.id, user.email, user.is_active, "", "", ""]]
    return [
        [user.id, user.email, user.is_active, it.id, it.title, it.description or ""]
        for it in user.items
    ]


def stream_csv(users):
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(CSV_HEADER)
    for user in users:
        writer.writerows(user_to_rows(schemas.User.model_validate(user)))
        if buf.tell() > 64_000:
            yield buf.getvalue()
            buf.seek(0)
            buf.truncate(0)
    yield buf.getvalue()


def in_chunks(pieces, size=500):
    """Join many small string pieces into fewer, bigger sends."""
    for batch in batched(pieces, size):
        yield "".join(batch)


def stream_json(users):
    yield "["
    for i, user in enumerate(users):
        yield ("," if i else "") + schemas.User.model_validate(user).model_dump_json()
    yield "]"


@router.get("/users/report")
def users_report(
    fmt: str = Query("json", pattern="^(json|csv)$"),
    db: Session = Depends(get_db),
):
    users = crud.get_users_with_items(db)
    payload = [schemas.User.model_validate(u) for u in users]

    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(CSV_HEADER)
        for user in payload:
            writer.writerows(user_to_rows(user))
        return Response(buf.getvalue(), media_type="text/csv")

    body = json.dumps([u.model_dump() for u in payload], separators=(",", ":"))
    return Response(body, media_type="application/json")
