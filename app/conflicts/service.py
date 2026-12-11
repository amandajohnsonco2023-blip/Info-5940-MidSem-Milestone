"""ConflictService (C11; business-logic-model section 5; FR-8).

The model only groups passages into versions (`grouping.py`); the majority, labels, agreement
records and weights are decided by plain code (`decisions.py`, C7). The model call happens
before any write, so no write lock is held while waiting for it (as U2's UR1).
"""

import logging
from collections import defaultdict
from collections.abc import Iterable, Sequence

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, delete, select

from app.clock import Clock
from app.conflicts.decisions import (
    MSG_TOPIC,
    TOPIC_MAX,
    VersionSupport,
    agreement_outcomes,
    decide_majority,
    is_split,
    label_versions,
    normalize_topic,
    order_versions,
    winner,
)
from app.conflicts.enums import ConflictStatus
from app.conflicts.grouping import (
    SYSTEM,
    ComparedPassage,
    ValidVersion,
    VersionGrouping,
    build_prompt,
    distinct_sources,
    select_passages,
    validate_grouping,
)
from app.conflicts.models import Conflict, ConflictResolution, ConflictSupport, ConflictVersion
from app.conflicts.views import (
    ComparisonResult,
    ConflictVersionView,
    ConflictView,
    ResolvedConflict,
    SupportView,
)
from app.courses.models import CourseContext, Lecture
from app.errors import NotFound, PermissionDenied, ValidationFailed
from app.llm.types import Message, ModelClient
from app.rerun import Collision, run_with_rerun
from app.sources.enums import SourceKind
from app.sources.models import Source
from app.sources.service import SourceService
from app.sources.views import LectureRef
from app.trust.enums import TrustAction
from app.trust.models import AgreementRecord, Endorsement, SlidesFlag
from app.trust.rules import MSG_COURSE_INSTRUCTORS_ONLY, can_trust_action
from app.trust.service import TrustService, WeightService
from app.trust.weighting import precedence_rank, upvote_score

log = logging.getLogger(__name__)

MSG_CONFLICT_NOT_FOUND = "Disagreement not found"
MSG_VERSION = "Choose one of the versions."
MSG_LECTURE_NOT_FOUND = "Lecture not found"


