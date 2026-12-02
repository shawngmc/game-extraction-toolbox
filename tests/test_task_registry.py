'''Checks that run without any game files: every task loads and its metadata is well-formed.'''
import json
import os

import pytest
from click.testing import CliRunner

import gex.lib.tasks.impl as impl
from gex.lib.tasks.basetask import BaseTask
from gex.lib.utils import helper
from gex.commands.tasks.list import list_cli

TASK_NAMES = list(impl.__all__)
IMPL_DIR = os.path.join(os.path.dirname(impl.__file__))
VALID_OUT_STATUSES = {"good", "playable", "partial", "no-rom"}


def metadata_path(task_name):
    return os.path.join(IMPL_DIR, task_name, "metadata.json")


TASKS_WITH_METADATA = [t for t in TASK_NAMES if os.path.exists(metadata_path(t))]


@pytest.mark.parametrize("task_name", TASK_NAMES)
def test_task_loads(task_name):
    # load_task returns None (rather than raising) when a task's import fails,
    # so a None here means the task is broken - e.g. a missing dependency.
    task = helper.load_task(task_name)
    assert task is not None, f"task '{task_name}' failed to load"
    assert isinstance(task, BaseTask)
    assert task.get_task_name() == task_name
    assert task.get_title(), f"task '{task_name}' has no title"


def test_tasks_list_command_runs():
    result = CliRunner().invoke(list_cli, [])
    assert result.exit_code == 0, result.output
    assert result.exception is None


@pytest.mark.parametrize("task_name", TASKS_WITH_METADATA)
def test_metadata_is_well_formed(task_name):
    with open(metadata_path(task_name), encoding="UTF-8") as metadata_file:
        metadata = json.load(metadata_file)

    assert "in" in metadata and "out" in metadata
    out_files = metadata["out"]["files"]
    assert out_files, f"'{task_name}' lists no output files"

    for entry in out_files:
        assert entry.get("status") in VALID_OUT_STATUSES, (
            f"'{task_name}' output '{entry.get('filename')}' has status {entry.get('status')!r}"
        )
