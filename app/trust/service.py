"""TrustService and WeightService (C7; business-logic-model sections 2 and 3).

Every use case re-checks permissions with `can_trust_action` (BR-U3-2.1) and commits once.
Weights are written only here, by `WeightService`, from the pure `compute_weight` (BR-U3-3.1).
"""

import logging
from collections import defaultdict
from collections.abc import Iterable, Mapping

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, func, select

from app.clock import Clock
from app.courses.models import CourseContext
from app.errors import NotFound, PermissionDenied
from app.rerun import Collision, run_with_rerun
from app.sources.enums import SourceKind
from app.sources.models import Source
from app.trust.enums import AgreementOutcome, TrustAction
from app.trust.models import AgreementRecord, Endorsement, SlidesFlag, Upvote
from app.trust.rules import can_trust_action, denial_message
from app.trust.views import RankingExplanation, SourceWeight, TrustSummary
from app.trust.weighting import (
    DEFAULT_WEIGHT_CONFIG,
    PRECEDENCE,
    SEARCH_LINE,
    WeightConfig,
    WeightInputs,
    compute_weight,
    ranking_lines,
)

log = logging.getLogger(__name__)

MSG_NOTE_NOT_FOUND = "Note not found"  # same text as U2's message
BACKFILL_BATCH = 200


def _in(column, ids: Iterable[int]):
    return col(column).in_(list(ids))


def _counts(session: Session, model, source_ids: list[int]) -> dict[int, int]:
    rows = session.exec(select(model.source_id, func.count())
                        .where(_in(model.source_id, source_ids)).group_by(model.source_id))
    return dict(rows.all())


