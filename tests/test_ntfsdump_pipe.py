"""MFT references and path-only warnings for ntfsdump pipelines."""

import json
import struct
import subprocess
import sys

import pytest

from ntfsdump.errors import NtfsDumpError
from ntfsfind import cli, core
from ntfsfind.output import render_ntfsdump
from ntfsfind.record import Record

PATH = "/test_dir/file_1.txt"
QUERY = r"^/test_dir/file_1\.txt$"


@pytest.fixture(scope="module")
def reused_path(ntfs_sample, tmp_path_factory):
    # Clone the live FILE record twice in a private MFT. The name remains
    # identical, but only the two new entries have the allocation flag clear.
    mft = bytearray(core.read_image_mft(ntfs_sample, core.ImageFile))
    size = int.from_bytes(mft[28:32], "little")
    live = mft[52 * size : 53 * size]
    for entry_id in (100, 101):
        start = entry_id * size
        mft[start : start + size] = live
        struct.pack_into("<H", mft, start + 16, 42)  # sequence
        struct.pack_into("<H", mft, start + 22, 0)  # flags
        struct.pack_into("<I", mft, start + 44, entry_id)
    target = tmp_path_factory.mktemp("reused") / "reused.mft"
    target.write_bytes(mft)
    return str(target)


@pytest.mark.parametrize(
    "options, count", [([], 3), (["--deleted-only"], 2), (["--size", "6"], 3)]
)
def test_deleted_text_warns_once_without_altering_paths(
    reused_path, capsys, options, count
):
    assert cli.main([reused_path, QUERY, *options]) == 0
    captured = capsys.readouterr()
    assert captured.out == (PATH + "\n") * count
    assert captured.err.count("Warning:") == 1
    assert "--allocated-only" in captured.err
    assert "--from-ntfsfind" in captured.err


def test_no_warning_for_library_or_filtered_out_deletions(reused_path, capsys):
    assert core.ntfsfind(reused_path, QUERY) == [PATH] * 3
    assert cli.main([reused_path, QUERY, "--allocated-only"]) == 0
    captured = capsys.readouterr()
    assert captured.out == PATH + "\n"
    assert captured.err == ""


def test_deleted_references_distinguish_same_name_records(reused_path, capsys):
    assert (
        cli.main([reused_path, QUERY, "--deleted-only", "--output-format", "ntfsdump"])
        == 0
    )
    captured = capsys.readouterr()
    assert captured.err == ""
    assert [json.loads(line) for line in captured.out.splitlines()] == [
        dict(path=PATH, entry_id=entry, sequence=42, allocated=False, stream_name=None)
        for entry in (100, 101)
    ]


def test_named_data_stream_reference(ntfs_sample):
    lines = core.ntfsfind(
        ntfs_sample, ads_only=True, size="20312", output_format="ntfsdump"
    )
    assert [json.loads(line) for line in lines] == [
        dict(
            path="/$Extend/$UsnJrnl:$J",
            entry_id=42,
            sequence=1,
            allocated=True,
            stream_name="$J",
        )
    ]


def test_installed_ntfsdump_reads_search_results(ntfs_sample, tmp_path, capsys):
    # Exercise the installed CLI to catch incompatible pins or protocol changes.
    assert cli.main([str(ntfs_sample), QUERY, "--output-format", "ntfsdump"]) == 0
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ntfsdump",
            "--from-ntfsfind",
            "-o",
            str(tmp_path),
            str(ntfs_sample),
        ],
        input=capsys.readouterr().out,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / PATH.lstrip("/")).read_bytes() == b"file_1"


@pytest.mark.parametrize(
    "query, hint",
    [(r"^/\$MFT$|^/$", "--files-only"), (r"^/test_dir:\$I30$", "--ads-only")],
)
def test_unsupported_matches_fail_without_partial_output(
    ntfs_sample, capsys, query, hint
):
    assert cli.main([str(ntfs_sample), query, "--output-format", "ntfsdump"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert hint in captured.err


def test_directory_ads_preserves_control_characters():
    stream = "résumé\n"
    record = Record(
        path=f"/dir:{stream}",
        base_path="/dir",
        entry_id=50,
        allocated=True,
        is_dir=True,
        size=6,
        stream_name=stream,
        is_data_stream=True,
        sequence=2,
    )
    (line,) = render_ntfsdump([record])
    assert line.isascii()
    assert line.splitlines() == [line]
    assert json.loads(line)["stream_name"] == stream


def test_reference_requires_sequence():
    record = Record(PATH, PATH, 52, True, False, 6)
    with pytest.raises(NtfsDumpError, match="Missing MFT reference"):
        render_ntfsdump([record])


def test_verbose_cannot_pollute_references():
    with pytest.raises(SystemExit, match="2"):
        cli.main(["image.raw", QUERY, "--output-format", "ntfsdump", "--verbose"])
