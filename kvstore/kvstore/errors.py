"""Exceptions raised by kvstore."""


class KVStoreError(Exception):
    """Base class for all kvstore errors."""


class TransactionError(KVStoreError):
    """Raised when a transaction operation is invalid."""


class ConflictError(TransactionError):
    """Raised when committing a transaction whose watched keys changed."""

    def __init__(self, keys):
        self.keys = list(keys)
        super().__init__(
            "watched keys changed since transaction start: " + ", ".join(self.keys)
        )
