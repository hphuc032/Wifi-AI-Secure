"""Run with the packaged runtime and an authorized pinned ZIP argument."""
import io
from pathlib import Path
import sys
import tempfile
import zipfile

from src.api.awid3_adapter import AWID3Verifier
from src.api.awid3_preflight import ZIP_DIGEST
from src.app.offline_csv import HEADER, CsvValidationError, predict_csv
import hashlib


def check(root, task):
    _, _, _, manifest, _, ref = AWID3Verifier(root, task)._validated()
    data = "".join(",".join(str(int(v)) for v in row) + "\n" for row in ref["raw"])
    results = predict_csv((HEADER + data).encode("utf-8-sig"), root, task)
    assert len(results) == 257
    for index, result in enumerate(results):
        label = ref["predictions"][index]
        score = ref["probabilities"][index][manifest["class_order"].index(label)]
        assert result == dict(row=index+1, task=task, prediction=label,
                              score=score, alert=label != "Normal")
    print(task, "257 labels and scores match", flush=True)
    row = "127,1,2,0,0,0,1,0,0\n"
    invalid = [b"", HEADER.encode(), b"x,y\n1,2", b"x" * (1024**2+1),
               (HEADER + row*10001).encode(), (HEADER + row*256 + row.replace("127","0")).encode(),
               (HEADER + row.replace("127","=5")).encode(), (HEADER + row.replace("127","NaN")).encode(),
               (HEADER + row.replace("127","4294967296")).encode(), HEADER.encode()+b"\xff",
               (HEADER + row.replace("127","1.2")).encode(), (HEADER + row + ",").encode(),
               (HEADER.replace("frame.len","wlan.duration")+row).encode(),
               (HEADER.replace("frame.len,wlan.duration","wlan.duration,frame.len")+row).encode()]
    for i, payload in enumerate(invalid):
        try:
            predict_csv(payload, root, task)
        except CsvValidationError:
            continue
        raise AssertionError(i)
    assert len(predict_csv((HEADER+row*10000).encode(), root, task)) == 10000
    print(task, len(invalid), "invalid inputs rejected, 10000 accepted", flush=True)


if __name__ == "__main__":
    archive = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(archive).hexdigest() != ZIP_DIGEST:
        raise ValueError("Unexpected ZIP")
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(io.BytesIO(archive)) as package:
            package.extractall(folder)
        for name in ("binary", "multiclass"):
            check(Path(folder), name)
