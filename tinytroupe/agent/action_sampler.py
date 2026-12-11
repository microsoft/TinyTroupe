"""Out-of-world categorical choice, separate from a person's realized actions.

Sampling model-estimated behavioral alternatives is an experimental mechanism,
not evidence that the probabilities are calibrated to human behavior.
"""

import logging
import random
from fractions import Fraction

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tinytroupe.utils import JsonSerializableRegistry


logger = logging.getLogger("tinytroupe")


class ActionOption(BaseModel):
    """An instruction for a possible turn, not speech, thought, or tool arguments."""

    model_config = ConfigDict(extra="forbid")
    id: int = Field(strict=True, ge=1)
    probability: float = Field(strict=True, ge=0, le=1, allow_inf_nan=False)
    action_type: str = Field(strict=True, min_length=1)
    description: str = Field(strict=True, min_length=1)

    @model_validator(mode="after")
    def validate_text(self):
        if not self.action_type.strip() or not self.description.strip():
            raise ValueError("An action option needs a nonblank type and description.")
        return self

    def instruction(self) -> dict:
        """Return only the selected instruction, without exposing probabilities."""
        return self.model_dump(exclude={"probability"})


class ActionDistribution(BaseModel):
    """Numbered, distinct behavioral alternatives with probabilities summing to one."""

    model_config = ConfigDict(extra="forbid")
    options: list[ActionOption] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_distribution(self):
        ids = [option.id for option in self.options]
        if sorted(ids) != list(range(1, len(ids) + 1)):
            raise ValueError("Option IDs must number each alternative once, from 1 to n.")
        descriptions = {(option.action_type, option.description) for option in self.options}
        if len(descriptions) != len(self.options):
            raise ValueError("Duplicate action alternatives do not define distinct choices.")
        if sum(Fraction(str(option.probability)) for option in self.options) != 1:
            raise ValueError("Action probabilities must sum exactly to one.")
        return self


class ActionSelection(BaseModel):
    """A technical diagnostic record; never an episodic event or cognitive state."""

    model_config = ConfigDict(extra="forbid")
    distribution: ActionDistribution
    selected_id: int = Field(strict=True, ge=1)
    draw: float = Field(strict=True, ge=0, lt=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def validate_selection(self):
        cumulative = Fraction(0)
        for option in sorted(self.distribution.options, key=lambda item: item.id):
            cumulative += Fraction(str(option.probability))
            if Fraction.from_float(self.draw) < cumulative:
                if self.selected_id != option.id:
                    raise ValueError("Selected option does not match the recorded draw.")
                return self
        raise ValueError("The recorded draw is not covered by the distribution.")

    @property
    def option(self) -> ActionOption:
        return next(option for option in self.distribution.options if option.id == self.selected_id)


class ActionSamplingError(RuntimeError):
    """Fail visibly without allowing malformed-action retries to resample a choice."""


def _restore_random(state):
    """Restore Python's RNG after JSON has converted its state tuples to lists."""
    generator = random.Random()
    generator.setstate((state[0], tuple(state[1]), state[2]))
    return generator


class ActionSampler(JsonSerializableRegistry):
    """Validate and sample technical alternatives using an independent RNG.

    Args:
        seed (int | None): Reproducible seed, or system entropy when omitted.
        stream_id (str): Stable identity separating agents sharing a configured seed.

    ``last_selection`` exposes the most recent technical record for inspection.
    Serialization retains the RNG position, not merely its original seed.
    """

    serializable_attributes = ["seed", "stream_id", "_random", "last_selection"]
    custom_serializers = {"_random": lambda generator: generator.getstate()}
    custom_deserializers = {
        "_random": _restore_random,
        "last_selection": lambda value: ActionSelection.model_validate(value) if value is not None else None,
    }

    def __init__(self, seed: int | None = None, stream_id: str = ""):
        if seed is not None and type(seed) is not int:
            raise ValueError("Action sampling seed must be an integer or None.")
        if not isinstance(stream_id, str):
            raise ValueError("Action sampling stream_id must be a string.")
        self.seed = seed
        self.stream_id = stream_id
        initial_seed = f"{seed}:{stream_id}" if seed is not None and stream_id else seed
        self._random = random.Random(initial_seed)
        self.last_selection = None

    def sample(self, distribution: ActionDistribution) -> ActionSelection:
        """Draw once, in option-ID order, without changing or normalizing the weights."""
        distribution = ActionDistribution.model_validate(distribution.model_dump())
        draw = self._random.random()
        unit = Fraction.from_float(draw)
        cumulative = Fraction(0)
        for option in sorted(distribution.options, key=lambda item: item.id):
            cumulative += Fraction(str(option.probability))
            if unit < cumulative:
                self.last_selection = ActionSelection(
                    distribution=distribution, selected_id=option.id, draw=draw,
                )
                logger.debug("Action sampler selected option %s with draw %s.", option.id, draw)
                return self.last_selection.model_copy(deep=True)
        raise ActionSamplingError("A validated action distribution did not cover the draw.")
