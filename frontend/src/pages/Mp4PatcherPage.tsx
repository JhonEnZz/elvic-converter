import React, { useEffect, useState } from 'react';
import { AlertTriangle, Box, Download, Play } from 'lucide-react';
import { apiClient } from '../api/client';
import type { VideoAnalysisReport } from '../types/api';

interface Mp4PatcherPageProps {
  activeReport: VideoAnalysisReport | null;
  onPatchDone: () => void;
}

export const Mp4PatcherPage: React.FC<Mp4PatcherPageProps> = ({
  activeReport,
  onPatchDone,
}) => {
  const [methods, setMethods] = useState<any[]>([]);
  const [filePath, setFilePath] = useState(activeReport?.file_path || '');
  const [selectedMethod, setSelectedMethod] = useState('fast_start');
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (activeReport?.file_path && !filePath) {
      setFilePath(activeReport.file_path);
    }
  }, [activeReport, filePath]);

  useEffect(() => {
    apiClient.getPatchMethods().then(setMethods).catch(() => {});
  }, []);

  const handleRun = async () => {
    setError(null);
    setBusy(true);
    setResult(null);
    try {
      const res = await apiClient.runPatch({
        file_path: filePath,
        method_id: selectedMethod,
      });
      setResult(res);
      onPatchDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="border-b-[5px] border-black pb-4">
        <h2 className="text-3xl font-black uppercase">MP4 CONTAINER PATCHER</h2>
        <p className="text-sm font-bold text-neutral-700 mt-1">
          Manipulasi struktur atom MP4/MOV tanpa re-encode video, disertai validasi track &amp; metadata HDR/Dolby Vision.
        </p>
      </div>

      <div className="brutal-panel p-5 space-y-3">
        <label className="block text-xs font-black uppercase">PATH FILE MP4 / MOV / M4V SUMBER</label>
        <input
          type="text"
          value={filePath}
          onChange={(e) => setFilePath(e.target.value)}
          placeholder="Masukkan path file MP4/MOV..."
          className="brutal-input w-full text-xs font-mono"
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {methods.map((m) => {
          const active = selectedMethod === m.id;
          return (
            <button
              key={m.id}
              onClick={() => setSelectedMethod(m.id)}
              className={`text-left p-4 border-[4px] border-black transition-all ${
                active
                  ? 'bg-[#ffff00] shadow-[6px_6px_0_#000] translate-x-[-2px] translate-y-[-2px]'
                  : 'bg-white hover:bg-[#00ffff] shadow-[4px_4px_0_#000]'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[10px] font-mono font-black px-1.5 py-0.5 bg-black text-white">
                  v{m.version}
                </span>
                <span
                  className={`brutal-badge text-[10px] font-mono ${
                    m.compatibility_status === 'verified' ? 'bg-[#00ff66]' : 'bg-[#ff9500]'
                  }`}
                >
                  {m.compatibility_status}
                </span>
              </div>
              <h3 className="text-sm font-black uppercase mt-2 flex items-center gap-1.5">
                <Box className="w-4 h-4 shrink-0" />
                <span>{m.name}</span>
              </h3>
              <p className="text-[11px] font-bold mt-1.5 leading-snug">{m.description}</p>
              <div className="mt-3 pt-2 border-t-2 border-black text-[10px] font-mono font-bold space-y-0.5">
                <div>HDR: {m.hdr_compatibility}</div>
                <div>DV: {m.dolby_vision_compatibility}</div>
              </div>
            </button>
          );
        })}
      </div>

      <div>
        <button
          onClick={handleRun}
          disabled={!filePath.trim() || busy}
          className="brutal-button text-xs flex items-center gap-2"
        >
          <Play className="w-4 h-4" />
          {busy ? 'Menjalankan Container Patching...' : 'Jalankan MP4 Patching'}
        </button>
      </div>

      {error && (
        <div className="border-[4px] border-black bg-[#ff0000] text-white p-4 font-black text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div className="brutal-panel p-5 space-y-4 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-3 bg-[#00ff66] border-[3px] border-black p-3">
            <div className="text-xs font-mono font-black">
              OUTPUT PATCHED: {result.output_file}
            </div>
            <a
              href={`/api/files/download?path=${encodeURIComponent(result.output_file)}`}
              className="brutal-btn-alt text-xs flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" />
              Download Patched MP4
            </a>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs font-mono">
            <div className="p-3 bg-[#f4f3ee] border-[3px] border-black">
              <span className="block text-[10px] font-black uppercase">FAST START AFTER</span>
              <span className="font-black">{String(result.validation.fast_start_after)}</span>
            </div>
            <div className="p-3 bg-[#f4f3ee] border-[3px] border-black">
              <span className="block text-[10px] font-black uppercase">TRACKS BEFORE/AFTER</span>
              <span className="font-black">
                {result.validation.track_count_before} → {result.validation.track_count_after}
              </span>
            </div>
            <div className="p-3 bg-[#f4f3ee] border-[3px] border-black">
              <span className="block text-[10px] font-black uppercase">HDR PRESERVED</span>
              <span className="font-black">{String(result.validation.hdr_preserved)}</span>
            </div>
            <div className="p-3 bg-[#f4f3ee] border-[3px] border-black">
              <span className="block text-[10px] font-black uppercase">VIDEO STREAM COPY</span>
              <span className="font-black">{String(result.validation.video_codec_unchanged)}</span>
            </div>
          </div>

          <div className="bg-[#ffffcc] border-[3px] border-black p-3 text-xs font-mono">
            <strong>PATCH NOTES:</strong> {JSON.stringify(result.patch_notes)}
          </div>
        </div>
      )}
    </div>
  );
};
