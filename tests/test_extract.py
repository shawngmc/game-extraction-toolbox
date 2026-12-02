'''Extraction tests against locally supplied game files.

Each task is run into a temporary directory and every output that has verification
metadata is checked against it (CRC/size/SHA/zip entries). Nothing is committed.
Tasks without a configured source folder are skipped.
'''
import os

import pytest

import gex.lib.tasks.impl as impl
from gex.lib.utils import helper
from gex_test_utils import source_dir_for

VERIFIABLE_STATUSES = {"good", "playable"}


def tasks_with_metadata():
    return [t for t in impl.__all__
            if os.path.exists(os.path.join(os.path.dirname(impl.__file__), t, "metadata.json"))]


@pytest.mark.parametrize("task_name", tasks_with_metadata())
def test_extract_matches_metadata(task_name, tmp_path):
    src_dir = source_dir_for(task_name)
    if not src_dir or not os.path.isdir(src_dir):
        pytest.skip(f"no local source folder for '{task_name}' (set GEX_SRC_{task_name.upper()} or GEX_SRC_ROOT)")

    task = helper.load_task(task_name)
    assert task is not None, f"task '{task_name}' failed to load"
    task.read_task_metadata()

    task.execute(src_dir, str(tmp_path))

    failures = []
    checked = 0
    for entry in task._metadata["out"]["files"]:
        if entry.get("status") not in VERIFIABLE_STATUSES or not entry.get("verify"):
            continue
        checked += 1
        name = entry["filename"]
        out_path = tmp_path / name
        if not out_path.exists():
            failures.append(f"{name}: not written")
            continue
        result = task.verify_out_file(name, out_path.read_bytes())
        # verify_out_file returns True or a matched version name on success,
        # None if there is nothing to check, and a list of errors on failure.
        if not (result is True or isinstance(result, str)):
            failures.append(f"{name}: verification failed ({result})")

    assert checked, f"'{task_name}' has no verifiable outputs in its metadata"
    assert not failures, "\n".join(failures)
