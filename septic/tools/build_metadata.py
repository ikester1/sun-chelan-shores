"""Generate installation target identity independently of runtime source formatting."""


def target_metadata(target):
    """Return the same small module for each single-target delivery."""
    if target not in ("simulator", "advantech"):
        raise ValueError("Unknown delivery target: " + target)
    return (
        "# Build-selected target metadata.\n"
        f"DEFAULT_TARGET = {target!r}\n"
        f"IMPLEMENTED_TARGETS = {(target,)!r}\n"
    )
