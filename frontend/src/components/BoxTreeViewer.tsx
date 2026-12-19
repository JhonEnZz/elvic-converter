import React, { useState } from 'react';
import { ChevronDown, ChevronRight } from 'lucide-react';
import type { Mp4BoxSummary } from '../types/api';
import { formatBytes } from '../utils/format';

interface BoxNodeProps {
  box: Mp4BoxSummary;
  depth?: number;
}

const BoxNode: React.FC<BoxNodeProps> = ({ box, depth = 0 }) => {
  const [expanded, setExpanded] = useState(depth < 2);
  const hasChildren = box.children && box.children.length > 0;
  const detailKeys = Object.keys(box.details || {});

  return (
    <div className="font-mono text-xs">
      <div
        onClick={() => hasChildren && setExpanded(!expanded)}
        className={`flex items-center justify-between py-1.5 px-2 border-b border-black/20 hover:bg-[#ffff00] ${
          hasChildren ? 'cursor-pointer' : ''
        }`}
        style={{ paddingLeft: `${depth * 18 + 8}px` }}
      >
        <div className="flex items-center gap-2">
          {hasChildren ? (
            expanded ? (
              <ChevronDown className="w-3.5 h-3.5 text-black" />
            ) : (
              <ChevronRight className="w-3.5 h-3.5 text-black" />
            )
          ) : (
            <span className="w-3.5 inline-block" />
          )}
          <span className="px-1.5 py-0.5 bg-black text-[#00ffff] font-black">
            {box.box_type}
          </span>
          {detailKeys.length > 0 && (
            <span className="text-[11px] font-bold text-black truncate max-w-md">
              {JSON.stringify(box.details)}
            </span>
          )}
        </div>
        <div className="text-[11px] font-bold text-black shrink-0 ml-3">
          0x{box.offset.toString(16)} • {formatBytes(box.size)}
        </div>
      </div>
      {hasChildren && expanded && (
        <div>
          {box.children.map((child, i) => (
            <BoxNode key={`${child.box_type}-${child.offset}-${i}`} box={child} depth={depth + 1} />
          ))}
        </div>
      )}
    </div>
  );
};

export const BoxTreeViewer: React.FC<{ boxes: Mp4BoxSummary[] }> = ({ boxes }) => {
  if (!boxes || boxes.length === 0) {
    return <p className="text-xs font-bold text-black">Tidak ada struktur atom ISO BMFF.</p>;
  }
  return (
    <div className="bg-white border-[3px] border-black p-2 max-h-80 overflow-y-auto">
      {boxes.map((b, idx) => (
        <BoxNode key={`${b.box_type}-${b.offset}-${idx}`} box={b} depth={0} />
      ))}
    </div>
  );
};
