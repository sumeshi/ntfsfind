import io
import os
import re
from collections import deque
from concurrent.futures import Future, ProcessPoolExecutor
from contextlib import closing
from functools import partial
from itertools import batched, compress
from pathlib import Path
from typing import Callable, Generator, Iterable, Iterator, Optional, Sequence, Union

from mft import PyMftEntry, PyMftParser
from ntfsdump.image import ImageFile
from ntfsdump.logger import MetaData
from ntfsdump.sources import SourceResolver, VmwareSource

from ntfsfind import output
from ntfsfind.export import export_mft, require_new_destination
from ntfsfind.filters import build_filters, paths_only_filters
from ntfsfind.image import read_image_mft
from ntfsfind.mft_validation import validate_mft_layout
from ntfsfind.raw_attributes import AttributeIdentity, record_attribute_ids
from ntfsfind.record import Record, iter_records
from ntfsfind.snapshots import validate_selected_snapshot


def is_mft_file(path: Union[str, Path]) -> bool:
    try:
        with open(path, "rb") as f:
            magic = f.read(4)
        return magic in (b"FILE", b"BAAD")
    except Exception:
        return False


def gen_filepaths(entries: list[PyMftEntry]) -> Generator[str, None, None]:
    for record in iter_records(entries):
        yield record.path


def filter_by_pattern(pattern: re.Pattern, filepath: str) -> Optional[str]:
    if re.search(pattern, filepath):
        return filepath
    return None


def _record_matches(
    record: Record,
    filters: Sequence[Callable[[Record], bool]],
    pattern: Optional[re.Pattern],
) -> bool:
    for predicate in filters:
        if not predicate(record):
            return False
    if pattern is not None and pattern.search(record.path) is None:
        return False
    return True


_BATCH_SIZE = 2048
_MAX_WORKERS = 8


def _match_paths(paths: tuple[str, ...], pattern: re.Pattern) -> bytes:
    return bytes(pattern.search(path) is not None for path in paths)


def _match_batch(
    batch: tuple[Record, ...],
    filters: Sequence[Callable[[Record], bool]],
    pattern: Optional[re.Pattern],
) -> bytes:
    return bytes(_record_matches(record, filters, pattern) for record in batch)


def _matching_records(
    records: Iterable[Record],
    filters: Sequence[Callable[[Record], bool]],
    pattern: Optional[re.Pattern],
    multiprocess: bool,
) -> Generator[Record, None, None]:
    if not multiprocess:
        for record in records:
            if _record_matches(record, filters, pattern):
                yield record
        return

    # Submit each batch as soon as it is parsed. The parent can then parse
    # ahead while workers filter earlier batches. Only match flags come back.
    workers = min(os.process_cpu_count() or 1, _MAX_WORKERS)
    limit = min(workers * 2, _MAX_WORKERS)
    pending: deque[tuple[tuple[Record, ...], Future[bytes]]] = deque()

    def take_oldest() -> Iterator[Record]:
        batch, future = pending.popleft()
        return compress(batch, future.result())

    with ProcessPoolExecutor(max_workers=workers) as executor:
        try:
            for batch in batched(records, _BATCH_SIZE):
                if pattern is not None and not filters:
                    paths = tuple(record.path for record in batch)
                    future = executor.submit(_match_paths, paths, pattern)
                else:
                    future = executor.submit(_match_batch, batch, filters, pattern)
                pending.append((batch, future))
                if len(pending) == limit:
                    yield from take_oldest()
            while pending:
                yield from take_oldest()
        finally:
            for _, future in pending:
                future.cancel()


