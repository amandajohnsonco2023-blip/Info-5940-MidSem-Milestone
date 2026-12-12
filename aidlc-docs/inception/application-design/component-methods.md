# Margins: Component Methods

**Stage**: INCEPTION - Application Design

Method signatures for each component, with one-line purposes and input/output types. These are interface contracts, not implementations. **Business rules** (weight constants, smoothing priors, thresholds, chunk sizes, step caps, prompt wording) **are defined later in Functional Design** for each unit.

**Conventions**
- Services take a SQLModel `Session` in their constructor (Q8: A): `NoteService(session)`.
- Services that start background jobs also take the app's `JobRunner` in their constructor (`SiteImportService(session, runner)`) and call `JobRunner.start(job, work)` after the job row is committed (U1 NFR Design Q1: A). No method takes FastAPI `BackgroundTasks`.
- `viewer: User` is the signed-in user. Services re-check the specific permission and raise `PermissionDenied`, `NotFound` or `ValidationFailed`; C1 maps these to HTTP 403, 404 and 422.
- `PublicSource` is the anonymity-safe view from C5. Templates and agent tools never receive a raw `Source` with the uploader's name.
- Types in `CamelCase` without a prefix are Pydantic models or SQLModel tables to be detailed in Functional Design.

---

## C1: Web Shell and Auth (`app/web/`)

```python
def get_current_user(request: Request, session: Session) -> User | None
    # Read the signed session cookie and load the user.
def require_user(user: User | None = Depends(get_current_user)) -> User
    # Redirect to /login when not signed in (FR-1.4).
def require_instructor_flag(user: User = Depends(require_user)) -> User
    # 403 unless the account has the seeded instructor flag.
def require_member(course_id: int, user: User = Depends(require_user), session: Session = ...) -> CourseContext
    # 404 unless the user belongs to the course (does not reveal that the course exists; U1 Q12: A);
    # returns CourseContext(course, user, role).
def require_course_instructor(ctx: CourseContext = Depends(require_member)) -> CourseContext
    # 403 unless role is course instructor (professor or TA).
def login_user(request: Request, user: User, now: datetime) -> None   # built in U1 (D15): fresh session with user ID and login time
def logout_user(request: Request) -> None                            # built in U1 (D15)
def render_markdown(text: str) -> Markup
    # markdown-it-py with raw HTML disabled; the result is safe because HTML is escaped.

# Added for U2 (U2 Code Generation; U1 never imports later units):
def get_on_course_created(request: Request) -> Callable[[Course, User], None] | None
    # the course-created hook a later unit registered on app.state (U2: site import, BR-U2-12)
def page_extensions(request: Request, page: str, session: Session, ctx: CourseContext,
                    **page_context) -> dict
    # merges the template context later units register on app.state.page_extensions[page]
    # ("course_page", "lecture_page"); U2 adds note lists and counts, U3 will add badges
def create_app(settings=None, clock=None, executor=None, model_client=None,
               fetcher_factory=None, chat_model_client=None) -> FastAPI
    # app/factory.py; model_client and fetcher_factory are U2 test seams; chat_model_client is U5's (D18)
```

## C2: Accounts (`app/accounts/`)

```python
class AccountService:
    def sign_up(self, form: SignUpForm) -> User                      # student account; raises EmailTaken
    def authenticate(self, email: str, password: str) -> User | None # None on any failure (one generic message)
    def get(self, user_id: int) -> User
    def find_by_email(self, email: str) -> User | None              # added at U1 Code Generation

def hash_password(password: str) -> str
def verify_password(password: str, password_hash: str) -> bool
def seed_instructors(session: Session, list_file: Path, clock: Clock, bcrypt_rounds: int) -> SeedReport
    # CLI `uv run seed-instructors <file.csv>`: create/flag instructor accounts
def seed_instructor_rows(session, rows: list[SeedRow], clock, bcrypt_rounds) -> SeedReport
    # same logic without a file; used by seed-demo (U1 Code Generation)
def seed_demo(session: Session, clock: Clock, bcrypt_rounds: int = DEFAULT_ROUNDS) -> DemoReport
    # app/demo/service.py; CLI `uv run seed-demo`: demo course, outline and logins (D11, D15)
```

