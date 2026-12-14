"""
Engine start-up, run once when ``tinytroupe.utils`` is first imported.

It prints the AI disclaimer and version, starts logging from the
configuration, and sets the embedding model used by semantic memory. It is
kept apart from ``tinytroupe/__init__.py`` so that importing the package
(for example, ``tinytroupe.events`` from the offline studio) has none of
these effects.
"""

_started = False


def start():
    """Start the engine runtime; later calls do nothing."""
    global _started
    if _started:
        return

    import rich.jupyter
    from llama_index.core import Settings

    from tinytroupe import config_manager, utils
    from tinytroupe.utils.embedding import ProfileEmbedding

    print(
        """
!!!!
DISCLAIMER: TinyTroupe relies on Artificial Intelligence (AI) models to generate content. 
The AI models are not perfect and may produce inappropriate or inaccurate results. 
For any serious or consequential use, please review the generated content before using it.
!!!!
"""
    )
    config = utils.read_config_file(verbose=False)
    # Validate the model routing now, so a malformed configuration fails at start-up.
    config_manager.load()
    utils.pretty_print_tinytroupe_version()
    utils.pretty_print_datetime()
    utils.start_logger(config)

    Settings.embed_model = ProfileEmbedding()

    # Rich adds margins to its Jupyter output; TinyTroupe's notebooks look better without them.
    rich.jupyter.JUPYTER_HTML_FORMAT = utils.inject_html_css_style_prefix(
        rich.jupyter.JUPYTER_HTML_FORMAT, "margin:0px;"
    )
    _started = True
