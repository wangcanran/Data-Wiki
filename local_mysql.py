"""Local MySQL sandbox. Uses a dedicated data directory and never connects to system instances."""
from pathlib import Path
import os
import secrets
import shutil
import subprocess
import time

from dotenv import dotenv_values
import pymysql

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "mysql-local"
CONFIG = DATA / "local.env"
PORT = 3318


def start():
    binary = shutil.which("mysqld")
    if not binary:
        raise SystemExit("Install MySQL Server 8 and put mysqld on PATH.")
    DATA.mkdir(exist_ok=True, parents=True)
    directory = DATA / "db"
    if not CONFIG.exists():
        if directory.exists():
            raise SystemExit("Existing data directory without configuration. Aborting.")
        with CONFIG.open("x", encoding="utf-8") as f:
            f.write(f"MYSQL_HOST=127.0.0.1\nMYSQL_PORT={PORT}\nMYSQL_DATABASE=wiki\nMYSQL_USER=wiki\n")
            f.write(f"MYSQL_PASSWORD={secrets.token_urlsafe(36)}\n")
            f.write(f"LOCAL_ADMIN_PASSWORD={secrets.token_urlsafe(36)}\n")
    cfg = dotenv_values(CONFIG)
    args = [binary, "--no-defaults", f"--datadir={directory}", "--mysqlx=OFF",
            "--bind-address=127.0.0.1", f"--port={PORT}", "--secure-file-priv=NULL",
            "--skip-log-bin", "--innodb-buffer-pool-size=128M", f"--log-error={DATA/'mysql.log'}"]
    init = DATA / "first-start.sql"
    if not directory.exists():
        with init.open("x", encoding="utf-8") as f:
            f.write(f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{cfg['LOCAL_ADMIN_PASSWORD']}';\n")
            f.write("CREATE DATABASE wiki CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_ci;\n")
            f.write(f"CREATE USER 'wiki'@'127.0.0.1' IDENTIFIED BY '{cfg['MYSQL_PASSWORD']}';\n")
            f.write("GRANT SELECT,INSERT,UPDATE,DELETE,CREATE,REFERENCES ON wiki.* TO 'wiki'@'127.0.0.1';\n")
        # Initialization does not start a listener. Set passwords before accepting the first connection.
        subprocess.run(args + ["--initialize-insecure"], check=True)
    if init.exists():
        args.append(f"--init-file={init}")
    proc = subprocess.Popen(args)
    for _ in range(150):
        if proc.poll() is not None:
            raise SystemExit(f"MySQL exited. Check {DATA/'mysql.log'}.")
        try:
            with pymysql.connect(host="127.0.0.1",port=PORT,user="wiki",password=cfg["MYSQL_PASSWORD"],
                                 database="wiki",connect_timeout=2) as db:
                with db.cursor() as cur:
                    cur.execute("SELECT @@datadir")
                    if Path(cur.fetchone()[0]).resolve() != directory.resolve():
                        raise SystemExit("Port belongs to a different database.")
            init.unlink(missing_ok=True)
            print(f"Local MySQL ready on 127.0.0.1:{PORT}", flush=True)
            break
        except pymysql.err.OperationalError:
            time.sleep(.4)
    else:
        raise SystemExit("MySQL not ready. Check the project MySQL log.")
    proc.wait()


if __name__ == "__main__":
    start()
