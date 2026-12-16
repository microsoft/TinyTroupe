"""
TinyTroupe: LLM-powered multiagent persona simulation.

Importing the package has no side effects. The engine starts, printing its
disclaimer and configuring logging, when its modules are first imported (see
``tinytroupe.runtime``).
"""

from tinytroupe.configuration import ConfigManager, config_manager, get_config

__all__ = ["ConfigManager", "config_manager", "get_config"]

# The engine API reference must not import Studio's optional host adapters.
__pdoc__ = {"studio": False}