class WeightService:
    """BR-U3-3.9 to 3.11. Never commits except in `recompute_all` (callers own transactions)."""

    def __init__(self, session: Session, config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> None:
        self.session = session
        self.config = config

    def inputs(self, source_ids: Iterable[int]) -> dict[int, WeightInputs]:
        ids = sorted(set(source_ids))
        if not ids:
            return {}
        kinds = dict(self.session.exec(select(Source.id, Source.kind)
                                       .where(_in(Source.id, ids))).all())
        upvotes = _counts(self.session, Upvote, ids)
        flags = _counts(self.session, SlidesFlag, ids)
        endorsed = set(self.session.exec(select(Endorsement.source_id)
                                         .where(_in(Endorsement.source_id, ids))).all())
        agreed: dict[int, int] = defaultdict(int)
        total: dict[int, int] = defaultdict(int)
        for source_id, outcome, n in self.session.exec(
                select(AgreementRecord.source_id, AgreementRecord.outcome, func.count())
                .where(_in(AgreementRecord.source_id, ids))
                .group_by(AgreementRecord.source_id, AgreementRecord.outcome)):
            total[source_id] += n
            if AgreementOutcome(outcome) is AgreementOutcome.agreed:
                agreed[source_id] += n
        return {
            source_id: WeightInputs(
                kind=SourceKind(kind), upvotes=upvotes.get(source_id, 0),
                flags=flags.get(source_id, 0), endorsed=source_id in endorsed,
                agreed=agreed[source_id], comparisons=total[source_id])
            for source_id, kind in kinds.items()
        }

    def recompute_many(self, source_ids: Iterable[int]) -> dict[int, float]:
        """Compute and store weights in the caller's transaction (no commit)."""
        weights = {source_id: compute_weight(inputs, self.config)
                   for source_id, inputs in self.inputs(source_ids).items()}
        if not weights:
            return {}
        for source in self.session.exec(select(Source).where(_in(Source.id, weights))):
            if source.weight != weights[source.id]:
                source.weight = weights[source.id]
                self.session.add(source)
        self.session.flush()
        return weights

    def recompute(self, source_id: int) -> float | None:
        return self.recompute_many([source_id]).get(source_id)

    def recompute_all(self) -> int:
        """Startup backfill (Q7: A): every source, in batches, one commit per batch."""
        ids = list(self.session.exec(select(Source.id).order_by(Source.id)).all())
        for start in range(0, len(ids), BACKFILL_BATCH):
            try:
                self.recompute_many(ids[start:start + BACKFILL_BATCH])
                self.session.commit()
            except BaseException:
                self.session.rollback()
                raise
        return len(ids)

    def get_weights(self, source_ids: Iterable[int]) -> dict[int, SourceWeight]:
        ids = sorted(set(source_ids))
        if not ids:
            return {}
        inputs = self.inputs(ids)
        stored = dict(self.session.exec(select(Source.id, Source.weight)
                                        .where(_in(Source.id, ids))).all())
        return {source_id: SourceWeight(source_id, stored[source_id], i.upvotes, i.flags,
                                        i.endorsed)
                for source_id, i in inputs.items()}

    def ranking_explanation(self) -> RankingExplanation:
        return RankingExplanation(PRECEDENCE, ranking_lines(self.config), SEARCH_LINE)


class TrustService:
    def __init__(self, session: Session, clock: Clock,
                 config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> None:
        self.session = session
        self.clock = clock
        self.weights = WeightService(session, config)

    # --- helpers -------------------------------------------------------------------------------

    def _get(self, ctx: CourseContext, source_id: int) -> Source:
        source = self.session.get(Source, source_id, populate_existing=True)
        if source is None or source.course_id != ctx.course.id:
            raise NotFound(MSG_NOTE_NOT_FOUND)
        return source

    def _require(self, ctx: CourseContext, source: Source, action: TrustAction) -> None:
        own = source.uploader_id is not None and source.uploader_id == ctx.user.id
        kind = SourceKind(source.kind)
        if not can_trust_action(action, ctx.role, own, kind):
            raise PermissionDenied(denial_message(action, ctx.role, own, kind))

    def _toggle(self, ctx: CourseContext, source_id: int, model, action: TrustAction) -> bool:
        """BR-U3-1.2, 1.3, 1.5: add or remove the viewer's row, recompute, commit."""

        def use_case() -> bool:
            source = self._get(ctx, source_id)
            self._require(ctx, source, action)
            existing = self.session.exec(select(model).where(
                model.source_id == source_id, model.user_id == ctx.user.id)).first()
            try:
                if existing is not None:
                    self.session.delete(existing)
                    on = False
                else:
                    self.session.add(model(source_id=source_id, user_id=ctx.user.id,
                                           created_at=self.clock.now()))
                    on = True
                self.session.flush()
                self.weights.recompute(source_id)
                self.session.commit()
            except IntegrityError as error:
                self.session.rollback()
                raise Collision() from error
            except BaseException:
                self.session.rollback()
                raise
            return on

        on = run_with_rerun(use_case)
        log.info("%s %s: source %s by user %s", action.value, "added" if on else "removed",
                 source_id, ctx.user.id)
        return on

    # --- signals (US-5.1, US-5.2, US-5.3) ------------------------------------------------------

    def toggle_upvote(self, ctx: CourseContext, source_id: int) -> bool:
        return self._toggle(ctx, source_id, Upvote, TrustAction.upvote)

    def toggle_slides_flag(self, ctx: CourseContext, source_id: int) -> bool:
        return self._toggle(ctx, source_id, SlidesFlag, TrustAction.slides_flag)

    def set_endorsement(self, ctx: CourseContext, source_id: int, endorsed: bool) -> None:
        """BR-U3-1.4: course instructors; idempotent; one endorsement per source."""

        def use_case() -> None:
            source = self._get(ctx, source_id)
            self._require(ctx, source, TrustAction.endorse)
            try:
                changed = self._set_endorsed([source_id], ctx.user.id, endorsed)
                if changed:
                    self.weights.recompute(source_id)
                self.session.commit()
            except IntegrityError as error:
                self.session.rollback()
                raise Collision() from error
            except BaseException:
                self.session.rollback()
                raise

        run_with_rerun(use_case)
        log.info("Endorsement %s: source %s by user %s", "set" if endorsed else "removed",
                 source_id, ctx.user.id)

    def _set_endorsed(self, source_ids: Iterable[int], user_id: int, endorsed: bool) -> set[int]:
        """No commit, no permission check: used by `set_endorsement` and conflict resolution.
        Returns the sources whose endorsement changed."""
        ids = set(source_ids)
        if not ids:
            return set()
        existing = set(self.session.exec(select(Endorsement.source_id)
                                         .where(_in(Endorsement.source_id, ids))).all())
        if endorsed:
            changed = ids - existing
            for source_id in sorted(changed):
                self.session.add(Endorsement(source_id=source_id, endorsed_by=user_id,
                                             created_at=self.clock.now()))
        else:
            changed = existing
            if changed:
                self.session.exec(delete(Endorsement).where(_in(Endorsement.source_id, changed)))
        self.session.flush()
        return changed

    def endorse_sources(self, source_ids: Iterable[int], user_id: int) -> set[int]:
        """BR-U3-8.2: endorse notes and website sources (never instructor material); no commit."""
        ids = set(source_ids)
        if not ids:
            return set()
        eligible = set(self.session.exec(select(Source.id).where(
            _in(Source.id, ids),
            col(Source.kind).in_([SourceKind.student_note, SourceKind.website]))).all())
        return self._set_endorsed(eligible, user_id, True)

    # --- agreement records (C11 writes them through here) --------------------------------------

    def record_agreement(self, conflict_id: int,
                         outcomes: Mapping[int, AgreementOutcome]) -> set[int]:
        """BR-U3-7.4: replace the conflict's records as a set; no commit. Returns the sources
        whose record was added, removed or flipped (they need a recompute, BR-U3-7.5)."""
        old = {source_id: AgreementOutcome(outcome) for source_id, outcome in self.session.exec(
            select(AgreementRecord.source_id, AgreementRecord.outcome)
            .where(AgreementRecord.conflict_id == conflict_id)).all()}
        new = dict(outcomes)
        if old == new:
            return set()
        self.session.exec(delete(AgreementRecord).where(AgreementRecord.conflict_id == conflict_id))
        now = self.clock.now()
        for source_id, outcome in sorted(new.items()):
            self.session.add(AgreementRecord(conflict_id=conflict_id, source_id=source_id,
                                             outcome=outcome, created_at=now))
        self.session.flush()
        return {s for s in set(old) | set(new) if old.get(s) != new.get(s)}

    # --- reads ---------------------------------------------------------------------------------

    def course_has_endorsements(self, course_id: int) -> bool:
        """BR-U3-1.7 (FR-5.4): for U4's "no instructor has endorsed any source" note."""
        return self.session.exec(
            select(Endorsement.id).join(Source, Source.id == Endorsement.source_id)
            .where(Source.course_id == course_id).limit(1)).first() is not None

    def trust_summaries(self, ctx: CourseContext, source_ids: Iterable[int] | None = None
                        ) -> dict[int, TrustSummary]:
        """Badges and controls for the viewer; all course sources when `source_ids` is None.
        Counts only, never who upvoted or flagged (BR-U3-2.3)."""
        query = select(Source.id, Source.kind, Source.uploader_id).where(
            Source.course_id == ctx.course.id)
        if source_ids is not None:
            wanted = list(set(source_ids))
            if not wanted:
                return {}
            query = query.where(_in(Source.id, wanted))
        rows = list(self.session.exec(query).all())
        ids = [row[0] for row in rows]
        if not ids:
            return {}
        upvotes = _counts(self.session, Upvote, ids)
        flags = _counts(self.session, SlidesFlag, ids)
        endorsed = set(self.session.exec(select(Endorsement.source_id)
                                         .where(_in(Endorsement.source_id, ids))).all())
        my_upvotes = set(self.session.exec(select(Upvote.source_id).where(
            _in(Upvote.source_id, ids), Upvote.user_id == ctx.user.id)).all())
        my_flags = set(self.session.exec(select(SlidesFlag.source_id).where(
            _in(SlidesFlag.source_id, ids), SlidesFlag.user_id == ctx.user.id)).all())
        summaries: dict[int, TrustSummary] = {}
        for source_id, kind, uploader_id in rows:
            kind = SourceKind(kind)
            own = uploader_id is not None and uploader_id == ctx.user.id
            summaries[source_id] = TrustSummary(
                source_id=source_id, course_id=ctx.course.id,
                signals_apply=kind in (SourceKind.student_note, SourceKind.website),
                own_source=own, upvotes=upvotes.get(source_id, 0),
                upvoted_by_me=source_id in my_upvotes, flags=flags.get(source_id, 0),
                flagged_by_me=source_id in my_flags, endorsed=source_id in endorsed,
                can_upvote=can_trust_action(TrustAction.upvote, ctx.role, own, kind),
                can_flag=can_trust_action(TrustAction.slides_flag, ctx.role, own, kind),
                can_endorse=can_trust_action(TrustAction.endorse, ctx.role, own, kind),
            )
        return summaries

    def trust_summary(self, ctx: CourseContext, source_id: int) -> TrustSummary:
        summary = self.trust_summaries(ctx, [source_id]).get(source_id)
        if summary is None:
            raise NotFound(MSG_NOTE_NOT_FOUND)
        return summary
