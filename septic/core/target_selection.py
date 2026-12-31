"""Select one small target adapter; reusable Linux mechanisms stay shared.

The Advantech target validates native prerequisites before activation. Hardware packages never import simulator services.
Adapters follow the contract in core/target_protocol.py, checked on first selection.
"""

from importlib import import_module
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.interfaces import Storage, SmsTransport

from core.target_protocol import check, hook, check_provider, check_transport

from core.build_target import (
    DEFAULT_TARGET as DEFAULT_TARGET,
    IMPLEMENTED_TARGETS as IMPLEMENTED_TARGETS,
)

_CHECKED = set()


# Load the selected installation adapter.
def target_for(config):
    target = config.get("target", DEFAULT_TARGET)
    if target not in IMPLEMENTED_TARGETS:
        raise ValueError("Target is not implemented: " + str(target))
    adapter = import_module("targets." + target + ".adapter")
    if target not in _CHECKED:
        check(adapter)
        _CHECKED.add(target)
    return adapter


# Ask whether the configured target has a capability; a config naming no target has none.
def capable(config, capability):
    from core.target_protocol import CAPABILITIES

    if capability not in CAPABILITIES:
        raise KeyError(f"Unknown target capability {capability}")
    return "target" in config and capability in target_for(config).CAPABILITIES


# Let an adapter supply host storage, retaining Linux as the installed default.
def storage_for(config: dict) -> "Storage":
    adapter = target_for(config)  # Refuse unsupported hardware before creating any files.
    factory = hook(adapter, "create_storage")
    if factory is not None:
        storage = factory()
    else:
        from core import linux_storage as storage
    return check_provider(
        storage,
        (
            "lock_file",
            "replace_durable",
            "write_fixed_snapshot",
            "require_ram_filesystem",
            "write_text_report",
        ),
        "Storage provider",
    )


# Create the selected target’s SMS transport.
def sms_for(config: dict) -> "SmsTransport":
    target = target_for(config)
    factory = hook(target, "create_transport")
    return check_transport(factory(config) if factory is not None else target)


# Load release bindings independently of the runtime adapter.
def bindings_for(config):
    target = config.get("target", DEFAULT_TARGET)
    if target not in IMPLEMENTED_TARGETS:
        raise ValueError("Target is not implemented: " + str(target))
    return import_module("targets." + target + ".bindings")


# Recover a known installation or use the selected build's safe defaults.
def bindings_for_path(path):
    for target in IMPLEMENTED_TARGETS:
        bindings = bindings_for({"target": target})
        if bindings.recognizes_path(path):
            return bindings
    return bindings_for({})


# Give native and simulator command entrypoints their selected installation defaults.
def default_config_path():
    return bindings_for({}).default_config_path()
