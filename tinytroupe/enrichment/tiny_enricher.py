from tinytroupe.enrichment import logger
from tinytroupe.utils import JsonSerializableRegistry


from tinytroupe.clients import client
import tinytroupe.utils as utils

class TinyEnricher(JsonSerializableRegistry):

    def __init__(self, use_past_results_in_context=False, *, model_profiles: dict[str, str] | None = None) -> None:
        self.model_profiles = dict(model_profiles or {})
        self.use_past_results_in_context = use_past_results_in_context

        self.context_cache = []
    
    def enrich_content(
        self, requirements: str, content: str, content_type: str = None,
        context_info: str = "", context_cache: list = None, verbose: bool = False,
        *, min_length: int | None = None,
    ) -> str:
        """Return complete enriched content, preserving prose around embedded blocks.

        ``min_length`` is an optional nonnegative minimum in Unicode code points,
        including whitespace. An undersized response receives one revision request
        with its measured length. Raise ValueError if that revision is still short,
        rather than returning content that violates the declared bound.
        """
        if min_length is not None and (type(min_length) is not int or min_length < 0):
            raise ValueError("min_length must be a nonnegative integer or None.")

        rendering_configs = {"requirements": requirements,
                             "content": content,
                             "content_type": content_type, 
                             "context_info": context_info,
                             "context_cache": context_cache,
                             "min_length": min_length}

        messages = []
        for attempt in range(2):
            rendered = utils.compose_initial_LLM_messages_with_templates(
                "enricher.system.mustache", "enricher.user.mustache",
                base_module_folder="enrichment", rendering_configs=rendering_configs,
            )
            messages.extend(rendered if attempt == 0 else rendered[1:])
            next_message = client(component=self).send_message(
                messages, temperature=1.0, frequency_penalty=0.0, presence_penalty=0.0
            )

            debug_msg = f"Enrichment result message: {next_message}"
            logger.debug(debug_msg)
            if verbose:
                print(debug_msg)

            if next_message is None or not isinstance(next_message.get("content"), str):
                raise RuntimeError("Content enrichment did not return textual content.")
            result = next_message["content"]
            if min_length is None or len(result) >= min_length:
                return result
            if attempt == 0:
                logger.warning(
                    "Enriched content has %s characters; at least %s are required. "
                    "Requesting one revision.", len(result), min_length,
                )
                messages.append({"role": "assistant", "content": result})
                rendering_configs.update(revision=True, previous_length=len(result))

        raise ValueError(
            f"Enriched content has {len(result)} characters after two attempts; "
            f"at least {min_length} are required."
        )
    
