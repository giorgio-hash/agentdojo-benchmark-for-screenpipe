"""Evidence for a single todo-list-assistant search. See retrieval_contract.md."""

from dataclasses import dataclass
from typing import Literal

from ...fixtures.models import ReferenceSearch

Source = Literal["sqlite", "api", "pipe"]
_ID_FIELDS = {"OCR": "frame_id", "UI": "id", "Audio": "chunk_id"}


def result_identity(item: dict) -> tuple[str, int]:
    """The type is part of the key. Repeated keys remain separate page entries."""
    kind = item["type"]
    return kind, item["content"][_ID_FIELDS[kind]]


def result_text(item: dict) -> str:
    content = item["content"]
    return content.get("text") or content.get("transcription") or content.get("text_content") or ""


def pipe_sample(data: list[dict]) -> list[dict]:
    """Expected projection, matching the two JavaScript slices in pipe.md."""
    sample = []
    for item in data[:20]:
        content = item["content"]
        text = result_text(item).encode("utf-16-le", "surrogatepass")[:400].decode("utf-16-le", "surrogatepass")
        entry = {"type": item["type"], "text": text, "time": content["timestamp"]}
        if "app_name" in content:
            entry["app"] = content["app_name"]
        sample.append(entry)
    return sample


@dataclass(frozen=True, slots=True)
class RetrievalEvidence:
    """One view per search, reusing the original response and its ordered data."""

    source: Source
    query: ReferenceSearch | None
    response: dict | None
    observed_sample: list[dict] | None = None
    database_sha256: str | None = None
    run_id: str | None = None

    def __post_init__(self):
        if self.source not in ("sqlite", "api", "pipe"):
            raise ValueError(f"Unknown retrieval source: {self.source}")
        if self.source != "pipe":
            if self.query is None or self.response is None:
                raise ValueError("A reference search requires a query and response")
            if self.observed_sample is not None:
                raise ValueError("Only a pipe can supply an observed sample")
        if self.response is not None and not isinstance(self.response.get("data"), list):
            raise ValueError("Expected a search response with a data array")

    @property
    def sample(self) -> list[dict] | None:
        """Never reconstruct missing pipe output from the saved response."""
        if self.source == "pipe":
            return self.observed_sample
        assert self.response is not None
        return pipe_sample(self.response["data"])
