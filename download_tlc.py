import logging
import os
import subprocess
import sys
import time

import requests

BASE = "https://d37ci6vzurychx.cloudfront.net"
SERVICES = ["yellow", "fhvhv"]
MONTHS = ["2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09"]
OUT_DIR = "data"
LOG_DIR = "logs"
BUCKET = "gs://adsp-31011-team5-data/bronze"
MAX_RETRIES = 3

os.makedirs(LOG_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(LOG_DIR, "ingest.log")),
    ],
)
log = logging.getLogger("ingest")


def download(url, path):
    name = os.path.basename(path)
    if os.path.exists(path):
        log.info("skip download %s (already exists)", name)
        return True

    tmp = path + ".part"
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            with requests.get(url, stream=True, timeout=600) as r:
                if r.status_code == 404:
                    log.error("%s not found (404), it may not be published yet", name)
                    return False
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    f.writelines(r.iter_content(chunk_size=8 * 1024 * 1024))
            os.replace(tmp, path)
            size_mb = os.path.getsize(path) / 1e6
            log.info("downloaded %s (%.1f MB)", name, size_mb)
            return True
        except requests.RequestException as e:
            if os.path.exists(tmp):
                os.remove(tmp)
            log.warning("download attempt %d/%d failed for %s: %s",
                        attempt, MAX_RETRIES, name, e)
            if attempt < MAX_RETRIES:
                time.sleep(10 * attempt)

    log.error("failed to download %s after %d attempts", name, MAX_RETRIES)
    return False


def upload(path, folder):
    name = os.path.basename(path)
    dest = f"{BUCKET}/{folder}/"
    for attempt in range(1, MAX_RETRIES + 1):
        result = subprocess.run(
            ["gcloud", "storage", "cp", "--no-clobber", path, dest],
            capture_output=True, text=True, check=False,
        )
        if result.returncode == 0:
            if "Skipping" in result.stderr:
                log.info("skip upload %s (already in %s)", name, dest)
            else:
                log.info("uploaded %s to %s", name, dest)
            return True
        log.warning("upload attempt %d/%d failed for %s: %s",
                    attempt, MAX_RETRIES, name, result.stderr.strip())
        if attempt < MAX_RETRIES:
            time.sleep(10 * attempt)

    log.error("failed to upload %s after %d attempts", name, MAX_RETRIES)
    return False


def process(url, path, folder, failures):
    if download(url, path):
        if not upload(path, folder):
            failures.append(os.path.basename(path))
    else:
        failures.append(os.path.basename(path))


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    log.info("start ingestion: services=%s months=%s", SERVICES, MONTHS)
    failures = []

    for s in SERVICES:
        for m in MONTHS:
            name = f"{s}_tripdata_{m}.parquet"
            process(f"{BASE}/trip-data/{name}", os.path.join(OUT_DIR, name), s, failures)

    for name in ["taxi_zone_lookup.csv", "taxi_zones.zip"]:
        process(f"{BASE}/misc/{name}", os.path.join(OUT_DIR, name), "zones", failures)

    if failures:
        log.error("ingestion finished with %d failures: %s", len(failures), failures)
        sys.exit(1)
    log.info("ingestion finished, all files ok")


if __name__ == "__main__":
    main()
