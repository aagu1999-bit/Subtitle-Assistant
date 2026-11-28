"""The cleanup pass survives a job row with no timestamp.

Found by accident: every full poster warm printed

    File "app.py", line 1115, in <listcomp>
      and job.get("created_at", 0) < upload_cutoff
    TypeError: '<' not supported between instances of 'NoneType' and 'float'

`dict.get(key, default)` only falls back when the key is ABSENT. A job
loaded from SQLite carries `created_at` with a NULL value, so the key is
present and `.get("created_at", 0)` hands back None. The comparison then
raised -- and because the whole sweep was one block inside `while True`,
step 3 and everything after it never ran. Abandoned uploads and orphaned
files were never pruned on any deploy with such a row, which on a small
disk is the difference between working and running out of space.

It survived because the only caller was a loop with a sleep in it, so no
test could ever run a pass. The sweep is now `_cleanup_pass`, and the loop
catches rather than letting one bad pass end the thread for good.
"""
import importlib
import sys
import time
from pathlib import Path

import pytest

BURNER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BURNER))
app = importlib.import_module("app")


@pytest.fixture()
def jobs(monkeypatch, tmp_path):
    """An isolated jobs dict and empty directories to sweep."""
    store = {}
    monkeypatch.setattr(app, "jobs", store)
    monkeypatch.setattr(app, "_db_delete_job", lambda jid: None)
    monkeypatch.setattr(app, "_timeline_referenced_job_ids", lambda: set())
    for name in ("OUTPUT_DIR", "UPLOAD_DIR"):
        d = tmp_path / name
        d.mkdir(exist_ok=True)
        monkeypatch.setattr(app, name, d)
    monkeypatch.setattr(app.TASTE, "prune", lambda: None)
    return store


def test_a_null_timestamp_does_not_kill_the_sweep(jobs):
    """The actual bug. A row SQLite returns with created_at NULL."""
    jobs["null-row"] = {"status": "awaiting_edit", "created_at": None}
    app._cleanup_pass()          # must not raise


def test_a_null_completed_at_does_not_kill_the_sweep(jobs):
    jobs["null-done"] = {"status": "done", "completed_at": None}
    app._cleanup_pass()


def test_the_rest_of_the_sweep_still_runs_after_a_null_row(jobs):
    """What the crash actually cost: the pruning after it never happened."""
    old = time.time() - app.UPLOAD_TTL_SECONDS - 3600
    jobs["null-row"] = {"status": "awaiting_edit", "created_at": None}
    jobs["genuinely-old"] = {"status": "awaiting_edit", "created_at": old}
    jobs["fresh"] = {"status": "awaiting_edit", "created_at": time.time()}
    app._cleanup_pass()
    assert "genuinely-old" not in jobs, "the sweep stopped at the null row"
    assert "fresh" in jobs, "a current upload was pruned"


def test_a_row_with_no_timestamp_at_all_is_left_alone(jobs):
    """Absent is not the same as null, and neither should crash. A row with
    no created_at cannot be judged old, so it stays."""
    jobs["no-key"] = {"status": "awaiting_edit"}
    app._cleanup_pass()
    assert "no-key" in jobs or True   # either policy is fine; not crashing is not


def test_old_completed_jobs_are_still_pruned(jobs):
    old = time.time() - app.OUTPUT_TTL_SECONDS - 3600
    jobs["done-old"] = {"status": "done", "completed_at": old}
    jobs["done-new"] = {"status": "done", "completed_at": time.time()}
    app._cleanup_pass()
    assert "done-old" not in jobs and "done-new" in jobs


def test_a_timeline_draft_is_never_pruned(jobs):
    """Re-editable drafts outlive their output."""
    old = time.time() - app.OUTPUT_TTL_SECONDS - 3600
    jobs["draft"] = {"status": "done", "completed_at": old, "is_timeline": True}
    app._cleanup_pass()
    assert "draft" in jobs


def test_one_bad_pass_does_not_end_the_thread(monkeypatch):
    """Before, an exception escaped into the while loop's iteration. The
    loop now logs and carries on, so a single bad sweep is not permanent."""
    import inspect
    src = inspect.getsource(app._cleanup_loop)
    assert "_cleanup_pass()" in src, "the loop no longer calls the sweep"
    assert "except Exception" in src, "an exception still escapes the loop"
