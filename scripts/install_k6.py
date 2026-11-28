"""Download and verify the official portable k6 v2.4.0 archive for this checkout."""
import hashlib
from pathlib import Path
import platform
import shutil
import sys
import tarfile
from tempfile import TemporaryDirectory
from urllib.request import urlopen
import zipfile


ROOT = Path(__file__).resolve().parents[1]
VERSION = "v2.4.0"
PLATFORMS = {
    "win32": ("windows-amd64.zip", "aaa90b3afc336faf90172c7addf45c4f41305f6f188e3d564f79466e80ac68e3", "k6.exe"),
    "linux": ("linux-amd64.tar.gz", "5a5ecf23529ccf93135bc7e5b0c1cd5126ecf5f2672e22eed1556a0ab74abb87", "k6"),
}


def install() -> Path:
    if sys.platform not in PLATFORMS or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise ValueError("portable installer supports Windows and Linux x86-64")
    suffix, digest, executable = PLATFORMS[sys.platform]
    asset = f"k6-{VERSION}-{suffix}"
    directory = ROOT / "bin" / "tools" / f"k6-{VERSION}"
    directory.mkdir(parents=True, exist_ok=True)
    archive_file = directory / asset
    destination = directory / executable
    with TemporaryDirectory(dir=directory) as temp:
        if not archive_file.exists():
            download = Path(temp) / asset
            url = f"https://github.com/grafana/k6/releases/download/{VERSION}/{asset}"
            with urlopen(url, timeout=45) as response, download.open("wb") as stream:
                data = response.read(100 * 1024 * 1024 + 1)
                if len(data) > 100 * 1024 * 1024:
                    raise ValueError("k6 asset exceeds the download limit")
                stream.write(data)
            if hashlib.sha256(download.read_bytes()).hexdigest() != digest:
                raise ValueError("official k6 asset SHA-256 mismatch")
            download.replace(archive_file)
        elif hashlib.sha256(archive_file.read_bytes()).hexdigest() != digest:
            raise ValueError("cached k6 asset SHA-256 mismatch")

        archive_path = f"{asset.removesuffix('.zip').removesuffix('.tar.gz')}/{executable}"
        staged = Path(temp) / executable
        if suffix.endswith(".zip"):
            with zipfile.ZipFile(archive_file) as archive:
                staged.write_bytes(archive.read(archive_path))
        else:
            with tarfile.open(archive_file, mode="r:gz") as archive:
                member = archive.getmember(archive_path)
                if not member.isfile():
                    raise ValueError("k6 archive entry is not a regular file")
                with archive.extractfile(member) as stream, staged.open("wb") as binary:
                    shutil.copyfileobj(stream, binary)
        staged.chmod(0o755)
        if not destination.exists() or destination.read_bytes() != staged.read_bytes():
            staged.replace(destination)
    return destination


if __name__ == "__main__":
    try:
        print(install())
    except (OSError, ValueError, KeyError, tarfile.TarError, zipfile.BadZipFile) as error:
        raise SystemExit(f"k6 provisioning failed: {error}") from error
