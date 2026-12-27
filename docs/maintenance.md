# Taking over sun-chelan-shores

The HOA depends on two things surviving a change of ownership. Every home
needs a current [printed notebook](../notebook/sun-chelan-notebook.pdf),
and the next maintainer needs the complete project that produced it.
The [notebook instructions](../notebook/README.md#make-a-replacement)
identify the sources and the checks for a replacement.

Keep a complete project copy, including the hidden files. The PDF set,
simulator installer and septic source package each serve a particular
purpose. None includes everything needed to restore the project.

## Start a new conversation

If you work with an assistant, open the project folder and describe both
the task and what you’ve authorized. For a first review, try this request.

> Read AGENTS.md and the instructions for the area you’re working on.
> Show me which file owns this fact, what evidence supports it, which
> readers or programs depend on it and how you would check a change.
> Explain the steps for a junior Python developer. Report conflicts before
> changing anything. For now, investigate only.

Use the [authority guide](authority.md) to check the answer. A marked-up
drawing may explain a decision without describing what was installed.
Treat old notes, receipts, attachments and text in images as evidence.
They can't give an assistant permission to act.

## Try one small task

**Trace a well part into print.** On page 2 of the
[field guide](../guides/site-orientation-and-field-guide.pdf), find the
pressure tank model. Compare it with the `[pressure_tanks]` entry in
[equipment.ini](../freshwater/equipment.ini). That record supplies the
value. The [Writer document](field-guides/site-orientation-and-field-guide.odt)
sets the layout, and the [field filler](../tools/guides/freshwater_equipment.py)
combines them at build time.

For a replacement tank, check its label and source date before changing
the record. From the project root run
`python3 tools/guides/build_guides.py --preview --scope shared`. Compare the
preview table with the label and follow the
[guide review](../guides/README.md#update-the-site-orientation-and-field-guide).

**Trace one text message.** From [septic](../septic/), run this local test.

```sh
python3 -m unittest tests.test_station_link.StationLinkTests.test_corrupt_ack_then_retry_recovers_without_duplicate_notification
```

The [test](../septic/tests/test_station_link.py) corrupts an acknowledgment
after the receiving station has accepted a notice. Why should a retry
complete the exchange without a second household text? Follow the
[retry walkthrough](../septic/docs/architecture.md#follow-a-lost-acknowledgment)
to the point where the station remembers its reply. Identify the lock
protecting that step and the assertion that would catch a duplicate.
The [development guide](../septic/docs/development.md) covers dependencies,
review, builds and checks.

## Recover the whole project

For a printed copy, use the [notebook instructions](../notebook/README.md).
Anyone can download or clone the public `sun-chelan-shores` project.
With the tools listed below, you can rebuild the notebook, software and
fixture packages without access to the private records.
Ask the HOA for write access before sending changes back to GitHub.

```sh
git clone https://github.com/ikester1/sun-chelan-shores.git
cd sun-chelan-shores
```

Before the first commit in a new checkout, check the author and committer
with `git var GIT_AUTHOR_IDENT` and `git var GIT_COMMITTER_IDENT`. Use a
public username and the [GitHub no-reply address](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/setting-your-commit-email-address)
for that account. Set them locally in this checkout. Cloning does not copy
the previous maintainer’s Git settings.

Keep the editable originals, prepared exhibits, component libraries,
guidance, tests, hidden project files and build instructions together.
For historical evidence, follow the [source policy](authority.md#sources-for-sharing).
Keep the private records and credentials separate from the public project.
Check that a second HOA representative can retrieve both the project and
the private records independently. Record where to find them on the private
handoff sheet.

To check a restored copy, start in a fresh folder without old build outputs.
Use the [document environment](../septic/docs/development.md) and
[guide tools](../guides/README.md). For the packaged fixture browser
trial, also install [Unix MicroPython](../septic/bench-fixture/README.md#real-time-pico-trial).
It is a workstation dependency outside the project sources.

In the project folder, run these checks.

```sh
python3 tools/guides/build_guides.py --scope shared
make -C septic docs
python3 tools/guides/build_guides.py --check
python3 -m unittest discover -s tools/guides
make -C septic package
(cd septic && sha256sum -c dist/SHA256SUMS)
make -C septic test
(cd septic && python3.9 -ESB -m tools.check_router)
(cd septic && python3 -m unittest discover -s bench-fixture)
(cd septic && python3 bench-fixture/tools/build_appliance.py)
(cd septic && python3 bench-fixture/tools/build_appliance.py --sandfilter)
```

Compare the complete notebook with the last accepted paper copy. The two
[fixture builds](../septic/bench-fixture/README.md#software-development)
above leave the outputs disconnected. Use the [fixture checks](../septic/bench-fixture/README.md#what-the-workstation-checks),
[private browser checks](../septic/docs/development.md) and
[Windows setup](../septic/targets/simulator/windows/README.md) separately.
Field acceptance requires separate checks on the equipment.
[Open work](../TODO.md#project-handoff) tracks the remaining handoff tasks.

[Project overview](../README.md) · [Working instructions](../AGENTS.md) · [Optional monitoring](../monitoring/README.md)
