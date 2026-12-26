import React, { useMemo, useState } from 'react';
import { CheckCircle2, ChevronDown, ChevronRight, ShieldCheck, Sparkles, XCircle } from 'lucide-react';
import type { ToolTraceItem } from '../types';

interface Props {
  traces: ToolTraceItem[];
  streaming?: boolean;
  activeStatus?: string;
}

export function formatActiveToolStatus(toolName: string): string {
  switch (toolName) {
    case 'search_restaurants':
      return 'Finding top spots near you...';
    case 'get_menu':
      return 'Scanning menus & allergen safety...';
    case 'add_to_cart':
      return 'Updating your cart...';
    case 'view_cart':
      return 'Reviewing your cart...';
    case 'preview_order':
      return 'Double-checking price & safety guardrails...';
    case 'place_order':
      return 'Confirming your order...';
    case 'track_order':
      return 'Checking live delivery status...';
    case 'cancel_order':
      return 'Cancelling your order...';
    default:
      return 'Working on your request...';
  }
}

function getCollapsedSummary(traces: ToolTraceItem[]): { label: string; isSafety: boolean } {
  const hasOk = (name: string) => traces.some((t) => t.tool === name && t.ok);
  if (hasOk('place_order')) return { label: 'Order placed & confirmed', isSafety: true };
  if (hasOk('cancel_order')) return { label: 'Order cancellation updated', isSafety: false };
  if (hasOk('preview_order')) return { label: 'Checked safety & prepared order summary', isSafety: true };
  if (hasOk('add_to_cart')) return { label: 'Added safe picks to your cart', isSafety: false };
  if (hasOk('track_order')) return { label: 'Checked live delivery status', isSafety: false };
  if (traces.every((t) => t.tool === 'view_cart')) return { label: 'Reviewed your cart', isSafety: false };
  if (hasOk('get_menu')) return { label: 'Checked menus & allergen safety', isSafety: true };
  if (traces.some((t) => t.tool === 'search_restaurants')) {
    return { label: 'Personalized menu picks for your profile', isSafety: false };
  }
  return { label: 'Checked options for your profile', isSafety: false };
}

function getFriendlyStepLabel(t: ToolTraceItem): string {
  const city = typeof t.arguments?.city === 'string' && t.arguments.city.trim() ? t.arguments.city.trim() : '';
  switch (t.tool) {
    case 'search_restaurants':
      return city ? `Searched ${city} kitchens` : 'Searched nearby kitchens';
    case 'get_menu':
      return 'Checked menu & filtered allergens';
    case 'add_to_cart':
      return 'Updated your cart';
    case 'view_cart':
      return 'Reviewed cart & safety checks';
    case 'preview_order':
      return 'Verified totals & safety guardrails';
    case 'place_order':
      return 'Placed & confirmed order';
    case 'track_order':
      return 'Checked live delivery status';
    case 'cancel_order':
      return 'Processed order cancellation';
    default:
      return 'Completed check';
  }
}

function getFriendlyDetail(t: ToolTraceItem): string {
  if (!t.ok) {
    // Strip internal error-code prefixes like "Blocked/Error (some_code): "
    return t.result_summary.replace(/^Blocked\/Error\s*\([^)]+\):\s*/i, '').trim() || 'Could not complete this step.';
  }
  return t.result_summary;
}

export const ToolTracePanel: React.FC<Props> = ({ traces, streaming = false, activeStatus }) => {
  const [open, setOpen] = useState(false);

  const dedupedSteps = useMemo(() => {
    const out: ToolTraceItem[] = [];
    for (const item of traces) {
      const prev = out[out.length - 1];
      if (prev && prev.tool === item.tool) {
        // Collapse consecutive identical tool steps, keeping the latest outcome
        out[out.length - 1] = item;
      } else {
        out.push(item);
      }
    }
    return out;
  }, [traces]);

  if (!traces.length && !activeStatus) return null;

  const summary = getCollapsedSummary(traces);
  const displayLabel = streaming && activeStatus ? activeStatus : summary.label;
  const Icon = summary.isSafety && !(streaming && activeStatus) ? ShieldCheck : Sparkles;

  return (
    <div className="mb-2.5 rounded-xl border border-[#ECE4D8] bg-[#FFFBF5] overflow-hidden">
      <button
        type="button"
        onClick={() => dedupedSteps.length > 0 && setOpen((o) => !o)}
        className={`w-full flex items-center justify-between px-3 py-1.5 text-[11px] font-medium text-[#14151A] transition ${
          dedupedSteps.length > 0 ? 'hover:bg-[#FFF2EC] cursor-pointer' : 'cursor-default'
        }`}
      >
        <span className="inline-flex items-center gap-1.5 min-w-0">
          <Icon className={`h-3.5 w-3.5 shrink-0 ${summary.isSafety && !(streaming && activeStatus) ? 'text-emerald-600' : 'text-[#FF5A1F]'} ${streaming && activeStatus ? 'animate-pulse' : ''}`} />
          <span className="truncate">{displayLabel}</span>
        </span>
        {dedupedSteps.length > 0 &&
          (open ? <ChevronDown className="h-3.5 w-3.5 shrink-0" /> : <ChevronRight className="h-3.5 w-3.5 shrink-0" />)}
      </button>

      {open && dedupedSteps.length > 0 && (
        <div className="border-t border-[#EDE6DC] divide-y divide-[#F0EAE1] bg-white">
          {dedupedSteps.map((t, idx) => (
            <div key={`${t.tool}-${idx}`} className="px-3 py-2 text-[11px]">
              <div className="flex items-center gap-1.5 font-semibold text-[#14151A]">
                {t.ok ? (
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                ) : (
                  <XCircle className="h-3.5 w-3.5 shrink-0 text-amber-600" />
                )}
                <span>{getFriendlyStepLabel(t)}</span>
              </div>
              <div className="mt-0.5 pl-5 text-[#646978]">{getFriendlyDetail(t)}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
