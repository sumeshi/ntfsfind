"""Check the downloadable ZIP on a fresh runner without installing the project."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

PROJECT = "ntfsfind"


def verify(archive: Path) -> None:
    if importlib.util.find_spec(PROJECT) is not None:
        raise RuntimeError(
            f"{PROJECT} must not be installed on the verification runner"
        )

    fixture = Path(__file__).resolve().parent
    expected = (fixture / "version.txt").read_text(encoding="utf-8").strip()
    image = fixture / "smoke.raw"
    with TemporaryDirectory() as directory:
        work = Path(directory)
        with ZipFile(archive) as package:
            package.extractall(work)

        notices = work / "third-party-licenses"
        manifest = json.loads((notices / "manifest.json").read_text(encoding="utf-8"))
        if not any(
            item["name"] == PROJECT and item["version"] == expected for item in manifest
        ):
            raise ValueError(f"Missing license information for {PROJECT} {expected}")
        for item in manifest:
            folder = notices / f"{item['name']}-{item['version']}"
            for path in item["notices"]:
                if not (folder / path).is_file():
                    raise FileNotFoundError(folder / path)

        binary = work / (PROJECT + (".exe" if os.name == "nt" else ""))
        if os.name != "nt":
            binary.chmod(0o755)

        def run(*args: str | Path) -> str:
            return subprocess.run(
                [binary, *args],
                cwd=work,
                check=True,
                stdout=subprocess.PIPE,
                text=True,
                timeout=120,
            ).stdout.strip()

        version = run("--version")
        if version != expected:
            raise ValueError(f"Expected version {expected}, got {version!r}")

        run("-m", "--help")
        for options in ((), ("--no-multiprocess",), ("-m",)):
            result = run(*options, image, r"^/smoke\.txt$")
            if result != "/smoke.txt":
                raise ValueError(f"Unexpected result for {options}: {result!r}")
        print(f"Verified {PROJECT} {version}, license notices and all search modes")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
