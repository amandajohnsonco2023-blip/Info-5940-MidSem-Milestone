"""Agent errors (domain-entities.md sections 3.1 and 3.3). Pure.

Neither is shown to users directly: the guide job turns both into "Guide generation failed;
try again." (BR-U4-8.8).
"""


class AgentStopped(Exception):
    """The run reached a cap and the final turn gave no text (BR-U4-1.5)."""

    def __init__(self, reason: str = "no_final_text") -> None:
        super().__init__(reason)
        self.reason = reason


class UngroundedOutput(Exception):
    """No section with a valid citation remains after checking citations (BR-U4-4.6)."""

    def __init__(self, dropped_sections: int) -> None:
        super().__init__(f"No cited section remains ({dropped_sections} dropped)")
        self.dropped_sections = dropped_sections
