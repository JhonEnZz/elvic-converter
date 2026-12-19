import React from 'react';
import { Lock } from 'lucide-react';

interface RoadmapModulePageProps {
  title: string;
  phase: string;
  summary: string;
  plannedItems: string[];
}

export const RoadmapModulePage: React.FC<RoadmapModulePageProps> = ({
  title,
  phase,
  summary,
  plannedItems,
}) => {
  return (
    <div className="space-y-6 w-full max-w-5xl">
      <div className="flex items-center justify-between gap-3 border-b-[5px] border-black pb-4">
        <div>
          <h2 className="text-3xl font-black uppercase">{title}</h2>
          <p className="text-sm font-bold text-neutral-700 mt-1">{summary}</p>
        </div>
        <span className="brutal-badge bg-black text-[#ffff00] text-xs font-mono">{phase}</span>
      </div>

      <div className="brutal-card bg-[#ffff00] space-y-4">
        <div className="flex items-center gap-2 text-sm font-black uppercase">
          <Lock className="w-5 h-5" />
          <span>MODUL DIJADWALKAN PADA {phase} (TANPA TOMBOL SIMULASI PALSU)</span>
        </div>
        <p className="text-xs font-bold leading-relaxed">
          Aplikasi saat ini berjalan pada <strong>Phase 1 (Project Setup, Dashboard &amp; Video/HDR Analyzer)</strong>. Modul ini akan diaktifkan pada fase berikutnya.
        </p>
        <div className="bg-white border-[3px] border-black p-4">
          <h3 className="text-xs font-black uppercase mb-2">RUANG LINGKUP TEKNIS {phase}</h3>
          <ul className="space-y-1.5 text-xs font-bold list-disc pl-5">
            {plannedItems.map((item, idx) => (
              <li key={idx}>{item}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
};
