"""Every tunable agent limit in one place (U4-MAINT-3; tech-stack-decisions.md section 2.2).

Pure. The time budget and thin threshold are settings (`app/config.py`), not constants.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Caps:
    max_steps: int
    max_tool_calls: int


# U4-PERF-3 (NFR Requirements Q2: A): caps grow with the lectures in scope.
GUIDE_MAX_STEPS = 24
GUIDE_MAX_TOOL_CALLS = 60
WHOLE_COURSE_LECTURES = 8  # whole-course guides use the caps of an 8-lecture guide


def guide_caps(lecture_count: int | None) -> Caps:
    """`None` (or 0) means a whole-course guide."""
    lectures = lecture_count or WHOLE_COURSE_LECTURES
    return Caps(max_steps=min(6 + lectures, GUIDE_MAX_STEPS),
                max_tool_calls=min(10 + 3 * lectures, GUIDE_MAX_TOOL_CALLS))


# U4-PERF-5, settled by U5's NFR Requirements: chat keeps 6 and 8 (U5-PERF-3); each
# per-lecture analysis run uses 8 and 12 (U5-PERF-5, was 30 and 60).
CHAT_CAPS = Caps(max_steps=6, max_tool_calls=8)
ANALYZE_CAPS = Caps(max_steps=8, max_tool_calls=12)

# NFR Design AP1 (Q4: B, clarification 1: A): only the last N tool calls keep search text.
KEEP_RECENT_TOOL_RESULTS = 10

# Tool argument limits (domain-entities.md section 3.2; U4-PERF-6).
QUERY_MAX_CHARS = 300
RETRIEVE_TOP_K_DEFAULT = 8
RETRIEVE_TOP_K_MAX = 12
TOPIC_MAX_CHARS = 120
COMPARE_PASSAGES_MIN = 2
COMPARE_PASSAGES_MAX = 12
GET_WEIGHTS_MAX_IDS = 30

# Whole-course guides (BR-U4-6.4; U4-PERF-7, NFR Requirements Q6: B).
MAX_TOPICS = 5
MAX_SOURCE_TITLES = 60

# Job events are at most 200 characters (U1 BR-8.2).
PROGRESS_MAX_CHARS = 200
