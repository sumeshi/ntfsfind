import json
import pickle
import re
import concurrent.futures.process as process_pool
from concurrent.futures import Future
from types import SimpleNamespace

import pytest
from ntfsdump.errors import NtfsDumpError
from ntfsdump.image import is_ntfs_volume_description

from ntfsfind import core
from ntfsfind import filters as filters_module
from ntfsfind.record import Record, iter_records

# Complete 1024-byte FILE record with a valid USA and empty attribute list;
# these tests replace the native parser but still exercise raw-header scanning.
_test_record = bytearray(1024)
_test_record[:4] = b"FILE"
_test_record[4:8] = (40).to_bytes(2, "little") + (3).to_bytes(2, "little")
_test_record[20:22] = (48).to_bytes(2, "little")
_test_record[24:28] = (56).to_bytes(4, "little")
_test_record[28:32] = (1024).to_bytes(4, "little")
_test_record[40:46] = b"\xaa\xbb\x00\x00\x00\x00"
_test_record[48:52] = b"\xff\xff\xff\xff"
_test_record[510:512] = b"\xaa\xbb"
_test_record[1022:1024] = b"\xaa\xbb"
TEST_MFT = bytes(_test_record)


class FakeAttribute:
    def __init__(self, name):
        self.name = name


class FakeEntry:
    def __init__(self, full_path, attributes=()):
        self.full_path = full_path
        self._attributes = list(attributes)

    def attributes(self):
        return self._attributes


def test_is_mft_file_accepts_file_and_baad(tmp_path):
    valid = tmp_path / "valid.mft"
    valid.write_bytes(b"FILE" + b"\x00" * 64)
    baad = tmp_path / "baad.mft"
    baad.write_bytes(b"BAAD" + b"\x00" * 64)

    assert core.is_mft_file(str(valid)) is True
    assert core.is_mft_file(str(baad)) is True


def test_is_mft_file_rejects_other_inputs(tmp_path):
    other = tmp_path / "other.bin"
    other.write_bytes(b"\x00" * 64)

    assert core.is_mft_file(str(other)) is False
    assert core.is_mft_file(str(tmp_path)) is False
    assert core.is_mft_file(str(tmp_path / "missing.bin")) is False


def test_gen_filepaths_normalizes_windows_paths():
    entries = [
        FakeEntry(
            r"Windows\System32\cmd.exe",
            [FakeAttribute(None), FakeAttribute("Zone.Identifier")],
        )
    ]

    assert list(core.gen_filepaths(entries)) == [
        "/Windows/System32/cmd.exe",
        "/Windows/System32/cmd.exe:Zone.Identifier",
    ]


def test_gen_filepaths_does_not_double_prefix():
    entries = [FakeEntry("/Windows/System32/cmd.exe")]

    assert list(core.gen_filepaths(entries)) == ["/Windows/System32/cmd.exe"]


def test_filter_by_pattern_matches_and_misses():
    pattern = re.compile(r"\.evtx$")

    assert core.filter_by_pattern(pattern, "/Logs/Setup.evtx") == "/Logs/Setup.evtx"
    assert core.filter_by_pattern(pattern, "/Logs/Setup.log") is None


def test_filter_by_pattern_uses_search_semantics():
    pattern = re.compile(r"Setup")

    assert core.filter_by_pattern(pattern, "/Logs/Setup.evtx") == "/Logs/Setup.evtx"


def test_ntfsfind_suppresses_ntfsdump_progress_lines(tmp_path, monkeypatch):
    source = tmp_path / "evidence.mft"
    source.write_bytes(b"FILE" + b"\x00" * 64)

    import ntfsdump.logger

    monkeypatch.setattr(ntfsdump.logger.MetaData, "quiet", False)
    monkeypatch.setattr(core, "is_mft_file", lambda path: True)
    monkeypatch.setattr(
        core, "find_records", lambda mft, pattern, multiprocess, *a, **k: []
    )

    core.ntfsfind(source=str(source), search_query="x")

    # ntfsfind's stdout is piped into ntfsdump as a path list; the progress
    # lines must therefore stay suppressed unless verbose is requested.
    assert ntfsdump.logger.MetaData.quiet is True


