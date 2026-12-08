"""Site import limits in one place (U2-MAINT-3; tech-stack-decisions.md section 2)."""

MAX_HTML_PAGES = 20  # including the entry page (FD Q18: A)
MAX_LINKED_PAGES = MAX_HTML_PAGES - 1
MAX_PDFS = 15
MAX_RESPONSE_BYTES = 5 * 1024 * 1024

CONNECT_TIMEOUT_SECONDS = 5.0  # NFR Q11: A
READ_TIMEOUT_SECONDS = 15.0
TOTAL_TIMEOUT_SECONDS = 30.0
MAX_REDIRECTS = 5  # BR-U2-11.2
ALLOWED_PORTS = {"http": 80, "https": 443}  # NFR Q13: A
REQUEST_PAUSE_SECONDS = 0.5  # NFR Q14: A
FETCH_TIME_LIMIT_SECONDS = 300.0  # NFR Q15: A
USER_AGENT = "MarginsBot/0.1 (course study tool; student project)"
ROBOTS_AGENT = "MarginsBot"

OUTLINE_PAGE_CHARS = 20_000  # FD Q21: A
OUTLINE_EXTRA_PAGES = 3

PRIORITY_KEYWORDS = ("schedule", "syllabus", "calendar", "lecture", "slides", "notes", "exam",
                     "prelim")  # FD Q19: A
# FD Q21: A, narrowed after the live CS 2110 run (CD18): link text naming a schedule, or a
# page whose last path part is one of these (so "lectures/" counts, "lectures/lec01/" doesn't).
SCHEDULE_KEYWORDS = ("schedule", "syllabus", "calendar")
SCHEDULE_SEGMENTS = ("schedule", "syllabus", "calendar", "lecture", "lectures")
