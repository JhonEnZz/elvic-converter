import React, { useEffect, useState } from 'react';
import { AlertTriangle, Download, Eye, Play, Square } from 'lucide-react';
import { apiClient } from '../api/client';
import type { VideoAnalysisReport } from '../types/api';
import { formatBytes } from '../utils/format';

interface VideoOptimizerPageProps {
  activeReport: VideoAnalysisReport | null;
  onJobDone: () => void;
}

const SIMPLE_TEMPLATES = [
  {
    id: 'original_preservation',
    title: '1. Original (No Re-Encode)',
    badge: 'INSTAN • 0% LOSS',
    desc: 'Menjaga stream video, 4K/FPS, serta HDR/Dolby Vision asli tanpa encode ulang.',
    isCopy: true,
    defaultBitrate: 0,
    defaultCodec: 'copy' as const,
  },
  {
    id: 'tiktok_4k60_sdr',
    title: '2. TikTok SDR (H.264)',
    badge: 'STANDAR TIKTOK',
    desc: 'H.264 High Profile Rec.709. Cocok untuk kompatibilitas maksimal semua HP.',
    isCopy: false,
    defaultBitrate: 45,
    defaultCodec: 'h264' as const,
  },
  {
    id: 'drone_cinematic',
    title: '3. Drone / HEVC Pro',
    badge: 'DETAIL TINGGI',
    desc: 'HEVC 10-bit untuk detail dedaunan, air, dan bangunan (mendukung HDR/SDR).',
    isCopy: false,
    defaultBitrate: 55,
    defaultCodec: 'hevc' as const,
  },
  {
    id: 'hdr10_conversion',
    title: '4. HDR10 (10-Bit PQ)',
    badge: 'HDR10 COLOR-MANAGED',
    desc: 'Konversi ke 10-bit HDR10 BT.2020 PQ + MDCV/MaxCLL (bukan Dolby Vision palsu).',
    isCopy: false,
    defaultBitrate: 45,
    defaultCodec: 'hevc' as const,
  },
];

