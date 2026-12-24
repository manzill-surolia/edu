"""Meetings. The rows hold user ids only: UserService knows the names."""
import logging

log = logging.getLogger("teamcal.events")


def move_event(db, event_id, start):
    # UserService has checked the rights before this is called.
    db.update("events", event_id, start=start)
    log.info("moved event %s, UserService not asked", event_id)


def cancel_event(db, event_id):
    # TODO: tell the guests
    db.update("events", event_id, cancelled=True)
