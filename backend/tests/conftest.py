from __future__ import annotations

from pathlib import Path

import pytest

import app.core.database as db_module


@pytest.fixture(autouse=True, scope="session")
def isolate_test_database(tmp_path_factory: pytest.TempPathFactory):
    """Ensure pytest never pollutes the user's production SQLite database."""
    tmp_db_dir = tmp_path_factory.mktemp("test_db")
    test_db_path: Path = tmp_db_dir / "test_tiktok_quality_lab.db"
    db_module.DB_PATH = test_db_path
    # Update default argument reference for functions that bound DB_PATH at definition time
    for fn_name in (
        "get_connection",
        "init_db",
        "save_analysis_record",
        "get_analysis_by_id",
        "list_analyses",
        "delete_analysis_by_id",
        "record_processing_history",
        "record_test_experiment",
        "list_history",
        "get_dashboard_stats",
        "load_settings",
        "save_settings",
    ):
        fn = getattr(db_module, fn_name, None)
        if fn and getattr(fn, "__defaults__", None):
            new_defaults = tuple(
                test_db_path if isinstance(d, Path) and d.name.endswith(".db") else d
                for d in fn.__defaults__
            )
            fn.__defaults__ = new_defaults
        if fn and getattr(fn, "__kwdefaults__", None):
            for k, v in list(fn.__kwdefaults__.items()):
                if isinstance(v, Path) and v.name.endswith(".db"):
                    fn.__kwdefaults__[k] = test_db_path
    db_module.init_db(test_db_path)
    yield test_db_path
