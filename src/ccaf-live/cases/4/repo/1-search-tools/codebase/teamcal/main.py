"""The command line: python -m teamcal.main 12 2026-06-15T10:00"""
import sys

from teamcal import config, events
from teamcal.database import Database


def main():
    event_id, start = sys.argv[1:]
    # move_event wants the start in UTC.
    events.move_event(Database(config.DATABASE_PATH), int(event_id), start)


if __name__ == "__main__":
    main()
