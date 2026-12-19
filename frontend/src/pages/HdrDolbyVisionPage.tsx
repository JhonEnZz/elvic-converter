import React from 'react';
import { AlertCircle, CheckCircle2, Info, ShieldCheck } from 'lucide-react';
import { HdrIndicatorBlock } from '../components/StatusBadge';
import type { NavSection, VideoAnalysisReport } from '../types/api';

interface HdrDolbyVisionPageProps {
  activeReport: VideoAnalysisReport | null;
  onNavigate: (sec: NavSection) => void;
}

const PROCESSING_MODES = [
  {
    name: '1. Original HDR Preservation',
    desc: 'Mempertahankan stream video asli tanpa re-encode (stream copy / remux bila perlu).',
    phase: 'Phase 2',
  },
  {
    name: '2. Dolby Vision Preservation',
    desc: 'Menjaga profil Dolby Vision dan RPU NALU; memblokir proses diam-diam yang menghapus RPU.',
    phase: 'Phase 2',
  },
  {
    name: '3. HDR10 Preservation',
    desc: 'Mempertahankan 10-bit, BT.2020, PQ (smpte2084), MDCV & MaxCLL/MaxFALL.',
    phase: 'Phase 2',
  },
  {
    name: '4. HDR10+ Preservation',
    desc: 'Memeriksa & menjaga dynamic metadata SMPTE ST 2094-40 sebelum dan sesudah proses.',
    phase: 'Phase 2',
  },
  {
    name: '5. HLG Preservation',
    desc: 'Mempertahankan BT.2020 & ARIB STD-B67 tanpa konversi diam-diam ke PQ atau SDR.',
    phase: 'Phase 2',
  },
  {
    name: '6. HDR to SDR Conversion',
    desc: 'Tone mapping terkalibrasi ke Rec.709 dengan preview dan validasi (bukan sekadar ubah flag).',
    phase: 'Phase 2',
  },
  {
    name: '7. HDR10 Conversion',
    desc: 'Konversi terkelola bila sumber mendukung; tidak pernah melabeli output sebagai Dolby Vision.',
    phase: 'Phase 2',
  },
];

