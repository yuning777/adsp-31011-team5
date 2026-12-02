import os
import subprocess
import requests

BASE = "https://d37ci6vzurychx.cloudfront.net"
SERVICES = ["yellow", "fhvhv"]
MONTHS = ["2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09"]
OUT_DIR = "data"
BUCKET = "gs://adsp-31011-team5-data/bronze"


def download(url, path):
    if os.path.exists(path):
        print("skip download", os.path.basename(path))
        return True
    try:
        with requests.get(url, stream=True, timeout=600) as r:
            r.raise_for_status()
            tmp = path + ".part"
            with open(tmp, "wb") as f:
                for chunk in r.iter_content(chunk_size=8 * 1024 * 1024):
                    f.write(chunk)
            os.replace(tmp, path)
        print("downloaded", os.path.basename(path))
        return True
    except Exception as e:
        print("failed download", os.path.basename(path), e)
        return False


def upload(path, folder):
    dest = f"{BUCKET}/{folder}/"
    result = subprocess.run(
        ["gcloud", "storage", "cp", "--no-clobber", path, dest],
        capture_output=True, text=True,
    )
    if result.returncode == 0:
        print("uploaded", os.path.basename(path), "->", dest)
    else:
        print("failed upload", os.path.basename(path), result.stderr.strip())


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    for s in SERVICES:
        for m in MONTHS:
            name = f"{s}_tripdata_{m}.parquet"
            path = os.path.join(OUT_DIR, name)
            if download(f"{BASE}/trip-data/{name}", path):
                upload(path, s)

    for name in ["taxi_zone_lookup.csv", "taxi_zones.zip"]:
        path = os.path.join(OUT_DIR, name)
        if download(f"{BASE}/misc/{name}", path):
            upload(path, "zones")


if __name__ == "__main__":
    main()
