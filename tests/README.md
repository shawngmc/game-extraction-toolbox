# Tests

## Running
```
pip install -e ".[test]"
pytest
```

With no game files configured, `test_task_registry.py` runs and the extraction tests skip.

## Pointing tests at your own game files
Game files are **never** committed to this repository, and test output is written to a
temporary directory and discarded. Supply your own copies through environment variables:

- `GEX_SRC_ROOT` - a folder containing one sub-folder per task name, e.g. `acac/`, `genesis/`.
- `GEX_SRC_<TASK>` - the exact input folder for one task (task name in upper case), e.g.
  `GEX_SRC_ACAC="D:\game-rom-extraction-sources\Steam\steamapps\common\Arcade Classics Anniversary Collection"`.

Run a single task's extraction test:
```
pytest tests/test_extract.py -k acac
```

## What is checked
- `test_task_registry.py`: every task loads, `tasks list` runs, and each `metadata.json` is well-formed.
- `test_extract.py`: each task's outputs with `good`/`playable` status and verification data are
  written and match the CRC/size/SHA recorded in its metadata.

Do not add game files, extracted ROMs, or copies of metadata derived from them to this repository.