export const HdrDolbyVisionPage: React.FC<HdrDolbyVisionPageProps> = ({
  activeReport,
  onNavigate,
}) => {
  if (!activeReport) {
    return (
      <div className="space-y-6">
        <div className="border-b-[5px] border-black pb-4">
          <h2 className="text-3xl font-black uppercase">HDR &amp; DOLBY VISION INSPECTOR</h2>
          <p className="text-sm font-bold text-neutral-700 mt-1">
            Inspeksi mendalam HDR10, HDR10+, HLG, dan Dolby Vision berdasarkan bitstream &amp; metadata aktual.
          </p>
        </div>
        <div className="brutal-card bg-[#ffff00] text-center p-10">
          <Info className="w-10 h-10 mx-auto mb-3" />
          <p className="text-base font-black uppercase">BELUM ADA VIDEO YANG DIPILIH.</p>
          <p className="text-xs font-bold mt-1">
            Analisis video terlebih dahulu di Video Analyzer atau pilih dari Processing History.
          </p>
          <button onClick={() => onNavigate('analyzer')} className="brutal-button mt-5 text-xs">
            Buka Video Analyzer
          </button>
        </div>
      </div>
    );
  }

  const { hdr, video, color } = activeReport;
  const dv = hdr.dolby_vision;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 border-b-[5px] border-black pb-4">
        <div>
          <h2 className="text-3xl font-black uppercase">HDR &amp; DOLBY VISION INSPECTOR</h2>
          <p className="text-sm font-mono font-bold mt-1">FILE AKTIF: {activeReport.file_name}</p>
        </div>
        <div className="flex items-center gap-3">
          <span className="brutal-badge bg-[#00ff66] text-xs font-mono">
            INSPECTION ACTIVE
          </span>
          <button
            onClick={() => onNavigate('optimizer')}
            className="brutal-button text-xs"
          >
            BUKA VIDEO OPTIMIZER →
          </button>
        </div>
      </div>

      <HdrIndicatorBlock hdr={hdr} video={video} color={color} />

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="brutal-panel p-5 space-y-4">
          <div className="flex items-center gap-2 text-sm font-black uppercase border-b-[3px] border-black pb-2">
            <ShieldCheck className="w-4 h-4" />
            <span>INSPEKSI METADATA WARNA &amp; BITSTREAM</span>
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs font-mono">
            <div className="p-2.5 bg-[#f4f3ee] border-[3px] border-black">
              <span className="text-[10px] font-black uppercase block">Color Primaries</span>
              <span className="font-bold">{color?.color_primaries || 'unspecified'}</span>
            </div>
            <div className="p-2.5 bg-[#f4f3ee] border-[3px] border-black">
              <span className="text-[10px] font-black uppercase block">Transfer Function</span>
              <span className="font-bold">{color?.color_transfer || 'unspecified'}</span>
            </div>
            <div className="p-2.5 bg-[#f4f3ee] border-[3px] border-black">
              <span className="text-[10px] font-black uppercase block">Matrix Coefficients</span>
              <span className="font-bold">{color?.color_space || 'unspecified'}</span>
            </div>
            <div className="p-2.5 bg-[#f4f3ee] border-[3px] border-black">
              <span className="text-[10px] font-black uppercase block">Bit Depth / Subsampling</span>
              <span className="font-bold">
                {video?.bit_depth ?? '?'}-bit / {video?.chroma_subsampling || '?'}
              </span>
            </div>
            <div className="p-2.5 bg-[#f4f3ee] border-[3px] border-black">
              <span className="text-[10px] font-black uppercase block">MaxCLL / MaxFALL</span>
              <span className="font-bold">
                {color?.max_cll ?? 'N/A'} / {color?.max_fall ?? 'N/A'}
              </span>
            </div>
            <div className="p-2.5 bg-[#f4f3ee] border-[3px] border-black">
              <span className="text-[10px] font-black uppercase block">HDR10+ Dynamic Meta</span>
              <span className="font-bold">
                {hdr.hdr10_plus_metadata_present ? 'TERDETEKSI' : 'TIDAK ADA'}
              </span>
            </div>
          </div>

          {color?.mastering_display_metadata && (
            <div className="p-3 bg-black text-[#00ff66] border-[3px] border-black text-[11px] font-mono overflow-x-auto">
              <div className="text-[#ffff00] font-bold mb-1">MASTERING DISPLAY (MDCV):</div>
              <pre>{JSON.stringify(color.mastering_display_metadata, null, 2)}</pre>
            </div>
          )}
        </div>

        <div className="brutal-panel p-5 space-y-4">
          <div className="flex items-center justify-between border-b-[3px] border-black pb-2">
            <span className="text-sm font-black uppercase">STATUS DOLBY VISION</span>
            <span
              className={`brutal-badge text-[11px] font-mono ${
                dv.detected ? 'bg-[#ff00ff] text-black' : 'bg-[#e5e5e5] text-black'
              }`}
            >
              {dv.detected ? `DETECTED (P${dv.profile || '?'})` : 'NOT DOLBY VISION'}
            </span>
          </div>

          {dv.detected ? (
            <div className="space-y-3 text-xs font-bold">
              <div className="flex items-center gap-2">
                {dv.verified_by_bitstream ? (
                  <CheckCircle2 className="w-4 h-4" />
                ) : (
                  <AlertCircle className="w-4 h-4 text-[#ff0000]" />
                )}
                <span>
                  {dv.verified_by_bitstream
                    ? `RPU Bitstream Terverifikasi (${dv.rpu_nalu_count_sampled ?? '?'} frame sampel)`
                    : 'Hanya penanda container/side_data; RPU bitstream belum terverifikasi'}
                </span>
              </div>
              <div className="bg-[#ffff00] border-[3px] border-black p-3 space-y-1 font-mono">
                <div>Profile: {dv.profile || 'Unknown'} | Level: {dv.level || 'Unknown'}</div>
                <div>Container Atom: {dv.container_box_found || 'N/A'}</div>
                <div>
                  BL: {String(dv.bl_present)} | EL: {String(dv.el_present)} | RPU: {String(dv.rpu_present)}
                </div>
                <div>Kompatibilitas: {dv.bl_signal_compatibility_label || 'Unknown'}</div>
              </div>
              {dv.compatibility_notes.map((n, i) => (
                <p key={i}>• {n}</p>
              ))}
            </div>
          ) : (
            <p className="text-xs font-bold leading-relaxed">
              Tidak ditemukan atom <code className="bg-black text-white px-1">dvcC/dvvC/dvwC</code>,
              DOVI configuration record, maupun RPU NALUs. Aplikasi tidak akan memaksakan klaim Dolby
              Vision pada video non-Dolby Vision.
            </p>
          )}

          {hdr.warnings.length > 0 && (
            <div className="bg-[#ff0000] text-white border-[3px] border-black p-3 space-y-1">
              <div className="text-xs font-black uppercase">PERINGATAN KOMPATIBILITAS</div>
              {hdr.warnings.map((w, i) => (
                <p key={i} className="text-xs font-bold">
                  • {w}
                </p>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="brutal-panel p-6">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b-[3px] border-black pb-2 mb-4">
          <h3 className="text-base font-black uppercase">
            MODE PRESERVASI &amp; KONVERSI HDR (JALANKAN DI MENU VIDEO OPTIMIZER)
          </h3>
          <button
            onClick={() => onNavigate('optimizer')}
            className="brutal-btn-alt text-xs"
          >
            PILIH PRESET DI VIDEO OPTIMIZER →
          </button>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {PROCESSING_MODES.map((m) => (
            <button
              key={m.name}
              onClick={() => onNavigate('optimizer')}
              className="text-left bg-[#f4f3ee] hover:bg-[#ffff00] border-[3px] border-black p-3 shadow-[4px_4px_0_#000] transition-colors"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-black uppercase">{m.name}</span>
                <span className="text-[10px] font-mono font-black px-1.5 py-0.5 bg-[#00ff66] text-black border border-black">
                  AKTIF
                </span>
              </div>
              <p className="text-[11px] font-bold mt-2 leading-relaxed">{m.desc}</p>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
};
