import React from 'react';
import {
  CheckCircle2,
  Database,
  Film,
  HardDrive,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import type { DashboardResponse, NavSection } from '../types/api';
import { formatBytes, formatDateTime } from '../utils/format';

interface DashboardPageProps {
  data: DashboardResponse | null;
  loading: boolean;
  onRefresh: () => void;
  onNavigate: (sec: NavSection) => void;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({
  data,
  loading,
  onRefresh,
  onNavigate,
}) => {
  const engine = data?.engine;
  const stats = data?.stats;

  const BinaryRow = ({
    label,
    ok,
    version,
    note,
  }: {
    label: string;
    ok?: boolean;
    version?: string | null;
    note?: string | null;
  }) => (
    <div className="flex items-start justify-between gap-3 py-3 border-b-[3px] border-black last:border-b-0">
      <div>
        <div className="flex items-center gap-2 text-sm font-black uppercase text-black">
          {ok ? (
            <CheckCircle2 className="w-4 h-4 text-black shrink-0" />
          ) : (
            <ShieldAlert className="w-4 h-4 text-[#ff0000] shrink-0" />
          )}
          <span>{label}</span>
        </div>
        {version && <p className="text-[11px] font-mono font-bold text-neutral-700 mt-0.5 truncate max-w-md">{version}</p>}
        {!ok && note && <p className="text-[11px] font-bold text-[#ff0000] mt-0.5">{note}</p>}
      </div>
      <span
        className={`brutal-badge text-[11px] font-mono shrink-0 ${
          ok ? 'bg-[#00ff66] text-black' : 'bg-[#ff0000] text-white'
        }`}
      >
        {ok ? 'ONLINE' : 'MISSING'}
      </span>
    </div>
  );

  return (
    <div className="space-y-8">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b-[5px] border-black pb-5">
        <div>
          <h2 className="text-3xl font-black uppercase tracking-tight text-black">
            DASHBOARD LAB KUALITAS VIDEO
          </h2>
          <p className="text-sm font-bold text-neutral-700 mt-1">
            Ringkasan metrik aktual, status engine lokal, dan hasil analisis video sumber.
          </p>
        </div>
        <div className="flex items-center gap-3">
          <button onClick={() => onNavigate('analyzer')} className="brutal-button text-xs">
            + Analisis Video Baru
          </button>
          <button
            onClick={onRefresh}
            disabled={loading}
            className="brutal-btn-alt text-xs flex items-center gap-1.5"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
            Refresh
          </button>
        </div>
      </div>

      {/* Top KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
        <div className="brutal-card bg-[#ffff00]">
          <div className="flex items-center justify-between text-xs font-black uppercase">
            <span>VIDEO DIANALISIS</span>
            <Film className="w-5 h-5" />
          </div>
          <div className="text-4xl font-black mt-3 font-mono">
            {stats ? stats.analyzed_videos_count : '—'}
          </div>
          <div className="text-xs font-bold mt-2">
            Diproses (opt/patch): {stats ? stats.processed_videos_count : 0}
          </div>
        </div>

        <div className="brutal-card bg-[#00ffff]">
          <div className="flex items-center justify-between text-xs font-black uppercase">
            <span>TOTAL UKURAN ASLI</span>
            <HardDrive className="w-5 h-5" />
          </div>
          <div className="text-3xl font-black mt-3 font-mono">
            {stats ? formatBytes(stats.total_original_bytes) : '—'}
          </div>
          <div className="text-xs font-bold mt-2">Akumulasi ukuran file sumber</div>
        </div>

        <div className="brutal-card bg-[#ffffff]">
          <div className="flex items-center justify-between text-xs font-black uppercase">
            <span>TOTAL UKURAN OPTIMASI</span>
            <Sparkles className="w-5 h-5" />
          </div>
          <div className="text-2xl font-black mt-3 font-mono uppercase">
            {stats && stats.processed_videos_count > 0
              ? formatBytes(stats.total_optimized_bytes)
              : 'BELUM TERSEDIA'}
          </div>
          <div className="text-xs font-bold mt-2">
            {stats && stats.processed_videos_count > 0
              ? 'Total output optimasi selesai'
              : 'Aktif pada Phase 2'}
          </div>
        </div>

        <div className="brutal-card bg-[#00ff66]">
          <div className="flex items-center justify-between text-xs font-black uppercase">
            <span>HDR PROCESSING</span>
            <Database className="w-5 h-5" />
          </div>
          <div className="text-2xl font-black mt-3 font-mono">
            {engine
              ? engine.hdr_processing_status === 'full'
                ? 'FULL VERIFIED'
                : engine.hdr_processing_status === 'partial_no_bitstream_tools'
                ? 'PARTIAL'
                : 'UNAVAILABLE'
              : '—'}
          </div>
          <div className="text-xs font-bold mt-2">
            {engine ? `${engine.hdr_capabilities.length} kapabilitas HDR aktif` : 'Memeriksa...'}
          </div>
        </div>
      </div>

      {/* Engine Status & HDR Distribution */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="brutal-panel p-6">
          <h3 className="text-base font-black uppercase border-b-[3px] border-black pb-2 mb-3">
            STATUS ENGINE & BINARY LOKAL
          </h3>
          {engine ? (
            <div>
              <BinaryRow
                label="FFmpeg"
                ok={engine.ffmpeg.available}
                version={engine.ffmpeg.version}
                note={engine.ffmpeg.note}
              />
              <BinaryRow
                label="FFprobe"
                ok={engine.ffprobe.available}
                version={engine.ffprobe.version}
                note={engine.ffprobe.note}
              />
              <BinaryRow
                label="dovi_tool (Dolby Vision RPU)"
                ok={engine.dovi_tool.available}
                version={engine.dovi_tool.version}
                note={engine.dovi_tool.note}
              />
              <BinaryRow
                label="hdr10plus_tool (HDR10+ SEI)"
                ok={engine.hdr10plus_tool.available}
                version={engine.hdr10plus_tool.version}
                note={engine.hdr10plus_tool.note}
              />
            </div>
          ) : (
            <p className="text-xs font-bold">Memuat status engine...</p>
          )}
        </div>

        <div className="brutal-panel p-6 flex flex-col justify-between">
          <div>
            <h3 className="text-base font-black uppercase border-b-[3px] border-black pb-2 mb-4">
              DISTRIBUSI FORMAT SDR / HDR TERDETEKSI
            </h3>
            {stats && stats.hdr_distribution.length > 0 ? (
              <div className="space-y-4">
                {stats.hdr_distribution.map((row) => {
                  const pct = Math.round(
                    (row.count / Math.max(1, stats.analyzed_videos_count)) * 100
                  );
                  return (
                    <div key={row.hdr_format}>
                      <div className="flex justify-between text-xs font-black uppercase mb-1">
                        <span>{row.hdr_format}</span>
                        <span className="font-mono">
                          {row.count} VIDEO ({pct}%)
                        </span>
                      </div>
                      <div className="h-5 bg-white border-[3px] border-black">
                        <div
                          className="h-full bg-[#ff00ff] border-r-[3px] border-black"
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>
            ) : (
              <div className="border-[3px] border-dashed border-black bg-[#ffffcc] p-6 text-center">
                <p className="text-sm font-black uppercase">BELUM ADA DATA ANALISIS VIDEO.</p>
                <p className="text-xs font-bold mt-1">
                  Unggah atau analisis file MP4/MOV di menu Video Analyzer untuk melihat distribusi aktual.
                </p>
              </div>
            )}
          </div>

          <div className="mt-6 pt-4 border-t-[3px] border-black">
            <h4 className="text-xs font-black uppercase mb-2">
              STATISTIK KEBERHASILAN METODE OPTIMASI (HASIL UJI AKTUAL)
            </h4>
            {stats && stats.method_test_stats.length > 0 ? (
              <div className="space-y-2">
                {stats.method_test_stats.map((m) => (
                  <div
                    key={m.method_name}
                    className="flex items-center justify-between text-xs bg-[#00ff66] border-[3px] border-black px-3 py-2 font-bold"
                  >
                    <span>{m.method_name}</span>
                    <span className="font-mono">
                      {m.preserved_count}/{m.total_tests} PRESERVED
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-xs font-bold bg-[#ffff00] border-[3px] border-black p-3">
                <strong>BELUM TERSEDIA.</strong> Aplikasi tidak membuat statistik palsu — data akan terisi otomatis setelah pengujian aktual di TikTok Test Lab (Phase 4).
              </p>
            )}
          </div>
        </div>
      </div>

      {/* Recent Processing History */}
      <div className="brutal-panel p-6">
        <div className="flex items-center justify-between border-b-[3px] border-black pb-3 mb-4">
          <h3 className="text-base font-black uppercase">RIWAYAT PEMROSESAN TERBARU</h3>
          <button
            onClick={() => onNavigate('history')}
            className="text-xs font-black uppercase underline hover:bg-[#ffff00] px-2 py-1"
          >
            LIHAT SEMUA →
          </button>
        </div>
        {data && data.recent_history.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b-[3px] border-black bg-[#ffff00] font-black uppercase">
                  <th className="py-2.5 px-3 border-r-2 border-black">File</th>
                  <th className="py-2.5 px-3 border-r-2 border-black">Operasi</th>
                  <th className="py-2.5 px-3 border-r-2 border-black">Ukuran</th>
                  <th className="py-2.5 px-3 border-r-2 border-black">Detail</th>
                  <th className="py-2.5 px-3">Waktu</th>
                </tr>
              </thead>
              <tbody>
                {data.recent_history.slice(0, 8).map((item) => (
                  <tr key={item.id} className="border-b-2 border-black font-semibold">
                    <td className="py-2.5 px-3 border-r-2 border-black font-bold">{item.input_file}</td>
                    <td className="py-2.5 px-3 border-r-2 border-black font-mono uppercase">
                      {item.operation_type}
                    </td>
                    <td className="py-2.5 px-3 border-r-2 border-black font-mono">
                      {formatBytes(item.input_size)}
                    </td>
                    <td className="py-2.5 px-3 border-r-2 border-black">
                      {String(item.details?.hdr_format || '')}{' '}
                      {item.details?.resolution ? `• ${String(item.details.resolution)}` : ''}
                    </td>
                    <td className="py-2.5 px-3 font-mono">{formatDateTime(item.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-xs font-bold">Belum ada riwayat pemrosesan.</p>
        )}
      </div>
    </div>
  );
};
