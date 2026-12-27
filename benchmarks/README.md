# Search benchmarks for 3.4.1

## Pre-release comparison

We repeated the single-process regex case on 3.4.0 (`fd6b3dd`) and the
updated 3.4.1 search code (`4350c80`). Both used ntfsdump 3.4.0. The
mft dependency changed from 0.10.0 to 0.12.0. Each value is the median
of three fresh processes on one pinned CPU with CPython 3.13.5 on Linux.
The order alternated between runs.

| Revision | Wall time | CPU time | Peak RSS |
| --- | ---: | ---: | ---: |
| 3.4.0 | 4.602 s | 4.601 s | 270.0 MiB |
| 3.4.1 (`4350c80`) | 1.072 s | 1.072 s | 78.7 MiB |

Run `benchmarks/search.py sample.mft 50000 regex 0` with each environment's
Python and the script from `4350c80`. All six runs returned 50,011 lines
with the same [regex checksum](#method). The timer excludes printing.
See [parallel search measurements](pipeline.md) for worker costs and
automatic selection.

## Initial comparison at `c999ba6`

The comparison uses the locked dependencies of each revision, including
mft 0.10.0 → 0.12.0. Both use the published ntfsdump 3.4.0. Each pair shows
3.4.0 → 3.4.1, with the median of three fresh processes per version and case.
Runs used Linux x86-64, CPython 3.13.5 and three available CPUs on a shared
Intel Xeon Platinum 8573C VM. Timings varied with machine load and other
build jobs. The 500,000-record miss took 35.0–69.4 seconds on 3.4.0 and
10.9–18.6 seconds on 3.4.1. These figures measure the combined changes
to the parser and search code.

### Single process

| Workload | Rows | Wall s | CPU s | Peak RSS MiB | Added records/s | Input MiB/s |
|---|---:|---:|---:|---:|---:|---:|
| miss, 50,000 | 0 | 3.54 → 1.59 | 3.53 → 1.59 | 246.4 → 76.0 | 14,112 → 31,426 | 13.9 → 30.8 |
| miss, 100,000 | 0 | 7.06 → 2.68 | 7.04 → 2.67 | 470.8 → 130.0 | 14,161 → 37,351 | 13.9 → 36.6 |
| miss, 500,000 | 0 | 40.38 → 11.56 | 40.30 → 11.52 | 2,232.9 → 551.1 | 12,384 → 43,251 | 12.1 → 42.3 |
| text, 50,000 | 50,102 | 5.29 → 1.21 | 5.28 → 1.20 | 269.8 → 78.6 | 9,456 → 41,251 | 9.3 → 40.5 |
| regex, 50,000 | 50,011 | 4.70 → 1.24 | 4.66 → 1.23 | 270.0 → 78.5 | 10,628 → 40,402 | 10.4 → 39.7 |
| filter, 50,000 | 50,003 | 4.26 → 1.47 | 4.24 → 1.46 | 270.2 → 78.7 | 11,739 → 34,087 | 11.5 → 33.5 |
| csv, 50,000 | 50,103 | 5.00 → 2.24 | 4.99 → 2.24 | 270.1 → 93.4 | 10,005 → 22,296 | 9.8 → 21.9 |
| json, 50,000 | 50,102 | 7.56 → 2.61 | 7.53 → 2.60 | 270.1 → 105.2 | 6,618 → 19,163 | 6.5 → 18.8 |

### Process pool

All cases add 50,000 records. The pool uses three workers. Worker RSS is
the largest individual child peak. Adding worker and parent peaks would
overcount shared pages. CPU includes the parent and child processes.

| Workload | Chunk | Wall s | CPU s | Parent RSS MiB | Worker RSS MiB | Added records/s |
|---|---:|---:|---:|---:|---:|---:|
| miss | 10,000 | 7.06 → 1.59 | 7.91 → 1.62 | 278.1 → 109.2 | 262.6 → 95.5 | 7,080 → 31,418 |
| text | 10,000 | 7.36 → 1.62 | 8.90 → 1.66 | 313.8 → 109.6 | 268.5 → 95.4 | 6,790 → 30,835 |
| miss | 1,000 | 6.87 → 2.28 | 7.65 → 2.34 | 246.4 → 108.6 | 231.0 → 93.2 | 7,273 → 21,959 |
| text | 1,000 | 6.63 → 1.59 | 7.95 → 1.61 | 278.9 → 109.1 | 231.7 → 93.3 | 7,541 → 31,354 |
| filter | 10,000 | 5.83 → 2.68 | 7.45 → 3.25 | 314.4 → 131.1 | 268.6 → 120.5 | 8,577 → 18,650 |
| filter | 1,000 | 4.76 → 2.61 | 5.89 → 3.37 | 279.2 → 112.2 | 232.8 → 96.8 | 10,505 → 19,180 |

The initial implementation used one process by default. For these simple predicates, sending
work to a pool costs extra memory and offers no consistent speed advantage.
At this revision the optional pool used the 10,000-item chunk size and limited each batch
to 40,000 records. Regex-only searches send paths. Metadata filters send
records. Both return only match flags and preserve input order.

## Method

The input is the 256 KiB MFT from the public test image, extended by
cloning slot 52 and setting a unique record number for every clone. This
stresses many files under one parent. Volumes with many directories,
extensions or hard links may use more memory. The timer covers
`find_records` through creation of its final list of formatted strings.
It excludes setup, building the input, hashing and printing. Peak RSS
includes the interpreter and input. Input throughput counts the logical
MFT size once per search even when it is scanned twice.

- `miss` searches for a missing extension.
- `text`, `json` and `csv` match every path, including named attributes.
  CSV counts the header row.
- `regex` matches numbered text files under `/test_dir`.
- `filter` combines the txt extension, six-byte size and a creation date
  through 2020-07-25.

All trials agreed on the row count and SHA-256 of UTF-8 output with LF
after each row. All no-match results hash to the empty digest.

| Workload | SHA-256 |
|---|---|
| miss | `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855` |
| text | `b637628929455f285f62839f073fccdf23eb28bd908a38b443df5d0fb2c26d29` |
| regex | `b8265d025d67ce4b17283e8520d1c43de6039fe3b8ba838923a075f07fd7da0f` |
| filter | `8c3bf1d307c7de9f076e7bef75d511bf65e3bbb5d6b004dd2d685435b38e2055` |
| csv | `9c1fd2fcbff7af4d7fcfe713352b9816c08078acdb9bbf0298b88a34e30f563a` |
| json | `67f996b3d103b11bef73a608417f12ed18ed76950acb6f74e7b2c9d7414e3797` |

As an independent check, all 14,711 rows from a full JSON search of
`samples/MFT` in the mft 0.12.0 source distribution matched 3.4.0.
The input SHA-256 was
`c78f4968345b70783fbf6573d86c4bf300295ae26ddde4033dd1037b802e13c1`
and the output SHA-256 was
`29bf10d750b1aa2419182144fc03419bd2121dd5eb95bcd7432508b472b63ae3`.

## Reproduction

From a checkout of `c999ba6`, use the verified [test sample](https://github.com/msuhanov/ntfs-samples/blob/master/ntfs.tgz)
extracted as a sparse `ntfs.raw`. The archive SHA-256 is
`06d69d832f911bd3e09b8331d8d48e1d44a0ad82fdf034addf7d14811ed57db0`.
Use a new destination for the exported MFT. Adjust CPU affinity to your host.

```sh
git worktree add --detach ../ntfsfind-340 v3.4.0
uv sync --locked --python 3.13
uv sync --project ../ntfsfind-340 --locked --python 3.13
.venv/bin/ntfsfind ntfs.raw --out-mft sample.mft
for trial in 1 2 3; do
    for repo in ../ntfsfind-340 .; do
        run_search() {
            taskset -c 0,1,2 "$repo/.venv/bin/python" benchmarks/search.py sample.mft "$@"
        }
        for n in 50000 100000 500000; do run_search "$n" miss 0; done
        for mode in text regex filter csv json; do run_search 50000 "$mode" 0; done
        for chunk in 10000 1000; do
            for mode in miss text filter; do run_search 50000 "$mode" "$chunk"; done
        done
    done
done
```
