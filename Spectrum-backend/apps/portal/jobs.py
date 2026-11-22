from apps.core.tasks import job


@job("portal.render_snapshot")
def render_snapshot(pk: int) -> None:
    """The PDF of a submission record, made as soon as it is taken (portal/snapshots.py)."""
    from apps.core.models import Snapshot

    from .snapshots import render

    snapshot = Snapshot.objects.filter(pk=pk).first()
    if snapshot is not None:
        render(snapshot)


@job("portal.email_snapshots")
def email_snapshots(email: str) -> None:
    """A teacher's records not yet emailed, sent together (portal/snapshots.py)."""
    from .snapshots import email_snapshots as send

    send(email)
