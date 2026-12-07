import csv
import io
import json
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
