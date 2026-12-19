import type {
  AnalysisListItem,
  AppSettings,
  DashboardResponse,
  EngineHealthResponse,
  HistoryItem,
  VideoAnalysisReport,
} from '../types/api';

const API_BASE = '/api';

async function handleJson<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || JSON.stringify(data);
    } catch {
      msg = await res.text();
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const apiClient = {
  getHealth: () => fetch(`${API_BASE}/health`).then((r) => handleJson<EngineHealthResponse>(r)),

  getDashboard: () => fetch(`${API_BASE}/dashboard`).then((r) => handleJson<DashboardResponse>(r)),

  getHistory: (limit = 100) =>
    fetch(`${API_BASE}/history?limit=${limit}`).then((r) => handleJson<HistoryItem[]>(r)),

  getSettings: () => fetch(`${API_BASE}/settings`).then((r) => handleJson<AppSettings>(r)),

  saveSettings: (settings: AppSettings) =>
    fetch(`${API_BASE}/settings`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(settings),
    }).then((r) => handleJson<AppSettings>(r)),

  listAnalyses: (limit = 50) =>
    fetch(`${API_BASE}/analyzer/analyses?limit=${limit}`).then((r) =>
      handleJson<AnalysisListItem[]>(r)
    ),

  getAnalysis: (id: string) =>
    fetch(`${API_BASE}/analyzer/analyses/${id}`).then((r) => handleJson<VideoAnalysisReport>(r)),

  deleteAnalysis: (id: string) =>
    fetch(`${API_BASE}/analyzer/analyses/${id}`, { method: 'DELETE' }).then((r) =>
      handleJson<{ deleted: boolean; id: string }>(r)
    ),

  analyzeLocalPath: (filePath: string, gopSampleFrames?: number) =>
    fetch(`${API_BASE}/analyzer/analyze-local-path`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        file_path: filePath,
        gop_sample_frames: gopSampleFrames ?? null,
      }),
    }).then((r) => handleJson<VideoAnalysisReport>(r)),

  async uploadChunkedAndAnalyze(
    file: File,
    onProgress: (pct: number, stage: string) => void
  ): Promise<VideoAnalysisReport> {
    const chunkSizeFallback = 8 * 1024 * 1024;
    const estChunks = Math.max(1, Math.ceil(file.size / chunkSizeFallback));

    onProgress(2, 'Menginisialisasi sesi upload lokal...');
    const initRes = await fetch(`${API_BASE}/analyzer/upload/init`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        file_name: file.name,
        file_size: file.size,
        total_chunks: estChunks,
      }),
    }).then((r) => handleJson<{ upload_id: string; chunk_size_bytes: number }>(r));

    const chunkSize = initRes.chunk_size_bytes || chunkSizeFallback;
    const totalChunks = Math.max(1, Math.ceil(file.size / chunkSize));

    // Re-init if backend chunk_size differs from fallback
    let activeUploadId = initRes.upload_id;
    if (totalChunks !== estChunks) {
      const reInit = await fetch(`${API_BASE}/analyzer/upload/init`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          file_name: file.name,
          file_size: file.size,
          total_chunks: totalChunks,
        }),
      }).then((r) => handleJson<{ upload_id: string; chunk_size_bytes: number }>(r));
      activeUploadId = reInit.upload_id;
    }

    for (let idx = 0; idx < totalChunks; idx++) {
      const start = idx * chunkSize;
      const end = Math.min(file.size, start + chunkSize);
      const slice = file.slice(start, end);
      const form = new FormData();
      form.append('upload_id', activeUploadId);
      form.append('chunk_index', String(idx));
      form.append('file', slice, `chunk_${idx}.part`);

      await fetch(`${API_BASE}/analyzer/upload/chunk`, {
        method: 'POST',
        body: form,
      }).then((r) => handleJson(r));

      const pct = Math.min(82, Math.round(((idx + 1) / totalChunks) * 80) + 2);
      onProgress(pct, `Mengunggah chunk ${idx + 1}/${totalChunks}...`);
    }

    onProgress(88, 'Menjalankan FFprobe, MP4 Atom Parser & Verifikasi HDR/Dolby Vision...');
    const report = await fetch(`${API_BASE}/analyzer/upload/complete`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ upload_id: activeUploadId }),
    }).then((r) => handleJson<VideoAnalysisReport>(r));

    onProgress(100, 'Analisis selesai.');
    return report;
  },

  // Jobs
  getJob: (jobId: string) => fetch(`${API_BASE}/jobs/${jobId}`).then((r) => handleJson<any>(r)),
  cancelJob: (jobId: string) =>
    fetch(`${API_BASE}/jobs/${jobId}/cancel`, { method: 'POST' }).then((r) => handleJson<any>(r)),

  // Phase 2: Optimizer
  getOptimizerPresets: () => fetch(`${API_BASE}/optimizer/presets`).then((r) => handleJson<any[]>(r)),
  checkOptimizerCompat: (payload: {
    file_path: string;
    preset_id: string;
    preserve_source_hdr?: boolean;
    confirm_hdr_to_sdr?: boolean;
  }) =>
    fetch(`${API_BASE}/optimizer/check-compatibility`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }).then((r) => handleJson<any>(r)),
  startOptimize: (payload: Record<string, unknown>) =>
    fetch(`${API_BASE}/optimizer/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }).then((r) => handleJson<any>(r)),

  // Phase 3: MP4 Patcher
  getPatchMethods: () => fetch(`${API_BASE}/patcher/methods`).then((r) => handleJson<any[]>(r)),
  runPatch: (payload: { file_path: string; method_id: string; output_dir?: string | null }) =>
    fetch(`${API_BASE}/patcher/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }).then((r) => handleJson<any>(r)),

  // Phase 4: TikTok Test Lab
  compareAbc: (payload: Record<string, unknown>) =>
    fetch(`${API_BASE}/testlab/compare`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }).then((r) => handleJson<any>(r)),

  // Phase 5: Batch Processing
  uploadBatchFiles: async (files: FileList | File[]) => {
    const form = new FormData();
    Array.from(files).forEach((f) => form.append('files', f));
    return fetch(`${API_BASE}/batch/upload-files`, { method: 'POST', body: form }).then((r) =>
      handleJson<{ file_paths: string[] }>(r)
    );
  },
  startBatch: (payload: Record<string, unknown>) =>
    fetch(`${API_BASE}/batch/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }).then((r) => handleJson<any>(r)),
  getBatch: (batchId: string) => fetch(`${API_BASE}/batch/${batchId}`).then((r) => handleJson<any>(r)),
  cancelBatch: (batchId: string) =>
    fetch(`${API_BASE}/batch/${batchId}/cancel`, { method: 'POST' }).then((r) => handleJson<any>(r)),
  retryBatch: (batchId: string, confirmHdrToSdr = false) =>
    fetch(`${API_BASE}/batch/${batchId}/retry`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ confirm_hdr_to_sdr: confirmHdrToSdr }),
    }).then((r) => handleJson<any>(r)),
};
