"""U3's part of U2's single delete step (BR-U3-9.1; business-logic-model 5.4).

`app.sources.service.remove_source_rows` calls `remove_trust_rows` first, in the same
transaction, for every way a source disappears: delete (US-4.5), a Refresh replacing website
sources, and instructor material replacing a duplicate website source (A4). No commit.
"""

from collections.abc import Iterable

from sqlmodel import Session, col, delete, select

from app.clock import Clock, SystemClock
from app.conflicts.models import ConflictSupport, ConflictVersion
from app.trust.models import AgreementRecord, Endorsement, SlidesFlag, Upvote
from app.trust.service import WeightService


def remove_trust_rows(session: Session, source_ids: Iterable[int],
                      clock: Clock | None = None) -> None:
    ids = sorted(set(source_ids))
    if not ids:
        return
    conflict_ids = set(session.exec(
        select(ConflictVersion.conflict_id)
        .join(ConflictSupport, ConflictSupport.version_id == ConflictVersion.id)
        .where(col(ConflictSupport.source_id).in_(ids))).all())
    conflict_ids |= set(session.exec(select(AgreementRecord.conflict_id).where(
        col(AgreementRecord.source_id).in_(ids))).all())
    for model in (Upvote, SlidesFlag, Endorsement, AgreementRecord, ConflictSupport):
        session.exec(delete(model).where(col(model.source_id).in_(ids)))
    session.flush()
    if not conflict_ids:
        return
    # Imported here: app.sources.service imports this module, and ConflictService imports
    # app.sources.service (for the presenter), so a top-level import would be circular.
    from app.conflicts.service import ConflictService

    changed = ConflictService(session, clock or SystemClock()).rebuild_after_removal(conflict_ids)
    WeightService(session).recompute_many(changed - set(ids))