def test_ntfsfind_verbose_reenables_ntfsdump_progress_lines(tmp_path, monkeypatch):
    source = tmp_path / "evidence.mft"
    source.write_bytes(b"FILE" + b"\x00" * 64)

    import ntfsdump.logger

    monkeypatch.setattr(ntfsdump.logger.MetaData, "quiet", True)
    monkeypatch.setattr(core, "is_mft_file", lambda path: True)
    monkeypatch.setattr(
        core, "find_records", lambda mft, pattern, multiprocess, *a, **k: []
    )

    core.ntfsfind(source=str(source), search_query="x", verbose=True)

    assert ntfsdump.logger.MetaData.quiet is False


def test_ntfsfind_fixed_strings_escapes_dot(tmp_path, monkeypatch):
    source = tmp_path / "evidence.mft"
    source.write_bytes(b"FILE" + b"\x00" * 64)
    captured = {}

    def fake_find_records(mft, pattern, multiprocess, **kwargs):
        captured["pattern"] = pattern
        return []

    monkeypatch.setattr(core, "is_mft_file", lambda path: True)
    monkeypatch.setattr(core, "find_records", fake_find_records)

    result = core.ntfsfind(source=str(source), search_query="a.b", fixed_strings=True)

    assert result == []
    assert captured["pattern"].pattern == re.escape("a.b")


def test_ntfsfind_ignore_case_sets_flag(tmp_path, monkeypatch):
    source = tmp_path / "evidence.mft"
    source.write_bytes(b"FILE" + b"\x00" * 64)
    captured = {}

    def fake_find_records(mft, pattern, multiprocess, **kwargs):
        captured["pattern"] = pattern
        return []

    monkeypatch.setattr(core, "is_mft_file", lambda path: True)
    monkeypatch.setattr(core, "find_records", fake_find_records)

    result = core.ntfsfind(source=str(source), search_query="ABC", ignore_case=True)

    assert result == []
    assert captured["pattern"].flags & re.IGNORECASE


def test_ntfsfind_skips_search_without_query(tmp_path, monkeypatch):
    source = tmp_path / "evidence.mft"
    source.write_bytes(b"FILE" + b"\x00" * 64)

    def fail_find_records(mft, pattern, multiprocess):
        raise AssertionError("find_records must not be called")

    monkeypatch.setattr(core, "is_mft_file", lambda path: True)
    monkeypatch.setattr(core, "find_records", fail_find_records)

    assert core.ntfsfind(source=str(source)) == []


def test_gpt_volume_description_detection():
    # GPT description detection is provided by ntfsdump 3.2.0 (is_ntfs_volume_description).
    assert is_ntfs_volume_description("NTFS / exFAT (0x07)") is True
    assert is_ntfs_volume_description("Basic data partition") is True
    assert is_ntfs_volume_description("Windows Recovery Environment") is True
    assert is_ntfs_volume_description("EFI system partition") is False
    assert is_ntfs_volume_description("Unallocated") is False


def _make_fake_parser(entries):
    class FakeParser:
        def __init__(self, stream):
            self._entries = entries

        def entries(self):
            return self._entries

    return FakeParser


class FakeExecutorRecorder:
    last_max_workers = None

    def __init__(self, max_workers=None):
        FakeExecutorRecorder.last_max_workers = max_workers

    def __enter__(self):
        return self

    def __exit__(self, *exc_info):
        return False

    def submit(self, func, *args):
        future = Future()
        future.set_result(func(*args))
        return future


@pytest.fixture
def auto_search(monkeypatch):
    # Simulate a CPU-heavy first batch without relying on wall-clock timing.
    monkeypatch.setattr(core, "_BATCH_SIZE", 2)
    monkeypatch.setattr(core.os, "process_cpu_count", lambda: 8)
    ticks = iter([0, core._AUTO_MIN_MATCH_NS])
    monkeypatch.setattr(core, "thread_time_ns", lambda: next(ticks))
    monkeypatch.setattr(
        core, "ProcessPoolExecutor", lambda **kw: pytest.fail("Unexpected worker pool")
    )
    return [Record(f"/{i}", f"/{i}", i, True, False, i) for i in range(9)]


