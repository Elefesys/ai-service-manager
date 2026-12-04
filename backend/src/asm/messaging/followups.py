"""Route returned by the short admission transaction before a rights read."""

from typing import Literal, Self

from pydantic import model_validator

from asm.messaging.results import Result
from asm.telegram.database import TelegramProbe


class ClientQuestionRoute(Result):
    provider: Literal["CONTROLLED", "TELEGRAM"]
    probe: TelegramProbe | None

    @model_validator(mode="after")
    def check_probe(self) -> Self:
        if (self.provider == "TELEGRAM") != (self.probe is not None):
            raise ValueError("Invalid client question route")
        return self
