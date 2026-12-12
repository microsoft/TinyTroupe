"""Small, ordered transformations of immutable presentation records."""

from dataclasses import dataclass, replace
from typing import Protocol

from tinytroupe.utils.rendering import break_text_at_length


@dataclass(frozen=True)
class PresentationOutput:
    """Original evidence and its separate display text; no live agent references."""

    source: str
    action_type: str
    original_text: str
    text: str
    target: str = ""
    translation_language: str | None = None
    source_language: str | None = None
    show_original: bool = False
    original_display: str | None = None

    def __post_init__(self):
        for field in ("source", "action_type", "original_text", "text", "target"):
            if not isinstance(getattr(self, field), str):
                raise TypeError(f"PresentationOutput.{field} must be a string.")
        if self.translation_language is not None and not isinstance(self.translation_language, str):
            raise TypeError("translation_language must be a string or None.")
        if self.source_language is not None and not isinstance(self.source_language, str):
            raise TypeError("source_language must be a string or None.")
        if self.translation_language is not None and (
            not self.translation_language.strip()
            or self.source_language is None or not self.source_language.strip()
        ):
            raise ValueError("Translated presentation requires source and target language names.")
        if type(self.show_original) is not bool:
            raise TypeError("show_original must be a boolean.")
        if self.original_display is not None and not isinstance(self.original_display, str):
            raise TypeError("original_display must be a string or None.")

    def display_text(self) -> str:
        """Return plain text; the destination renderer must escape its own markup."""
        if self.translation_language is None:
            return self.text
        text = (
            f"\N{GLOBE WITH MERIDIANS} Translated from {self.source_language} "
            f"to {self.translation_language}:\n{self.text}"
        )
        if self.show_original:
            original = self.original_text if self.original_display is None else self.original_display
            text += f"\n\nOriginal:\n{original}"
        return text


class PresentationProcessingError(RuntimeError):
    """An expected stage failure, with the original event available for inspection."""

    def __init__(self, stage: str, output: PresentationOutput, message: str):
        self.stage = stage
        self.output = output
        super().__init__(f"{stage}: {message}")


class PresentationProcessor(Protocol):
    """A stage transforms a display record, or returns None to hide it."""

    def process(self, output: PresentationOutput) -> PresentationOutput | None:
        ...


class PresentationPipeline:
    """Run stages in order, preserving original evidence and event identity."""

    def __init__(self, processors: list[PresentationProcessor] | tuple[PresentationProcessor, ...] = ()):
        self.processors = tuple(processors)
        if any(not callable(getattr(stage, "process", None)) for stage in self.processors):
            raise TypeError("Every presentation stage must implement process(output).")

    def process(self, output: PresentationOutput) -> PresentationOutput | None:
        """Process a record without exposing mutable simulation data to stages."""
        identity = (output.source, output.action_type, output.original_text, output.target)
        for stage in self.processors:
            result = stage.process(output)
            if result is None:
                return None
            if not isinstance(result, PresentationOutput):
                raise PresentationProcessingError(type(stage).__name__, output, "invalid output record")
            if (result.source, result.action_type, result.original_text, result.target) != identity:
                raise PresentationProcessingError(type(stage).__name__, output, "changed original evidence or identity")
            output = result
        return output


class PresentationActionFilter:
    """Keep included action types, then remove excluded types; never filter actions themselves."""

    def __init__(self, include: set[str] | None = None, exclude: set[str] | None = None):
        for values in (include, exclude):
            if values is not None and (
                isinstance(values, str) or any(not isinstance(value, str) or not value.strip() for value in values)
            ):
                raise ValueError("Action filters require collections of nonblank action types.")
        self.include = None if include is None else frozenset(include)
        self.exclude = frozenset(exclude or ())

    def process(self, output: PresentationOutput) -> PresentationOutput | None:
        """Stop the pipeline for hidden action types, before expensive stages run."""
        if self.include is not None and output.action_type not in self.include:
            return None
        return None if output.action_type in self.exclude else output


class PresentationTruncator:
    """Apply the existing character-prefix limit and omission marker to a view."""

    def __init__(self, max_length: int | None):
        if max_length is not None and (type(max_length) is not int or max_length < 0):
            raise ValueError("max_length must be a nonnegative integer or None.")
        self.max_length = max_length

    def process(self, output: PresentationOutput) -> PresentationOutput:
        """Shorten displayed text and any displayed original, never original evidence."""
        original = output.original_text if output.original_display is None else output.original_display
        return replace(
            output,
            text=break_text_at_length(output.text, self.max_length),
            original_display=break_text_at_length(original, self.max_length),
        )