## C3: Courses and Membership (`app/courses/`)

```python
class CourseService:
    # constructor takes an optional on_course_created(course, creator) callback, called once after the
    # course is committed; wired to U2's SiteImportService.start_import (U2 FD Q28: A, BR-U2-12)
    def create_course(self, creator: User, form: CourseForm) -> Course          # instructor flag required
    def get_course(self, course_id: int) -> Course
    def list_my_courses(self, user: User) -> list[CourseWithRole]
    def regenerate_join_code(self, ctx: CourseContext, kind: JoinCodeKind) -> str  # "student" | "instructor"

class MembershipService:
    def join_by_code(self, user: User, code: str) -> JoinResult                 # role decided by which code matched
        # JoinResult(course, membership, message): the route needs the course and the BR-4.6 message
    def get_role(self, user: User, course_id: int) -> CourseRole | None

class CourseRequestService:
    # same optional on_course_created callback as CourseService; create_from_request calls it after commit
    def submit(self, user: User, form: CourseRequestForm) -> CourseRequest
    def list_open(self, viewer: User) -> list[CourseRequest]                    # instructor flag required
    def list_mine(self, user: User) -> list[CourseRequest]                      # BR-5.9 (added at U1 Code Generation)
    def get_open(self, viewer: User, request_id: int) -> CourseRequest          # form prefill; resolved -> already handled
    def create_from_request(self, viewer: User, request_id: int, form: CourseForm) -> Course
    def dismiss(self, viewer: User, request_id: int) -> None

class CourseStructureService:
    def get_outline(self, course_id: int) -> CourseOutline                     # lectures, exams, has_schedule
    def get_lecture_page(self, course_id: int, lecture_id: int) -> LecturePage  # lecture plus prev/next IDs (added at U1 Code Generation)
    def replace_structure(self, course_id: int, outline: ExtractedOutline | None,
                          before_remove: Callable[[list[int]], None] | None = None) -> StructureChange
        # None = no schedule; lectures matched by number so IDs survive a refresh;
        # before_remove(lecture_ids) runs in the same transaction before rows are deleted (U1 BR-6.4, BR-6.5)
    def lectures_for_scope(self, course_id: int, scope: GuideScope) -> list[Lecture]
        # exam -> its lecture range; custom range; whole course -> [] with topic mode

def select_exam_lectures(lectures: list[Lecture], exam: Exam) -> list[Lecture]   # pure, property-testable
```

## C4: Course Site Import (`app/ingestion/site/`)

Contracts as built at U2 Code Generation (2026-12-08); decisions CD6, CD17, CD18 in
`construction/u2-content-ingestion/code/business-logic-summary.md`.

