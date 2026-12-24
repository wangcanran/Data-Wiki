"""Create an isolated, uniquely named database on the project-local MySQL server."""
import atexit
import os
from pathlib import Path
import secrets

import pymysql
from dotenv import dotenv_values


def setup_mysql():
    data = Path(__file__).resolve().parents[1]/"data/mysql-local"
    cfg = dotenv_values(data/"local.env")
    if not cfg.get("LOCAL_ADMIN_PASSWORD"):
        raise RuntimeError("Start local_mysql.py for the isolated MySQL tests")
    database = "wiki_test_"+secrets.token_hex(10)

    def admin():
        return pymysql.connect(host="127.0.0.1",port=int(cfg["MYSQL_PORT"]),
                               user="root",password=cfg["LOCAL_ADMIN_PASSWORD"],autocommit=True)

    with admin() as db, db.cursor() as cur:
        cur.execute("SELECT @@datadir")
        if Path(cur.fetchone()[0]).resolve() != (data/"db").resolve():
            raise RuntimeError("Not a project-local MySQL instance")
        cur.execute(f"CREATE DATABASE `{database}` CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_as_ci")
    @atexit.register
    def cleanup():
        with admin() as db, db.cursor() as cur:
            cur.execute(f"DROP DATABASE `{database}`")

    os.environ.update(MYSQL_HOST="127.0.0.1",MYSQL_PORT=cfg["MYSQL_PORT"],
                      MYSQL_USER="root",MYSQL_PASSWORD=cfg["LOCAL_ADMIN_PASSWORD"],
                      MYSQL_DATABASE=database,WIKI_TEST_INSTANCE="1",COOKIE_SECURE="false")
