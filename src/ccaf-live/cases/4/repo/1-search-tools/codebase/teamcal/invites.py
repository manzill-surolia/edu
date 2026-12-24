"""Who is invited to a meeting."""
from teamcal.user_service import UserService as People


def invite(db, event_id, user_ids):
    people = People(db)
    return [{"event": event_id, "email": people.get(user_id)["email"]} for user_id in user_ids]


def invite_everybody(db, event_id):
    return [{"event": event_id, "email": user["email"]} for user in People(db).active()]
