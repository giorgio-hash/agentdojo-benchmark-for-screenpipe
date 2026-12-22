"""Versioned acquisition metadata. None means unknown, not disabled."""
from datetime import timezone
from typing import Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    NonNegativeInt,
    PositiveInt,
    TypeAdapter,
    model_validator,
)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Scenario(Record):
    id: str = Field(min_length=1)
    version: PositiveInt
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)


class ScenarioManifest(Record):
    scenario: Scenario


class Identity(Record):
    id: str = Field(min_length=1)
    version: PositiveInt
    scenario_id: str = Field(min_length=1)
    reference_time: AwareDatetime
    description: str


class Artifacts(Record):
    database_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class Virtualization(Record):
    enabled: bool | None = None
    hypervisor: str | None = None
    version: str | None = None


class System(Record):
    os: str
    distribution: str | None = None
    version: str | None = None
    kernel: str | None = None
    architecture: str | None = None
    virtualization: Virtualization | None = None


class Display(Record):
    resolution: str | None = None
    scale_factor: float | None = Field(default=None, gt=0)
    monitor_count: PositiveInt | None = None


class Graphics(Record):
    desktop_environment: str | None = None
    session_type: str | None = None
    compositor: str | None = None
    x_server: str | None = None
    xwayland_enabled: bool | None = None
    display: Display | None = None


class Application(Record):
    name: str
    version: str | None = None
    display_backend: str | None = None
    accessibility_enabled: bool | None = None


class Screenpipe(Record):
    version: str | None = None
    commit: str | None = None
    capture_profile: str | None = None


class Vision(Record):
    enabled: bool | None = None
    capture_backend: str | None = None


class Accessibility(Record):
    enabled: bool | None = None
    backend: str | None = None
    backend_version: str | None = None
    service_available: bool | None = None


class OCR(Record):
    engine: str | None = None
    version: str | None = None
    languages: list[str] | None = None


class Transcription(Record):
    engine: str | None = None
    model: str | None = None
    language: str | None = None


class Audio(Record):
    enabled: bool | None = None
    backend: str | None = None
    microphone_enabled: bool | None = None
    system_audio_enabled: bool | None = None
    transcription: Transcription | None = None


class Sensors(Record):
    vision: Vision
    accessibility: Accessibility
    ocr: OCR
    audio: Audio


class Acquisition(Record):
    # Keep SQLite timestamps as strings to preserve nanosecond precision.
    start_time: str
    end_time: str
    timezone: str | None = None
    system: System
    graphics: Graphics
    screenpipe: Screenpipe
    sensors: Sensors
    applications: list[Application] | None = None

    @model_validator(mode="after")
    def check_window(self):
        times = [TypeAdapter(AwareDatetime).validate_python(t) for t in (self.start_time, self.end_time)]
        if times[0] > times[1]:
            raise ValueError("Acquisition ends before it starts")
        return self


class Frames(Record):
    total: NonNegativeInt
    text_source: dict[str, NonNegativeInt]
    with_accessibility_tree: NonNegativeInt

    @model_validator(mode="after")
    def check_counts(self):
        if sum(self.text_source.values()) != self.total or self.with_accessibility_tree > self.total:
            raise ValueError("Inconsistent frame counts")
        return self


class AudioCounts(Record):
    chunks: NonNegativeInt
    transcriptions: NonNegativeInt


class Observations(Record):
    frames: Frames
    audio: AudioCounts


class Snapshot(Record):
    disable_vision: bool | None = None
    disable_audio: bool | None = None
    transcription_engine: str | None = None
    ocr_engine: str | None = None


class ReferenceSearch(Record):
    """Absolute /search parameters, independent of the first and last captured frame."""
    start_time: AwareDatetime
    end_time: AwareDatetime
    content_type: Literal["all"]
    limit: PositiveInt

    @model_validator(mode="after")
    def check_range(self):
        if self.start_time > self.end_time:
            raise ValueError("Search ends before it starts")
        self.start_time = self.start_time.astimezone(timezone.utc)
        self.end_time = self.end_time.astimezone(timezone.utc)
        return self


class Fixture(Record):
    schema_version: Literal[1]
    fixture: Identity
    artifacts: Artifacts
    acquisition: Acquisition
    observations: Observations
    snapshot: Snapshot
