"""Make a consistent logical backup of the selected MySQL database using mysqldump."""
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

root = Path(__file__).resolve().parent
load_dotenv(root / ".env")
from database import mysql_url


def backup():
    cfg = mysql_url()
    folder = root / "backups"
    folder.mkdir(exist_ok=True)
    dest = folder / datetime.now(timezone.utc).strftime("wiki-%Y%m%d-%H%M%S-%f.sql")
    with dest.open("xb") as f:
        subprocess.run(["mysqldump","--no-defaults","--single-transaction","--quick",
                        "--no-tablespaces","--skip-triggers","--set-gtid-purged=OFF",
                        "--default-character-set=utf8mb4","--protocol=TCP",
                        "--host",cfg.host,"--port",str(cfg.port),"--user",cfg.username,cfg.database],
                       stdout=f, env={**os.environ,"MYSQL_PWD":cfg.password}, check=True)
    print(dest)


if __name__ == "__main__":
    backup()
