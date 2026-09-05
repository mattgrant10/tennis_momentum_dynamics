"""Exact, audit-first player and match identity reconciliation."""

from .reconciliation import (
    CanonicalMatchIdentity,
    IdentityAudit,
    IdentityIssue,
    IdentityResolutionError,
    audit_identity,
    canonicalize_match_identity,
    require_reconciled_identity,
)

__all__ = [
    "CanonicalMatchIdentity",
    "IdentityAudit",
    "IdentityIssue",
    "IdentityResolutionError",
    "audit_identity",
    "canonicalize_match_identity",
    "require_reconciled_identity",
]
