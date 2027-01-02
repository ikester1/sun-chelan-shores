PYTHON ?= python3
BASE ?= HEAD
DOC_PYTHON ?= $(PYTHON)
KICAD_CLI ?= $(shell $(PYTHON) -c 'from tools.check_kicad import installed_cli; print(installed_cli())')

GUIDE_TOOL = ../tools/guides/build_guides.py

.PHONY: message-preview guide-check docs preview-docs trade-docs system-docs service-diagrams watch-docs quality test browser-test package clean
guide-check:
	$(PYTHON) $(GUIDE_TOOL) --check

.PHONY: verify
verify: BASE = origin/main
verify:
	$(PYTHON) tools/prepare_distribution.py --base "$(BASE)"

docs:
	$(PYTHON) tools/generate_controller_timing.py
	$(DOC_PYTHON) $(GUIDE_TOOL) --scope septic --kicad-cli "$(KICAD_CLI)"

system-docs:
	$(PYTHON) tools/generate_controller_timing.py
	$(DOC_PYTHON) $(GUIDE_TOOL) --scope system --kicad-cli "$(KICAD_CLI)"

trade-docs:
	$(PYTHON) tools/generate_controller_timing.py
	$(DOC_PYTHON) $(GUIDE_TOOL) --scope service --kicad-cli "$(KICAD_CLI)"

preview-docs:
	$(DOC_PYTHON) $(GUIDE_TOOL) --preview --scope septic --kicad-cli "$(KICAD_CLI)"

quality:
	$(PYTHON) -m tools.push_checks quality "$(BASE)"

test:
	$(PYTHON) -m tools.push_checks suite "$(BASE)"

browser-test:
	$(PYTHON) run_tests.py --base "$(BASE)" --skip-long-running --browser

# Build local evidence on a fresh checkout. Existing packages consume the checked reader copies.
package: guide-check
	@test -f build/schematic-build.json -a -f build/guides/software-maintainer-reference.pdf || $(MAKE) docs
	mkdir -p dist
	$(PYTHON) tools/package.py --target advantech dist/septic_monitor.v3.tgz
	$(PYTHON) tools/package.py --target simulator dist/septic-monitor-simulator.tgz
	$(PYTHON) tools/package.py --target source dist/septic-monitor-source.tgz
	sha256sum dist/septic_monitor.v3.tgz dist/septic-monitor-simulator.tgz dist/septic-monitor-source.tgz > dist/SHA256SUMS
	sha256sum dist/septic_monitor.v3.tgz > dist/advantech-SHA256SUMS
	tar -tzf dist/septic_monitor.v3.tgz > dist/advantech-package-manifest.txt

clean:
	$(PYTHON) -c "import shutil; [shutil.rmtree(p) for p in ('build', 'dist') if __import__('pathlib').Path(p).is_dir()]"

service-diagrams:
	$(DOC_PYTHON) tools/build_service_set.py

watch-docs:
	$(DOC_PYTHON) tools/watch_docs.py --kicad-cli "$(KICAD_CLI)"

# Disposable editorial preview; never sends SMS or publishes a guide.
message-preview:
	mkdir -p build
	$(PYTHON) tools/preview_messages.py > build/cellphone-message-preview.md
