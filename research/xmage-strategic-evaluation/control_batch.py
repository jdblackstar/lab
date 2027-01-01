"""Write the paired control batches and verify any stalled game separately."""

from concurrent.futures import ProcessPoolExecutor
import csv
import json
from multiprocessing import get_context
from pathlib import Path
from time import monotonic

from common import csv_rows, write_csv
from menu_policy import PRIVATE
from menu_stalls import check


def run(f, jobs, workers, fixture, trial):
    stalled = f.with_name(f.stem + "_stalls.csv")
    log = PRIVATE / (f.stem + "_failures.jsonl")
    pending = {}
    if log.exists():
        for line in log.read_text().splitlines():
            record = json.loads(line)
            job = tuple(record["job"])
            if record["error"][1].endswith("RuntimeError: Too many prompts\n"):
                assert job not in pending
                pending[job] = record["error"]
        jobs = [j for j in jobs if j not in pending]
    technical = 0
    start = monotonic()
    if jobs:
        with (
            f.open("a", newline="") as stream,
            ProcessPoolExecutor(workers, mp_context=get_context("spawn")) as pool,
        ):
            writer = None
            for i, (r, error) in enumerate(pool.map(fixture, jobs), 1):
                if error:
                    with log.open("a") as record:
                        print(json.dumps(dict(job=r, error=error)), file=record)
                    if error[1].endswith("RuntimeError: Too many prompts\n"):
                        pending[r] = error
                    else:
                        technical += 1
                        print("technical failure", r, flush=True)
                else:
                    if writer is None:
                        writer = csv.DictWriter(
                            stream, fieldnames=list(r), lineterminator="\n"
                        )
                        if not stream.tell():
                            writer.writeheader()
                    writer.writerow(r)
                    stream.flush()
                if i in (1, workers, len(jobs)) or i % 100 == 0:
                    print(
                        f.stem,
                        i,
                        "of",
                        len(jobs),
                        "pending stalls",
                        len(pending),
                        "s/game",
                        round((monotonic() - start) / i, 3),
                        flush=True,
                    )
    if technical:
        # Other games are already on disk. A diagnosed restart can keep all of them.
        raise RuntimeError(f"{technical} technical failures, inspect {log}")
    if pending:
        stops = []
        for job, (folder, _) in sorted(pending.items()):
            folder = Path(folder)
            assert folder.resolve().parent == (PRIVATE / "errors").resolve()
            stops.append(check(job, folder, trial))
        if stalled.exists():
            assert csv_rows(stalled) == [
                {k: str(v) for k, v in r.items()} for r in stops
            ]
        else:
            write_csv(stalled, stops)
    return set(pending)
