import React, { useEffect, useState } from 'react';
import { Eye, RefreshCw, Trash2 } from 'lucide-react';
import { apiClient } from '../api/client';
import type { AnalysisListItem, NavSection, VideoAnalysisReport } from '../types/api';
import { formatBytes, formatDateTime } from '../utils/format';

interface HistoryPageProps {
  onOpenReport: (report: VideoAnalysisReport, target?: NavSection) => void;
}

export const HistoryPage: React.FC<HistoryPageProps> = ({ onOpenReport }) => {
  const [items, setItems] = useState<AnalysisListItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await apiClient.listAnalyses(100);
      setItems(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleOpen = async (id: string) => {
    try {
      const report = await apiClient.getAnalysis(id);
      onOpenReport(report, 'analyzer');
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await apiClient.deleteAnalysis(id);
      setItems((prev) => prev.filter((x) => x.id !== id));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-4 border-b-[5px] border-black pb-4">
        <div>
          <h2 className="text-3xl font-black uppercase">PROCESSING &amp; ANALYSIS HISTORY</h2>
          <p className="text-sm font-bold text-neutral-700 mt-1">
            Riwayat analisis video yang tersimpan di database SQLite lokal.
          </p>
        </div>
        <button
          onClick={load}
          disabled={loading}
          className="brutal-btn-alt text-xs flex items-center gap-1.5"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      {error && (
        <div className="border-[4px] border-black bg-[#ff0000] text-white p-3 text-xs font-black">
          {error}
        </div>
      )}

      <div className="brutal-panel overflow-hidden">
        {items.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="border-b-[4px] border-black bg-[#ffff00] font-black uppercase">
                  <th className="py-3 px-4 border-r-2 border-black">File</th>
                  <th className="py-3 px-4 border-r-2 border-black">Resolusi / FPS</th>
                  <th className="py-3 px-4 border-r-2 border-black">Codec / Bit</th>
                  <th className="py-3 px-4 border-r-2 border-black">HDR Format</th>
                  <th className="py-3 px-4 border-r-2 border-black">Source Hint</th>
                  <th className="py-3 px-4 border-r-2 border-black">Ukuran</th>
                  <th className="py-3 px-4 border-r-2 border-black">Waktu</th>
                  <th className="py-3 px-4 text-right">Aksi</th>
                </tr>
              </thead>
              <tbody>
                {items.map((row) => (
                  <tr key={row.id} className="border-b-2 border-black hover:bg-[#ffffcc] font-bold">
                    <td className="py-3 px-4 border-r-2 border-black font-black">{row.file_name}</td>
                    <td className="py-3 px-4 border-r-2 border-black font-mono">
                      {row.width ?? '?'}×{row.height ?? '?'} • {row.fps ?? '?'}fps
                    </td>
                    <td className="py-3 px-4 border-r-2 border-black font-mono">
                      {row.codec || '?'} • {row.bit_depth ?? '?'}-bit
                    </td>
                    <td className="py-3 px-4 border-r-2 border-black">
                      <span className="font-mono font-black">{row.hdr_format}</span>
                      <span className="block text-[10px]">{row.hdr_status}</span>
                    </td>
                    <td className="py-3 px-4 border-r-2 border-black">{row.source_hint || 'Generic'}</td>
                    <td className="py-3 px-4 border-r-2 border-black font-mono">{formatBytes(row.file_size)}</td>
                    <td className="py-3 px-4 border-r-2 border-black font-mono">{formatDateTime(row.created_at)}</td>
                    <td className="py-3 px-4 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          onClick={() => handleOpen(row.id)}
                          className="px-2.5 py-1 bg-[#00ffff] border-[2px] border-black font-black uppercase inline-flex items-center gap-1 hover:bg-[#ffff00]"
                        >
                          <Eye className="w-3 h-3" />
                          Buka
                        </button>
                        <button
                          onClick={() => handleDelete(row.id)}
                          title="Hapus catatan riwayat (tidak menghapus file video asli)"
                          className="p-1.5 bg-[#ff0000] text-white border-[2px] border-black"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="p-8 text-center text-sm font-black uppercase">
            Belum ada riwayat analisis tersimpan.
          </div>
        )}
      </div>
    </div>
  );
};
