import React from 'react';
import { Flame, ShieldAlert, ShieldCheck } from 'lucide-react';

export const DietBadge: React.FC<{ vegType?: string | null; jainFriendly?: boolean | null }> = ({
  vegType,
  jainFriendly,
}) => {
  const vt = (vegType || 'unknown').toLowerCase();
  if (vt === 'veg') {
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-md bg-emerald-50/80 px-1.5 py-0.5 text-[10px] font-bold tracking-tight text-emerald-800 ring-1 ring-emerald-200/80"
        title={jainFriendly ? 'Vegetarian · Jain Friendly' : 'Vegetarian'}
      >
        <span
          aria-hidden="true"
          className="inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-[3px] border-[1.5px] border-[#0F8A43] bg-white"
        >
          <span className="h-1.5 w-1.5 rounded-full bg-[#0F8A43]" />
        </span>
        {jainFriendly ? 'Jain Veg' : 'Veg'}
      </span>
    );
  }
  if (vt === 'egg') {
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-md bg-amber-50/80 px-1.5 py-0.5 text-[10px] font-bold tracking-tight text-amber-900 ring-1 ring-amber-200/80"
        title="Contains Egg"
      >
        <span
          aria-hidden="true"
          className="inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-[3px] border-[1.5px] border-amber-600 bg-white"
        >
          <span className="h-1.5 w-1.5 rounded-full bg-amber-600" />
        </span>
        Egg
      </span>
    );
  }
  if (vt === 'nonveg') {
    return (
      <span
        className="inline-flex items-center gap-1.5 rounded-md bg-rose-50/80 px-1.5 py-0.5 text-[10px] font-bold tracking-tight text-[#8F1D1D] ring-1 ring-rose-200/80"
        title="Non-Vegetarian"
      >
        <span
          aria-hidden="true"
          className="inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-[3px] border-[1.5px] border-[#A61B1B] bg-white"
        >
          <svg viewBox="0 0 10 10" className="h-2 w-2 fill-[#A61B1B]">
            <polygon points="5,1.2 9,8.5 1,8.5" />
          </svg>
        </span>
        Non-Veg
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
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
