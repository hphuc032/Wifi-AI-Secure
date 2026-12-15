"""Raw tokens -> fixed pair domain -> TRAIN-only numeric scaling."""
import hashlib
import re
import sys

import numpy as np

from .source import CLASSES, MODEL, ORDER, PINS, PREPARED, canonical, decode, digest, require, sha

BOUNDS = ((1, 4294967295), (0, 65535), (0, 3), (0, 15)) + ((0, 1),) * 5
SPECIFICATION = dict(version="projection/v1", contract=MODEL["contract_version"], hashes=PINS,
                     raw=list(ORDER), prepared=list(PREPARED), dtype="<f8", bounds=list(map(list, BOUNDS)),
                     encoding="16*type+subtype", scaling="TRAIN_ONLY_MINMAX_UNCLIPPED")


class InvalidFeature(ValueError):
    pass


def parse(tokens):
    require(len(tokens) == len(ORDER), "raw width")
    values = []
    for token, (low, high) in zip(tokens, BOUNDS, strict=True):
        if token == "":
            raise InvalidFeature("missing")
        if not isinstance(token, str) or not re.fullmatch("[0-9]+", token):
            raise InvalidFeature("invalid")
        digits = token.lstrip("0") or "0"
        if len(digits) > 10 or not low <= int(digits) <= high:
            raise InvalidFeature("range")
        values.append(int(digits))
    return values


def _validate(x, names):
    require(tuple(names) == ORDER and isinstance(x, np.ndarray) and x.dtype == "<f8"
            and x.ndim == 2 and x.shape[1] == 9 and len(x) and np.isfinite(x).all()
            and (x == np.floor(x)).all(), "raw schema")
    low, high = np.array(BOUNDS).T
    require((x >= low).all() and (x <= high).all(), "raw domain")


def fit_train(batches, *, names, split, scope, selector, release_id, split_digest, code_sha, seed):
    """Only synthetic fixtures can be fitted in this revision. No real split authorized."""
    require(split == "TRAIN" and scope == "SYNTHETIC" and selector in ("ALL", "NORMAL_ONLY"),
            "fit requires synthetic TRAIN")
    require(re.fullmatch("[a-f0-9]{40}", code_sha) and type(seed) is int and seed >= 0
            and all(re.fullmatch("[a-f0-9]{64}", h) for h in (release_id, split_digest)),
            "fit provenance")
    fingerprint = hashlib.sha256()
    labels, pairs = set(), set()
    count = 0
    low, high = np.full(2, np.inf), np.full(2, -np.inf)
    for x, y in batches:
        _validate(x, names)
        require(y.dtype == "<i8" and y.shape == (len(x),), "label schema")
        labels.update(y.tolist())
        pairs.update((16*x[:, 2] + x[:, 3]).astype(int).tolist())
        low = np.minimum(low, x[:, :2].min(axis=0))
        high = np.maximum(high, x[:, :2].max(axis=0))
        count += len(x)
        for row, label in zip(x, y, strict=True):
            fingerprint.update(row.tobytes() + label.tobytes())
    require(labels == ({0} if selector == "NORMAL_ONLY" else set(range(len(CLASSES)))), "TRAIN labels")
    return canonical(dict(spec=SPECIFICATION, fit_scope="TRAIN_ONLY", source=scope, selector=selector,
                          release_id=release_id, split_digest=split_digest, seed=seed, code_sha=code_sha,
                          class_order=CLASSES, train_sha256=fingerprint.hexdigest(), count=count,
                          python=sys.version.split()[0], numpy=np.__version__, pairs=sorted(pairs),
                          minimum=low.tolist(), maximum=high.tolist(), constant=(low == high).tolist()))


def transform(x, *, names, state_bytes, expected_sha256):
    require(sha(state_bytes) == expected_sha256, "state pin")
    state = decode(state_bytes)
    require(state["spec"] == SPECIFICATION and state["fit_scope"] == "TRAIN_ONLY"
            and state["source"] == "SYNTHETIC" and state["class_order"] == list(CLASSES)
            and state["selector"] in ("NORMAL_ONLY", "ALL") and state["count"] > 0, "state scope")
    _validate(x, names)
    require(type(state["count"]) is int and type(state["seed"]) is int and state["seed"] >= 0
            and re.fullmatch("[a-f0-9]{40}", state["code_sha"])
            and all(re.fullmatch("[a-f0-9]{64}", state[k])
                    for k in ("train_sha256", "split_digest", "release_id"))
            and state["pairs"] and all(type(k) is int and 0 <= k < 64 for k in state["pairs"])
            and state["pairs"] == sorted(set(state["pairs"])), "state provenance")
    lo, hi = np.array(state["minimum"]), np.array(state["maximum"])
    require(lo.shape == hi.shape == (2,) and (lo <= hi).all() and
            (lo >= [1, 0]).all() and (hi <= [4294967295, 65535]).all() and
            (lo == np.floor(lo)).all() and (hi == np.floor(hi)).all() and
            (lo == hi).tolist() == state["constant"], "state bounds")
    out = np.zeros((len(x), 71), dtype="<f8")
    np.divide(x[:, :2] - lo, hi - lo, out=out[:, :2], where=hi != lo)
    pairs = (16*x[:, 2] + x[:, 3]).astype(int)
    out[np.arange(len(x)), 2 + pairs] = 1
    out[:, 66:] = x[:, 4:]
    require(np.isfinite(out).all(), "prepared finite")
    return out, dict(mode="PREPARED", state_sha256=expected_sha256, schema=digest(SPECIFICATION),
                     feature_order_sha256=digest(PREPARED), release_id=state["release_id"],
                     unseen_pairs=sorted(set(pairs.tolist()) - set(state["pairs"])),
                     constant_drift=((hi == lo) & (x[:, :2] != lo)).sum(axis=0).tolist())