```python
class SiteImportService:
    def __init__(self, session, clock, model: ModelClient, runner: JobRunner | None = None,
                 fetcher_factory: Callable[[], SafeFetcher] = SafeFetcher,
                 monotonic: Callable[[], float] = time.monotonic)
    def start_import(self, ctx: CourseContext) -> Job
        # first import or Refresh; course instructors only; JobAlreadyActive when one is running;
        # also started by the course-created hook (start_import_after_create, FD Q28: A)
    def import_site(self, course_id: int, job_id: int) -> str          # runs inside the job; "course:<id>"
        # fetch phase (no writes) -> outline extraction -> one store transaction -> index website text

def start_import_after_create(session_factory, clock, model_client: Callable[[], ModelClient],
                              runner, fetcher_factory) -> Callable[[Course, User], None]
    # the hook registered on app.state.on_course_created; never raises

class SafeFetcher:                       # resolve -> validate -> connect to the checked IP (Host + SNI)
    def __init__(self, resolver=system_resolver, transport: httpx.BaseTransport | None = None,
                 monotonic=time.monotonic, sleep=time.sleep)
    def fetch(self, url: str, *, link_text: str | None = None, is_entry: bool = False,
              accept: tuple[str, ...] = ("html", "pdf")) -> FetchedDocument
        # raises FetchError(reason): unsafe | too_large | timeout | unreachable | not_html_or_pdf
    def fetch_robots(self, url: str) -> RobotsRules                 # unreadable robots.txt allows all

def validate_public_url(url: str, resolve: Callable[[str], list[IPAddress]]) -> ValidatedUrl
    # pure given the resolver; http/https on ports 80/443 only; every resolved address public;
    # raises UnsafeUrl
def same_site_links(page_url: str, links: Iterable[tuple[str, str]],
                    scope_url: str | None = None) -> list[CrawlLink]
    # pure; (href, link text) pairs from extract_links; in the scope folder, de-duplicated,
    # priority links first (FD Q17: A, Q19: A)
def plan_crawl(links: Iterable[CrawlLink], max_pages: int = 19, max_pdfs: int = 15) -> CrawlPlan
def extract_links(html: str) -> list[tuple[str, str]]
def extract_html_text(html: str) -> str
def page_title(html: str) -> str | None

class CourseStructureExtractor:
    def extract(self, pages: list[OutlinePage], term: str | None = None) -> ExtractedOutline | None
        # one generate_structured call with RawOutline, then build_outline; None = no schedule;
        # term ("Fall 2026") completes dates the site shows without a year
def build_outline(raw: RawOutline) -> ExtractedOutline | None    # pure (BR-U2-11.12, 11.13)
```

## C5: Sources (`app/sources/`)

```python
class SourceService:
    def __init__(self, session, clock, model: ModelClient | None = None,
                 runner: JobRunner | None = None)
    def upload(self, ctx: CourseContext, upload: UploadedFile | None,
               form_data: dict[str, str]) -> tuple[Source, Job]
        # form_data: title, name_display ("anonymous" default | "named"); kind from the role
        # (FD Q4: A); validates and parses before saving (BR-U2-1); raises ValidationFailed
    def set_lecture_tags(self, ctx: CourseContext, source_id: int, lecture_ids: Iterable[int]) -> None
        # uploader only; [] = untagged; clears "Re-tag needed"; rerun on a simultaneous save
    def set_anonymity(self, ctx: CourseContext, source_id: int, anonymous: bool) -> None
    def replace_file(self, ctx: CourseContext, source_id: int, upload: UploadedFile | None) -> Job
        # keeps ID, title, tags and everything later units attach; old version until indexed
    def delete(self, ctx: CourseContext, source_id: int) -> None      # uploader only; one transaction
    def get_source(self, ctx: CourseContext, source_id: int) -> PublicSourceDetail
    def get_owned(self, ctx: CourseContext, source_id: int, action: SourceAction) -> Source
    def list_sources(self, ctx: CourseContext, filters: SourceFilters | None = None) -> list[PublicSource]
    def list_for_lecture(self, ctx: CourseContext, lecture_id: int
                         ) -> tuple[list[PublicSource], list[PublicSource]]   # (material, notes)
    def list_untagged(self, ctx: CourseContext) -> list[PublicSource]
    def list_website_sources(self, ctx: CourseContext) -> list[PublicSource]
    def list_lecture_counts(self, course_id: int) -> dict[int, LectureNoteCounts]
    def count_retag_needed(self, ctx: CourseContext) -> int          # the viewer's own notes
    def course_page_sources(self, ctx: CourseContext) -> CoursePageSources
    def present_many(self, ctx: CourseContext, sources: list[Source]) -> list[PublicSource]
    def remove_website_sources(self, course_id: int) -> int           # inside the import transaction
    def professor_hashes(self, course_id: int) -> set[str]
    def retag_hook(self, course_id: int) -> Callable[[list[int]], None]   # replace_structure's before_remove

def remove_source_rows(session, source_ids: Iterable[int]) -> None
    # THE single row-removal step for sources (BR-U2-8); U3 and U4 add their rows here
def present_source(source, uploader_name: str | None, viewer, lectures: tuple[LectureRef, ...] = ()
                   ) -> PublicSource
    # the ONLY place uploader names are exposed; viewer = anything with .user.id and .role
    # (a CourseContext fits); "Anonymous classmate" to students other than the uploader
def present_detail(source, uploader_name, viewer, lectures, has_schedule: bool) -> PublicSourceDetail
def can_source_action(action: SourceAction, role: CourseRole | None, is_uploader: bool,
                      kind: SourceKind) -> bool                      # pure permission table
```

