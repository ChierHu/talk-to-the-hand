"""Every way a round can go wrong, as its own error type."""


class SimonError(Exception):
    """Base for everything this module raises on purpose."""


class UnknownSentenceError(SimonError):
    """The built-in grammar doesn't know this sentence."""


class BadGoalError(SimonError):
    """A goal names a block, fact or place that doesn't exist."""


class OutOfReachError(SimonError):
    """The arm can't put its fingertips there."""


class BlockNotSeenError(SimonError):
    """The wrist camera can't find a block the task needs."""


class GraspFailedError(SimonError):
    """The gripper closed and came up empty."""


class BlockedError(SimonError):
    """The arm ran into something on its way."""


class NoRoomError(SimonError):
    """There is no free spot on the table to put a block down."""


class GaveUpError(SimonError):
    """The robot tried as often as it is allowed to."""


class BusyError(SimonError):
    """A round is already running."""
