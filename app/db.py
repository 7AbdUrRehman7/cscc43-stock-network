"""Database connection shared by everyone. Use: conn = db.get_conn()"""
import os
import psycopg2

def get_conn():
    return psycopg2.connect(
        dbname=os.environ.get("PGDATABASE", "stocknet"),
        user=os.environ.get("PGUSER", "postgres"),
        password=os.environ.get("PGPASSWORD", "postgres"),
        host=os.environ.get("PGHOST", "localhost"),
        port=os.environ.get("PGPORT", "5432"),
    )
