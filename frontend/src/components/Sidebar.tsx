import React from 'react';
import {
  Activity,
  Box,
  Cpu,
  FlaskConical,
  History,
  Layers,
  ScanSearch,
  Settings,
  Sparkles,
  Sun,
} from 'lucide-react';
import type { NavSection } from '../types/api';

interface SidebarProps {
  active: NavSection;
  onSelect: (section: NavSection) => void;
  engineStatus: string;
}

interface NavItem {
  id: NavSection;
  label: string;
  icon: React.ReactNode;
  phaseBadge?: string;
}

const NAV_ITEMS: NavItem[] = [
  { id: 'dashboard', label: 'Dashboard', icon: <Activity className="w-4 h-4" /> },
  { id: 'analyzer', label: 'Video Analyzer', icon: <ScanSearch className="w-4 h-4" /> },
  { id: 'hdr', label: 'HDR & Dolby Vision', icon: <Sun className="w-4 h-4" /> },
  { id: 'optimizer', label: 'Video Optimizer', icon: <Sparkles className="w-4 h-4" /> },
  { id: 'patcher', label: 'MP4 Patcher', icon: <Box className="w-4 h-4" /> },
  { id: 'testlab', label: 'TikTok Test Lab', icon: <FlaskConical className="w-4 h-4" /> },
  { id: 'batch', label: 'Batch Processing', icon: <Layers className="w-4 h-4" /> },
  { id: 'history', label: 'Processing History', icon: <History className="w-4 h-4" /> },
  { id: 'settings', label: 'Settings', icon: <Settings className="w-4 h-4" /> },
];

export const Sidebar: React.FC<SidebarProps> = ({ active, onSelect, engineStatus }) => {
  return (
    <aside className="w-72 shrink-0 bg-[#ffffff] border-r-[5px] border-black flex flex-col justify-between min-h-screen">
      <div>
        <div className="px-5 py-5 border-b-[5px] border-black bg-[#ffff00]">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 bg-black text-[#ffff00] flex items-center justify-center border-[3px] border-black">
              <Cpu className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-base font-black tracking-tight text-black uppercase leading-none">
                TIKTOK QUALITY LAB
              </h1>
              <p className="text-[11px] font-mono font-bold text-black mt-1 uppercase">
                FULL SUITE // LOCAL ENGINE
              </p>
            </div>
          </div>
        </div>

        <nav className="p-3 space-y-2">
          {NAV_ITEMS.map((item) => {
            const isActive = active === item.id;
            return (
              <button
                key={item.id}
                onClick={() => onSelect(item.id)}
                className={`w-full flex items-center justify-between px-3 py-2.5 text-xs font-black uppercase tracking-wide border-[3px] border-black transition-all ${
                  isActive
                    ? 'bg-[#00ffff] text-black shadow-[4px_4px_0_#000] translate-x-[-1px] translate-y-[-1px]'
                    : 'bg-white text-black hover:bg-[#ffff00] hover:shadow-[3px_3px_0_#000]'
                }`}
              >
                <span className="flex items-center gap-2.5">
                  {item.icon}
                  <span>{item.label}</span>
                </span>
                {item.phaseBadge && (
                  <span className="text-[10px] px-1.5 py-0.5 bg-black text-white font-mono">
                    {item.phaseBadge}
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="p-4 border-t-[5px] border-black bg-[#000000] text-white space-y-2">
        <div className="flex items-center justify-between text-xs font-black uppercase">
          <span>ENGINE LOKAL</span>
          <span
            className={`px-2 py-0.5 border-2 border-white font-mono ${
              engineStatus === 'ready' ? 'bg-[#00ff66] text-black' : 'bg-[#ff0000] text-white'
            }`}
          >
            {engineStatus.toUpperCase()}
          </span>
        </div>
        <p className="text-[11px] font-mono text-neutral-300 leading-snug">
          100% LOKAL DI LOCALHOST. ZERO UPLOAD KE SERVER EKSTERNAL.
        </p>
      </div>
    </aside>
  );
};
