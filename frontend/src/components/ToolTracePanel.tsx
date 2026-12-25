import React, { useState } from 'react';
import { CheckCircle2, ChevronDown, ChevronRight, Terminal, XCircle } from 'lucide-react';
import type { ToolTraceItem } from '../types';

interface Props {
  traces: ToolTraceItem[];
}

export const ToolTracePanel: React.FC<Props> = ({ traces }) => {
  const [open, setOpen] = useState(false);

  if (!traces.length) return null;

  return (
    <div className="mb-2.5 rounded-xl border border-[#E7E9EE] bg-[#FAFAFC] overflow-hidden">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="w-full flex items-center justify-between px-3 py-1.5 text-[11px] font-medium text-[#525866] hover:bg-[#F2F4F8] transition cursor-pointer"
      >
        <span className="inline-flex items-center gap-1.5">
          <Terminal className="h-3 w-3 text-[#FF5A1F]" />
          <span>
            {traces.length} step{traces.length > 1 ? 's' : ''}
          </span>
          <span className="text-[#9CA3AF]">·</span>
          <span className="text-[#6B7280] truncate max-w-[260px]">
            {traces.map((t) => t.tool.replace(/_/g, ' ')).join(' → ')}
          </span>
        </span>
        {open ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
      </button>

      {open && (
        <div className="border-t border-[#E7E9EE] divide-y divide-[#ECEEF2] bg-white">
          {traces.map((t, idx) => (
            <div key={`${t.tool}-${idx}`} className="px-3 py-2 text-[11px]">
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 font-mono font-semibold text-[#14151A]">
                  {t.ok ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                  ) : (
                    <XCircle className="h-3.5 w-3.5 text-rose-600" />
                  )}
                  {t.tool}()
                </span>
                <span className="text-[#9CA3AF] font-mono">{t.latency_ms}ms</span>
              </div>
              <div className="mt-1 text-[#4B5563]">{t.result_summary}</div>
              {Object.keys(t.arguments || {}).length > 0 && (
                <pre className="mt-1 rounded-lg bg-[#F6F7F9] px-2 py-1 text-[10px] text-[#4B5563] overflow-x-auto">
                  {JSON.stringify(t.arguments)}
                </pre>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
