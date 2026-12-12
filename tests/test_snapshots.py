import pytest

from ntfsdump.errors import NtfsDumpError
from ntfsfind import core
from ntfsfind.cli import main


def make_vm(tmp_path, disk_metadata):
    (tmp_path / "vm.vmx").write_text(
        'scsi0:0.present = "TRUE"\nscsi0:0.fileName = "current.vmdk"\n'
    )
    (tmp_path / "vm.vmsd").write_text(
        'snapshot.numSnapshots = "1"\nsnapshot0.uid = "1"\n' + disk_metadata
    )
    return tmp_path


@pytest.mark.parametrize(
    "disk_metadata",
    [
        'snapshot0.numDisks = "0"\n',
        'snapshot0.numDisks = "2"\nsnapshot0.disk0.fileName = "snapshot.vmdk"\n',
        'snapshot0.numDisks = "invalid"\n',
        "",
    ],
)
def test_incomplete_snapshot_does_not_list_current_disks(
    tmp_path, capsys, disk_metadata
):
    source = make_vm(tmp_path, disk_metadata)
    assert main([str(source), "--list-disks", "--snapshot", "1"]) == 1
    output = capsys.readouterr()
    assert "Disk metadata was not found for snapshot 1" in output.err
    assert "current.vmdk" not in output.out
    # An explicit snapshot error must not disable current-state inspection.
    assert main([str(source), "--list-disks"]) == 0
    assert "current.vmdk" in capsys.readouterr().out


@pytest.mark.parametrize(
    "disk_metadata",
    [
        'snapshot0.numDisks = "0"\n',
        'snapshot0.numDisks = "2"\nsnapshot0.disk0.fileName = "snapshot.vmdk"\n',
    ],
)
def test_incomplete_snapshot_is_rejected_before_opening_image(
    tmp_path, monkeypatch, disk_metadata
):
    source = make_vm(tmp_path, disk_metadata)

    def unexpected_image(*args, **kwargs):
        pytest.fail("An incomplete snapshot must not open the current image")

    monkeypatch.setattr(core, "ImageFile", unexpected_image)
    with pytest.raises(
        NtfsDumpError, match="Disk metadata was not found for snapshot 1"
    ):
        core.ntfsfind(source, search_query=".", snapshot="1")


@pytest.fixture
def multiple_vms(tmp_path):
    for name in ("A", "B"):
        (tmp_path / f"{name}.vmx").write_text(
            f'scsi0:0.fileName = "{name}-current.vmdk"\n'
        )
        (tmp_path / f"{name}.vmsd").write_text(
            f'snapshot.numSnapshots = "1"\nsnapshot0.uid = "1"\n'
            f'snapshot0.displayName = "{name}-snapshot"\nsnapshot0.numDisks = "1"\n'
            f'snapshot0.disk0.fileName = "{name}-snapshot.vmdk"\n'
        )
    return tmp_path


@pytest.mark.parametrize("action", ["--list-disks", "--list-snapshots"])
def test_multiple_vms_require_disambiguation(multiple_vms, capsys, action):
    assert main([str(multiple_vms), action]) == 1
    result = capsys.readouterr()
    assert not result.out
    assert "A.vmx" in result.err and "B.vmx" in result.err


@pytest.mark.parametrize(
    "filename,options,expected",
    [
        ("B.vmx", ["--snapshot", "1"], "B-snapshot.vmdk"),
        ("B.vmsd", [], "B-current.vmdk"),
    ],
)
def test_explicit_vm_never_lists_another_disk(
    multiple_vms, capsys, filename, options, expected
):
    path = multiple_vms / filename
    result = main([str(path), "--list-disks", *options])
    captured = capsys.readouterr()
    assert result == 0, captured.err
    assert expected in captured.out
    assert "A-current.vmdk" not in captured.out
    assert "A-snapshot.vmdk" not in captured.out


@pytest.mark.parametrize("snapshot", [None, "1"])
def test_ambiguous_vm_search_fails_before_opening_image(
    multiple_vms, monkeypatch, snapshot
):
    def unexpected_image(*args, **kwargs):
        pytest.fail("An ambiguous source must not open a disk")

    monkeypatch.setattr(core, "ImageFile", unexpected_image)
    with pytest.raises(NtfsDumpError, match="Ambiguous VMware metadata"):
        core.ntfsfind(multiple_vms, search_query=".", snapshot=snapshot)


@pytest.mark.parametrize("metadata", ["vm.vmx", "vm.vmsd"])
def test_metadata_never_selects_loose_current_disk(tmp_path, capsys, metadata):
    (tmp_path / metadata).write_text("")
    (tmp_path / "other.vmdk").write_bytes(b"# Disk DescriptorFile\n")
    assert main([str(tmp_path), "--list-disks"]) == 1
    result = capsys.readouterr()
    assert not result.out
    assert result.err


def test_duplicate_snapshot_uid_is_rejected(tmp_path, capsys):
    source = make_vm(
        tmp_path,
        'snapshot0.numDisks = "1"\nsnapshot0.disk0.fileName = "old.vmdk"\n'
        'snapshot1.uid = "1"\nsnapshot1.numDisks = "1"\n'
        'snapshot1.disk0.fileName = "new.vmdk"\n',
    )
    assert main([str(source), "--list-disks", "--snapshot", "1"]) == 1
    captured = capsys.readouterr()
    assert not captured.out
    assert "Snapshot ID 1 is ambiguous" in captured.err
