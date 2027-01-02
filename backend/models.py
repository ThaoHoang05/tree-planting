from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Pct = Annotated[float, Field(ge=0, le=100)]
ADC = Annotated[int, Field(ge=0, le=4095)]
Seconds = Annotated[int, Field(ge=1, le=15)]
Mode = Literal["auto", "manual", "schedule", "ai"]
Clock = Annotated[str, Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Auto(Model):
    soilOnPct: Pct = 35
    soilOffPct: Pct = 60
    maxPumpSec: Seconds = 15
    soakSec: int = Field(60, ge=60, le=86400)


class Schedule(Model):
    enabled: bool = False
    times: list[Clock] = Field(default_factory=list, max_length=24)
    durationSec: Seconds = 10


class Control(Model):
    mode: Mode = "auto"
    auto: Auto = Field(default_factory=Auto)
    schedule: Schedule = Field(default_factory=Schedule)

    @model_validator(mode="after")
    def check(self):
        s = self.schedule
        if self.auto.soilOnPct >= self.auto.soilOffPct:
            raise ValueError("soilOnPct must be below soilOffPct")
        if self.mode == "schedule" and not s.enabled:
            raise ValueError("Schedule must be enabled")
        if s.enabled and (not s.times or s.durationSec > self.auto.maxPumpSec):
            raise ValueError("Invalid schedule or duration")
        if len(set(s.times)) != len(s.times):
            raise ValueError("Duplicate schedule times")
        return self


class Reading(Model):
    updatedAt: int
    soilRaw: ADC
    soilPct: Pct
    soilOk: bool
    lightRaw: ADC
    lightPct: Pct
    dhtOk: bool
    temp: float | None = Field(None, ge=-40, le=85)
    hum: Pct | None = None
    rain: bool | None = None
    waterLevelOk: bool | None = None
    pumpOn: bool

    @model_validator(mode="after")
    def check(self):
        if self.dhtOk and (self.temp is None or self.hum is None):
            raise ValueError("Missing DHT measurements")
        if not 500 <= self.soilRaw <= 3300:
            self.soilOk = False
        return self


class Status(Model):
    lastSeen: int
    activeMode: Mode
    revision: int = Field(ge=0)
    pumpOn: bool
    lastWateredAt: int = Field(ge=0)
    reason: str = Field(max_length=200)


class Manual(Model):
    pump: bool
    durationSec: Seconds = 5


class Ack(Model):
    commandId: UUID
    accepted: bool
    reason: str = Field(max_length=200)
    updatedAt: int
