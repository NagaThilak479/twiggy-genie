import React, { useState } from 'react';
import { AlertTriangle, CheckCircle2, Clock, Lock, MapPin, ShieldCheck } from 'lucide-react';
import type { OrderPreview } from '../types';

interface Props {
  preview: OrderPreview;
  onConfirm: (confirmationId: string, confirmHighValue: boolean) => Promise<void>;
  disabled?: boolean;
}

export const OrderPreviewCard: React.FC<Props> = ({ preview, onConfirm, disabled }) => {
  const [hvChecked, setHvChecked] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const needsHv = preview.requires_high_value_confirmation;

  const handleConfirm = async () => {
    setError(null);
    setSubmitting(true);
    try {
      await onConfirm(preview.confirmation_id, needsHv ? hvChecked : false);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Order placement failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mt-3 rounded-2xl border border-[#FFD7C7] bg-gradient-to-br from-[#FFF9F6] to-white p-4 shadow-sm animate-fade-up">
      <div className="flex items-start justify-between gap-2 pb-3 border-b border-[#F2E2DA]">
        <div>
          <div className="inline-flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-[#E04610]">
            <Lock className="h-3 w-3" />
            Order Preview · Confirmation Required
          </div>
          <h4 className="font-display font-bold text-sm text-[#14151A] mt-0.5">{preview.restaurant_name}</h4>
          <div className="flex items-center gap-3 text-[11px] text-[#646978] mt-1">
            <span className="inline-flex items-center gap-1">
              <Clock className="h-3 w-3" />
              ETA ~{preview.eta_minutes} min
            </span>
            <span className="inline-flex items-center gap-1 truncate max-w-[180px]">
              <MapPin className="h-3 w-3" />
              {preview.delivery_address}
            </span>
          </div>
        </div>
        <span className="rounded-lg bg-[#FFF2EC] border border-[#FFD5C2] px-2 py-1 text-[10px] font-semibold text-[#E04610] inline-flex items-center gap-1 shrink-0">
          <ShieldCheck className="h-3 w-3" />
          Verified
        </span>
      </div>

      <div className="py-2.5 space-y-1.5 text-xs border-b border-[#F2E2DA]">
        {preview.items.map((item) => (
          <div key={item.dish_id} className="flex justify-between text-[#252833]">
            <span>
              <span className="font-semibold">{item.quantity}×</span> {item.dish_name}
            </span>
            <span className="font-medium">₹{item.line_total.toFixed(0)}</span>
          </div>
        ))}
      </div>

      <div className="py-2.5 space-y-1 text-[11px] text-[#646978]">
        <div className="flex justify-between">
          <span>Subtotal</span>
          <span>₹{preview.subtotal.toFixed(2)}</span>
        </div>
        <div className="flex justify-between">
          <span>GST (5%)</span>
          <span>₹{preview.tax.toFixed(2)}</span>
        </div>
        <div className="flex justify-between">
          <span>Delivery Fee ({preview.distance_km} km)</span>
          <span>{preview.delivery_fee === 0 ? 'FREE' : `₹${preview.delivery_fee.toFixed(2)}`}</span>
        </div>
        <div className="flex justify-between text-sm font-bold text-[#14151A] pt-1.5 border-t border-dashed border-[#E5E7EB]">
          <span>Final Total</span>
          <span>₹{preview.total.toFixed(2)}</span>
        </div>
      </div>

      {needsHv && (
        <label className="mt-2 flex items-start gap-2 rounded-xl bg-[#FFF2EC] border border-[#FFD5C2] p-2.5 text-[11px] text-[#14151A] cursor-pointer">
          <input
            type="checkbox"
            checked={hvChecked}
            onChange={(e) => setHvChecked(e.target.checked)}
            className="mt-0.5 accent-[#FF5A1F]"
          />
          <span>
            <strong className="inline-flex items-center gap-1 text-[#E04610]">
              <AlertTriangle className="h-3 w-3 text-[#FF5A1F]" />
              High-Value Safety Confirmation:
            </strong>{' '}
            I explicitly confirm placing this order of <strong>₹{preview.total.toFixed(2)}</strong> (above ₹
            {preview.high_value_threshold.toFixed(0)}).
          </span>
        </label>
      )}

      {error && (
        <div className="mt-2 rounded-lg bg-rose-50 border border-rose-200 px-2.5 py-1.5 text-[11px] text-rose-700">
          {error}
        </div>
      )}

      <div className="mt-3 flex items-center justify-between gap-2">
        <code className="text-[10px] text-[#8B91A1] truncate max-w-[160px]" title={preview.confirmation_id}>
          {preview.confirmation_id.slice(0, 18)}…
        </code>
        <button
          type="button"
          onClick={handleConfirm}
          disabled={disabled || submitting || (needsHv && !hvChecked)}
          className="inline-flex items-center gap-1.5 rounded-xl bg-[#FF5A1F] hover:bg-[#E04610] text-white px-4 py-2 text-xs font-semibold shadow-sm transition disabled:opacity-50 cursor-pointer"
        >
          <CheckCircle2 className="h-3.5 w-3.5" />
          {submitting ? 'Placing...' : needsHv ? 'Confirm High-Value Order' : 'Confirm & Place Order'}
        </button>
      </div>
    </div>
  );
};
