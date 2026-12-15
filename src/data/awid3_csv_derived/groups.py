"""No filename-derived groups or split authorization."""
from .source import require


def audit_groups(index, *, unverified_proxies=()):
    return dict(status="BLOCKED", verified_independent_groups=0,
                proxy_count=len(unverified_proxies), **index.stats,
                basis="eligible rows; byte duplicates and canonical 253 fields excluding Label",
                sequence_overlap="ADJACENT_PAIR_SCREEN_ONLY", capture_independence="UNVERIFIED")


def check_split(train_ids, validation_ids):
    """Reject observed overlap and fail closed even when record IDs are disjoint."""
    require(set(train_ids).isdisjoint(validation_ids), "record overlap")
    raise ValueError("BLOCKED: no approved independent capture evidence")
