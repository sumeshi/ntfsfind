# Contributing to ntfsfind

## Run the checks locally

Use Python 3.13 or 3.14 and uv 0.13.9. On Linux, building dependencies from
source requires a C compiler and the Python development headers.

```sh
uv sync --locked
uv run --locked black --check --workers 1 src
uv run --locked flake8 src
uv run --locked mypy src
uv run --locked pytest
uv build
```

The tests download and verify a public NTFS sample. See the
[search benchmarks](benchmarks/README.md) and
[parallel search measurements](benchmarks/pipeline.md)
for timings, output checks and reproduction steps.

To try the CLI with Docker Compose, put `sample.raw` in your working
directory. Compose mounts this directory at `/data`.

```sh
docker compose run --build --rm app -e evtx /data/sample.raw
```

## Check a branch build

Pushes to `develop` and `master` run tests and build Linux and Windows ZIPs.
Pull requests run tests only. Markdown-only changes skip both workflows.
A new CI run cancels the previous run for the same ref. Once the workflow
is on the default branch, you can also run CI manually from GitHub Actions.

Download `binary-linux` or `binary-windows` from the run within seven days.
Fresh runners check each executable's version and bundled license notices,
then test all three search modes on a small NTFS volume without installing the project.
Branch builds do not publish packages or releases.

## Prepare a release

For a coordinated release, wait until PyPI serves both the wheel and source
distribution of **ntfsdump**. Then update the exact ntfsdump version in
`pyproject.toml` on `develop`. If pytsk3 changed, update its version and
source checksum in `.github/scripts/collect_licenses.py`, the checks in
`tests/test_license_collection.py` and the bundled version in `README.md`.

```sh
uv lock --upgrade-package ntfsdump
uv sync --locked
uv run --locked pytest
uv run --locked python .github/scripts/collect_licenses.py ntfsfind dist/third-party-licenses
uv build
```

Review and commit `uv.lock` with the dependency changes. The tests pipe
results to the installed ntfsdump CLI. Also install the new ntfsfind wheel
alongside the intended PyPI version of ntfsdump in a fresh environment.
Check both versions and run a search and extraction with that pair.
Verify both platform builds before releasing ntfsfind. The tag check
compares only ntfsfind's own version.

A `v*` tag push can start publication from any branch. For an approved
release, tag the reviewed `master` commit with `v<version>` matching
`src/ntfsfind/__about__.py`. After the version check, the Python 3.13 and
3.14 tests, binary builds and Python package build run in parallel.
Publication waits for all checks to pass. The workflow uses the repository's
`PYPI_TOKEN` for PyPI and attaches the ZIPs with dependency notices to the
GitHub release.

## Third-party notices

For the Rust dependencies of `mft`, the collector downloads up to four
crates at a time, verifies their checksums against `Cargo.lock` and writes
the notices in lockfile order. The manifest records any explicit exceptions
for archives missing license text. Unhandled omissions fail the build.