def test_auto_times_one_batch_and_submits_only_remaining_paths(
    monkeypatch, auto_search
):
    sent = []

    class Pool(FakeExecutorRecorder):
        def submit(self, func, paths, pattern):
            sent.extend(paths)
            return super().submit(func, paths, pattern)

    monkeypatch.setattr(core, "ProcessPoolExecutor", Pool)
    result = list(
        core._matching_records(
            iter(auto_search),
            (),
            re.compile("[02468]"),
            None,
            slots=core._AUTO_MIN_SLOTS,
        )
    )
    assert result == auto_search[::2]
    assert sent == [record.path for record in auto_search[2:]]
    assert FakeExecutorRecorder.last_max_workers == 4


@pytest.mark.parametrize("count", [0, 1, 2, 3])
def test_auto_skips_workers_for_sparse_mft(auto_search, count):
    rows = auto_search[:count]
    assert (
        list(
            core._matching_records(iter(rows), (), re.compile("."), None, slots=100000)
        )
        == rows
    )


def test_fast_sample_keeps_search_local_even_if_first_batch_has_no_matches(
    monkeypatch, auto_search
):
    ticks = iter([0, core._AUTO_MIN_MATCH_NS - 1])
    monkeypatch.setattr(core, "thread_time_ns", lambda: next(ticks))
    assert (
        list(
            core._matching_records(
                iter(auto_search), (), re.compile("8"), None, slots=100000
            )
        )
        == auto_search[-1:]
    )


@pytest.mark.parametrize(
    "reason",
    [
        "disabled",
        "small",
        "one_cpu",
        "unknown_cpu",
        "child",
        "daemon",
        "filter",
        "no_pattern",
    ],
)
def test_ineligible_search_skips_sampling_and_workers(monkeypatch, auto_search, reason):
    monkeypatch.setattr(
        core, "thread_time_ns", lambda: pytest.fail("Unexpected sample")
    )
    if reason in ("one_cpu", "unknown_cpu"):
        monkeypatch.setattr(
            core.os, "process_cpu_count", lambda: 1 if reason == "one_cpu" else None
        )
    if reason == "child":
        monkeypatch.setattr(core.multiprocessing, "parent_process", lambda: object())
    if reason == "daemon":
        monkeypatch.setattr(
            core.multiprocessing,
            "current_process",
            lambda: SimpleNamespace(daemon=True),
        )
    pattern = None if reason == "no_pattern" else re.compile(".")
    filters = [lambda row: row.allocated] if reason == "filter" else []
    slots = core._AUTO_MIN_SLOTS - 1 if reason == "small" else 100000
    mode = False if reason == "disabled" else None
    assert (
        list(
            core._matching_records(
                iter(auto_search), filters, pattern, mode, slots=slots
            )
        )
        == auto_search
    )


@pytest.mark.parametrize("fixed_strings, mode", [(True, None), (False, False)])
def test_fixed_strings_and_default_api_never_start_workers(
    tmp_path, monkeypatch, auto_search, fixed_strings, mode
):
    source = tmp_path / "source.mft"
    source.write_bytes(TEST_MFT)
    monkeypatch.setattr(core, "_AUTO_MIN_SLOTS", 1)
    monkeypatch.setattr(
        core, "thread_time_ns", lambda: pytest.fail("Unexpected sample")
    )
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser([]))
    monkeypatch.setattr(core, "iter_records", lambda *a, **kw: iter(auto_search))
    options = {"multiprocess": mode} if fixed_strings else {}
    assert core.ntfsfind(source, "/", fixed_strings=fixed_strings, **options) == [
        record.path for record in auto_search
    ]


@pytest.mark.parametrize("failure", ["creation", "submit", "broken"])
@pytest.mark.parametrize("mode", [None, True])
def test_pool_failure_preserves_auto_results_but_propagates_when_forced(
    monkeypatch, auto_search, failure, mode
):
    class Pool(FakeExecutorRecorder):
        jobs = 0

        def __init__(self, max_workers):
            if failure == "creation":
                raise OSError("unavailable")

        def submit(self, func, *args):
            self.jobs += 1
            if self.jobs == 2 and failure == "submit":
                raise RuntimeError("unavailable")
            if self.jobs == 2 and failure == "broken":
                future = Future()
                future.set_exception(core.BrokenProcessPool("unavailable"))
                return future
            return super().submit(func, *args)

    monkeypatch.setattr(core, "ProcessPoolExecutor", Pool)
    result = core._matching_records(
        iter(auto_search), (), re.compile("[02468]"), mode, slots=100000
    )
    if mode:
        with pytest.raises((OSError, RuntimeError), match="unavailable"):
            list(result)
    else:
        assert list(result) == auto_search[::2]


