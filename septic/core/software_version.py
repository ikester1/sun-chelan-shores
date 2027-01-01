"""Build-selected protocol and per-target executable revisions; not hardware qualification."""

PROTOCOL_VERSION = 1
TARGET_REVISIONS = {"advantech": 13, "simulator": 16}


# Select release metadata during packaging, without runtime target detection.
def version_for(target):
    return f"{PROTOCOL_VERSION}.{TARGET_REVISIONS[target]}"


# Development/source execution uses the simulator target; native packaging freezes its own constant.
VERSION = version_for("simulator")
