class DomainError(Exception):
    """ドメインのルールに反する操作。"""


class InvalidStateTransition(DomainError):
    pass


class InvalidTuning(DomainError):
    pass
