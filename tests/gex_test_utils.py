'''Helpers for locating locally supplied game source files.

Game source files are NEVER stored in this repository. Extraction tests only
run when the developer points GEX_SRC_ROOT (or a per-task variable) at their
own copy of the files, and they skip otherwise.

Lookup order for a task named <task>:
  1. GEX_SRC_<TASK>  - exact input folder for that task (task name upper-cased)
  2. GEX_SRC_ROOT/<task> - a folder named after the task inside a common root
'''
import os

SRC_ROOT_ENV = "GEX_SRC_ROOT"


def source_dir_for(task_name):
    '''Return the local source folder for a task, or None if none is configured'''
    specific = os.environ.get(f"GEX_SRC_{task_name.upper()}")
    if specific:
        return specific
    root = os.environ.get(SRC_ROOT_ENV)
    if root:
        return os.path.join(root, task_name)
    return None
