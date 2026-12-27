"""Benchmark find_records on the exported test MFT (Linux, CPython 3.13)."""

import hashlib
import io
import json
import re
import resource
import struct
import sys
import time
from pathlib import Path

from ntfsfind import core


def main():
    sample, count_arg, case, chunk_arg = sys.argv[1:]
    count = int(count_arg)
    chunk = None if chunk_arg == "auto" else int(chunk_arg)
    data = Path(sample).read_bytes()
    assert len(data) == 256 * 1024
    # Clone the sample's six-byte file. Give each slot its own record ID.
    slot = bytearray(data[52 * 1024 : 53 * 1024])
    buffer = io.BytesIO()
    buffer.write(data)
    for number in range(256, count + 256):
        struct.pack_into("<I", slot, 44, number)
        buffer.write(slot)
    mft = buffer.getvalue()
    buffer.close()
    query = {
        "miss": r"\.missing$",
        "regex": r"^/test_dir/file_\d+\.txt$",
    }.get(case, ".")
    if case == "alternatives":
        # A large filename list makes matching expensive relative to parsing.
        numbers = "|".join(str(i) for i in range(8192, 0, -1))
        query = rf"^/test_dir/file_(?:{numbers})\.txt$"
    filters = (
        core.build_filters(extension="txt", size="6", created="<=2020-07-25")
        if case == "filter"
        else ()
    )
    fmt = case if case in ("json", "csv") else "text"

    if chunk and hasattr(core, "_BATCH_SIZE"):
        core._BATCH_SIZE = chunk
    elif chunk:  # Reproduce the older executor.map implementation.

        class Pool(core.ProcessPoolExecutor):
            def map(self, fn, *iterables, timeout=None, chunksize=1):
                return super().map(fn, *iterables, timeout=timeout, chunksize=chunk)

        # Override only the chunk size for this isolated benchmark process.
        core.ProcessPoolExecutor = Pool  # type: ignore[misc]

    pattern = re.compile(query)
    start = time.perf_counter()
    cpu = time.process_time()
    multiprocess = None if chunk is None else bool(chunk)
    lines = core.find_records(mft, pattern, multiprocess, filters, fmt)
    elapsed = time.perf_counter() - start
    child = resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu = time.process_time() - cpu + child.ru_utime + child.ru_stime
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    digest = hashlib.sha256()
    for line in lines:
        digest.update(line.encode() + b"\n")
    print(
        json.dumps(
            dict(
                count=count,
                case=case,
                chunk=chunk,
                seconds=elapsed,
                cpu=cpu,
                rss=rss / 1024,
                worker=child.ru_maxrss / 1024,
                lines=len(lines),
                sha256=digest.hexdigest(),
            )
        )
    )


if __name__ == "__main__":
    main()
