# Parallel search and metadata costs

## Automatic selection

With neither flag, the CLI considers parallel matching only for a regex
without filters on an MFT with at least 32,768 slots. It calculates the slot
count from the record size in the MFT header. It requires at least two
available CPUs and skips automatic pools in child and daemon processes.

The first 2,048 paths are matched locally. If the matching thread spends
at least 32 ms of CPU time on them and another full batch is available,
up to four workers handle the remaining paths. Parsing and I/O time do not
enter the decision. The first batch contributes its results exactly once.
This is a heuristic. The first batch may differ from later batches.

Automatic mode continues locally if worker creation or submission fails,
and rechecks batches affected by a broken pool. Parser and matching errors
still propagate. Use `--no-multiprocess` to bypass both sampling and worker
creation. Use `-m` or `--multiprocess` to force workers and report pool errors.

## Worker pipeline

The parent validates the MFT and resolves directories and extensions. It
submits a batch of 2,048 records, then continues parsing while workers
check earlier batches. Forced mode uses up to eight workers based on available CPUs.
At most two batches per worker and eight total can be outstanding. The
parent applies the returned match flags in submission order, even if a
later batch finishes first. Regex-only jobs send just paths. The queue
limit applies to pending work. The MFT, directory index and final result
list still require space.

Text and extraction references skip unused timestamps, flags and sizes
when the filters only need paths, allocation, type or stream details. The
parser still decodes attributes and validates extension references.
Metadata predicates, custom predicates and structured reports use complete
records.

## Results

The baseline is `c999ba6`, the first 3.4.1 implementation. Each pair shows
baseline → updated. The measurements use medians from four fresh processes per
case, alternating execution order. Each input adds 50,000 records to the
[exported sample](README.md#method). Runs used CPython 3.13.5 on Linux
x86-64 with three available CPUs. Timings cover `find_records` through
formatting the output. CPU time includes the parent and all workers.
Worker RSS is the largest peak of any individual child. Shared pages mean
the memory columns cannot be added together.

| Workload | Mode | Wall s | CPU s | Parent MiB | Worker MiB |
|---|---|---:|---:|---:|---:|
| No match | Single | 1.30 → 0.85 | 1.29 → 0.85 | 76.1 → 76.1 | — |
| Numbered files | Single | 1.28 → 0.84 | 1.27 → 0.84 | 78.6 → 78.4 | — |
| Numbered files | Pool | 1.60 → 0.92 | 1.67 → 0.95 | 109.8 → 81.5 | 95.6 → 67.8 |
| Extension, size and date | Single | 1.70 → 1.25 | 1.69 → 1.25 | 78.6 → 78.6 | — |
| Extension, size and date | Pool | 2.86 → 2.26 | 3.62 → 3.03 | 131.1 → 91.3 | 120.6 → 74.5 |

The pool used 10,000-item chunks in batches of 40,000 on the baseline and
six outstanding batches of 2,048 on the updated code. These numbers include
both the metadata changes and the pipeline. Timings vary on this shared VM.

A second run used an intentionally expensive regex with 8,192 alternatives
for numbered files in descending order. The repeated file matched the last
alternative. The pool took 4.09 → 2.82 s and parent RSS fell from 110.7 to
82.6 MiB. The updated single process took 3.69 s. The pool traded extra CPU
time for lower elapsed time, using 5.59 CPU seconds versus 3.68 for the
single process. Builds were running during these trials. The updated pool
ranged from 2.10 to 2.97 s.

All runs matched the [expected row counts and SHA-256 digests](README.md#method).
The two regex cases both returned 50,011 paths. An independent full JSON
search of `samples/MFT` from the mft 0.12.0 source archive retained all
14,711 rows with SHA-256
`29bf10d750b1aa2419182144fc03419bd2121dd5eb95bcd7432508b472b63ae3`.

## Reproduction

Use the [verified sample](README.md#reproduction) and the benchmark driver
in this checkout for both revisions. Adjust CPU affinity for your host.
The last argument is zero for single process, a chunk size for the old
pool or the batch size for the new pool. To test automatic selection on
this revision, pass `auto`. On Linux, `worker` is zero if no workers ran.

```sh
taskset -c 0,1,2 .venv/bin/python benchmarks/search.py sample.mft 50000 regex auto
taskset -c 0,1,2 .venv/bin/python benchmarks/search.py sample.mft 50000 alternatives auto
```

To reproduce the explicit single-process and pool comparisons, run the
following from the repository root.

```sh
git worktree add --detach ../ntfsfind-before c999ba6
uv sync --locked --python 3.13
uv sync --project ../ntfsfind-before --locked --python 3.13
.venv/bin/ntfsfind ntfs.raw --out-mft sample.mft
for trial in 1 2 3 4; do
    repos="../ntfsfind-before ."
    if [ $((trial % 2)) -eq 0 ]; then repos=". ../ntfsfind-before"; fi
    for repo in $repos; do
        chunk=2048
        if [ "$repo" = ../ntfsfind-before ]; then chunk=10000; fi
        run_search() {
            taskset -c 0,1,2 "$repo/.venv/bin/python" benchmarks/search.py sample.mft 50000 "$@"
        }
        run_search miss 0
        for mode in regex filter alternatives; do
            run_search "$mode" "$chunk"
            if [ "$mode" != alternatives ] || [ "$repo" = . ]; then
                run_search "$mode" 0
            fi
        done
    done
done
```

## Input consistency

A separate prototype passed a read-only memory map directly to the parser.
For the 50,000-record miss, median peak RSS over three runs was 75.1 MiB
with the map and 76.2 MiB with immutable bytes. A buffered file prototype
used 27.2 MiB. Both file-backed variants observed a filename changed between
the directory and record passes in a controlled test. The current search
keeps a single immutable input for both passes. The native parser and entry
objects cannot be pickled, so workers operate on parsed data.

## License collection

The collector fetched 87 checksum-pinned crates with at most four downloads
in progress. Median elapsed time over three runs with fresh output directories
fell from 10.73 s to 4.54 s. Peak RSS fell from 43.4 to 33.1 MiB. All 199
files, including the manifest, matched byte for byte. Network latency affects
these times.
