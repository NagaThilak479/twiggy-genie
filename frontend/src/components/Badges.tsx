import React from 'react';
import { Flame, ShieldAlert, ShieldCheck } from 'lucide-react';

export const DietBadge: React.FC<{ vegType?: string | null; jainFriendly?: boolean | null }> = ({
  vegType,
  jainFriendly,
}) => {
  const vt = (vegType || 'unknown').toLowerCase();
  if (vt === 'veg') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700 ring-1 ring-emerald-200/70">
        <span className="h-1.5 w-1.5 rounded-full bg-emerald-600" />
        {jainFriendly ? 'Jain Veg' : 'Veg'}
      </span>
    );
  }
  if (vt === 'egg') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-amber-50 px-2 py-0.5 text-[11px] font-medium text-amber-800 ring-1 ring-amber-200/70">
        <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
        Egg
      </span>
    );
  }
  if (vt === 'nonveg') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-700 ring-1 ring-rose-200/70">
        <span className="h-1.5 w-1.5 rounded-full bg-rose-600" />
        Non-Veg
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
      Unknown
    </span>
  );
};

export const SpiceMeter: React.FC<{ level: number }> = ({ level }) => {
  if (level <= 0) {
    return <span className="text-[11px] text-[#646978]">No spice</span>;
  }
  return (
    <span className="inline-flex items-center gap-0.5" title={`Spice level ${level}/5`}>
      {[1, 2, 3, 4, 5].map((n) => (
        <Flame
          key={n}
          className={`h-3 w-3 ${n <= level ? 'fill-[#FF5A1F] text-[#FF5A1F]' : 'text-[#DDE0E6]'}`}
        />
      ))}
    </span>
  );
};

export const SafetyChip: React.FC<{ safe: boolean; label?: string }> = ({ safe, label }) =>
  safe ? (
    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
      <ShieldCheck className="h-3 w-3" />
      {label || 'Safe'}
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 rounded-full bg-rose-50 px-2 py-0.5 text-[11px] font-medium text-rose-700">
      <ShieldAlert className="h-3 w-3" />
      {label || 'Blocked'}
    </span>
  );
