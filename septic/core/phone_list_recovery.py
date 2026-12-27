"""Fetch a validated whole subscriber list from the established peer for automatic repair."""

from core.subscriptions import phone_number, subscriber_name


# Validate complete subscriber records without instantiating a file-writing store.
def records_valid(records, limit=100):
    if not isinstance(records, dict) or len(records) > limit:
        raise ValueError("Invalid subscriber list size")
    for number, record in records.items():
        if (
            phone_number(number) != number
            or not isinstance(record, dict)
            or set(record) != {"name", "periodic_status", "administrator"}
        ):
            raise ValueError("Invalid subscriber record")
        if record["name"]:
            subscriber_name(record["name"], legacy=True)
        if not isinstance(record["name"], str) or any(
            type(record[key]) is not bool for key in ("periodic_status", "administrator")
        ):
            raise ValueError("Invalid subscriber preferences")
    return records


# Request a replica from the configured peer using the current protocol.
def request_copy(link, mono):
    request_id = link.e.subscriptions.recovery_id
    if (
        request_id is None
        or not link.active
        or mono - getattr(link, "last_recovery_request", float("-inf")) < 60
    ):
        return
    if any(
        item["payload"]["kind"] == "list_recovery_request"
        and item["payload"].get("request_id") == request_id
        for item in link.pending.values()
    ):
        return
    if link.start("list_recovery_request", {"request_id": request_id}):
        link.last_recovery_request = mono


# Stop only requests and unsent frames belonging to the completed generation.
def finish_requests(link, request_id):
    with link.e.lock:
        for identifier, item in list(link.pending.items()):
            if (
                item["payload"]["kind"] == "list_recovery_request"
                and item["payload"].get("request_id") == request_id
            ):
                link.pending.pop(identifier)
                link.e.messages.cancel("partner", transfer=identifier)


# Accept only the configured counterpart and validate the complete records before repair.
def receive(link, payload):
    from core.station_link import list_revision

    request_id = payload.get("request_id")
    if (
        not link.active
        or link.e.monitor_setup.out_of_service
        or not isinstance(request_id, str)
        or len(request_id) != 16
    ):
        return True
    store = link.e.subscriptions
    if payload["kind"] == "list_recovery_request":
        if not store.recovery_error:
            records = records_valid(store.cached_records(), link.e.c["subscriber_limit"])
            link.emit(
                link.transfer_id(),
                {
                    "kind": "list_recovery_reply",
                    "request_id": request_id,
                    "records": records,
                    "revision": list_revision(records),
                },
            )
        return True
    if not store.recovery_error or store.recovery_id != request_id:
        return True
    records = records_valid(payload.get("records"), link.e.c["subscriber_limit"])
    if payload.get("revision") != list_revision(records):
        raise ValueError("Recovered phone-list checksum failed")
    if store.recover(records, expected_id=request_id):
        finish_requests(link, request_id)
    return True
