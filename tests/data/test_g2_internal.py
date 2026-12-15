import copy
import json
from pathlib import Path

import pytest

from src.data.g2_internal import check_header, check_summary, digest


SUMMARY = json.loads(Path("docs/data/G2_INTERNAL_V1.json").read_bytes())


def test_snapshot():
    assert check_summary(SUMMARY) == SUMMARY["quarantine"]["snapshot_id"]
    assert SUMMARY["quarantine"]["candidate_records"] == 36962899 - 49396
    assert SUMMARY["acceptance"]["G2"] == "BLOCKED"


@pytest.mark.parametrize("field,key,value", [
    ("identities", "archive_sha256", "0" * 64),
    ("acceptance", "official", "APPROVED"),
    ("acceptance", "inference", "ENABLED"),
    ("quarantine", "unique", 49395),
    ("quarantine", "rogueap_quarantined", 1),
    ("boundary", "independent_groups", 1),
])
def test_fail_closed(field, key, value):
    changed = copy.deepcopy(SUMMARY)
    changed[field][key] = value
    with pytest.raises(ValueError, match="SUMMARY_PIN"):
        check_summary(changed)


def test_reject_unpinned_order_even_with_self_digest():
    fake = [str(i) for i in range(253)] + ["Label"]
    with pytest.raises(ValueError, match="HEADER_DIGEST"):
        check_header(SUMMARY, SUMMARY["snapshot_id"], fake, digest(fake))