## C6: Ingestion Pipeline (`app/ingestion/`)

```python
class IngestionService:
    def __init__(self, session, clock, model: ModelClient, runner: JobRunner | None = None,
                 on_replaced: Callable[[Session, Source], None] | None = None)
    def process_source(self, source_id: int, job_id: int,
                       replacement: Replacement | None = None) -> str | None
        # runs in the job: chunk -> embed (batches of 50) -> store passages -> lecture suggestion
        # (up to 2 lectures, only with a schedule, FD Q15: A); "source:<id>", or None when the
        # stale-job guard dropped the result (NFR design UR2)
    def index_website_source(self, source_id: int, job_id: int) -> bool   # inside an import job
    def start_job(self, source: Source, requester_id: int,
                  replacement: Replacement | None = None) -> Job
    def retry_indexing(self, ctx: CourseContext, source_id: int) -> Job    # "Indexing pending" only
    def recover_interrupted(self) -> int                                   # startup: processing -> pending

def parse_file(filename: str, data: bytes) -> ParsedFile          # ParsedFile(text, file_type, pages)
    # raises ParseError(message, reason); UTF-8 only for .md/.txt; PDF page cap and text checks
def extract_pdf_text(data: bytes, max_chars: int = 300_000) -> ParsedFile
def chunk_text(text: str, max_chars: int = 1000, overlap: int = 150,
               min_chars: int = 300) -> list[Chunk]               # pure (P-6.1 to P-6.5)
def select_suggestions(raw: list[LectureSuggestion], valid_numbers: set[int],
                       limit: int = 2) -> list[int]               # pure (P-6.11)
def pack_vector(vector: list[float]) -> bytes                     # little-endian float32, shared with U3
def unpack_vector(data: bytes) -> list[float]
```

## C7: Trust and Weighting (`app/trust/`)

*Updated by the U3 carry-back (requirements D14): contracts as built; constants in `weighting.py` `WeightConfig`.*

```python
class TrustService:                                   # TrustService(session, clock)
    def toggle_upvote(self, ctx: CourseContext, source_id: int) -> bool          # notes and website pages, not own, not instructor material
    def toggle_slides_flag(self, ctx: CourseContext, source_id: int) -> bool     # students only
    def set_endorsement(self, ctx: CourseContext, source_id: int, endorsed: bool) -> None  # course instructor; one per note, idempotent
    def endorse_sources(self, source_ids: Iterable[int], user_id: int) -> set[int]  # for C11 resolution; no commit
    def record_agreement(self, conflict_id: int,
                         outcomes: Mapping[int, AgreementOutcome]) -> set[int]   # replaces the conflict's set; returns changed sources
    def course_has_endorsements(self, course_id: int) -> bool
    def trust_summaries(self, ctx: CourseContext, source_ids: Iterable[int] | None = None
                        ) -> dict[int, TrustSummary]                             # counts and allowed controls, never names
    def trust_summary(self, ctx: CourseContext, source_id: int) -> TrustSummary

class WeightService:                                  # WeightService(session, config=DEFAULT_WEIGHT_CONFIG)
    def recompute(self, source_id: int) -> float | None          # caller's transaction
    def recompute_many(self, source_ids: Iterable[int]) -> dict[int, float]
    def recompute_all(self) -> int                               # at app start (backfill)
    def get_weights(self, source_ids: Iterable[int]) -> dict[int, SourceWeight]
    def ranking_explanation(self) -> RankingExplanation           # for the "How sources are ranked" page

def remove_trust_rows(session: Session, source_ids: Iterable[int], clock: Clock | None = None) -> None
    # cleanup.py; called first by C5's remove_source_rows

# weighting.py (pure, property-testable)
def smoothed_score(positives: float, total: float, prior_mean: float, prior_strength: float) -> float
def compute_weight(inputs: WeightInputs, config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> float
    # 1.0 + 0.5*U + 0.25*F + 0.5*E + (A - 0.5); notes 0.5-2.75; instructor material 3.0
def initial_weight(kind: SourceKind, config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> float
def precedence_rank(kind: SourceKind, endorsed: bool, in_majority: bool,
                    slides_flagged: bool, upvote: float) -> tuple   # FR-6.1 order; higher sorts first
def ranking_lines(config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> tuple[str, ...]
```

