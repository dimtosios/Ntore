"""Write a consistent, verified SQLite backup without copying live sessions."""
import argparse
import sqlite3
from pathlib import Path
from server import DB


def backup(source, destination):
    if not source.is_file():
        raise FileNotFoundError(source)
    with destination.open('xb'):
        destination.chmod(0o600)
    with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
        src.backup(dst)
        dst.execute('delete from sessions')
        if dst.execute('pragma integrity_check').fetchall() != [('ok',)]:
            raise RuntimeError('Αποτυχία ελέγχου αντιγράφου.')
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('destination', type=Path)
    print(backup(DB, parser.parse_args().destination))
