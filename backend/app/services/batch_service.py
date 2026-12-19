from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from app.core.config import AppSettings, OUTPUTS_DIR
from app.core.database import load_settings, utc_now_iso
from app.core.job_manager import job_manager
from app.engines.video_optimizer import check_preset_compatibility, run_optimization_job
from app.services.analysis_service import analyze_video_file


@dataclass
class BatchItemState:
    item_id: str
    file_path: str
    file_name: str
    detected_hdr: Optional[str] = None
    chosen_preset: Optional[str] = None
    status: str = "pending"  # pending | analyzing | processing | completed | failed | cancelled
    progress: float = 0.0
    output_file: Optional[str] = None
    error: Optional[str] = None
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "item_id": self.item_id,
            "file_path": self.file_path,
            "file_name": self.file_name,
            "detected_hdr": self.detected_hdr,
            "chosen_preset": self.chosen_preset,
            "status": self.status,
            "progress": round(self.progress, 2),
            "output_file": self.output_file,
            "error": self.error,
            "warnings": self.warnings,
        }


@dataclass
class BatchQueueState:
    batch_id: str
    preset_id: str
    preservation_mode: str  # auto_hdr_safe | force_preset
    output_dir: str
    status: str = "running"  # running | completed | cancelled
    cancel_requested: bool = False
    items: list[BatchItemState] = field(default_factory=list)
    created_at: str = field(default_factory=utc_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return {
            "batch_id": self.batch_id,
            "preset_id": self.preset_id,
            "preservation_mode": self.preservation_mode,
            "output_dir": self.output_dir,
            "status": self.status,
            "cancel_requested": self.cancel_requested,
            "items": [i.to_dict() for i in self.items],
            "created_at": self.created_at,
        }


class BatchManager:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._batches: dict[str, BatchQueueState] = {}

    def start_batch(
        self,
        file_paths: list[str],
        preset_id: str,
        preservation_mode: str,
        output_dir: Optional[str],
        confirm_hdr_to_sdr: bool = False,
    ) -> BatchQueueState:
        settings = load_settings()
        batch_id = uuid.uuid4().hex[:12]
        out_dir = output_dir.strip() if output_dir and output_dir.strip() else str(settings.output_dir or OUTPUTS_DIR)

        items = [
            BatchItemState(
                item_id=uuid.uuid4().hex[:8],
                file_path=p.strip().strip('"'),
                file_name=Path(p.strip().strip('"')).name,
            )
            for p in file_paths
            if p.strip()
        ]
        batch = BatchQueueState(
            batch_id=batch_id,
            preset_id=preset_id,
            preservation_mode=preservation_mode,
            output_dir=out_dir,
            items=items,
        )
        with self._lock:
            self._batches[batch_id] = batch

        t = threading.Thread(
            target=self._run_batch,
            args=(batch_id, settings, confirm_hdr_to_sdr),
            daemon=True,
        )
        t.start()
        return batch

    def get_batch(self, batch_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            b = self._batches.get(batch_id)
            return b.to_dict() if b else None

    def list_batches(self) -> list[dict[str, Any]]:
        with self._lock:
            return [b.to_dict() for b in sorted(self._batches.values(), key=lambda x: x.created_at, reverse=True)]

    def cancel_batch(self, batch_id: str) -> bool:
        with self._lock:
            b = self._batches.get(batch_id)
            if not b:
                return False
            b.cancel_requested = True
            b.status = "cancelled"
            for item in b.items:
                if item.status in ("pending", "analyzing"):
                    item.status = "cancelled"
            return True

    def retry_failed(self, batch_id: str, confirm_hdr_to_sdr: bool = False) -> Optional[dict[str, Any]]:
        settings = load_settings()
        with self._lock:
            b = self._batches.get(batch_id)
            if not b:
                return None
            b.cancel_requested = False
            b.status = "running"
            for item in b.items:
                if item.status in ("failed", "cancelled"):
                    item.status = "pending"
                    item.error = None
                    item.progress = 0.0
        t = threading.Thread(
            target=self._run_batch,
            args=(batch_id, settings, confirm_hdr_to_sdr),
            daemon=True,
        )
        t.start()
        return b.to_dict()

    def _run_batch(self, batch_id: str, settings: AppSettings, confirm_hdr_to_sdr: bool) -> None:
        batch = self._batches[batch_id]
        for item in batch.items:
            if batch.cancel_requested:
                item.status = "cancelled"
                continue
            if item.status != "pending":
                continue

            path = Path(item.file_path)
            if not path.is_file():
                item.status = "failed"
                item.error = f"File tidak ditemukan: {path}"
                continue

            try:
                item.status = "analyzing"
                item.progress = 10.0
                report = analyze_video_file(path, settings, persist=False)
                item.detected_hdr = report.hdr.detected_format

                # Per-file HDR guard: never force SDR preset on HDR blindly unless auto_hdr_safe upgrades or user confirmed
                chosen = batch.preset_id
                if batch.preservation_mode == "auto_hdr_safe":
                    if report.hdr.is_dolby_vision:
                        chosen = "dolby_vision_preservation"
                    elif report.hdr.is_hdr:
                        chosen = "hdr_original_preservation"
                item.chosen_preset = chosen

                compat = check_preset_compatibility(
                    report, chosen, preserve_source_hdr=True, confirm_hdr_to_sdr=confirm_hdr_to_sdr
                )
                item.warnings = compat["warnings"]
                if compat["blocked"]:
                    raise ValueError(compat["block_reason"])

                item.status = "processing"
                item.progress = 35.0
                sub_job = job_manager.create_job("batch", f"Batch {item.file_name}")
                res = run_optimization_job(
                    sub_job.id,
                    path,
                    chosen,
                    settings,
                    preserve_source_hdr=True,
                    confirm_hdr_to_sdr=confirm_hdr_to_sdr,
                    output_dir=batch.output_dir,
                )
                item.output_file = res["output_file"]
                item.progress = 100.0
                item.status = "completed"
            except Exception as exc:
                item.status = "failed"
                item.error = str(exc)

        if not batch.cancel_requested:
            batch.status = "completed"


batch_manager = BatchManager()