def test_find_records_applies_filters_single(monkeypatch):
    entries = [FakeEntry(r"a\b\c.exe"), FakeEntry(r"a\b\d.txt")]
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser(entries))
    filters = filters_module.build_filters(extension="exe")

    assert core.find_records(TEST_MFT, None, False, filters=filters) == ["/a/b/c.exe"]


@pytest.mark.parametrize("multiprocess", [False, True])
def test_one_shot_filters_apply_to_every_record(monkeypatch, multiprocess):
    entries = [FakeEntry("a.txt"), FakeEntry("b.exe"), FakeEntry("c.txt")]
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser(entries))
    monkeypatch.setattr(core, "ProcessPoolExecutor", FakeExecutorRecorder)
    monkeypatch.setattr(core, "_BATCH_SIZE", 1)
    filters = iter(filters_module.build_filters(extension="exe"))
    assert core.find_records(TEST_MFT, None, multiprocess, filters) == ["/b.exe"]


def test_find_records_multiprocess_matches_single(monkeypatch):
    entries = [
        FakeEntry(r"a\b\c.exe"),
        FakeEntry(r"a\b\d.txt"),
        FakeEntry(r"x\y\z.exe"),
    ]
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser(entries))
    monkeypatch.setattr(core, "ProcessPoolExecutor", FakeExecutorRecorder)

    filters = filters_module.build_filters(extension="exe")
    single = core.find_records(TEST_MFT, None, False, filters=filters)
    multi = core.find_records(TEST_MFT, None, True, filters=filters)

    assert single == ["/a/b/c.exe", "/x/y/z.exe"]
    assert multi == single
    assert 1 <= FakeExecutorRecorder.last_max_workers <= 8


def test_multiprocess_uses_windows_worker_limit_on_large_hosts(monkeypatch):
    # Use the real executor's Windows limit validation, without launching
    # 61 processes or pretending the rest of the host OS is Windows.
    real_executor = process_pool.ProcessPoolExecutor
    monkeypatch.setattr(process_pool.os, "cpu_count", lambda: 64)
    monkeypatch.setattr(process_pool.os, "process_cpu_count", lambda: 64)
    monkeypatch.setattr(process_pool, "sys", SimpleNamespace(platform="win32"))

    def windows_executor(*args, **kwargs):
        with real_executor(*args, **kwargs) as executor:
            assert executor._max_workers == 8
        return FakeExecutorRecorder()

    monkeypatch.setattr(core, "ProcessPoolExecutor", windows_executor)
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser([FakeEntry("a.txt")]))
    assert core.find_records(TEST_MFT, None, True) == ["/a.txt"]


def test_find_records_output_format_routing(monkeypatch):
    entries = [FakeEntry(r"a\b\c.exe")]
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser(entries))

    json_lines = core.find_records(TEST_MFT, None, False, output_format="json")
    assert len(json_lines) == 1
    payload = json.loads(json_lines[0])
    assert payload["path"] == "/a/b/c.exe"
    assert payload["entry_id"] == 0

    csv_lines = core.find_records(TEST_MFT, None, False, output_format="csv")
    assert csv_lines[0].startswith("path,")
    assert "/a/b/c.exe" in csv_lines[1]

    table_lines = core.find_records(TEST_MFT, None, False, output_format="table")
    assert table_lines[0].split()[0] == "ENTRY"


def test_records_and_filters_are_picklable():
    entries = [FakeEntry(r"a\b\c.exe", [FakeAttribute("Zone.Identifier")])]
    records = list(iter_records(entries))
    restored = pickle.loads(pickle.dumps(records))
    assert [record.path for record in restored] == [record.path for record in records]

    filters = filters_module.build_filters(
        extension="exe", size=">=1", allocated_only=True
    )
    restored_filters = pickle.loads(pickle.dumps(filters))
    record = Record(
        path="/a/b/c.exe",
        base_path="/a/b/c.exe",
        entry_id=1,
        allocated=True,
        is_dir=False,
        size=10,
    )
    assert all(predicate(record) for predicate in restored_filters)