def find_records(
    mft: bytes,
    pattern: Optional[re.Pattern],
    multiprocess: bool,
    filters: Iterable[Callable[[Record], bool]] = (),
    output_format: str = "text",
    timestamp_source: str = "si",
    attribute_list_values: Optional[dict[tuple[int, int], bytes]] = None,
    raw_attribute_ids: dict[int, list[AttributeIdentity]] | None = None,
    on_deleted_text: Optional[Callable[[], None]] = None,
) -> list[str]:
    validate_mft_layout(mft)
    filters = tuple(filters)
    parser = PyMftParser(io.BytesIO(mft))
    records = iter_records(
        parser.entries,
        attribute_list_values=attribute_list_values,
        raw_attribute_ids=raw_attribute_ids,
        lookup=partial(record_attribute_ids, mft),
        paths_only=output_format in ("text", "ntfsdump")
        and paths_only_filters(filters),
    )
    with closing(_matching_records(records, filters, pattern, multiprocess)) as matched:
        if output_format == "text" and on_deleted_text is not None:
            lines = []
            deleted = False
            for record in matched:
                lines.append(record.path)
                deleted |= not record.allocated
            if deleted:
                on_deleted_text()
            return lines
        return output.format_records(matched, output_format, timestamp_source)


def ntfsfind(
    source: Union[str, Path],
    search_query: Optional[str] = None,
    volume: Optional[int] = None,
    image_format: Optional[str] = None,
    snapshot: Optional[str] = None,
    disk: Optional[int] = None,
    multiprocess: bool = False,
    ignore_case: bool = False,
    fixed_strings: bool = False,
    out_mft: Optional[str] = None,
    extension=None,
    path=None,
    size=None,
    created=None,
    modified=None,
    accessed=None,
    timestamp_source: str = "si",
    allocated_only: bool = False,
    deleted_only: bool = False,
    files_only: bool = False,
    dirs_only: bool = False,
    ads_only: bool = False,
    no_ads: bool = False,
    attributes=None,
    output_format: str = "text",
    verbose: bool = False,
    on_deleted_text: Optional[Callable[[], None]] = None,
) -> list[str]:
    if out_mft:
        require_new_destination(Path(out_mft))

    # ntfsfind's stdout is consumed as a path list when piped into ntfsdump,
    # so ntfsdump's progress lines must never reach stdout unless explicitly
    # requested via verbose=True. 'danger' messages still go to stderr.
    MetaData.quiet = not verbose

    filters = build_filters(
        extension=extension,
        path=path,
        size=size,
        created=created,
        modified=modified,
        accessed=accessed,
        timestamp_source=timestamp_source,
        allocated_only=allocated_only,
        deleted_only=deleted_only,
        files_only=files_only,
        dirs_only=dirs_only,
        ads_only=ads_only,
        no_ads=no_ads,
        attributes=attributes,
    )

    pattern = None
    if search_query is not None:
        query = re.escape(search_query) if fixed_strings else search_query
        pattern = re.compile(query, re.IGNORECASE) if ignore_case else re.compile(query)

    path_hint = Path(source)
    if (
        snapshot is not None
        or path_hint.is_dir()
        or path_hint.suffix.lower() in (".vmx", ".vmsd")
    ):
        resolved = SourceResolver().resolve(
            source, image_format=image_format, snapshot=snapshot, disk=disk
        )
        if isinstance(resolved, VmwareSource):
            validate_selected_snapshot(resolved, snapshot)

    needs_search = search_query is not None or bool(filters)
    attribute_list_values: dict[tuple[int, int], bytes] | None = (
        {} if needs_search else None
    )
    from_image = not is_mft_file(source)
    if not from_image:
        with open(source, "rb") as f:
            mft_content = f.read()
    else:
        mft_content = read_image_mft(
            source,
            ImageFile,
            volume=volume,
            image_format=image_format,
            snapshot=snapshot,
            disk=disk,
            attribute_list_values=attribute_list_values,
            raw_attribute_ids=None,
        )

    if out_mft:
        export_mft(Path(out_mft), mft_content)

    if search_query is None and not filters:
        return []

    return find_records(
        mft_content,
        pattern,
        multiprocess,
        filters=filters,
        output_format=output_format,
        timestamp_source=timestamp_source,
        attribute_list_values=attribute_list_values if from_image else None,
        on_deleted_text=on_deleted_text,
    )
