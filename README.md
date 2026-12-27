# ntfsfind

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg?style=flat)](https://github.com/sumeshi/ntfsfind/blob/master/LICENSE)
[![PyPI Version](https://img.shields.io/pypi/v/ntfsfind)](https://pypi.org/project/ntfsfind/)
[![CI](https://img.shields.io/github/actions/workflow/status/sumeshi/ntfsfind/ci.yaml)](https://github.com/sumeshi/ntfsfind/actions/workflows/ci.yaml)

![ntfsfind logo](https://gist.githubusercontent.com/sumeshi/c2f430d352ae763273faadf9616a29e5/raw/baa85b045e0043914218cf9c0e1d1722e1e7524b/ntfsfind.svg)

Search file paths, folders and alternate data streams (ADS) in an NTFS disk
image or an exported Master File Table (`$MFT`). You can filter by size,
date or deletion status without mounting the image. To copy matching files,
use [ntfsdump](https://github.com/sumeshi/ntfsdump).

## Installation

Download the Windows or Linux ZIP from [GitHub Releases](https://github.com/sumeshi/ntfsfind/releases)
and extract it. The executable runs without a separate Python installation.

- **Windows PowerShell** — Run `.\ntfsfind.exe --help`.
- **Linux** — Run `chmod +x ./ntfsfind`, then `./ntfsfind --help`.

With Python 3.13 or later, you can also install from PyPI.

```sh
python -m pip install ntfsfind
```

The Bash examples assume `ntfsfind` is on your `PATH`. If you use the ZIP,
substitute the path to the executable. In PowerShell, write wrapped commands
on a single line and remove the trailing backslash (`\`). Use `--version` to check your version.
The Python package also installs a compatible version of [ntfsdump](https://github.com/sumeshi/ntfsdump).

## Find files

List the current Windows event log files in an image.

```sh
ntfsfind --allocated-only --files-only --no-ads -e evtx image.raw
```

By default, searches include **both allocated and deleted records**.
Use `--allocated-only` for current records or `--deleted-only` to investigate
deleted ones. A deleted record does not guarantee that the file can be recovered.

```text
ntfsfind [OPTIONS] SOURCE [SEARCH_QUERY]
```

Search with a query, filters or both. A query is a case-sensitive regular
expression that can match any part of a path. Use forward slashes for
paths inside the image. The search covers names and metadata, so you can
find a document by its path even if its contents are unavailable.

```sh
# Find paths ending in Security.evtx, ignoring case
ntfsfind -i image.raw '/Security\.evtx$'

# Look for a literal string, including its dots
ntfsfind -F image.raw 'report.v2'

# List deleted files under a directory
ntfsfind --deleted-only --files-only --no-ads --path /Windows/System32 image.raw

# Show executable files of at least 10 MB created since January 2025
ntfsfind --files-only --no-ads -e exe --size '>=10MB' \
  --created '>=2025-01-01' --output-format table image.raw
```

### Narrow the results

A record must match the query and every filter you supply. You can omit
the query when using a filter.

| Goal | Options |
| --- | --- |
| Match a literal string or ignore case | `-F` / `--fixed-strings` and `-i` / `--ignore-case` work separately or together. |
| Match any of several extensions | `-e evtx,exe` or `--extension .evtx`. Matching ignores case and uses the base filename for streams. |
| Search within a path | `--path /Users/Alice` includes that path and its descendants. It ignores case and excludes `/Users/Alice2`. |
| Choose the record state | `--allocated-only` or `--deleted-only` |
| Choose the entry type | `--files-only` or `--dirs-only` |
| Select alternate data streams | `--ads-only` lists named data streams. `--no-ads` excludes those streams. |
| Match file attributes | `--attributes hidden,system` requires both attributes. |
| Filter by size | `--size '4KB..10MB'`, `--size '>=1GB'` or `--size 512` for exactly 512 bytes |
| Filter by time | `--created`, `--modified` or `--accessed` with a date, timestamp or range |

Size units are `B`, `KB`, `MB`, `GB` and `TB`, with 1 KB equal to 1,024 bytes.
For a stream, `--size` checks the stream's own size. Omit this filter to
include records whose size is unknown.

Dates and times without a timezone use UTC. A range such as
`--modified '2025-01-01..2025-12-31'` includes the entire last day.
You can also leave one end open, as in `--accessed '2025-04-01T09:00..'`.
The default `--timestamp-source si` uses NTFS standard information.
Use `--timestamp-source fn` for filename timestamps. Each hard link can
have its own path and filename timestamps.

### Read or save the results

The default `--output-format text` prints one path per line. A path
containing `[UNKNOWN]` means that part of its parent path could not be
verified. If the results include deleted records, text mode also warns on
standard error.

```sh
ntfsfind -e ps1 --output-format json image.raw > scripts.jsonl
ntfsfind --ads-only --output-format csv image.raw > streams.csv
```

Use `json` for one JSON object per line, `csv` for spreadsheets, or `table`
for a readable view sorted by entry ID. Keep `-v` / `--verbose` off when
saving or piping results because it adds progress messages to standard output.

### Extract matching files

A deleted path may now belong to a different file. Pass record references
to ntfsdump so it can check the identity of each match.

```sh
ntfsfind --deleted-only --files-only --no-ads -e evtx \
  --output-format ntfsdump image.raw \
  | ntfsdump --from-ntfsfind -o ./deleted-logs image.raw
```

Use the **same image, disk, snapshot and volume** on both sides.
For standalone downloads, check that ntfsdump supports `--from-ntfsfind`.
This format accepts files and named data streams, including streams on
directories. Use `--ads-only` to select those streams. To copy a folder
recursively, give its path directly to ntfsdump.

`--no-ads` excludes named data streams. Other named attributes, such as a
directory index, can still appear. If a directory or a non-data attribute
matches, ntfsfind stops before sending any references. Narrow the search
to the files or streams you need.

Do not use `--verbose` with `--output-format ntfsdump`. If you have to
pipe plain paths to an older version of ntfsdump, limit the search to
allocated files. Deleted data may already have been overwritten.

### Repeat searches using an exported MFT

Export once, then search the smaller file directly.

```sh
ntfsfind --out-mft case.mft image.raw
ntfsfind -e evtx case.mft
ntfsfind --deleted-only --files-only case.mft
```

Choose a new filename. ntfsfind refuses to overwrite an existing file.
Wait for the export to finish before opening it. If a search needs information
stored outside the MFT, ntfsfind asks you to search the original disk image.
Keep that image for extraction as well.

### Control parallel searches

In version 3.4.1, the CLI automatically decides whether to use extra processes
for large, CPU-intensive regular expression searches. Simple searches, literal
strings and searches with filters normally run in one process. The order of
results stays the same.

```sh
# Keep the search in one process
ntfsfind --no-multiprocess image.raw '\.evtx$'

# Request worker processes explicitly
ntfsfind -m image.raw '\.evtx$'
```

Use `--no-multiprocess` when memory is limited or child processes cause
problems. Automatic mode can continue locally if workers are unavailable.
With `-m` / `--multiprocess`, worker startup failures are reported as errors.

## Disk images and virtual machines

ntfsfind detects RAW, E01, VHD, VHDX and VMDK images. If detection fails,
specify `--image-format` with `raw`, `e01`, `vhd`, `vhdx` or `vmdk`.

On GPT or MBR disks, the default is to look for the system volume. Use
`-n` / `--volume` to select a specific NTFS partition by its address.
For an image of a single NTFS partition with no partition table, use address `0`.

### VMware

Pass a VM directory, a `.vmx` or a `.vmsd`. If the directory contains several
VMs, specify the file for the VM you want. Paired VMX and VMSD files must
share the same base name.

```sh
ntfsfind --list-snapshots ./WindowsVM
ntfsfind -s 5 --list-disks ./WindowsVM
ntfsfind -s 5 -d 1 -e evtx ./WindowsVM
```

Replace `5` with the snapshot ID from `--list-snapshots` and `1` with the disk
ID from `--list-disks` for that snapshot. Omit `-s` / `--snapshot` for the
current state. Use `-d` / `--disk` when the VM has several disks. To select
a partition on that disk, add `--volume`.

A VMSD alone can describe a snapshot. For the current state, use the VMX
or point directly to the VMDK. You can open a delta VMDK without merging
the chain. Keep the parent disks and split files in the starting disk's
directory or its subdirectories. VMDK chains cannot use symbolic links or
junctions. Disk paths in VMX and VMSD files must stay inside the VM directory.

### Hyper-V

Open the `.avhdx` for the checkpoint you want, or the base `.vhdx` for its
original state. Keep the parent disks available. For a copied VM, placing
the parents next to the child disk can help if the original paths have changed.
The `--snapshot` option applies only to VMware.

```sh
ntfsfind -e evtx ./HyperVM/Disk_0.avhdx
```

## Use from Python

```python
from ntfsfind import ntfsfind

if __name__ == "__main__":
    paths = ntfsfind(
        source="image.raw",
        extension="evtx",
        allocated_only=True,
        files_only=True,
        no_ads=True,
    )
    for path in paths:
        print(path)
```

The function returns a list of strings. Use `search_query=r"\.evtx$"` for
a regular expression or `output_format="json"` for JSON Lines. The Python
API defaults to one process (`multiprocess=False`). Set `multiprocess=None`
for automatic selection or `True` to request workers. Keep the main guard
when using workers.

## Contributing

[Report an issue](https://github.com/sumeshi/ntfsfind/issues) or see the
[contributor guide](https://github.com/sumeshi/ntfsfind/blob/develop/CONTRIBUTING.md) for tests, benchmarks and releases.

## License

ntfsfind is available under the [MIT License](https://github.com/sumeshi/ntfsfind/blob/master/LICENSE).

Built with [pymft-rs](https://github.com/omerbenamram/pymft-rs),
[ntfsdump](https://github.com/sumeshi/ntfsdump) and [Nuitka](https://github.com/Nuitka/Nuitka).

### Third-party licenses

The standalone binaries distributed via GitHub Releases bundle the following third-party libraries.
This includes the libraries provided by [ntfsdump](https://github.com/sumeshi/ntfsdump).

#### LGPL-3.0-or-later

The following libyal libraries are licensed under the [GNU Lesser General Public License v3.0 or later (LGPL-3.0-or-later)](https://www.gnu.org/licenses/lgpl-3.0.html).
You may obtain, modify, and rebuild them from their upstream sources in accordance with the LGPL.

- [libewf / libewf-python](https://github.com/libyal/libewf)
  - Bundled version: [`libewf-python==20260924`](https://pypi.org/project/libewf-python/20260924/) (source: https://github.com/libyal/libewf/releases/tag/20260924)
  - License text: https://github.com/libyal/libewf/blob/main/COPYING.LESSER
- [libvhdi / libvhdi-python](https://github.com/libyal/libvhdi)
  - Bundled version: [`libvhdi-python==20260901`](https://pypi.org/project/libvhdi-python/20260901/) (source: https://github.com/libyal/libvhdi/releases/tag/20260901)
  - License text: https://github.com/libyal/libvhdi/blob/main/COPYING.LESSER
- [libvmdk / libvmdk-python](https://github.com/libyal/libvmdk)
  - Bundled version: [`libvmdk-python==20260714`](https://pypi.org/project/libvmdk-python/20260714/) (source: https://github.com/libyal/libvmdk/releases/tag/20260714)
  - License text: https://github.com/libyal/libvmdk/blob/main/COPYING.LESSER

#### Apache-2.0

- [pytsk / pytsk3](https://github.com/py4n6/pytsk) — licensed under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0).
  - Bundled version: [`pytsk3==20260715`](https://pypi.org/project/pytsk3/20260715/)
  - License text: https://github.com/py4n6/pytsk/blob/master/LICENSE

#### MIT

- [pymft-rs / mft](https://github.com/omerbenamram/pymft-rs) — licensed under the [MIT License](https://opensource.org/licenses/MIT).
  - Bundled version: [`mft==0.12.0`](https://pypi.org/project/mft/0.12.0/)
  - License text: https://github.com/omerbenamram/pymft-rs/blob/master/pyproject.toml
