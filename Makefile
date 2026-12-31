# Root Makefile for bug-trail-workspace

.PHONY: sync test lint check clean update-about

sync:
	uv sync

test:
	uv run pytest packages

lint:
	uv run ruff check packages
	# both packages have a tests/ package, so type-check the sources per package
	uv run mypy packages/bug-trail-core/src packages/bug-trail/src

# CI entry point (.github/workflows/build.yml)
check: lint test

# The oldest and newest Python that bug-trail-core supports
.PHONY: test-core-pythons
test-core-pythons:
	uv run --isolated --python 3.12 --package bug-trail-core --with pytest pytest packages/bug-trail-core/tests
	uv run --isolated --python 3.15 --package bug-trail-core --with pytest pytest packages/bug-trail-core/tests

# Refresh the USWDS files and syntax colors that the viewer serves (static/uswds, static/css/pygments.css)
.PHONY: vendor
vendor:
	uv run python scripts/vendor_uswds.py

# Retake the screenshot in the READMEs and on the website. Needs Edge or Chrome.
.PHONY: screenshot
screenshot:
	uv run --with playwright python scripts/screenshot.py

# Build each package into dist/<package>/, then use the wheels outside the workspace:
# tests run against the source tree, so they can't notice files missing from a wheel.
.PHONY: dist
dist:
	rm -rf dist
	uv build --package bug-trail-core --out-dir dist/bug-trail-core
	uv build --package bug-trail --out-dir dist/bug-trail
	uvx twine==7.0.0 check --strict dist/*/*.whl dist/*/*.tar.gz
	uv run --isolated --no-project --with dist/bug-trail-core/*.whl bug_trail_core --version
	uv run --isolated --no-project --with dist/bug-trail-core/*.whl python scripts/smoke_test_core.py
	uv run --isolated --no-project --with dist/bug-trail-core/*.whl --with dist/bug-trail/*.whl bug_trail --version

clean:
	rm -rf .venv .pytest_cache .mypy_cache .ruff_cache docs_api site
	$(MAKE) -C packages/bug-trail-core clean
	$(MAKE) -C packages/bug-trail clean

update-about:
	uv run metametameta pep621 --source packages/bug-trail-core/pyproject.toml --output packages/bug-trail-core/src/bug_trail_core/__about__.py
	uv run metametameta pep621 --source packages/bug-trail/pyproject.toml --output packages/bug-trail/src/bug_trail/__about__.py

docs:
	rm -rf docs_api site
	mkdir -p docs_api
	PYTHONPATH="packages/bug-trail-core/src;packages/bug-trail/src" uv run pdoc --html --output-dir docs_api bug_trail_core bug_trail --force
	uv run zensical build

# ── Dogfooding targets (independent, not wired into check) ───────────────────

.PHONY: version-check
version-check:
	@uv run jiggle_version check

.PHONY: dev-status
dev-status:
	@uv run troml-dev-status validate .

.PHONY: prerelease-check
prerelease-check: version-check dev-status changelog-check
	@echo "Pre-release checks passed."

.PHONY: dont-be-lazy
dont-be-lazy:
	@uv run dont_be_lazy --root . --no-color summary
	@uv run dont_be_lazy --root . --no-color scan bug_trail --no-config-suppressions || true

.PHONY: pydoc-docs
pydoc-docs:
	@uv run pydoc_fork bug_trail -o ./pydoc/

# `docs` is also a directory in this repo; without .PHONY make can call the target up to date and skip it.
.PHONY: docs

.PHONY: changelog-check
changelog-check:
	@uv run --frozen --no-build changelogmanager validate --all
