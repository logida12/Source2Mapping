"""In-memory store; replace with a database for multi-user use."""
from app.models.api import Job, LibraryEntry


class Store:
    def __init__(self) -> None:
        self.jobs: dict[str, Job] = {}
        self.library: list[LibraryEntry] = []
        self.runs: list[dict] = []


store = Store()