## C8: Retrieval (`app/retrieval/`)

*Updated by the U3 carry-back (requirements D14): contracts as built.*

```python
class RetrievalService:                               # RetrievalService(session, model, config, alpha=0.2)
    def search(self, course_id: int, query: str, viewer: Viewer,
               lecture_ids: Iterable[int] | None = None, kinds: Iterable[SourceKind] | None = None,
               top_k: int = 12) -> list[RetrievedPassage]
        # indexed notes only; at most 3 passages per note; no model call when nothing to search
        # RetrievedPassage(passage_id, text, similarity, score, public_source, page_from, page_to)

def cosine_similarities(query: np.ndarray, matrix: np.ndarray) -> np.ndarray     # pure; zero vectors give 0
def combine_scores(similarity: np.ndarray, weights: np.ndarray, alpha: float = 0.2,
                   config: WeightConfig = DEFAULT_WEIGHT_CONFIG) -> np.ndarray   # pure
def rank_passages(items: Iterable[Scored], top_k: int = 12, per_source: int = 3) -> list[Scored]  # pure
def lecture_filter_allows(kind: SourceKind, tags: set[int], lecture_ids: set[int] | None) -> bool  # pure
```

## C9: Model Client (`app/llm/`)

```python
class ModelClient(Protocol):
    def generate(self, messages: list[Message], tools: list[ToolDeclaration] | None = None,
                 system: str | None = None) -> ModelTurn
        # ModelTurn(text: str | None, tool_calls: tuple[ToolCall, ...])
    def generate_structured(self, messages: list[Message], schema: type[T],
                            system: str | None = None) -> T     # one schema retry, then ModelOutputError
    def embed(self, texts: list[str], task: EmbedTask = EmbedTask.document) -> list[list[float]]
        # task: document (U2 indexing) | query (U3 retrieval); vectors L2-normalized

# Message(role: "user" | "model" | "tool", text, tool_calls, tool_results); role "tool" is sent to
# Gemini as "user" (D10). ToolCall(id, name, arguments, signature): replay a model turn with its
# ToolCall objects unchanged; Gemini 3 rejects a replayed call without its `signature` (CD17).
class GeminiClient(ModelClient): ...      # google-genai via GeminiTransport; settings GEMINI_MODEL,
                                          # GEMINI_EMBEDDING_MODEL, GEMINI_EMBEDDING_DIM, timeouts;
                                          # 3 attempts for 429/5xx/timeouts; raises ModelUnavailableError
                                          # timeouts: 60 s text generation (U4), 20 s embeddings (D19);
                                          # `attempts=` keyword added by U5 (D18)
class UnavailableModelClient(ModelClient): ...   # no GEMINI_API_KEY: every call raises ModelUnavailableError
class FakeModelClient(ModelClient): ...   # tests: scripted turns and structured outputs, deterministic
                                          # embeddings, failure injection, call log
def get_model_client(request: Request) -> ModelClient            # app.state.model_client
def build_chat_model_client(settings: Settings) -> ModelClient   # U5 (D13, D18): one attempt, CHAT_MODEL_TIMEOUT_SECONDS (30)
def get_chat_model_client(request: Request) -> ModelClient       # app.state.chat_model_client
def quote_content(label: str, text: str) -> str                  # source text as content, never instructions
```

