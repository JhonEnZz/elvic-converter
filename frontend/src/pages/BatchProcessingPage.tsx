import React, { useEffect, useRef, useState } from 'react';
import { Download, Layers, RotateCcw, Square, UploadCloud } from 'lucide-react';
import { apiClient } from '../api/client';

interface BatchProcessingPageProps {
  onBatchDone: () => void;
}

export const BatchProcessingPage: React.FC<BatchProcessingPageProps> = ({ onBatchDone }) => {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [presets, setPresets] = useState<any[]>([]);
  const [filePaths, setFilePaths] = useState<string[]>([]);
  const [manualPath, setManualPath] = useState('');
  const [presetId, setPresetId] = useState('drone_cinematic');
  const [preservationMode, setPreservationMode] = useState<'auto_hdr_safe' | 'force_preset'>('auto_hdr_safe');
  const [outputDir, setOutputDir] = useState('');
  const [confirmHdrToSdr, setConfirmHdrToSdr] = useState(false);
  const [batch, setBatch] = useState<any | null>(null);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient.getOptimizerPresets().then(setPresets).catch(() => {});
  }, []);

  useEffect(() => {
    if (!batch || batch.status !== 'running') return;
    const timer = setInterval(async () => {
      try {
        const updated = await apiClient.getBatch(batch.batch_id);
        setBatch(updated);
        if (updated.status !== 'running') {
          clearInterval(timer);
          onBatchDone();
        }
      } catch {
        clearInterval(timer);
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [batch, onBatchDone]);

  const handleUploadFiles = async (files: FileList) => {
    setError(null);
    setUploading(true);
    try {
      const res = await apiClient.uploadBatchFiles(files);
      setFilePaths((prev) => Array.from(new Set([...prev, ...res.file_paths])));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setUploading(false);
    }
  };

  const addManualPath = () => {
    const p = manualPath.trim().replace(/^"+|"+$/g, '');
    if (!p) return;
    setFilePaths((prev) => Array.from(new Set([...prev, p])));
    setManualPath('');
  };

  const handleStartBatch = async () => {
    setError(null);
    try {
      const res = await apiClient.startBatch({
        file_paths: filePaths,
        preset_id: presetId,
        preservation_mode: preservationMode,
        output_dir: outputDir || null,
        confirm_hdr_to_sdr: confirmHdrToSdr,
      });
      setBatch(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="space-y-6">
      <div className="border-b-[5px] border-black pb-4">
        <h2 className="text-3xl font-black uppercase">BATCH PROCESSING</h2>
        <p className="text-sm font-bold text-neutral-700 mt-1">
          Pemrosesan multi-file dengan deteksi HDR per-file (tidak menyamaratakan preset HDR tanpa memeriksa sumber).
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div
          onClick={() => inputRef.current?.click()}
          className="border-[5px] border-black bg-[#ffff00] shadow-[8px_8px_0_#000] p-6 text-center cursor-pointer hover:bg-[#ffff66]"
        >
          <input
            ref={inputRef}
            type="file"
            multiple
            accept=".mp4,.mov,.m4v,.mkv,.webm"
            className="hidden"
            onChange={(e) => {
              if (e.target.files?.length) handleUploadFiles(e.target.files);
              e.target.value = '';
            }}
          />
          <UploadCloud className="w-8 h-8 mx-auto mb-2" />
          <div className="text-sm font-black uppercase">
            {uploading ? 'MENGUNGGAH FILE BATCH...' : 'PILIH / DROP BANYAK FILE VIDEO'}
          </div>
          <p className="text-xs font-bold mt-1">MP4, MOV, M4V, MKV, WebM</p>
        </div>

        <div className="brutal-panel p-5 space-y-3">
          <label className="block text-xs font-black uppercase">TAMBAH PATH FILE LOKAL KE ANTREAN</label>
          <div className="flex gap-2">
            <input
              type="text"
              value={manualPath}
              onChange={(e) => setManualPath(e.target.value)}
              placeholder="Contoh: D:\Footage\clip1.mp4"
              className="brutal-input flex-1 text-xs font-mono"
            />
            <button type="button" onClick={addManualPath} className="brutal-btn-alt text-xs">
              + Tambah
            </button>
          </div>
          <div className="text-xs font-mono font-bold">
            Total file di antrean: {filePaths.length}
          </div>
          {filePaths.length > 0 && (
            <div className="max-h-24 overflow-y-auto border-2 border-black p-2 bg-[#f4f3ee] text-[11px] font-mono space-y-1">
              {filePaths.map((p, idx) => (
                <div key={idx} className="flex justify-between gap-2">
                  <span className="truncate">{p}</span>
                  <button
                    onClick={() => setFilePaths((prev) => prev.filter((_, i) => i !== idx))}
                    className="text-[#ff0000] font-black"
                  >
                    [X]
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Config */}
      <div className="brutal-panel p-5 space-y-4 text-xs">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          <div>
            <label className="block font-black uppercase mb-1">PRESET UTAMA</label>
            <select
              value={presetId}
              onChange={(e) => setPresetId(e.target.value)}
              className="brutal-input w-full font-mono"
            >
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block font-black uppercase mb-1">MODE PRESERVASI HDR PER-FILE</label>
            <select
              value={preservationMode}
              onChange={(e) => setPreservationMode(e.target.value as 'auto_hdr_safe' | 'force_preset')}
              className="brutal-input w-full font-mono"
            >
              <option value="auto_hdr_safe">Auto Per-File HDR Safe (Otomatis lindungi HDR/DV)</option>
              <option value="force_preset">Gunakan Preset Terpilih (Dengan Validasi)</option>
            </select>
          </div>
          <div>
            <label className="block font-black uppercase mb-1">OUTPUT DIRECTORY (OPSIONAL)</label>
            <input
              type="text"
              value={outputDir}
              onChange={(e) => setOutputDir(e.target.value)}
              placeholder="Kosongkan untuk storage/outputs"
              className="brutal-input w-full font-mono"
            />
          </div>
        </div>

        <label className="flex items-center gap-2 font-black uppercase">
          <input
            type="checkbox"
            checked={confirmHdrToSdr}
            onChange={(e) => setConfirmHdrToSdr(e.target.checked)}
            className="w-4 h-4 accent-black"
          />
          <span>Izinkan konversi HDR ke SDR jika mode Force Preset SDR dipilih</span>
        </label>

        <div className="flex flex-wrap gap-3">
          <button
            onClick={handleStartBatch}
            disabled={filePaths.length === 0 || batch?.status === 'running'}
            className="brutal-button text-xs flex items-center gap-2"
          >
            <Layers className="w-4 h-4" />
            Mulai Batch Processing ({filePaths.length} File)
          </button>

          {batch?.status === 'running' && (
            <button
              onClick={() => apiClient.cancelBatch(batch.batch_id)}
              className="brutal-btn-alt bg-[#ff0000] text-white text-xs flex items-center gap-1.5"
            >
              <Square className="w-3.5 h-3.5" />
              Cancel Batch
            </button>
          )}

          {batch && batch.status !== 'running' && (
            <>
              <button
                onClick={async () => {
                  const updated = await apiClient.retryBatch(batch.batch_id, confirmHdrToSdr);
                  setBatch(updated);
                }}
                className="brutal-btn-alt text-xs flex items-center gap-1.5"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                Retry Failed
              </button>
              <a
                href={`/api/batch/${batch.batch_id}/report.json`}
                className="brutal-btn-alt bg-[#00ffff] text-xs flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" />
                Export Batch Report .JSON
              </a>
            </>
          )}
        </div>
      </div>

      {error && (
        <div className="border-[4px] border-black bg-[#ff0000] text-white p-3 text-xs font-black">
          {error}
        </div>
      )}

      {batch && (
        <div className="brutal-panel overflow-hidden">
          <div className="p-4 bg-[#ffff00] border-b-[3px] border-black flex justify-between items-center text-xs font-black uppercase">
            <span>BATCH ID: {batch.batch_id}</span>
            <span>STATUS: {batch.status}</span>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono border-collapse">
              <thead>
                <tr className="border-b-[3px] border-black bg-white font-black uppercase">
                  <th className="py-2.5 px-3 border-r-2 border-black">File</th>
                  <th className="py-2.5 px-3 border-r-2 border-black">HDR Terdeteksi</th>
                  <th className="py-2.5 px-3 border-r-2 border-black">Preset Diterapkan</th>
                  <th className="py-2.5 px-3 border-r-2 border-black">Status</th>
                  <th className="py-2.5 px-3">Output / Error</th>
                </tr>
              </thead>
              <tbody>
                {batch.items.map((item: any) => (
                  <tr key={item.item_id} className="border-b-2 border-black font-bold">
                    <td className="py-2.5 px-3 border-r-2 border-black">{item.file_name}</td>
                    <td className="py-2.5 px-3 border-r-2 border-black">{item.detected_hdr || '-'}</td>
                    <td className="py-2.5 px-3 border-r-2 border-black">{item.chosen_preset || '-'}</td>
                    <td className="py-2.5 px-3 border-r-2 border-black uppercase">
                      <span
                        className={`brutal-badge text-[10px] ${
                          item.status === 'completed'
                            ? 'bg-[#00ff66]'
                            : item.status === 'failed'
                            ? 'bg-[#ff0000] text-white'
                            : 'bg-[#00ffff]'
                        }`}
                      >
                        {item.status} ({item.progress}%)
                      </span>
                    </td>
                    <td className="py-2.5 px-3">
                      {item.output_file ? (
                        <a
                          href={`/api/files/download?path=${encodeURIComponent(item.output_file)}`}
                          className="underline font-black text-black hover:bg-[#ffff00] px-1"
                        >
                          Download Output
                        </a>
                      ) : (
                        <span className="text-[#ff0000]">{item.error || '-'}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
};
