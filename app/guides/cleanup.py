"""U4's step in U2's `remove_source_rows` (BR-U4-9.1; Flow F)."""

from collections.abc import Iterable

from sqlmodel import Session, col, update

from app.guides.models import GuideCitation


def clear_guide_citations(session: Session, source_ids: Iterable[int]) -> None:
    """Citations of deleted sources keep their number but lose the source, so saved guides
    show "(removed note)". Does not commit: runs inside U2's delete transaction."""
    ids = list(source_ids)
    if not ids:
        return
    session.exec(update(GuideCitation).where(col(GuideCitation.source_id).in_(ids))
                 .values(source_id=None))
