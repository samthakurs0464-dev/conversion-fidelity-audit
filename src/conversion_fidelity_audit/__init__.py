"""Public API for inspecting and comparing local documents."""
from .core import audit, compare
from .readers import inspect
from .model import AuditError, Document

__all__ = ["AuditError", "Document", "audit", "compare", "inspect"]
__version__ = "0.2.0"
