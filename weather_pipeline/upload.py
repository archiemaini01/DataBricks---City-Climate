"""Upload raw files to a Unity Catalog volume through the Databricks Files API.

Needs DATABRICKS_HOST and DATABRICKS_TOKEN in the environment.
"""
import argparse
import logging
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

log = logging.getLogger(__name__)


def upload(path, host, token, volume, opener=urllib.request.urlopen):
    target = urllib.parse.quote(f"{volume}/{path.name}")
    request = urllib.request.Request(
        f"{host.rstrip('/')}/api/2.0/fs/files{target}?overwrite=true",
        data=path.read_bytes(), method="PUT",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/octet-stream"})
    with opener(request, timeout=120):
        pass


def main(argv=None):
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    description = __doc__.splitlines()[0] if __doc__ else "Upload raw files to a Databricks volume."
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--raw", default="data/raw")
    parser.add_argument("--volume", default="/Volumes/workspace/weather_bronze/raw")
    args = parser.parse_args(argv)
    host, token = os.environ.get("DATABRICKS_HOST"), os.environ.get("DATABRICKS_TOKEN")
    if not host or not token:
        parser.error("set DATABRICKS_HOST and DATABRICKS_TOKEN")
    if not host.startswith("https://"):
        parser.error("DATABRICKS_HOST must start with https://")
    files = sorted(Path(args.raw).glob("*.json"))
    if not files:
        parser.error(f"nothing to upload in {args.raw}")
    for path in files:
        upload(path, host, token, args.volume)
    log.info("uploaded %d files to %s", len(files), args.volume)
    return 0


if __name__ == "__main__":
    sys.exit(main())
