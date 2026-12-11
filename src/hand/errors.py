"""Every way a round can go wrong, as its own error type."""


class HandError(Exception):
    """Base for everything this module raises on purpose."""


class UnknownSentenceError(HandError):
    """The built-in grammar doesn't know this sentence."""


class BadGoalError(HandError):
    """A goal names a thing, fact or place that doesn't exist."""


class OutOfReachError(HandError):
    """The arm can't put its fingertips there."""


class NotSeenError(HandError):
    """The wrist camera can't find something the task needs."""


class GraspFailedError(HandError):
    """The gripper closed and came up empty."""


class EmptyHandedError(HandError):
    """A chatbot wants to put down something the gripper doesn't hold."""


class BlockedError(HandError):
    """The arm ran into something on its way."""


class NoRoomError(HandError):
    """There is nowhere to put something down."""


class GaveUpError(HandError):
    """The robot tried as often as it is allowed to."""


class BusyError(HandError):
    """A round is already running."""
