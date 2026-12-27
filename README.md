# ntfsfind

[![MIT License](https://img.shields.io/badge/license-MIT-blue.svg?style=flat)](https://github.com/sumeshi/ntfsfind/blob/master/LICENSE)
[![PyPI Version](https://img.shields.io/pypi/v/ntfsfind)](https://pypi.org/project/ntfsfind/)
[![CI](https://img.shields.io/github/actions/workflow/status/sumeshi/ntfsfind/ci.yaml)](https://github.com/sumeshi/ntfsfind/actions/workflows/ci.yaml)

![ntfsfind logo](https://gist.githubusercontent.com/sumeshi/c2f430d352ae763273faadf9616a29e5/raw/baa85b045e0043914218cf9c0e1d1722e1e7524b/ntfsfind.svg)

## Overview

`ntfsfind` searches NTFS file and directory records in a disk image or
an exported Master File Table (`$MFT`) without mounting the image. Search
paths with a regular expression or a literal string, then narrow the
results by size, date, deletion status or other file properties.

Results describe names and metadata. To copy matching files or alternate
data streams (ADS), pass the results to
[ntfsdump](https://github.com/sumeshi/ntfsdump).

[Usage](#usage) | [Options](#options) | [Examples](#examples) | [Parallel searches](#parallel-searches) | [VMware](#vmware-snapshots-and-disks) | [Python](#python-module)

## Features

- Search files, directories and named streams, including deleted records.
- Combine a path query with filters or search by metadata alone.
- Export the MFT once and use it for repeated searches.
- Search VMware snapshots and Hyper-V checkpoints without merging disks.
- Print paths or a table, export JSON Lines or CSV, or select records for ntfsdump.
- Let the CLI choose when to use extra processes or select the mode yourself.
- Use the same search and filter options from Python.

## Execution Environment

| Distribution | Requirements |
| --- | --- |
| Standalone ZIP | Windows or Linux on x86-64. Python is included. |
| Python package | Python 3.13 or later. Includes the CLI and Python API. |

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
on one line and remove the trailing backslash (`\`).

The Python package also installs a compatible version of [ntfsdump](https://github.com/sumeshi/ntfsdump).

## Supported Input

Replace `image.raw` with the path to your image. Examples using `ntfs.raw`
refer to the [public NTFS sample](https://github.com/msuhanov/ntfs-samples/blob/master/ntfs.tgz).

| Source | Examples |
| --- | --- |
| RAW or E01 image | `image.raw`, `evidence.E01` |
| Virtual hard disk or Hyper-V checkpoint | `disk.vhd`, `disk.vhdx`, `Disk_0.avhdx` |
| VMware disk, including split disks and snapshots | `disk.vmdk`, `Data-000005.vmdk` |
| VMware virtual machine | `./WindowsVM`, `WindowsVM.vmx`, `WindowsVM.vmsd` |
| Exported NTFS Master File Table | `case.mft`, `$MFT` |

ntfsfind automatically detects the image format. It supports NTFS volumes
on GPT and MBR disks. For an image of a single NTFS partition without a
partition table, use volume address `0`.

## Usage

### Command Line Interface

```text
ntfsfind [OPTIONS] SOURCE [SEARCH_QUERY]
```

`SOURCE` is the disk image, virtual machine or exported MFT on your
computer. A query is a case-sensitive regular expression that can match
any part of a path. Use forward slashes for paths inside the image.

```sh
ntfsfind --allocated-only --files-only --no-ads -e evtx image.raw
```

This lists current event log files. By default, searches include **both
allocated and deleted records**. A deleted record can remain visible even
when the file's contents have been overwritten.

#### Options

**Input and volume selection**

| Option | Description |
| --- | --- |
| `-h`, `--help` | Show usage and examples, then exit. |
| `-V`, `--version` | Print the installed version and exit. |
| `--image-format FORMAT` | Override automatic detection with `raw`, `e01`, `vhd`, `vhdx` or `vmdk`. |
| `-n`, `--volume ADDRESS` | Select an NTFS partition by address. The default is to look for the system volume. |
| `--list-snapshots` | List VMware snapshots and their IDs, then exit. |
| `-s`, `--snapshot ID` | Read a VMware snapshot by ID. Omit this option for the current state. |
| `--list-disks` | List VMware virtual disks and their IDs, then exit. Add `-s ID` to list disks at a snapshot. |
| `-d`, `--disk ID` | Select a VMware virtual disk. Required when more than one disk is available. |
| `--out-mft FILE` | Export the MFT to a new file. Omit the query and filters to export only. |

**Matching and filters**

| Option | Description |
| --- | --- |
| `-i`, `--ignore-case` | Ignore case in the search query. |
| `-F`, `--fixed-strings` | Match the query as a literal string. |
| `-e`, `--extension LIST` | Match any extension in a comma-separated list such as `evtx,exe`. Matching ignores case and accepts a leading dot. Streams match the base filename. |
| `--path PATH` | Match this path and its descendants, ignoring case. `/Users/Alice` excludes `/Users/Alice2`. |
| `--size SIZE` | Match an exact byte count, a comparison such as `>=1MB` or a range such as `4KB..10MB`. |
| `--created TIME` | Filter by creation time. |
| `--modified TIME` | Filter by last modification time. |
| `--accessed TIME` | Filter by last access time. |
| `--timestamp-source SOURCE` | Use `si` (default) or `fn` for time filters and table output. |
| `--allocated-only` | Include only allocated records. |
| `--deleted-only` | Include only deleted records. |
| `--files-only` | Include file records and any matching streams on files. |
| `--dirs-only` | Include directory records and any matching streams on directories. |
| `--ads-only` | Include only named data streams. |
| `--no-ads` | Exclude named data streams. |
| `--attributes LIST` | Require every listed attribute, for example `hidden,system` or `readonly`. |

**Output and parallel searches**

| Option | Description |
| --- | --- |
| `--output-format FORMAT` | Choose `text` (default), `json`, `csv`, `table` or `ntfsdump`. |
| `-v`, `--verbose` | Print progress on standard output. Leave this off when redirecting or piping results. |
| `-m`, `--multiprocess` | Force the use of worker processes for matching. |
| `--no-multiprocess` | Keep matching in one process. |

Each result must match the query and every filter. A filter can be used on
its own. The following pairs are mutually exclusive.

- `--allocated-only` and `--deleted-only`
- `--files-only` and `--dirs-only`
- `--ads-only` and `--no-ads`
- `--multiprocess` and `--no-multiprocess`

#### Examples

Find event logs anywhere in a Windows image. The following paths are an
example of the output.

```sh
ntfsfind -i image.raw '\.evtx$'
```

```text
/Windows/System32/winevt/Logs/Setup.evtx
/Windows/System32/winevt/Logs/Microsoft-Windows-All-User-Install-Agent%4Admin.evtx
/Logs/Windows PowerShell.evtx
/Logs/Microsoft-Windows-Winlogon%4Operational.evtx
/Logs/Microsoft-Windows-WinINet-Config%4ProxyConfigChanged.evtx
...
```

Search for paths containing the literal name `$MFT`. The backslash escapes
the dollar sign in the regular expression.

```sh
ntfsfind ntfs.raw '\$MFT'
```

```text
/$MFT
/$MFTMirr
```

Find the USN Journal's `$J` stream. Omit the query to list all named data streams.

```sh
ntfsfind --ads-only ntfs.raw ':\$J$'
```

```text
/$Extend/$UsnJrnl:$J
```

Search for a literal string, choose a different image type or select a
partition explicitly.

```sh
ntfsfind -F image.raw 'report.v2'
ntfsfind -i evidence.E01 '/Security\.evtx$'
ntfsfind --image-format raw evidence.bin '\.evtx$'
ntfsfind -n 2 -e evtx image.raw
```

#### Filter by Metadata

```sh
# Executables and event logs of at least 1 MB created since January 2025.
ntfsfind --files-only --no-ads -e evtx,exe --size '>=1MB' \
  --created '>=2025-01-01' image.raw

# Deleted files under System32.
ntfsfind --deleted-only --files-only --no-ads --path /Windows/System32 image.raw

# Executables of at least 10 MB in a table.
ntfsfind --files-only --no-ads -e exe --size '>=10MB' --output-format table image.raw

# Files marked both hidden and system.
ntfsfind --files-only --no-ads --attributes hidden,system image.raw
```

Size units are `B`, `KB`, `MB`, `GB` and `TB`, with 1 KB equal to 1,024 bytes.
A bare number matches an exact byte count. Fractional limits are precise,
so `--size '>=0.1KB'` matches files of 103 bytes or more. For streams,
`--size` checks the stream's own size. Omit the filter to include unknown sizes.

Dates and times without a timezone use UTC. A range such as
`--modified '2025-01-01..2025-12-31'` includes the entire last day.
You can also leave one end open, as in `--accessed '2025-04-01T09:00..'`.
The default `--timestamp-source si` uses NTFS standard information.
Use `--timestamp-source fn` for filename timestamps. Each hard link can
have its own path and filename timestamps.

For example, list allocated text files of exactly six bytes under `/test_dir`
in a sample NTFS image.

```sh
ntfsfind --allocated-only --files-only --no-ads --path /test_dir -e txt --size 6 ntfs.raw
```

```text
/test_dir/file_1.txt
/test_dir/file_2.txt
/test_dir/file_8.txt
```

#### Output Formats

The default `text` format prints one path per line. A path containing
`[UNKNOWN]` means that part of the parent path could not be verified.
If any text result is a deleted record, the CLI warns on standard error.

```sh
ntfsfind --allocated-only --files-only ntfs.raw '/file_1\.txt$'
```

```text
/test_dir/file_1.txt
```

Use `table` to review the same matches sorted by entry ID.

```sh
ntfsfind --allocated-only --files-only --output-format table ntfs.raw '/file_1\.txt$'
```

```text
ENTRY  STATE       SIZE  CREATED              MODIFIED             ATTR  PATH
52     ALLOC-FILE  6 B   2020-07-25 12:33:11  2020-07-25 12:33:24  -     /test_dir/file_1.txt
```

Choose `json` for one JSON object per line or `csv` for a spreadsheet.

```sh
ntfsfind -e ps1 --output-format json image.raw > scripts.jsonl
ntfsfind --ads-only --output-format csv image.raw > streams.csv
```

#### Export and Search the MFT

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

An incomplete final record or an invalid record size stops the search.
If you see this error, check the export before using its results.

#### Parallel Searches

Starting with 3.4.1, the CLI automatically decides when to use extra
processes for large, CPU-intensive regular expression searches. Simple
queries, literal strings and searches with filters normally run in one
process. All modes preserve the order of results.

```sh
# Let ntfsfind choose.
ntfsfind image.raw '\.evtx$'

# Avoid child processes, for example when memory is limited.
ntfsfind --no-multiprocess image.raw '\.evtx$'

# Request worker processes explicitly.
ntfsfind -m image.raw '\.evtx$'
```

If workers are unavailable, automatic mode can continue in one process.
With `-m`, worker startup failures are reported as errors. Use
`--no-multiprocess` to rule out multiprocessing when troubleshooting.

#### VMware Snapshots and Disks

Pass a VM directory, a `.vmx` or a `.vmsd`. In a folder with several VMs,
specify the file for the VM you want. Paired files must share a base name,
for example `WindowsVM.vmx` and `WindowsVM.vmsd`.

List the snapshots recorded in the VMSD file.

```sh
ntfsfind --list-snapshots ./WindowsVM
```

```text
ID  NAME          CREATED              PARENT
1   Initialized   2026-09-01 12:33:43  -
5   NetConnect    2026-09-02 02:25:08  1
6   PrepareTools  2026-09-10 17:46:35  5
7   SetConfigs    2026-09-25 00:51:39  5
```

Use the numeric `ID` with `--snapshot`. The `PARENT` column shows which
snapshot each one came from. Omit `--snapshot` to read the current state.
A VMSD alone can describe a snapshot. For the current state, use the VMX
or select a VMDK directly. If snapshot metadata is missing, open the
VMDK for the state you want to examine.

#### Virtual Disk Selection

List the current disks first if the VM has more than one.

```sh
ntfsfind --list-disks ./WindowsVM
```

```text
ID  NODE     SIZE     VMDK
0   scsi0:1  500 GiB  Data.vmdk
1   nvme0:0  100 GiB  Windows10_22H2(x64).vmdk
```

A single disk is selected automatically. With multiple disks, pass the desired
ID to `--disk`. A snapshot can have a different set of disks, so check its
listing before choosing one. Use `--volume` to select a partition on that disk.

```sh
ntfsfind -s 5 --list-disks ./WindowsVM
```

```text
ID  NODE     SIZE     VMDK
0   scsi0:1  500 GiB  Data-000005.vmdk
1   nvme0:0  100 GiB  Windows10_22H2(x64)-000005.vmdk
```

Search the Windows disk (`1`) for event logs and the data disk (`0`) for
documents at snapshot `5`.

```sh
ntfsfind -s 5 -d 1 -e evtx ./WindowsVM
ntfsfind -s 5 -d 0 -e docx,pdf ./WindowsVM
```

#### Snapshot Delta VMDK Chains

You can open a delta VMDK directly without merging the chain.

```sh
ntfsfind -e evtx ./WindowsVM/Data-000005.vmdk
```

Keep parent disks and split files in the starting disk's directory or its
subdirectories. VMDK chains cannot use symbolic links or junctions. Disk
paths in VMX and VMSD files must stay inside the VM directory.

#### Hyper-V Checkpoints

Open the `.avhdx` for the checkpoint you want, or the base `.vhdx` for its
original state. Keep the parent disks available. For a copied VM, placing
the parents next to the child disk can help if the original paths have changed.
The `--snapshot` option applies only to VMware.

```sh
ntfsfind -e evtx ./HyperVM/Disk_0.avhdx
```

#### Working with ntfsdump

For standalone downloads, check that ntfsdump supports `--from-ntfsfind`.
Use `--output-format ntfsdump` to send the entry number, sequence number,
allocation state and stream name along with each path. This format cannot
be combined with `--verbose`.

```sh
ntfsfind --allocated-only --files-only --output-format ntfsdump ntfs.raw '/file_1\.txt$'
```

```json
{"path": "/test_dir/file_1.txt", "entry_id": 52, "sequence": 1, "allocated": true, "stream_name": null}
```

**A deleted path may now belong to a different file.** Use
`--output-format ntfsdump` and `--from-ntfsfind` together so ntfsdump
can check the identity of each match before extracting it.

```sh
ntfsfind --deleted-only --files-only --no-ads -e evtx \
  --output-format ntfsdump image.raw \
  | ntfsdump --from-ntfsfind -o ./deleted-logs image.raw
```

Use the **same image, volume, disk and snapshot** in both commands. The
reference identifies the record and stream. The path supplies the output
name. A mismatch or a missing stream stops extraction. Completed files
remain in the output folder. Deleted data may already have been overwritten.

To extract named data streams, use `--ads-only` in ntfsfind. To copy an
entire folder, pass its path directly to ntfsdump. Keep `--verbose` off
when piping results.

For older versions that accept only plain paths, restrict the search to
allocated files.

```sh
ntfsfind --allocated-only --files-only --no-ads image.raw '\.evtx$' \
  | ntfsdump -o ./dump image.raw
```

The reference format accepts files and named data streams, including
streams on directories. With `--no-ads`, other named attributes such as
directory indexes can still match. A directory or a
non-data attribute stops the search before any references are sent.
Narrow the search to the files or streams you need.

### Python Module

`ntfsfind()` returns a list of strings in the requested output format.
An export without a search returns an empty list. The Python API defaults
to a single process. Pass `multiprocess=None` for the CLI's automatic
selection or `True` to request workers. Keep the main guard when using
either mode.

```python
from ntfsfind import ntfsfind

if __name__ == "__main__":
    paths = ntfsfind(
        source="image.raw",
        search_query=r"\.evtx$",
        volume=2,
        ignore_case=True,
        multiprocess=None,
    )
    for path in paths:
        print(path)
```

Search a VMware snapshot or filter by extension, size and creation time.

```python
from ntfsfind import ntfsfind

paths = ntfsfind(
    source="./WindowsVM",
    search_query=r"\.evtx$",
    snapshot="5",
    disk=1,
)

records = ntfsfind(
    source="image.raw",
    extension="evtx,exe",
    allocated_only=True,
    files_only=True,
    no_ads=True,
    size=">=1MB",
    created=">=2025-01-01",
    output_format="json",
)

for record in records:
    print(record)
```

#### Python Parameters

| Parameter | Default | Description |
| --- | --- | --- |
| `source` | Required | Image, VM directory, VMX, VMSD or exported MFT path. |
| `search_query` | `None` | Regular expression or literal string to match against the path. |
| `volume` | `None` | NTFS partition address. |
| `image_format` | `None` | Optional format override, for example `"raw"`. |
| `snapshot` | `None` | VMware snapshot ID, for example `"5"`. |
| `disk` | `None` | VMware disk ID, for example `1`. |
| `multiprocess` | `False` | Use `False` for one process, `None` for automatic selection or `True` for workers. |
| `ignore_case` | `False` | Ignore case in the query. |
| `fixed_strings` | `False` | Treat the query as literal text. |
| `out_mft` | `None` | New filename for an MFT export. |
| `extension` | `None` | Comma-separated extensions, for example `"evtx,exe"`. |
| `path` | `None` | Path prefix, for example `"/Windows"`. |
| `size` | `None` | Size expression such as `">=10MB"`. |
| `created` | `None` | Creation time or range. |
| `modified` | `None` | Modification time or range. |
| `accessed` | `None` | Access time or range. |
| `timestamp_source` | `"si"` | Use `"si"` or `"fn"` for timestamps. |
| `allocated_only` | `False` | Select allocated records. |
| `deleted_only` | `False` | Select deleted records. |
| `files_only` | `False` | Select file records. |
| `dirs_only` | `False` | Select directory records. |
| `ads_only` | `False` | Select named data streams. |
| `no_ads` | `False` | Exclude named data streams. |
| `attributes` | `None` | Require all listed attributes, for example `"hidden,system"`. |
| `output_format` | `"text"` | `"text"`, `"json"`, `"csv"`, `"table"` or `"ntfsdump"`. |
| `verbose` | `False` | Print progress messages. |
| `on_deleted_text` | `None` | Optional function called once with no arguments if text results include deleted records. |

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
