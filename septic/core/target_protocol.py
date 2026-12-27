"""What core expects from a target adapter module (targets/<name>/adapter.py).

Core calls the required functions directly. It calls an optional hook only
when the adapter lists it in HOOKS, so a missing or misspelled hook fails when
the adapter is first selected instead of silently turning a feature off.
"""

REQUIRED = {
    "start": "Start target services for a running engine; return a deadline-aware close(timeout) function that reports quiescence.",
    "read_inputs": "Read one observation when the reader mode is not Modbus.",
    "reboot_router": "Request the qualified full monitor reset, or firmware fallback.",
}

OPTIONAL = {
    "create_storage": "Return the host storage module; default core.linux_storage.",
    "create_transport": "Return the SMS transport; default the adapter module itself.",
    "create_clock": "Return the operational clock; default core.clocks.SystemClock.",
    "validate_config": "Refuse activation until target prerequisites pass.",
    "serial_lease": "Claim a host serial port before the shared RTU reader opens it and release after close.",
    "system_observations": "Add device-specific diagnostic observations.",
    "run_host": "Host the shared service as a supervised child process.",
    "simulator_view": "Return bounded target-only presentation records.",
    "watchdog_control": "Return firmware watchdog timeout control, or None if unavailable.",
}

# Attributes the module needs when it is its own transport (no create_transport).
TRANSPORT = ("send", "SMS_MODE")

# Target differences core may ask about; adapters list theirs in CAPABILITIES.
CAPABILITIES = {
    "simulated_equipment": "Inputs, SMS and host readings are simulated; physical checks cannot pass here.",
    "synchronous_replies": "Incoming SMS may wait briefly for the reply text.",
    "separate_sms_hook": "Incoming SMS arrives through its own restricted local socket.",
    "physical_inputs_only": "Readings come only from a real input transport with distinct channels.",
    "native_prerequisites": "Preflight checks router files, utilities and serial devices.",
    "automatic_reboot": "Stall recovery may reboot the device.",
}


# Check a supplied port once at construction, without a runtime typing dependency.
def check_provider(provider, methods, description):
    missing = [name for name in methods if not callable(getattr(provider, name, None))]
    if missing:
        raise TypeError(description + " missing callable " + ", ".join(missing))
    return provider


def check_transport(transport):
    """Check the transport returned by a target, not merely the adapter factory."""
    check_provider(transport, ("send",), "SMS transport")
    if not isinstance(getattr(transport, "SMS_MODE", None), str):
        raise TypeError("SMS transport needs a string SMS_MODE")
    return transport


# Raise TypeError listing every way an adapter module breaks the contract.
def check(adapter):
    name = getattr(adapter, "__name__", repr(adapter))
    problems = [
        f"missing required function {key}"
        for key in REQUIRED
        if not callable(getattr(adapter, key, None))
    ]
    hooks = getattr(adapter, "HOOKS", None)
    if not isinstance(hooks, frozenset):
        problems.append("HOOKS must be a frozenset of the optional hooks it provides")
        hooks = frozenset()
    problems += [f"unknown hook {key}" for key in sorted(hooks - set(OPTIONAL))]
    problems += [
        f"declared hook {key} is not a function"
        for key in sorted(hooks & set(OPTIONAL))
        if not callable(getattr(adapter, key, None))
    ]
    problems += [
        f"hook {key} is defined but not listed in HOOKS"
        for key in OPTIONAL
        if key not in hooks and callable(getattr(adapter, key, None))
    ]
    if "create_transport" not in hooks:
        problems += [
            f"missing transport attribute {key}" for key in TRANSPORT if not hasattr(adapter, key)
        ]
    capabilities = getattr(adapter, "CAPABILITIES", None)
    if not isinstance(capabilities, frozenset):
        problems.append("CAPABILITIES must be a frozenset of the capabilities it provides")
    else:
        problems += [
            f"unknown capability {key}" for key in sorted(capabilities - set(CAPABILITIES))
        ]
    if problems:
        raise TypeError(f"{name}: " + "; ".join(problems))
    return adapter


# Return a declared optional hook, or None; an unknown name is a core-side error.
def hook(adapter, key):
    if key not in OPTIONAL:
        raise KeyError(f"Unknown target hook {key}")
    return getattr(adapter, key) if key in getattr(adapter, "HOOKS", frozenset()) else None