## C10: Agent Core (`app/agent/`)

*Updated by U4 Code Generation (carry-back from U4 `business-logic-model.md` section 1).*

```python
class ToolRegistry:                       # built once from ToolSpec(name, description, args_model,
    def __init__(self, specs: Collection[ToolSpec]) -> None   #  fn, progress); tools/build_registry()
    def declarations(self, allowed: Collection[str]) -> list[ToolDeclaration]  # from model_json_schema()
    def call(self, name: str, raw_args: Any, ctx: ToolContext,
             allowed: Collection[str] | None = None) -> ToolOutcome
        # never raises for bad arguments or tool failures: ToolOutcome(content={"error": ...});
        # only ModelUnavailableError / ModelOutputError propagate

class AgentRunner:
    def __init__(self, registry: ToolRegistry, keep_recent: int = KEEP_RECENT_TOOL_RESULTS) -> None
    def run(self, profile: AgentProfile, ctx: ToolContext, user_message: str,
            on_progress: Callable[[str], None]) -> AgentOutput
        # AgentOutput(text, stop_reason: final_answer | final_after_cap, run: RunState);
        # raises AgentStopped when the caps are reached and the final turn gives no text

class CitationValidator:
    def validate(self, text: str, retrieved: Mapping[int, int],      # passage ID -> source ID
                 allowed_conflicts: Collection[int] = (),
                 lecture_numbers: Mapping[int, int] | None = None) -> CitedOutput
        # CitedOutput(sections, dropped_sections, uncited_items, placed_conflicts);
        # raises UngroundedOutput when no section keeps a valid citation

@dataclass(frozen=True)
class AgentProfile:            # "guide" | "chat" | "analyze_course"
    name: str; system_prompt: str; allowed_tools: frozenset[str]; max_steps: int
    max_tool_calls: int; final_turn_on_cap: bool; time_budget_seconds: float | None = None
def guide_profile(lecture_count: int | None, time_budget_seconds: float | None) -> AgentProfile
CHAT_PROFILE: AgentProfile; ANALYZE_COURSE_PROFILE: AgentProfile

@dataclass
class ToolContext:             # built by code, never from the model
    acting: CourseContext      # an in-memory course student who uploaded nothing (BR-U4-2.2)
    session: Session; model: ModelClient; clock: Clock
    scope_lecture_ids: tuple[int, ...] | None; scope_label: str; has_schedule: bool
    thin_threshold: int; lecture_labels: dict[int, tuple[int, str]]; run: RunState

# Tools: (args model) -> result model; passage and conflict IDs are shown as markers P12, C4
get_course_outline() -> OutlineResult
list_sources_for_lecture(lecture_id) -> ListSourcesResult
retrieve_passages(query, lecture_ids?, top_k?) -> RetrieveResult
compare_passages(topic, passage_ids, lecture_id?) -> CompareResult
find_coverage_gaps() -> CoverageReport
get_source_weights(source_ids) -> WeightsResult
get_resolved_conflicts(lecture_ids?) -> ResolvedResult
```

## C11: Conflicts (`app/conflicts/`)

*Updated by the U3 carry-back (requirements D14): contracts as built. `compare` and `resolved_for_lectures` take the viewer's `CourseContext` (sources are presented for the viewer).*

