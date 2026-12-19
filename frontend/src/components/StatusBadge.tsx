import React from 'react';
import type { ColorInfo, HdrAnalysisInfo, VideoStreamInfo } from '../types/api';

interface HdrBadgeCardProps {
  hdr: HdrAnalysisInfo;
  video?: VideoStreamInfo | null;
  color?: ColorInfo | null;
}

export const HdrIndicatorBlock: React.FC<HdrBadgeCardProps> = ({ hdr, video, color }) => {
  const bg = (() => {
    if (hdr.classification_status === 'Metadata Anomaly') return 'bg-[#ff0000] text-white';
    switch (hdr.detected_format) {
      case 'Dolby Vision':
        return 'bg-[#ff00ff] text-black';
      case 'HDR10+':
        return 'bg-[#ffff00] text-black';
      case 'HDR10':
        return 'bg-[#ff9500] text-black';
      case 'HLG':
        return 'bg-[#00ffff] text-black';
      case 'SDR Rec.709':
        return 'bg-[#00ff66] text-black';
      default:
        return 'bg-[#e5e5e5] text-black';
    }
  })();

  return (
    <div className={`border-[5px] border-black shadow-[8px_8px_0_#000] p-5 ${bg}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <span className="text-[11px] font-black uppercase tracking-widest block">
            FORMAT DINAMIS TERDETEKSI
          </span>
          <div className="text-2xl font-black uppercase mt-1 flex items-center gap-3 flex-wrap">
            <span>{hdr.detected_format}</span>
            {hdr.dolby_vision.detected && hdr.dolby_vision.profile && (
              <span className="text-xs font-mono font-black px-2.5 py-1 bg-black text-white border-2 border-black">
                PROFILE {hdr.dolby_vision.profile}
              </span>
            )}
          </div>
        </div>
        <span className="text-xs font-mono font-black uppercase px-3 py-1.5 bg-white text-black border-[3px] border-black shadow-[3px_3px_0_#000]">
          STATUS: {hdr.classification_status}
        </span>
      </div>

      <p className="text-xs font-bold mt-3">{hdr.origin_assessment}</p>

      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mt-4 pt-4 border-t-[3px] border-black text-xs font-mono">
        <div className="bg-white text-black p-2.5 border-[3px] border-black">
          <span className="block text-[10px] font-black uppercase">BIT DEPTH</span>
          <span className="font-bold">{video?.bit_depth ? `${video.bit_depth}-bit` : 'Unknown'}</span>
        </div>
        <div className="bg-white text-black p-2.5 border-[3px] border-black">
          <span className="block text-[10px] font-black uppercase">PRIMARIES</span>
          <span className="font-bold">{color?.color_primaries || 'unspecified'}</span>
        </div>
        <div className="bg-white text-black p-2.5 border-[3px] border-black">
          <span className="block text-[10px] font-black uppercase">TRANSFER</span>
          <span className="font-bold">{color?.color_transfer || 'unspecified'}</span>
        </div>
        <div className="bg-white text-black p-2.5 border-[3px] border-black">
          <span className="block text-[10px] font-black uppercase">MATRIX</span>
          <span className="font-bold">{color?.color_space || 'unspecified'}</span>
        </div>
      </div>
    </div>
  );
};
