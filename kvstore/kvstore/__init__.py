"""kvstore: a transactional in-memory key-value store."""

from .errors import ConflictError, TransactionError
from .store import Store

__all__ = ["Store", "ConflictError", "TransactionError"]
__version__ = "0.1.0"
