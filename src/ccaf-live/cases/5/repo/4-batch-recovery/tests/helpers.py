"""Shared by the tests: a night of a few pull requests on the pretend API."""

from demo.pretend_api import TROUBLE, WINDOW, PretendAPI
from pull_requests.backlog import Pull, backlog
from recovery.batches import counter, first_batch
from recovery.night import Night

PULLS = {pull.number: pull for pull in backlog()}


def night_of(api: PretendAPI, pulls: list[Pull]) -> Night:
    """The first batch is sent, and its results are read."""
    night = Night(pulls, api.window, counter(api))
    send(api, night, first_batch(pulls))
    return night


def send(api: PretendAPI, night: Night, requests: list[dict]) -> list[str]:
    """One batch from start to end. Returns the custom_ids that went out."""
    night.read(api.messages.batches.results(api.messages.batches.create(requests=requests).id))
    return api.sent[-1]


def retry(api: PretendAPI, night: Night) -> list[str]:
    return send(api, night, night.next_batch().requests)


def small_night(*numbers: int, trouble: dict | None = None, window: int = WINDOW) -> tuple[PretendAPI, Night]:
    api = PretendAPI(TROUBLE if trouble is None else trouble, window)
    return api, night_of(api, [PULLS[number] for number in numbers])