```python
class ConflictService:                                # ConflictService(session, clock, model=None)
    def compare(self, ctx: CourseContext, topic: str, passages: Sequence[RetrievedPassage],
                lecture_id: int | None = None) -> ComparisonResult
        # 2+ sources, at most 12 passages; model.generate_structured -> VersionGrouping;
        # validate_grouping, decide_majority, label_versions; store or update by (course, lecture, topic);
        # replace agreement records; a resolved topic is returned unchanged
    def resolve(self, ctx: CourseContext, conflict_id: int, version_id: int,
                endorse: bool) -> ConflictView                      # can be changed later
    def list_conflicts(self, ctx: CourseContext, lecture_id: int | None = None,
                       status: ConflictStatus | None = None, no_lecture: bool = False) -> list[ConflictView]
    def get(self, ctx: CourseContext, conflict_id: int) -> ConflictView
    def open_count(self, course_id: int) -> int
    def resolved_for_lectures(self, ctx: CourseContext,
                              lecture_ids: Iterable[int] | None) -> list[ResolvedConflict]
    def rebuild_after_removal(self, conflict_ids: Iterable[int]) -> set[int]   # used by C7 cleanup

# decisions.py (pure, property-testable)
def normalize_topic(topic: str) -> str
def decide_majority(versions: Iterable[VersionSupport]) -> MajorityDecision
    # counts distinct sources; tie -> no majority (assumption A3)
def label_versions(versions: Iterable[VersionSupport], decision: MajorityDecision,
                   chosen_index: int | None = None) -> dict[int, tuple[VersionLabel, ...]]
    # "Authoritative (instructor material)", "More commonly reported", "Resolved by course staff"
def agreement_outcomes(versions: Iterable[VersionSupport], winner_index: int | None) -> dict[int, AgreementOutcome]
def order_versions(versions: Iterable[VersionSupport], chosen_index: int | None,
                   best_rank: Mapping[int, tuple] | None = None) -> list[int]
    # chosen first, then support count, then precedence as a tie-breaker

# grouping.py (pure)
def validate_grouping(grouping: VersionGrouping, passages: Sequence[ComparedPassage]) -> list[ValidVersion] | None
```

## C12: Study Guides (`app/guides/`)

*Updated by U4 Code Generation.*

```python
class GuideService:
    def start_generation(self, ctx: CourseContext, choice: GuideScopeChoice) -> GenerationStart
        # GenerationStart(guide_id, job_id, already_running) or GenerationStart(empty_scope=report)
    def regenerate(self, ctx: CourseContext, guide_id: int) -> GenerationStart
    def generate(self, course_id: int, requester_id: int, choice: GuideScopeChoice, key: str,
                 job_id: int) -> str                                   # job work: "guide_version:<id>"
    def list_guides(self, ctx: CourseContext) -> list[GuideGroup]      # grouped by exam, range, whole
    def get_version(self, ctx: CourseContext, guide_id: int, version_id: int) -> GuideVersionView
    def latest_version_id(self, ctx: CourseContext, guide_id: int) -> int
    def compare_versions(self, ctx: CourseContext, guide_id: int, older_id: int | None = None,
                         newer_id: int | None = None) -> VersionDiff
    def delete_version(self, ctx: CourseContext, guide_id: int, version_id: int
                       ) -> tuple[int, int | None]                     # course instructors
    def delete_guide(self, ctx: CourseContext, guide_id: int) -> int  # course instructors

def clear_guide_citations(session: Session, source_ids: Iterable[int]) -> None
    # called by U2's remove_source_rows after U3's remove_trust_rows (BR-U4-9.1)
```

## C13: Coverage and Course Analysis (`app/coverage/`)

```python
class CoverageService:  # built by U5; constructed with (session, clock, model, runner, *, thin_threshold)
    def coverage_view(self, ctx: CourseContext) -> CoverageView          # course instructors; no-schedule state
    def candidates(self, ctx: CourseContext) -> list[EndorsementCandidate]   # up to 10, by weight
    def endorse_candidate(self, ctx: CourseContext, source_id: int) -> list[EndorsementCandidate]
    def analysis_panel(self, ctx: CourseContext, has_schedule: bool) -> AnalysisPanel
    def start_analysis(self, ctx: CourseContext, retry_job_id: int | None = None) -> int
        # job ID; the running job's ID when one is active; a retry runs only the lectures left

# analysis.py (U5): the job's work, one "analyze_course" run per lecture
def run_analysis(session, clock, job_id, course_id, lecture_ids, deps) -> None
    # raises AnalysisStopped(result_ref="retry:<ids>") when the AI service fails
# rows.py, analysis_plan.py (U5, pure): build_rows, pick_candidates, encode_retry / decode_retry

# gaps.py (pure, property-testable; built by U4)
def find_coverage_gaps(lectures: list[tuple[int, str]], note_counts: dict[int, int],
                       thin_threshold: int = 2) -> list[CoverageGap]   # threshold from THIN_THRESHOLD
# report.py (U4): build_report(...) -> CoverageReport; app/agent/tools/coverage.py:
def compute_coverage(session, clock, course_id, has_schedule, lecture_labels,
                     thin_threshold) -> CoverageReport
```

