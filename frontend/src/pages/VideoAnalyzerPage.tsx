import React, { useRef, useState } from 'react';
import {
  AlertTriangle,
  Download,
  FileCode2,
  FolderOpen,
  Search,
  UploadCloud,
} from 'lucide-react';
import { apiClient } from '../api/client';
import { BoxTreeViewer } from '../components/BoxTreeViewer';
import { HdrIndicatorBlock } from '../components/StatusBadge';
import type { VideoAnalysisReport } from '../types/api';
import { formatBitrate, formatBytes, formatDuration } from '../utils/format';

interface VideoAnalyzerPageProps {
  activeReport: VideoAnalysisReport | null;
  onReportReady: (report: VideoAnalysisReport) => void;
}

const SUPPORTED_EXTS = ['.mp4', '.mov', '.m4v', '.mkv', '.webm'];

export const VideoAnalyzerPage: React.FC<VideoAnalyzerPageProps> = ({
  activeReport,
  onReportReady,
}) => {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [localPath, setLocalPath] = useState('');
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [stageText, setStageText] = useState('');
  const [workerPeek, setWorkerPeek] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const runWorkerPeek = (file: File) => {
    try {
      const worker = new Worker(new URL('../workers/hashWorker.ts', import.meta.url), {
        type: 'module',
      });
      worker.onmessage = (e) => {
        if (e.data?.ok) {
          setWorkerPeek(
            `WEBWORKER PRE-CHECK: box="${e.data.firstBox}"${
              e.data.majorBrand ? `, ftyp="${e.data.majorBrand}"` : ''
            }`
          );
        }
        worker.terminate();
      };
      worker.postMessage({ file });
    } catch {
      // Non-critical pre-check
    }
  };

  const handleFile = async (file: File) => {
    setError(null);
    const ext = file.name.slice(file.name.lastIndexOf('.')).toLowerCase();
    if (!SUPPORTED_EXTS.includes(ext)) {
      setError(`Format "${ext}" tidak didukung. Gunakan: ${SUPPORTED_EXTS.join(', ')}`);
      return;
    }

    runWorkerPeek(file);
    setBusy(true);
    setProgress(1);
    setStageText('Menyiapkan upload chunked...');
    try {
      const report = await apiClient.uploadChunkedAndAnalyze(file, (pct, stage) => {
        setProgress(pct);
        setStageText(stage);
      });
      onReportReady(report);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const handleAnalyzeLocalPath = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!localPath.trim()) return;
    setError(null);
    setBusy(true);
    setProgress(45);
    setStageText('Membaca file lokal & menjalankan FFprobe + MP4 Atom Parser...');
    try {
      const report = await apiClient.analyzeLocalPath(localPath.trim());
      setProgress(100);
      setStageText('Analisis selesai.');
      onReportReady(report);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  };

  const downloadJson = (report: VideoAnalysisReport) => {
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `tql-report-${report.id}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const v = activeReport?.video;
  const c = activeReport?.color;
  const h = activeReport?.hdr;
  const ct = activeReport?.container;

  return (
    <div className="space-y-8">
      <div className="border-b-[5px] border-black pb-4">
        <h2 className="text-3xl font-black uppercase tracking-tight">VIDEO ANALYZER</h2>
        <p className="text-sm font-bold text-neutral-700 mt-1">
          Inspeksi bitstream, struktur atom MP4/MOV, color space, dan verifikasi HDR / Dolby Vision secara lokal.
        </p>
      </div>

      {/* Upload & Local Path Panel */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            const file = e.dataTransfer.files?.[0];
            if (file && !busy) handleFile(file);
          }}
          onClick={() => !busy && fileInputRef.current?.click()}
          className={`lg:col-span-2 border-[5px] border-black shadow-[8px_8px_0_#000] p-8 flex flex-col items-center justify-center text-center cursor-pointer transition-colors ${
            dragging ? 'bg-[#00ffff]' : 'bg-[#ffff00] hover:bg-[#ffff66]'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".mp4,.mov,.m4v,.mkv,.webm"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) handleFile(file);
              e.target.value = '';
            }}
          />
          <div className="w-12 h-12 bg-black text-[#ffff00] flex items-center justify-center mb-3">
            <UploadCloud className="w-7 h-7" />
          </div>
          <p className="text-base font-black uppercase">
            DRAG &amp; DROP VIDEO KE SINI, ATAU KLIK UNTUK MEMILIH FILE
          </p>
          <p className="text-xs font-bold mt-1">
            MP4, MOV, M4V, MKV, WEBM • CHUNKED UPLOAD HEMAT RAM UNTUK FILE 4K BESAR
          </p>
          {workerPeek && (
            <p className="text-xs font-mono font-black bg-black text-[#00ff66] px-2 py-1 mt-3">
              {workerPeek}
            </p>
          )}
        </div>

        <form
          onSubmit={handleAnalyzeLocalPath}
          className="brutal-panel p-5 flex flex-col justify-between bg-white"
        >
          <div>
            <div className="flex items-center gap-2 text-sm font-black uppercase">
              <FolderOpen className="w-4 h-4" />
              <span>ANALISIS PATH LOKAL</span>
            </div>
            <p className="text-xs font-bold text-neutral-700 mt-1">
              Untuk file iPhone/Drone multi-GB di disk Windows tanpa menyalin ulang.
            </p>
            <input
              type="text"
              value={localPath}
              onChange={(e) => setLocalPath(e.target.value)}
              placeholder="Contoh: D:\Footage\DJI_0012.MP4"
              className="brutal-input mt-3 w-full text-xs font-mono"
            />
          </div>
          <button
            type="submit"
            disabled={busy || !localPath.trim()}
            className="brutal-button mt-4 w-full text-xs flex items-center justify-center gap-1.5"
          >
            <Search className="w-4 h-4" />
            Analisis Dari Disk
          </button>
        </form>
      </div>

      {busy && (
        <div className="brutal-panel bg-[#00ffff] p-4">
          <div className="flex items-center justify-between text-xs font-black uppercase mb-2">
            <span>{stageText}</span>
            <span className="font-mono">{progress}%</span>
          </div>
          <div className="h-5 bg-white border-[3px] border-black">
            <div
              className="h-full bg-[#ff0000] border-r-[3px] border-black transition-all duration-300"
              style={{ width: `${progress}%` }}
            />
          </div>
        </div>
      )}

      {error && (
        <div className="border-[4px] border-black bg-[#ff0000] text-white p-4 shadow-[6px_6px_0_#000] flex items-start gap-2.5 text-sm font-black">
          <AlertTriangle className="w-5 h-5 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* Analysis Result Report */}
      {activeReport && h && ct && (
        <div className="space-y-6">
          <div className="brutal-panel p-5 flex flex-wrap items-center justify-between gap-4 bg-white">
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="text-lg font-black uppercase">{activeReport.file_name}</h3>
                <span className="brutal-badge text-[11px] font-mono bg-[#ffff00]">
                  {activeReport.source_classification.device_hint} (
                  {activeReport.source_classification.confidence})
                </span>
              </div>
              <p className="text-xs font-mono font-bold text-neutral-700 mt-1">
                SIZE: {formatBytes(activeReport.file_size_bytes)} • SHA-256:{' '}
                {activeReport.sha256.slice(0, 16)}...
              </p>
            </div>
            <div className="flex items-center gap-3">
              <a
                href={`/api/analyzer/analyses/${activeReport.id}/report.md`}
                className="brutal-btn-alt text-xs flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" />
                Report .MD
              </a>
              <button
                onClick={() => downloadJson(activeReport)}
                className="brutal-btn-alt text-xs flex items-center gap-1.5 bg-[#00ffff]"
              >
                <FileCode2 className="w-3.5 h-3.5" />
                Report .JSON
              </button>
            </div>
          </div>

          <HdrIndicatorBlock hdr={h} video={v} color={c} />

          {(h.evidence.length > 0 || h.warnings.length > 0) && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="brutal-panel p-5">
                <h4 className="text-xs font-black uppercase border-b-[3px] border-black pb-2 mb-3">
                  BUKTI VERIFIKASI HDR / BITSTREAM
                </h4>
                <ul className="space-y-1.5 text-xs font-semibold list-disc pl-4">
                  {h.evidence.map((ev, i) => (
                    <li key={i}>{ev}</li>
                  ))}
                  {h.dolby_vision.evidence.map((ev, i) => (
                    <li key={`dv-${i}`}>{ev}</li>
                  ))}
                </ul>
              </div>
              <div className="brutal-panel p-5 bg-[#ffffcc]">
                <h4 className="text-xs font-black uppercase border-b-[3px] border-black pb-2 mb-3">
                  PERINGATAN &amp; REKOMENDASI TEKNIS
                </h4>
                <ul className="space-y-1.5 text-xs font-bold">
                  {h.warnings.map((w, i) => (
                    <li key={`w-${i}`} className="text-[#ff0000]">
                      ⚠ {w}
                    </li>
                  ))}
                  {activeReport.recommendations.map((r, i) => (
                    <li key={`r-${i}`}>• {r}</li>
                  ))}
                </ul>
              </div>
            </div>
          )}

          {/* Video, Color, Audio Grid */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="brutal-panel p-5">
              <h4 className="text-sm font-black uppercase border-b-[3px] border-black pb-2 mb-3">
                VIDEO STREAM
              </h4>
              {v ? (
                <dl className="space-y-1 text-xs">
                  <Row label="Resolution" val={`${v.width} × ${v.height} (${v.aspect_ratio})`} />
                  <Row label="Orientation / 4K" val={`${v.orientation} • ${v.is_4k_uhd ? '4K UHD' : 'Non-4K'}`} />
                  <Row label="FPS / Avg FPS" val={`${v.fps ?? 'N/A'} / ${v.average_fps ?? 'N/A'} fps`} />
                  <Row label="Frame Rate Mode" val={v.frame_rate_mode} />
                  <Row label="Codec" val={`${v.codec_name} (${v.codec_tag_string || 'N/A'})`} />
                  <Row label="Profile / Level" val={`${v.codec_profile || 'N/A'} / L${v.codec_level || 'N/A'}`} />
                  <Row label="Bitrate" val={formatBitrate(v.bitrate_bps)} />
                  <Row label="Pixel Format" val={v.pixel_format || 'N/A'} />
                  <Row label="Chroma / Bit Depth" val={`${v.chroma_subsampling || 'N/A'} • ${v.bit_depth ?? '?'} bit`} />
                  <Row label="Duration / Frames" val={`${formatDuration(v.duration_sec)} • ${v.frame_count ?? 'N/A'}`} />
                  <Row
                    label="GOP Structure"
                    val={
                      v.gop_avg_frames
                        ? `Avg ${v.gop_avg_frames} fr (min ${v.gop_min_frames}, max ${v.gop_max_frames})`
                        : `${v.gop_keyframe_count ?? 0} keyframes di sampel`
                    }
                  />
                  <Row label="Keyframe Interval" val={v.keyframe_interval_sec ? `${v.keyframe_interval_sec}s` : 'N/A'} />
                </dl>
              ) : (
                <p className="text-xs font-bold">Tidak ada video stream.</p>
              )}
            </div>

            <div className="brutal-panel p-5">
              <h4 className="text-sm font-black uppercase border-b-[3px] border-black pb-2 mb-3">
                COLOR &amp; MASTERING METADATA
              </h4>
              {c ? (
                <dl className="space-y-1 text-xs">
                  <Row label="Color Primaries" val={c.color_primaries || 'unspecified'} />
                  <Row label="Transfer Char." val={c.color_transfer || 'unspecified'} />
                  <Row label="Matrix (Color Space)" val={c.color_space || 'unspecified'} />
                  <Row label="Color Range" val={c.color_range || 'unspecified'} />
                  <Row label="Chroma Location" val={c.chroma_location || 'unspecified'} />
                  <Row label="MaxCLL / MaxFALL" val={`${c.max_cll ?? 'N/A'} / ${c.max_fall ?? 'N/A'} nits`} />
                  <Row
                    label="Mastering Display"
                    val={c.mastering_display_metadata ? 'Tersedia (MDCV)' : 'Tidak ada'}
                  />
                  <Row
                    label="Side Data Types"
                    val={c.side_data_types.length > 0 ? c.side_data_types.join(', ') : 'None'}
                  />
                </dl>
              ) : (
                <p className="text-xs font-bold">Tidak ada data warna.</p>
              )}

              {h.dolby_vision.detected && (
                <div className="mt-4 pt-3 border-t-[3px] border-black bg-[#ff00ff] p-3">
                  <h5 className="text-xs font-black uppercase mb-2">DOLBY VISION DETAILS</h5>
                  <dl className="space-y-1 text-xs">
                    <Row label="Profile / Level" val={`${h.dolby_vision.profile || '?'} / ${h.dolby_vision.level || '?'}`} />
                    <Row label="RPU Present" val={String(h.dolby_vision.rpu_present)} />
                    <Row label="BL / EL Present" val={`${h.dolby_vision.bl_present} / ${h.dolby_vision.el_present}`} />
                    <Row
                      label="BL Compatibility"
                      val={h.dolby_vision.bl_signal_compatibility_label || 'N/A'}
                    />
                  </dl>
                </div>
              )}
            </div>

            <div className="brutal-panel p-5">
              <h4 className="text-sm font-black uppercase border-b-[3px] border-black pb-2 mb-3">
                AUDIO STREAMS ({activeReport.audio_stream_count})
              </h4>
              {activeReport.audio_streams.length > 0 ? (
                <div className="space-y-3">
                  {activeReport.audio_streams.map((a) => (
                    <div
                      key={a.stream_index}
                      className="bg-[#f4f3ee] border-[3px] border-black p-3 text-xs space-y-1"
                    >
                      <div className="font-mono font-black uppercase bg-black text-[#00ff66] inline-block px-2 py-0.5">
                        STREAM #{a.stream_index}
                      </div>
                      <Row label="Codec" val={a.codec_name || 'N/A'} />
                      <Row label="Bitrate" val={formatBitrate(a.bitrate_bps)} />
                      <Row label="Sample Rate" val={a.sample_rate_hz ? `${a.sample_rate_hz} Hz` : 'N/A'} />
                      <Row
                        label="Channels"
                        val={`${a.channels ?? '?'} ch (${a.channel_layout || 'unknown'})`}
                      />
                      <Row label="Duration" val={formatDuration(a.duration_sec)} />
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs font-bold">Tidak ada audio stream.</p>
              )}
            </div>
          </div>

          {/* Container & MP4 Atom Structure */}
          <div className="brutal-panel p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b-[3px] border-black pb-2">
              <h4 className="text-base font-black uppercase">
                CONTAINER &amp; STRUKTUR ATOM MP4/MOV
              </h4>
              <span className="text-xs font-mono font-bold">
                {ct.format_long_name || ct.format_name}
              </span>
            </div>

            {ct.is_isobmff ? (
              <>
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs font-mono">
                  <div className="bg-[#ffff00] border-[3px] border-black p-3">
                    <span className="block text-[10px] font-black uppercase">FTYP MAJOR BRAND</span>
                    <span className="font-black text-sm">{ct.ftyp_major_brand || 'N/A'}</span>
                  </div>
                  <div
                    className={`border-[3px] border-black p-3 ${
                      ct.fast_start ? 'bg-[#00ff66]' : 'bg-[#ff9500]'
                    }`}
                  >
                    <span className="block text-[10px] font-black uppercase">
                      FAST START (MOOV &lt; MDAT)
                    </span>
                    <span className="font-black text-sm">
                      {ct.fast_start === true ? 'YES' : ct.fast_start === false ? 'NO' : 'N/A'}
                    </span>
                  </div>
                  <div className="bg-[#00ffff] border-[3px] border-black p-3">
                    <span className="block text-[10px] font-black uppercase">MOOV / MDAT OFFSET</span>
                    <span className="font-black text-sm">
                      {ct.moov_offset ?? '?'} / {ct.mdat_offset ?? '?'}
                    </span>
                  </div>
                  <div className="bg-white border-[3px] border-black p-3">
                    <span className="block text-[10px] font-black uppercase">TRACKS / TIMESCALE</span>
                    <span className="font-black text-sm">
                      {ct.track_count} tracks • {ct.timing_timescale ?? '?'} Hz
                    </span>
                  </div>
                </div>

                {ct.tracks.length > 0 && (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs font-mono border-collapse">
                      <thead>
                        <tr className="border-b-[3px] border-black bg-[#ffff00] font-black uppercase">
                          <th className="py-2 px-3 border-r-2 border-black">Track</th>
                          <th className="py-2 px-3 border-r-2 border-black">Handler</th>
                          <th className="py-2 px-3 border-r-2 border-black">Sample Boxes</th>
                          <th className="py-2 px-3 border-r-2 border-black">stsz</th>
                          <th className="py-2 px-3 border-r-2 border-black">stss</th>
                          <th className="py-2 px-3">tref</th>
                        </tr>
                      </thead>
                      <tbody>
                        {ct.tracks.map((t, idx) => (
                          <tr key={idx} className="border-b-2 border-black font-bold">
                            <td className="py-2 px-3 border-r-2 border-black">#{t.track_id ?? idx + 1}</td>
                            <td className="py-2 px-3 border-r-2 border-black">
                              {t.handler_type} {t.handler_name ? `(${t.handler_name})` : ''}
                            </td>
                            <td className="py-2 px-3 border-r-2 border-black">{t.codec_boxes.join(', ') || '-'}</td>
                            <td className="py-2 px-3 border-r-2 border-black">{t.stsz_sample_count ?? '-'}</td>
                            <td className="py-2 px-3 border-r-2 border-black">{t.stss_sync_sample_count ?? '-'}</td>
                            <td className="py-2 px-3">{t.tref_types.join(', ') || '-'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                <div>
                  <h5 className="text-xs font-black uppercase mb-2">HIERARKI ATOM / BOX MP4</h5>
                  <BoxTreeViewer boxes={ct.top_level_boxes} />
                </div>
              </>
            ) : (
              <p className="text-xs font-bold">
                {ct.parse_warnings.join(' ') || 'Bukan file MP4/MOV ISO BMFF.'}
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
};

const Row: React.FC<{ label: string; val: string }> = ({ label, val }) => (
  <div className="flex justify-between gap-3 py-1.5 border-b border-black/25 last:border-b-0">
    <dt className="font-bold text-neutral-700 shrink-0">{label}</dt>
    <dd className="font-mono font-bold text-black text-right break-all">{val}</dd>
  </div>
);