def test_ntfsfind_validates_filters_before_io():
    with pytest.raises(NtfsDumpError) as excinfo:
        core.ntfsfind(source="/nonexistent/evidence.raw", size="bogus")
    assert "size" in str(excinfo.value).lower()


def test_ntfsfind_filter_only_uses_full_call(tmp_path, monkeypatch):
    source = tmp_path / "evidence.mft"
    source.write_bytes(b"FILE" + b"\x00" * 64)
    captured = {}

    def fake_find_records(
        mft, pattern, multiprocess, filters, output_format, timestamp_source, **kwargs
    ):
        captured["pattern"] = pattern
        captured["filters"] = filters
        captured["output_format"] = output_format
        return ["/a/b/c.evtx"]

    monkeypatch.setattr(core, "is_mft_file", lambda path: True)
    monkeypatch.setattr(core, "find_records", fake_find_records)

    result = core.ntfsfind(source=str(source), extension="evtx")

    assert result == ["/a/b/c.evtx"]
    assert captured["pattern"] is None
    assert captured["filters"]
    assert captured["output_format"] == "text"


def test_image_export_only_does_not_request_attribute_list_clusters(
    tmp_path, monkeypatch
):
    destination = tmp_path / "export.mft"
    monkeypatch.setattr(core, "is_mft_file", lambda path: False)

    def read_without_search(source, image_factory, **kwargs):
        assert kwargs["attribute_list_values"] is None
        assert kwargs["raw_attribute_ids"] is None
        return TEST_MFT

    monkeypatch.setattr(core, "read_image_mft", read_without_search)
    monkeypatch.setattr(core, "export_mft", lambda destination, content: None)

    assert core.ntfsfind("image.raw", out_mft=str(destination)) == []


def test_find_records_combines_pattern_and_filters(monkeypatch):
    entries = [
        FakeEntry(r"a\b\c.exe"),
        FakeEntry(r"a\b\c.txt"),
        FakeEntry(r"x\y\c.exe"),
    ]
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser(entries))
    filters = filters_module.build_filters(extension="exe")
    pattern = re.compile(r"c\.exe$")

    assert core.find_records(TEST_MFT, pattern, False, filters=filters) == [
        "/a/b/c.exe",
        "/x/y/c.exe",
    ]


def test_regex_pool_pipelines_paths_with_bounded_ordered_results(monkeypatch):
    pending = []
    consumed = []
    first = Record("/first", "/first", 42, True, False, 1)
    last = Record("/last", "/last", 43, True, False, 1)
    skipped = Record("/skip", "/skip", 44, True, False, 1)

    class PathExecutor(FakeExecutorRecorder):
        def submit(self, func, paths, pattern):
            assert all(isinstance(path, str) for path in paths)
            future = Future()
            pending.append(future)
            if len(pending) == 1:
                assert paths == ("/first", "/skip")
            else:
                future.set_result(func(paths, pattern))
                if len(pending) == 2:
                    # The second batch finishes first.
                    pending[0].set_result(b"\x01\x00")
            return future

    def records():
        for i, record in enumerate((first, skipped, first, skipped, last)):
            if i == 2:
                assert len(pending) == 1 and not pending[0].done()
            consumed.append(record)
            yield record

    monkeypatch.setattr(core, "ProcessPoolExecutor", PathExecutor)
    monkeypatch.setattr(core, "_BATCH_SIZE", 2)
    monkeypatch.setattr(core.os, "process_cpu_count", lambda: None)
    matches = core._matching_records(records(), (), re.compile("first|last"), True)
    assert next(matches) is first
    assert FakeExecutorRecorder.last_max_workers == 1
    assert len(consumed) == 4
    assert list(matches) == [first, last]
    assert len(pending) == 3


