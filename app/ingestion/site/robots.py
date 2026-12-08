"""robots.txt rules for the MarginsBot agent (BR-U2-11.8; FD Q20: A). Pure given the text."""

from urllib.robotparser import RobotFileParser

from app.ingestion.site.limits import ROBOTS_AGENT


class RobotsRules:
    """Parsed robots.txt; `None` text (couldn't be fetched) allows everything."""

    def __init__(self, text: str | None) -> None:
        self._parser: RobotFileParser | None = None
        if text is not None:
            self._parser = RobotFileParser()
            self._parser.parse(text.splitlines())

    def allows(self, url: str) -> bool:
        return self._parser is None or self._parser.can_fetch(ROBOTS_AGENT, url)
