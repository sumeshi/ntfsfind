"""Validate VMware metadata with older ntfsdump backends too."""

import re
from pathlib import Path

from ntfsdump.errors import NtfsDumpError
from ntfsdump.sources import VmwareSource
from ntfsdump.vmware import parse_vmx


def validate_vmware_source(
    source: VmwareSource, requested: str | Path, *, list_snapshots: bool = False
) -> None:
    """Reject cross-VM pairing and loose disk fallback in ntfsdump 3.3.5."""
    vm = source.vm
    selected = {p for p in (vm.vmx_path, vm.vmsd_path) if p is not None}
    if selected:
        path = Path(requested)
        candidates = sorted(
            p
            for p in vm.directory.iterdir()
            if p.suffix.lower() in (".vmx", ".vmsd") and p.is_file()
        )
        # A directory must identify exactly one VM. An explicit file fixes
        # the basename, but an older backend may have paired it with another.
        expected = set(candidates)
        if not path.is_dir():
            expected = {path} | {
                p
                for p in candidates
                if p.stem == path.stem and p.suffix.lower() != path.suffix.lower()
            }
        if selected != expected or len({p.stem for p in selected}) != 1:
            raise NtfsDumpError(
                "Ambiguous VMware metadata: "
                + ", ".join(p.name for p in candidates)
                + ". Isolate the matching VMX and VMSD in one directory."
            )
        if not list_snapshots and source.snapshot is None and vm.disks:
            if vm.vmx_path is None or not parse_vmx(vm.vmx_path):
                raise NtfsDumpError(
                    "No current disk is configured in the VMX. "
                    "Specify a VMDK directly or select a snapshot."
                )
    if not list_snapshots:
        validate_selected_snapshot(source, source.snapshot)


def validate_selected_snapshot(source: VmwareSource, snapshot_id: str | None) -> None:
    """Reject incomplete metadata before a backend can fall back to current disks.

    ntfsdump 3.3.2 omits missing disk filenames while parsing VMSD metadata,
    and may fall back to the current VMX for an empty snapshot. Compare the
    parsed disk list with the declared count until the dependency supplies
    this validation itself.
    """
    if snapshot_id is None:
        return
    snapshot = source.vm.get_snapshot(snapshot_id)
    if snapshot is None:
        raise NtfsDumpError(f"Snapshot ID {snapshot_id} was not found.")

    message = f"Disk metadata was not found for snapshot {snapshot_id}."
    if not snapshot.disks or source.vm.vmsd_path is None:
        raise NtfsDumpError(message)

    try:
        text = source.vm.vmsd_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise NtfsDumpError(message) from exc
    values = {}
    for line in text.splitlines():
        key, separator, value = line.strip().partition("=")
        if not separator or key.startswith("#"):
            continue
        value = value.strip()
        if value.startswith('"') and value.endswith('"'):
            value = value[1:-1]
        values[key.strip()] = value
    prefixes = [
        key[:-3]
        for key, value in values.items()
        if re.fullmatch(r"snapshot\d+\.uid", key) and value == str(snapshot.id)
    ]
    if len(prefixes) != 1:
        raise NtfsDumpError(message)
    try:
        count = int(values.get(prefixes[0] + "numDisks", "0"))
    except ValueError as exc:
        raise NtfsDumpError(message) from exc
    if count <= 0 or len(snapshot.disks) != count:
        raise NtfsDumpError(message)
