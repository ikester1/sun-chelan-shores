"""One optional progress text for an existing asynchronous request, without another registry."""

from core import sms_text as wording


# Store only a start instant; None means the best-effort notice was already attempted.
def begin(request, clock):
    request["_progress_since"] = clock.monotonic()


# Owners retain deadlines/completion; the sender cancels a notice whose owner has finished.
def poll(engine, request, recipient, current, *, ping=False):
    since = request.get("_progress_since")
    if not recipient or since is None or engine.clock.monotonic() - since < 5:
        return
    request["_progress_since"] = None

    def pending():
        with engine.lock:
            return current()

    engine.queue_message(
        engine.clock.time(),
        wording.PING_PROGRESS if ping else wording.REQUEST_PROGRESS,
        recipient,
        45,
        kind="request_progress",
        is_current=pending,
    )