@pytest.mark.parametrize("failure", ["worker", "parser", "close", "renderer"])
def test_pool_cancels_queued_batches_on_early_exit(monkeypatch, failure):
    futures = []
    record = Record("/path", "/path", 42, True, True, 1, sequence=1)

    class Executor(FakeExecutorRecorder):
        def submit(self, func, *args):
            future = Future()
            futures.append(future)
            if len(futures) == 1:
                if failure == "worker":
                    future.set_exception(ValueError("worker failed"))
                elif failure in ("close", "renderer"):
                    future.set_result(func(*args))
            return future

    def records():
        yield record
        if failure == "parser":
            raise ValueError("parser failed")
        yield record

    monkeypatch.setattr(core, "_BATCH_SIZE", 1)
    monkeypatch.setattr(core, "ProcessPoolExecutor", Executor)
    if failure == "renderer":
        monkeypatch.setattr(core, "PyMftParser", _make_fake_parser([]))
        monkeypatch.setattr(core, "iter_records", lambda *a, **kw: records())
        with pytest.raises(NtfsDumpError, match="Cannot extract a directory") as error:
            core.find_records(TEST_MFT, None, True, output_format="ntfsdump")
        # The renderer traceback still references the suspended generator.
        assert error.traceback
    else:
        matches = core._matching_records(records(), (), None, True)
        if failure == "close":
            assert next(matches) is record
            matches.close()
        else:
            with pytest.raises(ValueError, match=f"{failure} failed"):
                list(matches)
    assert futures[-1].cancelled()


@pytest.mark.parametrize("output_format", ["text", "ntfsdump"])
def test_path_search_omits_unused_metadata_but_keeps_stream_identity(
    monkeypatch, output_format
):
    class Unused:
        def __getattr__(self, name):
            raise AssertionError(f"Unexpected metadata access: {name}")

    entry = FakeEntry(
        "folder/a.txt",
        [
            SimpleNamespace(type_code=16, attribute_content=Unused()),
            SimpleNamespace(type_code=128, name="", attribute_content=Unused()),
            SimpleNamespace(type_code=128, name="ads", attribute_content=Unused()),
        ],
    )
    entry.entry_id = 42
    entry.sequence = 3
    entry.flags = 1
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser([entry]))
    filters = core.build_filters(
        extension="txt",
        path="/folder",
        allocated_only=True,
        files_only=True,
        ads_only=True,
    )
    lines = core.find_records(TEST_MFT, None, False, filters, output_format)
    if output_format == "text":
        assert lines == ["/folder/a.txt:ads"]
    else:
        assert [json.loads(line) for line in lines] == [
            dict(
                path="/folder/a.txt:ads",
                entry_id=42,
                sequence=3,
                allocated=True,
                stream_name="ads",
            )
        ]


def test_predicate_subclasses_get_all_metadata_even_for_text(monkeypatch):
    class CustomFilter(filters_module.ExtensionFilter):
        def __call__(self, record):
            return super().__call__(record) and record.size == 3

    entry = FakeEntry(
        "a.txt",
        [
            SimpleNamespace(
                type_code=128, name="", attribute_content=SimpleNamespace(data=b"abc")
            )
        ],
    )
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser([entry]))
    filters = [CustomFilter(frozenset({"txt"}))]
    assert core.find_records(TEST_MFT, None, False, filters) == ["/a.txt"]


@pytest.mark.parametrize(("code", "stream"), [(16, ""), (128, ""), (128, "ads")])
def test_path_search_keeps_attribute_decode_errors(monkeypatch, code, stream):
    class CorruptAttribute:
        type_code = code
        name = stream

        @property
        def attribute_content(self):
            raise NtfsDumpError("Damaged attribute")

    entry = FakeEntry("a.txt", [CorruptAttribute()])
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser([entry]))
    with pytest.raises(NtfsDumpError, match="Damaged attribute"):
        core.find_records(TEST_MFT, re.compile("missing"), False)


def test_late_search_error_does_not_publish_deleted_text_warning(monkeypatch):
    def records(*args, **kwargs):
        yield Record("/deleted", "/deleted", 42, False, False, 1)
        raise NtfsDumpError("Damaged attribute list")

    warnings = []
    monkeypatch.setattr(core, "iter_records", records)
    monkeypatch.setattr(core, "PyMftParser", _make_fake_parser([]))
    with pytest.raises(NtfsDumpError, match="Damaged attribute list"):
        core.find_records(
            TEST_MFT, None, False, on_deleted_text=lambda: warnings.append(1)
        )
    assert not warnings