## C14: Cited Chat (`app/chat/`)

```python
class ChatService:  # built by U5; (session, clock, model, chat_model, *, time_budget_seconds, thin_threshold)
    def list_threads(self, ctx: CourseContext) -> list[ChatThreadSummary]   # own threads only
    def latest_thread_id(self, ctx: CourseContext) -> int | None
    def get_thread(self, ctx: CourseContext, thread_id: int | None) -> ChatThreadView  # 404 if not the owner
    def ask(self, ctx: CourseContext, thread_id: int | None, question: str) -> tuple[int, ExchangeView]
        # thread_id None starts a thread (no separate new_thread); runs the "chat" profile with the
        # one-attempt chat client; ungrounded -> "The course notes and website don't cover this
        # question."; AI failure -> ChatUnavailable (nothing saved)
```

## C15: Jobs and Progress (`app/jobs/`)

```python
class JobService:
    def create(self, course_id: int, requester_id: int, kind: JobKind) -> Job
        # raises JobAlreadyActive(job_id) for site_import / course_analysis when one is active (U1 BR-8.4)
    def mark_running(self, job_id: int) -> None
    def add_event(self, job_id: int, message: str, step: int | None = None,
                  total: int | None = None) -> JobEvent
        # commits; refuses to run with uncommitted changes in the session (NFR design D2)
    def succeed(self, job_id: int, result_ref: str | None = None) -> None
    def fail(self, job_id: int, user_message: str, result_ref: str | None = None) -> None
        # result_ref added by U5 (D18): Analyze course keeps its retry list on a failed job
    def get_status(self, ctx: CourseContext, job_id: int) -> JobStatusView     # polled by HTMX
    def latest_for_course(self, course_id: int, kind: JobKind) -> Job | None   # course page import status (added at U2 FD)
    def recover_interrupted(self) -> int                                        # startup (BR-8.6)

class JobRunner:
    # Owns a ThreadPoolExecutor (JOB_MAX_WORKERS, default 4), created at app startup and shut down
    # at app stop (U1 NFR Design Q1: A, Q2: A). Tests pass an inline executor that runs jobs at once.
    def start(self, job: Job, work: Callable[[Session, int], str | None]) -> Future
        # work returns the result_ref (or None) used by succeed (BR-8.3); changed at U1 Code Generation
        # call after the job row is committed; submits the job to the executor and returns at once.
        # The worker opens its own Session, runs work, marks succeed/fail, never lets an exception escape
    def shutdown(self) -> None
        # at app stop: cancel jobs still waiting; jobs left queued or running are failed by startup recovery
```

## C16: Evaluation Harness (`app/evaluation/`; CLIs in `scripts/evaluate.py` and `scripts/generate_planted_set.py`)

```python
# manifest.py, generation.py, matching.py (pure)
def load_manifest(path: Path) -> PlantedManifest
def missing_facts(text: str, spec: PlantedSourceSpec) -> list[str]
def match_conflict(conflicts, planted) -> bool   # also match_gaps, match_contradiction, match_probe
# runner.py
def check_planted_set(manifest_path: Path) -> tuple[PlantedManifest, Path]
def run_evaluation(manifest_path: Path, *, model, chat_model, model_id, reports_dir=...)
    -> tuple[EvaluationResult, Path]   # scratch database; writes reports/evaluation-<date>.md
# cli.py
def generate_main(argv=None) -> int   # generate the planted notes once; --check, --regenerate
def evaluate_main(argv=None) -> int   # exit 1 only when it cannot run (no key, invalid set)
```
