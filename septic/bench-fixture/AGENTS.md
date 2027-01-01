# DAS bench fixture work

Follow the [septic project instructions](../AGENTS.md). Keep fixture code,
hardware records, experiments, design discussion, qualification criteria and
[open work](TODO.md) in this directory. Keep the monitor and fixture
independent. Limit parent project changes to links, launch points and the
interfaces needed to connect the development simulator.

## How the Fixtures Are Used

One person builds and tests one fixture at a time. Both builds use the
same temporary network **fixture-build** and [Bench Test address](docs/experiments.md#leave-the-pico-ready-for-assembly).
Start with a new Pico. Choose Lift Station or Sand Filter in the browser after the assembly checks.
The two finished fixtures can run together as Lakeside and Sand Filter.
Keep the assembly steps simple and preserve independent station operation.

Write for an HOA member using a three-ring binder. Match the guide and
browser to what’s visible on the fixture. Keep board labels in assembly
and bench tests. In software, name the action or guide section without page numbers.

## Monitor and Fixture Independence

Follow [Verification independence](docs/appliance-requirements.md#verification-independence).
Drive the fixture from its initial conditions, equipment models, experiment,
operator actions and elapsed time. Never use monitor alarms, messages,
response timing, internal state or expected answers to adjust the next input.

The monitor may use only signals available to the corresponding installed
monitor. Keep simulated water levels, injected faults, experiment steps,
controller internals and expected results out of its decisions. Keep the
workstation calendar handoff and transport controls separate from station
behavior.

Collect monitor responses separately. Demonstrations and debugging may
show internal state. Use independently derived expectations and observable
results for acceptance. Favor a few representative trials and show that
their checks catch consequential mistakes.

## Assembly and Test Records

Use through-hole parts for all hand-soldered joints on a DAS bench fixture PCB. Mount factory-assembled Pico and booster modules through their headers or
with wired terminals.

Keep real phone numbers, account details, received texts and run exports
out of Git. Follow the [Test Recorder procedure](docs/experiments.md#test-recorder)
for physical trials. Use the [workstation checks](README.md#what-the-workstation-checks)
on private ports for simulator link changes.
