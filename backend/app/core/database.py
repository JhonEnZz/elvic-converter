from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional

from app.core.config import DB_DIR, AppSettings

DB_PATH = DB_DIR / "tiktok_quality_lab.db"


@contextmanager
def get_connection(db_path: Path = DB_PATH) -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection with row dict access."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path = DB_PATH) -> None:
    """Initialize SQLite schema."""
    with get_connection(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS video_analyses (
                id TEXT PRIMARY KEY,
                file_name TEXT NOT NULL,
                file_path TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                sha256 TEXT NOT NULL,
                md5 TEXT NOT NULL,
                container_format TEXT NOT NULL,
                width INTEGER,
                height INTEGER,
                fps REAL,
                codec TEXT,
                bit_depth INTEGER,
                hdr_format TEXT NOT NULL,
                hdr_status TEXT NOT NULL,
                is_dolby_vision INTEGER NOT NULL DEFAULT 0,
                dv_profile TEXT,
                source_hint TEXT,
                report_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_analyses_created_at
                ON video_analyses(created_at DESC);

            CREATE TABLE IF NOT EXISTS processing_history (
                id TEXT PRIMARY KEY,
                analysis_id TEXT,
                operation_type TEXT NOT NULL,
                method_name TEXT,
                status TEXT NOT NULL,
                input_file TEXT NOT NULL,
                input_size INTEGER NOT NULL DEFAULT 0,
                output_file TEXT,
                output_size INTEGER NOT NULL DEFAULT 0,
                details_json TEXT,
                created_at TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_history_created_at
                ON processing_history(created_at DESC);

            CREATE TABLE IF NOT EXISTS test_experiments (
                id TEXT PRIMARY KEY,
                method_name TEXT NOT NULL,
                source_hdr_format TEXT NOT NULL,
                original_preserved INTEGER NOT NULL DEFAULT 0,
                video_reencoded INTEGER NOT NULL DEFAULT 0,
                hdr_preserved INTEGER NOT NULL DEFAULT 0,
                dv_preserved INTEGER NOT NULL DEFAULT 0,
                notes TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_analysis_record(record: dict[str, Any], db_path: Path = DB_PATH) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO video_analyses (
                id, file_name, file_path, file_size, sha256, md5,
                container_format, width, height, fps, codec, bit_depth,
                hdr_format, hdr_status, is_dolby_vision, dv_profile,
                source_hint, report_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["id"],
                record["file_name"],
                record["file_path"],
                record["file_size"],
                record["sha256"],
                record["md5"],
                record["container_format"],
                record.get("width"),
                record.get("height"),
                record.get("fps"),
                record.get("codec"),
                record.get("bit_depth"),
                record["hdr_format"],
                record["hdr_status"],
                1 if record.get("is_dolby_vision") else 0,
                record.get("dv_profile"),
                record.get("source_hint"),
                json.dumps(record["report"], ensure_ascii=False),
                record["created_at"],
            ),
        )
        conn.execute(
            """
            INSERT INTO processing_history (
                id, analysis_id, operation_type, method_name, status,
                input_file, input_size, output_file, output_size, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"hist_{record['id']}",
                record["id"],
                "analyze",
                "FFprobe + ISO-BMFF + HDR Verification",
                "completed",
                record["file_name"],
                record["file_size"],
                None,
                0,
                json.dumps(
                    {
                        "hdr_format": record["hdr_format"],
                        "hdr_status": record["hdr_status"],
                        "resolution": f"{record.get('width') or '?'}x{record.get('height') or '?'}",
                        "codec": record.get("codec"),
                    },
                    ensure_ascii=False,
                ),
                record["created_at"],
            ),
        )


def get_analysis_by_id(analysis_id: str, db_path: Path = DB_PATH) -> Optional[dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM video_analyses WHERE id = ?", (analysis_id,)
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        data["report"] = json.loads(data.pop("report_json"))
        data["is_dolby_vision"] = bool(data["is_dolby_vision"])
        return data


def list_analyses(limit: int = 50, db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, file_name, file_path, file_size, sha256, md5,
                   container_format, width, height, fps, codec, bit_depth,
                   hdr_format, hdr_status, is_dolby_vision, dv_profile,
                   source_hint, created_at
            FROM video_analyses
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["is_dolby_vision"] = bool(item["is_dolby_vision"])
            result.append(item)
        return result


def delete_analysis_by_id(analysis_id: str, db_path: Path = DB_PATH) -> bool:
    with get_connection(db_path) as conn:
        cur = conn.execute("DELETE FROM video_analyses WHERE id = ?", (analysis_id,))
        conn.execute("DELETE FROM processing_history WHERE analysis_id = ?", (analysis_id,))
        return cur.rowcount > 0


def record_processing_history(
    *,
    history_id: str,
    operation_type: str,
    method_name: str,
    status: str,
    input_file: str,
    input_size: int,
    output_file: Optional[str],
    output_size: int,
    details: Optional[dict[str, Any]] = None,
    analysis_id: Optional[str] = None,
    db_path: Path = DB_PATH,
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO processing_history (
                id, analysis_id, operation_type, method_name, status,
                input_file, input_size, output_file, output_size, details_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                history_id,
                analysis_id,
                operation_type,
                method_name,
                status,
                input_file,
                input_size,
                output_file,
                output_size,
                json.dumps(details or {}, ensure_ascii=False),
                utc_now_iso(),
            ),
        )


def record_test_experiment(
    *,
    experiment_id: str,
    method_name: str,
    source_hdr_format: str,
    original_preserved: bool,
    video_reencoded: bool,
    hdr_preserved: bool,
    dv_preserved: bool,
    notes: Optional[str] = None,
    db_path: Path = DB_PATH,
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO test_experiments (
                id, method_name, source_hdr_format, original_preserved,
                video_reencoded, hdr_preserved, dv_preserved, notes, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                experiment_id,
                method_name,
                source_hdr_format,
                1 if original_preserved else 0,
                1 if video_reencoded else 0,
                1 if hdr_preserved else 0,
                1 if dv_preserved else 0,
                notes,
                utc_now_iso(),
            ),
        )


def list_history(limit: int = 100, db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, analysis_id, operation_type, method_name, status,
                   input_file, input_size, output_file, output_size, details_json, created_at
            FROM processing_history
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item["details_json"]) if item["details_json"] else {}
            item.pop("details_json", None)
            items.append(item)
        return items


def get_dashboard_stats(db_path: Path = DB_PATH) -> dict[str, Any]:
    with get_connection(db_path) as conn:
        analysis_agg = conn.execute(
            """
            SELECT COUNT(*) AS analyzed_count,
                   COALESCE(SUM(file_size), 0) AS total_analyzed_bytes
            FROM video_analyses
            """
        ).fetchone()

        job_agg = conn.execute(
            """
            SELECT COUNT(*) AS processed_count,
                   COALESCE(SUM(input_size), 0) AS total_input_bytes,
                   COALESCE(SUM(output_size), 0) AS total_output_bytes
            FROM processing_history
            WHERE operation_type IN ('optimize', 'patch') AND status = 'completed'
            """
        ).fetchone()

        hdr_breakdown = conn.execute(
            """
            SELECT hdr_format, COUNT(*) AS count
            FROM video_analyses
            GROUP BY hdr_format
            ORDER BY count DESC
            """
        ).fetchall()

        experiment_rows = conn.execute(
            """
            SELECT method_name,
                   COUNT(*) AS total_tests,
                   SUM(original_preserved) AS preserved_count,
                   SUM(hdr_preserved) AS hdr_preserved_count,
                   SUM(dv_preserved) AS dv_preserved_count
            FROM test_experiments
            GROUP BY method_name
            """
        ).fetchall()

    return {
        "analyzed_videos_count": analysis_agg["analyzed_count"],
        "processed_videos_count": job_agg["processed_count"],
        "total_original_bytes": (
            job_agg["total_input_bytes"]
            if job_agg["processed_count"] > 0
            else analysis_agg["total_analyzed_bytes"]
        ),
        "total_optimized_bytes": job_agg["total_output_bytes"],
        "hdr_distribution": [dict(r) for r in hdr_breakdown],
        "method_test_stats": [dict(r) for r in experiment_rows],
    }


def load_settings(db_path: Path = DB_PATH) -> AppSettings:
    defaults = AppSettings()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT value_json FROM app_settings WHERE key = 'main'"
        ).fetchone()
        if not row:
            return defaults
        raw = json.loads(row["value_json"])
        return AppSettings(**{**defaults.model_dump(), **raw})


def save_settings(settings: AppSettings, db_path: Path = DB_PATH) -> AppSettings:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO app_settings (key, value_json, updated_at)
            VALUES ('main', ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value_json = excluded.value_json,
                updated_at = excluded.updated_at
            """,
            (json.dumps(settings.model_dump(), ensure_ascii=False), utc_now_iso()),
        )
    return settings
