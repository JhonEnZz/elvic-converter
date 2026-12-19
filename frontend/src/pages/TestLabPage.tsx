import React, { useState } from 'react';
import { AlertTriangle, FlaskConical, Image as ImageIcon } from 'lucide-react';
import { apiClient } from '../api/client';
import type { VideoAnalysisReport } from '../types/api';
import { formatBitrate, formatBytes, formatDuration } from '../utils/format';

interface TestLabPageProps {
  activeReport: VideoAnalysisReport | null;
  onExperimentRecorded: () => void;
}

export const TestLabPage: React.FC<TestLabPageProps> = ({
  activeReport,
  onExperimentRecorded,
}) => {
  const [originalPath, setOriginalPath] = useState(activeReport?.file_path || '');
  const [optimizedPath, setOptimizedPath] = useState('');
  const [tiktokPath, setTiktokPath] = useState('');
  const [methodName, setMethodName] = useState('Original / Patch / Preset Test');
  const [computeMetrics, setComputeMetrics] = useState(true);
  const [recordExperiment, setRecordExperiment] = useState(true);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<any | null>(null);
  const [diffTimestamp, setDiffTimestamp] = useState(0);
  const [diffUrl, setDiffUrl] = useState<string | null>(null);
  const [diffBusy, setDiffBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleCompare = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    setResult(null);
    try {
      const res = await apiClient.compareAbc({
        original_path: originalPath,
        optimized_path: optimizedPath || null,
        tiktok_path: tiktokPath || null,
        method_name: methodName,
        compute_metrics: computeMetrics,
        record_experiment: recordExperiment,
      });
      setResult(res);
      if (recordExperiment && tiktokPath.trim()) {
        onExperimentRecorded();
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateDiff = async () => {
    const targetB = tiktokPath.trim() || optimizedPath.trim();
    if (!originalPath.trim() || !targetB) return;
    setDiffBusy(true);
    setError(null);
    try {
      const res = await fetch('/api/testlab/diff-image', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          file_a: originalPath,
          file_b: targetB,
          timestamp_sec: diffTimestamp,
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      const blob = await res.blob();
      if (diffUrl) URL.revokeObjectURL(diffUrl);
      setDiffUrl(URL.createObjectURL(blob));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setDiffBusy(false);
    }
  };

  const fA = result?.files?.A_original;
  const fB = result?.files?.B_optimized;
  const fC = result?.files?.C_tiktok;
  const verdict = result?.verdicts?.A_vs_C || result?.verdicts?.A_vs_B;
  const metrics = result?.metrics?.A_vs_C || result?.metrics?.A_vs_B;
  const compareTargetPath = tiktokPath.trim() || optimizedPath.trim();

  return (
    <div className="space-y-6">
      <div className="border-b-[5px] border-black pb-4">
        <h2 className="text-3xl font-black uppercase">TIKTOK TEST LAB (A / B / C)</h2>
        <p className="text-sm font-bold text-neutral-700 mt-1">
          Perbandingan ilmiah Original (A), Optimized (B), dan Hasil Download TikTok (C) beserta SHA-256, streamhash, PSNR/SSIM/VMAF, dan difference image.
        </p>
      </div>

      <form onSubmit={handleCompare} className="brutal-panel p-6 space-y-4 text-xs">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          <div>
            <label className="block font-black uppercase mb-1">A. FILE ORIGINAL (WAJIB)</label>
            <input
              type="text"
              value={originalPath}
              onChange={(e) => setOriginalPath(e.target.value)}
              placeholder="Path file asli (A)..."
              className="brutal-input w-full font-mono"
            />
          </div>
          <div>
            <label className="block font-black uppercase mb-1">B. FILE OPTIMIZED / PATCHED (OPSIONAL)</label>
            <input
              type="text"
              value={optimizedPath}
              onChange={(e) => setOptimizedPath(e.target.value)}
              placeholder="Path file hasil optimasi/patch (B)..."
              className="brutal-input w-full font-mono"
            />
          </div>
          <div>
            <label className="block font-black uppercase mb-1">C. FILE DOWNLOAD TIKTOK (OPSIONAL)</label>
            <input
              type="text"
              value={tiktokPath}
              onChange={(e) => setTiktokPath(e.target.value)}
              placeholder="Path file hasil unduhan TikTok (C)..."
              className="brutal-input w-full font-mono"
            />
          </div>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 items-center">
          <div>
            <label className="block font-black uppercase mb-1">NAMA METODE YANG DIUJI</label>
            <input
              type="text"
              value={methodName}
              onChange={(e) => setMethodName(e.target.value)}
              className="brutal-input w-full font-mono"
            />
          </div>
          <label className="flex items-center gap-2 font-black uppercase pt-4">
            <input
              type="checkbox"
              checked={computeMetrics}
              onChange={(e) => setComputeMetrics(e.target.checked)}
              className="w-4 h-4 accent-black"
            />
            <span>Hitung PSNR / SSIM / VMAF</span>
          </label>
          <label className="flex items-center gap-2 font-black uppercase pt-4">
            <input
              type="checkbox"
              checked={recordExperiment}
              onChange={(e) => setRecordExperiment(e.target.checked)}
              className="w-4 h-4 accent-black"
            />
            <span>Simpan ke Statistik Dashboard (jika C diisi)</span>
          </label>
        </div>

        <button
          type="submit"
          disabled={busy || !originalPath.trim() || (!optimizedPath.trim() && !tiktokPath.trim())}
          className="brutal-button text-xs flex items-center gap-2"
        >
          <FlaskConical className="w-4 h-4" />
          {busy ? 'Menjalankan Komparasi & Metrik...' : 'Jalankan Perbandingan A/B/C'}
        </button>
      </form>

      {error && (
        <div className="border-[4px] border-black bg-[#ff0000] text-white p-4 font-black text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {result && (
        <div className="space-y-6">
          {/* Verdicts */}
          {verdict && (
            <div className="brutal-card bg-[#ffff00] space-y-3">
              <div className="text-sm font-black uppercase">
                LAPORAN VERIFIKASI ({tiktokPath.trim() ? 'A vs C (TikTok)' : 'A vs B (Optimized)'})
              </div>
              <div className="flex flex-wrap gap-2">
                {verdict.verdict_labels.map((lbl: string, idx: number) => (
                  <span
                    key={idx}
                    className={`brutal-badge text-xs font-mono ${
                      lbl.includes('lost') || lbl.includes('re-encoded') || lbl.includes('reduced')
                        ? 'bg-[#ff0000] text-white'
                        : 'bg-[#00ff66] text-black'
                    }`}
                  >
                    {lbl}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Objective Quality Metrics */}
          {metrics && (
            <div className="brutal-panel p-5 space-y-4">
              <h3 className="text-sm font-black uppercase border-b-[3px] border-black pb-2">
                METRIK OBJEKTIF KUALITAS (SAMPEL {metrics.sampled_window_sec} DETIK PERTAMA)
              </h3>
              {metrics.warning && (
                <div className="bg-[#ff0000] text-white border-[3px] border-black p-3 text-xs font-black">
                  ⚠ {metrics.warning}
                </div>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 font-mono">
                <div className="bg-[#00ffff] border-[3px] border-black p-4">
                  <span className="text-[11px] font-black uppercase block">PSNR (AVERAGE)</span>
                  <span className="text-2xl font-black">
                    {metrics.psnr_db !== null ? `${metrics.psnr_db.toFixed(2)} dB` : 'N/A'}
                  </span>
                </div>
                <div className="bg-[#00ff66] border-[3px] border-black p-4">
                  <span className="text-[11px] font-black uppercase block">SSIM (ALL)</span>
                  <span className="text-2xl font-black">
                    {metrics.ssim !== null ? metrics.ssim.toFixed(4) : 'N/A'}
                  </span>
                </div>
                <div className="bg-[#ff00ff] border-[3px] border-black p-4">
                  <span className="text-[11px] font-black uppercase block">VMAF (LIBVMAF)</span>
                  <span className="text-2xl font-black">
                    {metrics.vmaf !== null
                      ? metrics.vmaf.toFixed(2)
                      : metrics.vmaf_available
                      ? 'N/A'
                      : 'Tidak tersedia'}
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* Full Metadata Comparison Table */}
          <div className="brutal-panel p-5 overflow-x-auto">
            <h3 className="text-sm font-black uppercase mb-3">TABEL KOMPARASI TEKNIS A / B / C</h3>
            <table className="w-full text-left text-xs font-mono border-collapse">
              <thead>
                <tr className="bg-[#ffff00] border-b-[3px] border-black font-black uppercase">
                  <th className="py-2 px-3 border-r-2 border-black">Parameter</th>
                  <th className="py-2 px-3 border-r-2 border-black">A. Original</th>
                  {fB && <th className="py-2 px-3 border-r-2 border-black">B. Optimized</th>}
                  {fC && <th className="py-2 px-3">C. TikTok Download</th>}
                </tr>
              </thead>
              <tbody>
                {[
                  ['File Size', formatBytes(fA?.file_size_bytes), formatBytes(fB?.file_size_bytes), formatBytes(fC?.file_size_bytes)],
                  ['SHA-256 (File)', fA?.sha256?.slice(0, 14) + '...', fB ? fB.sha256?.slice(0, 14) + '...' : '-', fC ? fC.sha256?.slice(0, 14) + '...' : '-'],
                  ['MD5 (File)', fA?.md5?.slice(0, 14) + '...', fB ? fB.md5?.slice(0, 14) + '...' : '-', fC ? fC.md5?.slice(0, 14) + '...' : '-'],
                  ['Video Stream Hash', fA?.video_stream_sha256?.slice(0, 14) || 'N/A', fB?.video_stream_sha256?.slice(0, 14) || '-', fC?.video_stream_sha256?.slice(0, 14) || '-'],
                  ['Resolution', fA?.resolution, fB?.resolution, fC?.resolution],
                  ['FPS', String(fA?.fps ?? 'N/A'), String(fB?.fps ?? '-'), String(fC?.fps ?? '-')],
                  ['Video Codec', fA?.video_codec, fB?.video_codec, fC?.video_codec],
                  ['Bitrate', formatBitrate(fA?.bitrate_bps), formatBitrate(fB?.bitrate_bps), formatBitrate(fC?.bitrate_bps)],
                  ['Pixel Format / Bit', `${fA?.pixel_format} (${fA?.bit_depth}-bit)`, fB ? `${fB.pixel_format} (${fB.bit_depth}-bit)` : '-', fC ? `${fC.pixel_format} (${fC.bit_depth}-bit)` : '-'],
                  ['Color (Pri/Trc/Mat)', `${fA?.color_primaries}/${fA?.color_transfer}/${fA?.color_space}`, fB ? `${fB.color_primaries}/${fB.color_transfer}/${fB.color_space}` : '-', fC ? `${fC.color_primaries}/${fC.color_transfer}/${fC.color_space}` : '-'],
                  ['HDR Format', fA?.hdr_format, fB?.hdr_format, fC?.hdr_format],
                  ['DV Profile / RPU', `${fA?.dv_profile ?? '-'} / ${fA?.rpu_present ?? '-'}`, fB ? `${fB.dv_profile ?? '-'} / ${fB.rpu_present ?? '-'}` : '-', fC ? `${fC.dv_profile ?? '-'} / ${fC.rpu_present ?? '-'}` : '-'],
                  ['HDR10+ Dynamic', String(fA?.hdr10_plus_present), fB ? String(fB.hdr10_plus_present) : '-', fC ? String(fC.hdr10_plus_present) : '-'],
                  ['Audio Codec', fA?.audio_codec || 'None', fB?.audio_codec || '-', fC?.audio_codec || '-'],
                  ['Duration / Frames', `${formatDuration(fA?.duration_sec)} / ${fA?.frame_count}`, fB ? `${formatDuration(fB.duration_sec)} / ${fB.frame_count}` : '-', fC ? `${formatDuration(fC.duration_sec)} / ${fC.frame_count}` : '-'],
                ].map(([label, a, b, c]) => (
                  <tr key={label} className="border-b-2 border-black font-bold">
                    <td className="py-2 px-3 border-r-2 border-black">{label}</td>
                    <td className="py-2 px-3 border-r-2 border-black">{a ?? '-'}</td>
                    {fB && <td className="py-2 px-3 border-r-2 border-black">{b ?? '-'}</td>}
                    {fC && <td className="py-2 px-3">{c ?? '-'}</td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Side-by-side Player & Difference Image */}
          {compareTargetPath && (
            <div className="brutal-panel p-5 space-y-4">
              <h3 className="text-sm font-black uppercase border-b-[3px] border-black pb-2">
                SIDE-BY-SIDE VIDEO PLAYER &amp; DIFFERENCE IMAGE
              </h3>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="border-[3px] border-black bg-black p-2">
                  <div className="text-xs font-mono font-black text-[#ffff00] mb-1">
                    A. ORIGINAL ({fA?.file_name})
                  </div>
                  <video
                    controls
                    className="w-full max-h-80"
                    src={`/api/testlab/stream-video?path=${encodeURIComponent(originalPath)}`}
                  />
                </div>
                <div className="border-[3px] border-black bg-black p-2">
                  <div className="text-xs font-mono font-black text-[#00ffff] mb-1">
                    {tiktokPath.trim() ? `C. TIKTOK (${fC?.file_name})` : `B. OPTIMIZED (${fB?.file_name})`}
                  </div>
                  <video
                    controls
                    className="w-full max-h-80"
                    src={`/api/testlab/stream-video?path=${encodeURIComponent(compareTargetPath)}`}
                  />
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-3 pt-2">
                <label className="text-xs font-black uppercase">
                  TIMESTAMP DIFFERENCE (DETIK):
                </label>
                <input
                  type="number"
                  step="0.5"
                  min="0"
                  value={diffTimestamp}
                  onChange={(e) => setDiffTimestamp(Number(e.target.value) || 0)}
                  className="brutal-input w-24 text-xs font-mono"
                />
                <button
                  type="button"
                  onClick={handleGenerateDiff}
                  disabled={diffBusy}
                  className="brutal-btn-alt text-xs flex items-center gap-1.5"
                >
                  <ImageIcon className="w-4 h-4" />
                  {diffBusy ? 'Membuat Difference Image...' : 'Generate Difference Image'}
                </button>
              </div>

              {diffUrl && (
                <div className="border-[3px] border-black p-2 bg-black">
                  <div className="text-xs font-mono font-black text-[#00ff66] mb-2">
                    DIFFERENCE IMAGE (AREA TERANG = PERBEDAAN PIKSEL ANTARA A &amp; PEMBANDING)
                  </div>
                  <img src={diffUrl} alt="Frame difference" className="max-h-96" />
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
