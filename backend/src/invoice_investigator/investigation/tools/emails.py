"""Search bounded supplier emails and expand complete threads within the result limit."""

import re
from datetime import date

from sqlalchemy import ColumnElement, DateTime, cast, or_, select
from sqlalchemy.orm import Session

from ...db.v1.models import Email
from ..result import Evidence
from . import LIMIT, Arguments, Scope, SearchTerm


class Search(Arguments):
    term: SearchTerm | None = None
    thread_id: SearchTerm | None = None
    from_date: date | None = None
    through_date: date | None = None


def describe(mail: Email, term: str | None = None) -> Evidence:
    index = mail.body.lower().find(term.lower()) if term else -1
    start = max(0, index - 200)
    return Evidence(
        ref=f"email:{mail.id}",
        excerpt=(
            f"{mail.sent_at.isoformat()} | thread {mail.thread_id} | {mail.sender} to {mail.recipient} | "
            f"{mail.subject[:240]}\n{mail.body[start : start + 1200]}"
        ),
    )


def expand(
    db: Session, supplier_id: str, thread_ids: list[str], term: str | None
) -> list[Evidence]:
    statement = (
        select(Email)
        .where(Email.supplier_id == supplier_id, Email.thread_id.in_(thread_ids))
        .order_by(Email.sent_at, Email.id)
        .limit(LIMIT)
    )
    return [describe(mail, term) for mail in db.scalars(statement)]


def directly_related(db: Session, scope: Scope) -> list[Evidence]:
    if not scope.supplier_id or not scope.po_number:
        return []
    exact_reference = rf"\m{re.escape(scope.po_number)}\M"
    predicates: list[ColumnElement[bool]] = [
        Email.subject.bool_op("~*")(exact_reference),
        Email.body.bool_op("~*")(exact_reference),
    ]
    if scope.purchase_order_id:
        predicates.append(Email.purchase_order_id == scope.purchase_order_id)
    threads = db.scalars(
        select(Email.thread_id)
        .where(Email.supplier_id == scope.supplier_id, or_(*predicates))
        .distinct()
        .order_by(Email.thread_id)
        .limit(LIMIT)
    ).all()
    return expand(db, scope.supplier_id, list(threads), scope.po_number)


def search(db: Session, scope: Scope, args: Search) -> list[Evidence]:
    if not scope.supplier_id or not (
        args.term or args.thread_id or args.from_date or args.through_date
    ):
        return []
    statement = select(Email.thread_id).where(Email.supplier_id == scope.supplier_id)
    if args.term:
        statement = statement.where(
            or_(
                Email.subject.icontains(args.term, autoescape=True),
                Email.body.icontains(args.term, autoescape=True),
            )
        )
    if args.thread_id:
        statement = statement.where(Email.thread_id == args.thread_id)
    if args.from_date:
        statement = statement.where(Email.sent_at >= cast(args.from_date.isoformat(), DateTime))
    if args.through_date:
        from datetime import timedelta

        end = args.through_date + timedelta(days=1) if args.through_date < date.max else date.max
        statement = statement.where(Email.sent_at < cast(end.isoformat(), DateTime))
    threads = db.scalars(statement.distinct().order_by(Email.thread_id).limit(LIMIT)).all()
    return expand(db, scope.supplier_id, list(threads), args.term)