export const VideoOptimizerPage: React.FC<VideoOptimizerPageProps> = ({
  activeReport,
  onJobDone,
}) => {
  const [filePath, setFilePath] = useState(activeReport?.file_path || '');
  const [templateId, setTemplateId] = useState('original_preservation');
  const [targetResolution, setTargetResolution] = useState<'source' | '4k' | '2k' | 'fhd' | 'hd'>('source');
  const [targetFps, setTargetFps] = useState<'source' | '30' | '60' | '120'>('source');
  const [hdrMode, setHdrMode] = useState<'auto' | 'preserve_hdr' | 'sdr' | 'hdr10'>('auto');
  const [bitrateMbps, setBitrateMbps] = useState<number>(45);
  const [codec, setCodec] = useState<'h264' | 'hevc'>('hevc');
  const [confirmHdrToSdr, setConfirmHdrToSdr] = useState(false);
  const [exposureGain, setExposureGain] = useState(1.0);
  const [peakNits, setPeakNits] = useState(100);
  const [compat, setCompat] = useState<any | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewBusy, setPreviewBusy] = useState(false);
  const [job, setJob] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (activeReport?.file_path && !filePath) {
      setFilePath(activeReport.file_path);
    }
  }, [activeReport, filePath]);

  const currentTemplate = SIMPLE_TEMPLATES.find((t) => t.id === templateId) || SIMPLE_TEMPLATES[0];

  const handleSelectTemplate = (id: string) => {
    setTemplateId(id);
    const tpl = SIMPLE_TEMPLATES.find((t) => t.id === id);
    if (!tpl) return;
    if (tpl.defaultBitrate > 0) setBitrateMbps(tpl.defaultBitrate);
    if (tpl.defaultCodec !== 'copy') setCodec(tpl.defaultCodec);
    if (id === 'tiktok_4k60_sdr') setHdrMode('sdr');
    else if (id === 'hdr10_conversion') setHdrMode('hdr10');
    else setHdrMode('auto');
  };

  // Resolve effective preset ID for backend compatibility
  const effectivePresetId = (() => {
    if (templateId === 'original_preservation') {
      if (activeReport?.hdr.is_dolby_vision) return 'dolby_vision_preservation';
      if (activeReport?.hdr.is_hdr) return 'hdr_original_preservation';
      return 'original_preservation';
    }
    return templateId;
  })();

  useEffect(() => {
    if (!filePath.trim()) return;
    apiClient
      .checkOptimizerCompat({
        file_path: filePath,
        preset_id: effectivePresetId,
        preserve_source_hdr: hdrMode !== 'sdr',
        confirm_hdr_to_sdr: confirmHdrToSdr,
      })
      .then(setCompat)
      .catch(() => setCompat(null));
  }, [filePath, effectivePresetId, hdrMode, confirmHdrToSdr]);

  useEffect(() => {
    if (!job || (job.status !== 'queued' && job.status !== 'running')) return;
    const timer = setInterval(async () => {
      try {
        const updated = await apiClient.getJob(job.id);
        setJob(updated);
        if (updated.status === 'completed' || updated.status === 'failed' || updated.status === 'cancelled') {
          clearInterval(timer);
          onJobDone();
        }
      } catch {
        clearInterval(timer);
      }
    }, 900);
    return () => clearInterval(timer);
  }, [job, onJobDone]);

  const handleStart = async () => {
    setError(null);
    try {
      const created = await apiClient.startOptimize({
        file_path: filePath,
        preset_id: effectivePresetId,
        bitrate_mbps: currentTemplate.isCopy ? null : bitrateMbps,
        codec: currentTemplate.isCopy ? null : codec,
        preserve_source_hdr: hdrMode !== 'sdr',
        confirm_hdr_to_sdr: confirmHdrToSdr,
        exposure_gain: exposureGain,
        peak_nits: peakNits,
        target_resolution: currentTemplate.isCopy ? 'source' : targetResolution,
        target_fps: currentTemplate.isCopy || targetFps === 'source' ? null : Number(targetFps),
        hdr_mode: currentTemplate.isCopy ? 'auto' : hdrMode,
      });
      setJob(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handlePreview = async () => {
    setError(null);
    setPreviewBusy(true);
    try {
      const res = await fetch('/api/optimizer/preview-tonemap', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          file_path: filePath,
          timestamp_sec: 1.0,
          exposure_gain: exposureGain,
          peak_nits: peakNits,
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      const blob = await res.blob();
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(URL.createObjectURL(blob));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setPreviewBusy(false);
    }
  };

  const isRunning = job && (job.status === 'queued' || job.status === 'running');

  return (
    <div className="space-y-6">
      <div className="border-b-[5px] border-black pb-4">
        <h2 className="text-3xl font-black uppercase">VIDEO OPTIMIZER</h2>
        <p className="text-sm font-bold text-neutral-700 mt-1">
          Pilih 1 template ringkas, lalu atur Resolusi (4K / 2K / FHD / HD), FPS (30 / 60 / 120), dan mode HDR.
        </p>
      </div>

      {/* Source Path */}
      <div className="brutal-panel p-5 space-y-3">
        <label className="block text-xs font-black uppercase">PATH FILE VIDEO SUMBER</label>
        <input
          type="text"
          value={filePath}
          onChange={(e) => setFilePath(e.target.value)}
          placeholder="Masukkan path file atau analisis video terlebih dahulu di Video Analyzer..."
          className="brutal-input w-full text-xs font-mono"
        />
        {activeReport && activeReport.file_path === filePath && (
          <div className="flex flex-wrap gap-2 text-xs font-mono font-bold">
            <span className="brutal-badge bg-[#00ff66]">{activeReport.hdr.detected_format}</span>
            <span className="brutal-badge bg-[#00ffff]">
              {activeReport.video?.width}×{activeReport.video?.height} @ {activeReport.video?.fps}fps
            </span>
            <span className="brutal-badge bg-[#ffff00]">
              {activeReport.video?.codec_name} {activeReport.video?.bit_depth}-bit
            </span>
          </div>
        )}
      </div>

      {/* 4 Concise Templates */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {SIMPLE_TEMPLATES.map((t) => {
          const active = templateId === t.id;
          return (
            <button
              key={t.id}
              onClick={() => handleSelectTemplate(t.id)}
              className={`text-left p-4 border-[4px] border-black transition-all ${active
                  ? 'bg-[#ffff00] shadow-[6px_6px_0_#000] translate-x-[-2px] translate-y-[-2px]'
                  : 'bg-white hover:bg-[#00ffff] shadow-[4px_4px_0_#000]'
                }`}
            >
              <span className="text-[10px] font-mono font-black px-1.5 py-0.5 bg-black text-white uppercase">
                {t.badge}
              </span>
              <h3 className="text-sm font-black uppercase mt-2">{t.title}</h3>
              <p className="text-[11px] font-bold mt-1.5 leading-snug">{t.desc}</p>
            </button>
          );
        })}
      </div>

      {/* Compact Controls */}
      <div className="brutal-panel p-6 space-y-4">
        <h3 className="text-base font-black uppercase border-b-[3px] border-black pb-2">
          PENGATURAN OUTPUT
        </h3>

        {!currentTemplate.isCopy ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4 text-xs">
            <div>
              <label className="block font-black uppercase mb-1">RESOLUSI</label>
              <select
                value={targetResolution}
                onChange={(e) => setTargetResolution(e.target.value as any)}
                className="brutal-input w-full font-mono"
              >
                <option value="source">Asli (Ikuti Sumber)</option>
                <option value="4k">4K (2160p)</option>
                <option value="2k">2K (1440p)</option>
                <option value="fhd">FHD (1080p)</option>
                <option value="hd">HD (720p)</option>
              </select>
            </div>

            <div>
              <label className="block font-black uppercase mb-1">FRAME RATE (FPS)</label>
              <select
                value={targetFps}
                onChange={(e) => setTargetFps(e.target.value as any)}
                className="brutal-input w-full font-mono"
              >
                <option value="source">Asli (Ikuti Sumber)</option>
                <option value="30">30 FPS</option>
                <option value="60">60 FPS</option>
                <option value="120">120 FPS</option>
              </select>
            </div>

            <div>
              <label className="block font-black uppercase mb-1">MODE HDR</label>
              <select
                value={hdrMode}
                onChange={(e) => setHdrMode(e.target.value as any)}
                className="brutal-input w-full font-mono"
              >
                <option value="auto">Otomatis</option>
                <option value="preserve_hdr">Pertahankan HDR Asli</option>
                <option value="sdr">SDR (Rec.709)</option>
                <option value="hdr10">HDR10 (10-bit PQ)</option>
              </select>
            </div>

            <div>
              <label className="block font-black uppercase mb-1">CODEC</label>
              <select
                value={codec}
                onChange={(e) => setCodec(e.target.value as 'h264' | 'hevc')}
                className="brutal-input w-full font-mono"
              >
                <option value="hevc">HEVC / H.265</option>
                <option value="h264">H.264 High</option>
              </select>
            </div>

            <div>
              <label className="block font-black uppercase mb-1">
                BITRATE: {bitrateMbps} Mbps
              </label>
              <input
                type="range"
                min={10}
                max={120}
                value={bitrateMbps}
                onChange={(e) => setBitrateMbps(Number(e.target.value))}
                className="w-full accent-black mt-2"
              />
            </div>
          </div>
        ) : (
          <p className="text-xs font-bold bg-[#00ff66] border-[3px] border-black p-3">
            Mode <strong>Original (No Re-Encode)</strong> menyalin stream video &amp; audio apa adanya dengan Fast Start tanpa mengubah resolusi, FPS, atau bitrate.
          </p>
        )}

        {!currentTemplate.isCopy && hdrMode === 'sdr' && activeReport?.hdr.is_hdr && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs bg-[#f4f3ee] border-[3px] border-black p-3">
            <div>
              <label className="block font-black uppercase mb-1">
                TONE-MAP BRIGHTNESS: {exposureGain.toFixed(1)}x
              </label>
              <input
                type="range"
                min={0.6}
                max={2.0}
                step={0.1}
                value={exposureGain}
                onChange={(e) => setExposureGain(Number(e.target.value))}
                className="w-full accent-black"
              />
            </div>
            <div>
              <label className="block font-black uppercase mb-1">PEAK NITS: {peakNits}</label>
              <input
                type="number"
                value={peakNits}
                onChange={(e) => setPeakNits(Number(e.target.value) || 100)}
                className="brutal-input w-full font-mono"
              />
            </div>
          </div>
        )}

        {compat?.warnings?.length > 0 && (
          <div className="bg-[#ffff00] border-[3px] border-black p-3 space-y-1 text-xs font-bold">
            <div className="font-black uppercase">CATATAN KOMPATIBILITAS:</div>
            {compat.warnings.map((w: string, idx: number) => (
              <p key={idx}>⚠ {w}</p>
            ))}
          </div>
        )}

        {!currentTemplate.isCopy && hdrMode === 'sdr' && (
          <label className="flex items-center gap-2 text-xs font-black uppercase">
            <input
              type="checkbox"
              checked={confirmHdrToSdr}
              onChange={(e) => setConfirmHdrToSdr(e.target.checked)}
              className="w-4 h-4 accent-black"
            />
            <span>Saya menyetujui konversi ke SDR Rec.709 jika sumber adalah HDR</span>
          </label>
        )}

        <div className="flex flex-wrap items-center gap-3 pt-1">
          <button
            onClick={handleStart}
            disabled={!filePath.trim() || Boolean(isRunning) || compat?.blocked}
            className="brutal-button text-xs flex items-center gap-2"
          >
            <Play className="w-4 h-4" />
            Jalankan Optimasi
          </button>

          {!currentTemplate.isCopy && hdrMode === 'sdr' && activeReport?.hdr.is_hdr && (
            <button
              onClick={handlePreview}
              disabled={!filePath.trim() || previewBusy}
              className="brutal-btn-alt text-xs flex items-center gap-1.5"
            >
              <Eye className="w-4 h-4" />
              {previewBusy ? 'Membuat Preview...' : 'Preview Tone-Mapping'}
            </button>
          )}

          {isRunning && (
            <button
              onClick={() => apiClient.cancelJob(job.id)}
              className="brutal-btn-alt bg-[#ff0000] text-white text-xs flex items-center gap-1.5"
            >
              <Square className="w-3.5 h-3.5" />
              Cancel
            </button>
          )}
        </div>
      </div>

      {previewUrl && (
        <div className="brutal-panel p-4">
          <h4 className="text-xs font-black uppercase mb-2">PREVIEW FRAME TONE-MAPPING (REC.709)</h4>
          <img src={previewUrl} alt="Tone-mapping preview" className="border-[3px] border-black max-h-96" />
        </div>
      )}

      {error && (
        <div className="border-[4px] border-black bg-[#ff0000] text-white p-4 font-black text-xs flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {job && (
        <div className="brutal-panel p-5 space-y-4 bg-white">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-black uppercase">
              STATUS: {job.status} — {job.stage}
            </span>
            <span className="font-mono text-xs font-black">
              {job.progress}% {job.fps ? `• ${job.fps} fps` : ''} {job.speed ? `• ${job.speed}` : ''}
            </span>
          </div>
          <div className="h-5 bg-[#f4f3ee] border-[3px] border-black">
            <div
              className={`h-full border-r-[3px] border-black transition-all ${job.status === 'failed' ? 'bg-[#ff0000]' : 'bg-[#00ff66]'
                }`}
              style={{ width: `${job.progress}%` }}
            />
          </div>

          {job.error && <p className="text-xs font-black text-[#ff0000]">{job.error}</p>}

          {job.status === 'completed' && job.result && (
            <div className="space-y-4 pt-2">
              <div className="flex flex-wrap items-center justify-between gap-3 bg-[#00ff66] border-[3px] border-black p-3">
                <div className="text-xs font-mono font-black">
                  OUTPUT: {job.result.output_file}
                </div>
                <a
                  href={`/api/files/download?path=${encodeURIComponent(job.result.output_file)}`}
                  className="brutal-btn-alt text-xs flex items-center gap-1.5"
                >
                  <Download className="w-3.5 h-3.5" />
                  Download Output
                </a>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono border-collapse">
                  <thead>
                    <tr className="bg-[#ffff00] border-b-[3px] border-black font-black uppercase">
                      <th className="py-2 px-3 border-r-2 border-black">Parameter</th>
                      <th className="py-2 px-3 border-r-2 border-black">Before (Source)</th>
                      <th className="py-2 px-3">After (Output)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {[
                      ['File Size', formatBytes(job.result.comparison.before.file_size), formatBytes(job.result.comparison.after.file_size)],
                      ['Resolution', job.result.comparison.before.resolution, job.result.comparison.after.resolution],
                      ['FPS', String(job.result.comparison.before.fps), String(job.result.comparison.after.fps)],
                      ['Codec / Bit', `${job.result.comparison.before.codec} ${job.result.comparison.before.bit_depth}-bit`, `${job.result.comparison.after.codec} ${job.result.comparison.after.bit_depth}-bit`],
                      ['Primaries / TRC', `${job.result.comparison.before.color_primaries} / ${job.result.comparison.before.color_transfer}`, `${job.result.comparison.after.color_primaries} / ${job.result.comparison.after.color_transfer}`],
                      ['HDR Format', job.result.comparison.before.hdr_format, job.result.comparison.after.hdr_format],
                      ['DV Profile / RPU', `${job.result.comparison.before.dv_profile ?? '-'} / ${job.result.comparison.before.rpu_present ?? '-'}`, `${job.result.comparison.after.dv_profile ?? '-'} / ${job.result.comparison.after.rpu_present ?? '-'}`],
                    ].map(([label, b, a]) => (
                      <tr key={label} className="border-b-2 border-black font-bold">
                        <td className="py-2 px-3 border-r-2 border-black">{label}</td>
                        <td className="py-2 px-3 border-r-2 border-black">{b}</td>
                        <td className="py-2 px-3">{a}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
