"""Qalesya affiliate publishing hours, independent of GitHub's trigger time."""

from datetime import datetime
from zoneinfo import ZoneInfo

MY_TZ = ZoneInfo("Asia/Kuala_Lumpur")
AFFILIATE_START_HOUR = 7


class AffiliateWindowClosed(RuntimeError):
    """No further affiliate publish requests may start until 07:00 MYT."""

    def __init__(self, *, may_have_published=False):
        super().__init__("Post affiliate hanya 7 pagi hingga 12 malam waktu Malaysia.")
        self.may_have_published = may_have_published


def affiliate_posting_allowed(now=None):
    """Allow 07:00 <= local time < 24:00; naive times are Malaysia-local."""
    current = now or datetime.now(MY_TZ)
    if current.tzinfo is None:
        current = current.replace(tzinfo=MY_TZ)
    return current.astimezone(MY_TZ).hour >= AFFILIATE_START_HOUR


def require_affiliate_window(now=None, *, may_have_published=False):
    if not affiliate_posting_allowed(now):
        raise AffiliateWindowClosed(may_have_published=may_have_published)
