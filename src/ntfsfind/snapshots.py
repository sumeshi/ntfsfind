"""Validate snapshot selection before reading an image or listing its disks."""

from ntfsdump.errors import NtfsDumpError
from ntfsdump.sources import VmwareSource


def validate_selected_snapshot(source: VmwareSource, snapshot_id: str | None) -> None:
    if snapshot_id is None:
        return
    matches = [s for s in source.snapshots if str(s.id) == str(snapshot_id)]
    if not matches:
        raise NtfsDumpError(f"Snapshot ID {snapshot_id} was not found.")
    if len(matches) > 1:
        raise NtfsDumpError(f"Snapshot ID {snapshot_id} is ambiguous.")

    # ntfsdump checks disk completeness while parsing the selected VMSD.
    snapshot = matches[0]
    if not snapshot.disks or not snapshot.disk_metadata_complete:
        raise NtfsDumpError(f"Disk metadata was not found for snapshot {snapshot_id}.")
