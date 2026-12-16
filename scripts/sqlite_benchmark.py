#!/usr/bin/env python3

import argparse
import os
import sqlite3
import time

JOURNAL_MODES = {
    "DELETE",
    "TRUNCATE",
    "PERSIST",
    "MEMORY",
    "WAL",
    "OFF",
}

SYNCHRONOUS_VALUES = {
    "OFF",
    "NORMAL",
    "FULL",
    "EXTRA",
}


def configure_connection(conn, journal_mode, synchronous):
    """
    Configure both settings for this connection.

    journal_mode is explicitly set whenever a connection is opened.
    WAL persists across database reopenings; other modes should not be
    assumed to persist.
    """
    actual_mode = (
        conn.execute(f"PRAGMA journal_mode={journal_mode}").fetchone()[0].upper()
    )

    if actual_mode != journal_mode:
        raise RuntimeError(
            f"Requested journal_mode={journal_mode}, but SQLite selected {actual_mode}"
        )

    # synchronous is connection-specific.
    conn.execute(f"PRAGMA synchronous={synchronous}")


def remove_database_files(database):
    for path in (database, f"{database}-wal", f"{database}-shm"):
        try:
            os.remove(path)
        except FileNotFoundError:
            pass


def initialize_database(database, journal_mode, synchronous):
    conn = sqlite3.connect(database)
    try:
        configure_connection(conn, journal_mode, synchronous)
        conn.execute("CREATE TABLE IF NOT EXISTS items (id INTEGER PRIMARY KEY)")
        conn.commit()
    finally:
        conn.close()


def benchmark_same_connection(
    database,
    count,
    journal_mode,
    synchronous,
):
    start = time.perf_counter()

    conn = sqlite3.connect(database)
    try:
        configure_connection(conn, journal_mode, synchronous)

        for item_id in range(1, count + 1):
            conn.execute(
                "INSERT INTO items (id) VALUES (?)",
                (item_id,),
            )
            conn.commit()
    finally:
        conn.close()

    return time.perf_counter() - start


def benchmark_new_connection(
    database,
    count,
    journal_mode,
    synchronous,
):
    start = time.perf_counter()

    for item_id in range(1, count + 1):
        conn = sqlite3.connect(database)
        try:
            configure_connection(conn, journal_mode, synchronous)
            conn.execute(
                "INSERT INTO items (id) VALUES (?)",
                (item_id,),
            )
            conn.commit()
        finally:
            conn.close()

    return time.perf_counter() - start


def main():
    parser = argparse.ArgumentParser(
        description="Benchmark SQLite inserts using one or many connections."
    )

    parser.add_argument(
        "--mode",
        choices=("same", "new"),
        default="same",
        help="Use one connection or create a new connection per insert.",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=10_000,
        help="Number of rows to insert.",
    )
    parser.add_argument(
        "--database",
        default="insert_benchmark.sqlite3",
        help="SQLite database file.",
    )
    parser.add_argument(
        "--journal-mode",
        type=str.upper,
        choices=sorted(JOURNAL_MODES),
        default="DELETE",
        help="SQLite journal mode.",
    )
    parser.add_argument(
        "--synchronous",
        type=str.upper,
        choices=sorted(SYNCHRONOUS_VALUES),
        default="FULL",
        help="SQLite synchronous setting.",
    )

    args = parser.parse_args()

    if args.count <= 0:
        parser.error("--count must be greater than zero")

    # Reset is always enabled.
    remove_database_files(args.database)

    initialize_database(
        args.database,
        args.journal_mode,
        args.synchronous,
    )

    if args.mode == "same":
        elapsed = benchmark_same_connection(
            args.database,
            args.count,
            args.journal_mode,
            args.synchronous,
        )
    else:
        elapsed = benchmark_new_connection(
            args.database,
            args.count,
            args.journal_mode,
            args.synchronous,
        )

    print(f"mode:          {args.mode}")
    print(f"database:      {args.database}")
    print(f"journal_mode:  {args.journal_mode}")
    print(f"synchronous:   {args.synchronous}")
    print(f"inserts:       {args.count}")
    print(f"elapsed:       {elapsed:.4f} seconds")
    print(f"inserts/sec:   {args.count / elapsed:,.0f}")


if __name__ == "__main__":
    main()
