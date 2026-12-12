"""When runs start and when their maintenance window closes.

A run starts at a fixed time on the chosen weekdays. It is never started late: a start that
was missed, because the container was down or the clock jumped, is simply lost.
"""

from datetime import datetime, time, timedelta

LATE = timedelta(minutes=2)     # a start noticed later than this counts as missed


def parse_time(text: str) -> time:
    """"03:30" as a time; ValueError for anything else."""
    hours, _, minutes = text.strip().partition(":")
    if not (hours.isdigit() and minutes.isdigit() and len(minutes) == 2):
        raise ValueError(text)
    return time(int(hours), int(minutes))


def next_start(after: datetime, days, start: time):
    """The first start strictly after `after` (an aware datetime), or None with no days.

    days holds weekday numbers, Monday being 0. The wall-clock time is kept across changes
    of the UTC offset.
    """
    days = set(days)
    if not days:
        return None
    for ahead in range(8):
        day = (after + timedelta(days=ahead)).date()
        moment = datetime.combine(day, start, tzinfo=after.tzinfo)
        if day.weekday() in days and moment > after:
            return moment
    return None


def window_end(started: datetime, end: time) -> datetime:
    """The first moment after `started` whose wall-clock time is `end`.

    An end equal to the start time means a window of 24 hours.
    """
    moment = datetime.combine(started.date(), end, tzinfo=started.tzinfo)
    if moment <= started:
        moment = datetime.combine(started.date() + timedelta(days=1), end,
                                  tzinfo=started.tzinfo)
    return moment


def missed(planned: datetime, now: datetime) -> bool:
    return now - planned > LATE