class ConflictService:
    def __init__(self, session: Session, clock: Clock, model: ModelClient | None = None) -> None:
        self.session = session
        self.clock = clock
        self.model = model

    # --- helpers -------------------------------------------------------------------------------

    def _now(self):
        return self.clock.now()

    def _trust(self) -> TrustService:
        return TrustService(self.session, self.clock)

    def _require_staff(self, ctx: CourseContext, action: TrustAction) -> None:
        if not can_trust_action(action, ctx.role, False):
            raise PermissionDenied(MSG_COURSE_INSTRUCTORS_ONLY)

    def _find(self, course_id: int, lecture_id: int | None, key: str) -> Conflict | None:
        """BR-U3-6.6: the service checks the key itself (null lecture IDs are distinct in SQL)."""
        lecture_match = (col(Conflict.lecture_id).is_(None) if lecture_id is None
                         else Conflict.lecture_id == lecture_id)
        return self.session.exec(select(Conflict).where(
            Conflict.course_id == course_id, lecture_match,
            Conflict.topic_key == key).order_by(Conflict.id)).first()

    def _get(self, ctx: CourseContext, conflict_id: int) -> Conflict:
        conflict = self.session.get(Conflict, conflict_id, populate_existing=True)
        if conflict is None or conflict.course_id != ctx.course.id:
            raise NotFound(MSG_CONFLICT_NOT_FOUND)
        return conflict

    def _versions(self, conflict_id: int) -> list[ConflictVersion]:
        return list(self.session.exec(select(ConflictVersion).where(
            ConflictVersion.conflict_id == conflict_id).order_by(ConflictVersion.position)))

    def _supports(self, version_ids: list[int]) -> dict[int, list[ConflictSupport]]:
        result: dict[int, list[ConflictSupport]] = defaultdict(list)
        if version_ids:
            for support in self.session.exec(select(ConflictSupport).where(
                    col(ConflictSupport.version_id).in_(version_ids))
                    .order_by(ConflictSupport.id)):
                result[support.version_id].append(support)
        return result

    def _instructor_ids(self, source_ids: Iterable[int]) -> frozenset[int]:
        ids = list(set(source_ids))
        if not ids:
            return frozenset()
        return frozenset(self.session.exec(select(Source.id).where(
            col(Source.id).in_(ids), Source.kind == SourceKind.professor_material)).all())

    def _support_model(self, versions: list[ConflictVersion],
                       supports: dict[int, list[ConflictSupport]]) -> list[VersionSupport]:
        instructor = self._instructor_ids(s.source_id for v in supports.values() for s in v)
        return [VersionSupport(v.id, frozenset(s.source_id for s in supports.get(v.id, [])),
                               instructor) for v in versions]

    def _resolution(self, conflict_id: int) -> ConflictResolution | None:
        return self.session.exec(select(ConflictResolution).where(
            ConflictResolution.conflict_id == conflict_id)).first()

    def _apply_decision(self, conflict: Conflict) -> set[int]:
        """Recompute the majority and replace the agreement records from the current versions
        (BR-U3-6.1, 7.1 to 7.4). No commit. Returns sources whose records changed."""
        versions = self._versions(conflict.id)
        model = self._support_model(versions, self._supports([v.id for v in versions]))
        decision = decide_majority(model)
        conflict.majority_version_id = decision.majority_index
        self.session.add(conflict)
        resolution = self._resolution(conflict.id)
        chosen = resolution.version_id if resolution else None
        outcomes = agreement_outcomes(model, winner(decision, chosen))
        return self._trust().record_agreement(conflict.id, outcomes)

    # --- compare (US-8.1; U4's compare_passages tool and U5's analysis) ------------------------

    def compare(self, ctx: CourseContext, topic: str, passages: Sequence,
                lecture_id: int | None = None) -> ComparisonResult:
        """business-logic-model 5.1. `passages` are U3 `RetrievedPassage`s (or anything with
        `passage_id`, `text` and `public_source`). Model errors propagate; nothing is stored."""
        if self.model is None:
            raise RuntimeError("ConflictService.compare needs a model client")
        clean = " ".join((topic or "").split())
        if not clean or len(clean) > TOPIC_MAX:
            raise ValidationFailed({"topic": MSG_TOPIC})
        key = normalize_topic(clean)
        if not key:
            raise ValidationFailed({"topic": MSG_TOPIC})
        if lecture_id is not None:
            lecture = self.session.get(Lecture, lecture_id)
            if lecture is None or lecture.course_id != ctx.course.id:
                raise NotFound(MSG_LECTURE_NOT_FOUND)
        existing = self._find(ctx.course.id, lecture_id, key)
        if existing is not None and existing.status is ConflictStatus.resolved:
            return ComparisonResult(True, self._view(ctx, existing))  # BR-U3-6.8
        compared = select_passages([
            ComparedPassage(p.passage_id, p.public_source.id, p.text,
                            p.public_source.kind is SourceKind.professor_material)
            for p in passages if p.public_source.course_id == ctx.course.id])
        if distinct_sources(compared) < 2:
            return ComparisonResult(False)  # BR-U3-5.1: no model call
        grouping = self.model.generate_structured(
            [Message.user(build_prompt(clean, compared))], VersionGrouping, system=SYSTEM)
        versions = validate_grouping(grouping, compared)
        if versions is None:
            log.info("Comparison on %r: no factual conflict", key)
            return ComparisonResult(False)  # BR-U3-5.7; an open conflict stays unchanged

        def use_case() -> int:
            try:
                conflict_id = self._store(ctx.course.id, lecture_id, clean, key, versions)
                self.session.commit()
                return conflict_id
            except IntegrityError as error:
                self.session.rollback()
                raise Collision() from error
            except BaseException:
                self.session.rollback()
                raise

        conflict_id = run_with_rerun(use_case)
        conflict = self.session.get(Conflict, conflict_id, populate_existing=True)
        log.info("Comparison on %r: conflict %s with %d versions", key, conflict_id,
                 len(versions))
        return ComparisonResult(True, self._view(ctx, conflict))

    def _store(self, course_id: int, lecture_id: int | None, topic: str, key: str,
               versions: list[ValidVersion]) -> int:
        """Create the conflict, or replace an open one's versions (BR-U3-6.7). No commit."""
        now = self._now()
        conflict = self._find(course_id, lecture_id, key)
        if conflict is not None and conflict.status is ConflictStatus.resolved:
            return conflict.id  # resolved meanwhile by another request: keep it (BR-U3-6.8)
        if conflict is None:
            conflict = Conflict(course_id=course_id, lecture_id=lecture_id, topic=topic,
                                topic_key=key, created_at=now, updated_at=now)
            self.session.add(conflict)
            self.session.flush()
        else:
            self._delete_versions(conflict.id)
            conflict.topic = topic
            conflict.updated_at = now
        instructor = self._instructor_ids(s for v in versions for s, _ in v.supports)
        draft = [VersionSupport(i, v.source_ids, instructor) for i, v in enumerate(versions)]
        ranks = self._best_ranks(draft, decide_majority(draft).majority_index)
        for position, index in enumerate(order_versions(draft, None, ranks)):
            version = ConflictVersion(conflict_id=conflict.id, position=position,
                                      statement=versions[index].statement)
            self.session.add(version)
            self.session.flush()
            for source_id, excerpt in versions[index].supports:
                self.session.add(ConflictSupport(version_id=version.id, source_id=source_id,
                                                 excerpt=excerpt))
        self.session.flush()
        changed = self._apply_decision(conflict)
        WeightService(self.session).recompute_many(changed)
        return conflict.id

    def _delete_versions(self, conflict_id: int) -> None:
        version_ids = [v.id for v in self._versions(conflict_id)]
        if version_ids:
            self.session.exec(delete(ConflictSupport).where(
                col(ConflictSupport.version_id).in_(version_ids)))
            self.session.exec(delete(ConflictVersion).where(
                col(ConflictVersion.id).in_(version_ids)))
        self.session.flush()

    def _best_ranks(self, versions: list[VersionSupport], majority: int | None
                    ) -> dict[int, tuple]:
        """The best FR-6.1 precedence rank among each version's sources (BR-U3-6.9)."""
        ids = sorted({s for v in versions for s in v.source_ids})
        if not ids:
            return {}
        kinds = dict(self.session.exec(select(Source.id, Source.kind)
                                       .where(col(Source.id).in_(ids))).all())
        endorsed = set(self.session.exec(select(Endorsement.source_id)
                                         .where(col(Endorsement.source_id).in_(ids))).all())
        flagged = set(self.session.exec(select(SlidesFlag.source_id)
                                        .where(col(SlidesFlag.source_id).in_(ids))).all())
        weights = WeightService(self.session).inputs(ids)
        ranks: dict[int, tuple] = {}
        for version in versions:
            ranks[version.index] = max((precedence_rank(
                SourceKind(kinds[s]), s in endorsed, version.index == majority, s in flagged,
                upvote_score(weights[s].upvotes if s in weights else 0))
                for s in version.source_ids if s in kinds), default=())
        return ranks

    # --- resolve (US-8.2) ----------------------------------------------------------------------

    def resolve(self, ctx: CourseContext, conflict_id: int, version_id: int,
                endorse: bool) -> ConflictView:
        """business-logic-model 5.2; BR-U3-8.1 to 8.3."""
        self._require_staff(ctx, TrustAction.resolve_conflict)

        def use_case() -> None:
            conflict = self._get(ctx, conflict_id)
            versions = {v.id: v for v in self._versions(conflict.id)}
            if version_id not in versions:
                raise ValidationFailed({"version_id": MSG_VERSION})
            try:
                now = self._now()
                resolution = self._resolution(conflict.id)
                if resolution is None:
                    resolution = ConflictResolution(conflict_id=conflict.id,
                                                    version_id=version_id,
                                                    resolved_by=ctx.user.id, resolved_at=now)
                else:
                    resolution.version_id = version_id
                    resolution.resolved_by = ctx.user.id
                    resolution.resolved_at = now
                self.session.add(resolution)
                conflict.status = ConflictStatus.resolved
                conflict.updated_at = now
                self.session.add(conflict)
                self.session.flush()
                changed = self._apply_decision(conflict)
                if endorse:
                    backers = [s.source_id for s in self._supports([version_id])[version_id]]
                    changed |= self._trust().endorse_sources(backers, ctx.user.id)
                WeightService(self.session).recompute_many(changed)
                self.session.commit()
            except IntegrityError as error:
                self.session.rollback()
                raise Collision() from error
            except BaseException:
                self.session.rollback()
                raise

        run_with_rerun(use_case)
        log.info("Conflict %s resolved to version %s by user %s (endorse=%s)", conflict_id,
                 version_id, ctx.user.id, endorse)
        return self.get(ctx, conflict_id)

    # --- removal (called by app.trust.cleanup inside U2's delete step) -------------------------

    def rebuild_after_removal(self, conflict_ids: Iterable[int]) -> set[int]:
        """business-logic-model 5.4 step 3, after the removed sources' supports and records are
        gone. No commit. Returns the sources whose agreement records changed."""
        changed: set[int] = set()
        for conflict_id in sorted(set(conflict_ids)):
            conflict = self.session.get(Conflict, conflict_id)
            if conflict is None:
                continue
            versions = self._versions(conflict_id)
            supports = self._supports([v.id for v in versions])
            empty = [v.id for v in versions if not supports.get(v.id)]
            resolution = self._resolution(conflict_id)
            if empty:
                if resolution is not None and resolution.version_id in empty:
                    self.session.delete(resolution)  # chosen side gone: back to open
                    conflict.status = ConflictStatus.open
                    resolution = None
                self.session.flush()
                self.session.exec(delete(ConflictVersion).where(
                    col(ConflictVersion.id).in_(empty)))
            remaining = len(versions) - len(empty)
            if remaining < 2:
                changed |= self._delete_conflict(conflict)
                continue
            for position, version in enumerate(v for v in versions if v.id not in empty):
                version.position = position
                self.session.add(version)
            self.session.flush()
            changed |= self._apply_decision(conflict)
        return changed

    def _delete_conflict(self, conflict: Conflict) -> set[int]:
        before = set(self.session.exec(select(AgreementRecord.source_id).where(
            AgreementRecord.conflict_id == conflict.id)).all())
        self.session.exec(delete(AgreementRecord).where(
            AgreementRecord.conflict_id == conflict.id))
        self.session.exec(delete(ConflictResolution).where(
            ConflictResolution.conflict_id == conflict.id))
        self._delete_versions(conflict.id)
        self.session.delete(conflict)
        self.session.flush()
        return before

    # --- reads ---------------------------------------------------------------------------------

    def list_conflicts(self, ctx: CourseContext, lecture_id: int | None = None,
                       status: ConflictStatus | None = None, no_lecture: bool = False
                       ) -> list[ConflictView]:
        """Course instructors; newest first (business-logic-model 5.3)."""
        self._require_staff(ctx, TrustAction.view_conflicts)
        query = select(Conflict).where(Conflict.course_id == ctx.course.id)
        if status is not None:
            query = query.where(Conflict.status == status)
        if no_lecture:
            query = query.where(col(Conflict.lecture_id).is_(None))
        elif lecture_id is not None:
            query = query.where(Conflict.lecture_id == lecture_id)
        query = query.order_by(col(Conflict.updated_at).desc(), col(Conflict.id).desc())
        return self._views(ctx, list(self.session.exec(query)))

    def open_count(self, course_id: int) -> int:
        return len(self.session.exec(select(Conflict.id).where(
            Conflict.course_id == course_id, Conflict.status == ConflictStatus.open)).all())

    def get(self, ctx: CourseContext, conflict_id: int) -> ConflictView:
        self._require_staff(ctx, TrustAction.view_conflicts)
        return self._view(ctx, self._get(ctx, conflict_id))

    def resolved_for_lectures(self, ctx: CourseContext, lecture_ids: Iterable[int] | None
                              ) -> list[ResolvedConflict]:
        """BR-U3-8.4 (for U4 guides; any member's guide may show them)."""
        query = select(Conflict).where(Conflict.course_id == ctx.course.id,
                                       Conflict.status == ConflictStatus.resolved)
        if lecture_ids is not None:
            ids = list(set(lecture_ids))
            query = query.where(col(Conflict.lecture_id).is_(None)
                                | col(Conflict.lecture_id).in_(ids))
        result = []
        for view in self._views(ctx, list(self.session.exec(query.order_by(Conflict.id)))):
            chosen = view.chosen
            if chosen is not None:
                result.append(ResolvedConflict(
                    view.id, view.topic, view.lecture.id if view.lecture else None, chosen,
                    tuple(v for v in view.versions if not v.chosen)))
        return result

    def _view(self, ctx: CourseContext, conflict: Conflict) -> ConflictView:
        return self._views(ctx, [conflict])[0]

    def _views(self, ctx: CourseContext, conflicts: list[Conflict]) -> list[ConflictView]:
        if not conflicts:
            return []
        conflict_ids = [c.id for c in conflicts]
        versions: dict[int, list[ConflictVersion]] = defaultdict(list)
        for version in self.session.exec(select(ConflictVersion).where(
                col(ConflictVersion.conflict_id).in_(conflict_ids))
                .order_by(ConflictVersion.position)):
            versions[version.conflict_id].append(version)
        supports = self._supports([v.id for vs in versions.values() for v in vs])
        resolutions = {r.conflict_id: r for r in self.session.exec(select(ConflictResolution)
                       .where(col(ConflictResolution.conflict_id).in_(conflict_ids)))}
        source_ids = list({s.source_id for ss in supports.values() for s in ss})
        sources = list(self.session.exec(select(Source).where(col(Source.id).in_(source_ids))))
        public = {p.id: p for p in SourceService(self.session, None).present_many(ctx, sources)}
        lecture_ids = list({c.lecture_id for c in conflicts if c.lecture_id is not None})
        lectures = {lec.id: LectureRef(lec.id, lec.number, lec.title) for lec in (
            self.session.exec(select(Lecture).where(col(Lecture.id).in_(lecture_ids)))
            if lecture_ids else [])}
        instructor = frozenset(s.id for s in sources if s.kind is SourceKind.professor_material)
        views = []
        for conflict in conflicts:
            own = versions.get(conflict.id, [])
            model = [VersionSupport(v.id, frozenset(s.source_id for s in supports.get(v.id, [])),
                                    instructor) for v in own]
            decision = decide_majority(model)
            resolution = resolutions.get(conflict.id)
            chosen = resolution.version_id if resolution else None
            labels = label_versions(model, decision, chosen)
            order = order_versions(model, chosen, {v.id: (-v.position,) for v in own})
            by_id = {v.id: v for v in own}
            views.append(ConflictView(
                id=conflict.id, course_id=conflict.course_id, topic=conflict.topic,
                lecture=lectures.get(conflict.lecture_id) if conflict.lecture_id else None,
                status=conflict.status,
                versions=tuple(ConflictVersionView(
                    id=vid, statement=by_id[vid].statement, labels=labels[vid],
                    count=len(supports.get(vid, [])),
                    supports=tuple(SupportView(public[s.source_id], s.excerpt)
                                   for s in supports.get(vid, []) if s.source_id in public),
                    chosen=vid == chosen) for vid in order),
                split=is_split(decision, chosen),
                resolved_at=resolution.resolved_at if resolution else None,
                updated_at=conflict.updated_at,
            ))
        return views
