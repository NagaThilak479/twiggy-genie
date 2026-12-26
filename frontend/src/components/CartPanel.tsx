import React, { useState } from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Minus,
  Plus,
  ShieldCheck,
  ShoppingBag,
  Trash2,
  Truck,
  X,
} from 'lucide-react';

const FREE_DELIVERY_THRESHOLD = 500;
import type { Cart, OrderPreview, UserProfile } from '../types';
import { DietBadge } from './Badges';
import { OrderPreviewCard } from './OrderPreviewCard';

interface Props {
  user: UserProfile;
  cart: Cart | null;
  preview: OrderPreview | null;
  onUpdateQty: (dishId: string, qty: number) => Promise<void>;
  onClearCart: () => Promise<void>;
  onGeneratePreview: () => Promise<void>;
  onConfirmOrder: (confirmationId: string, confirmHighValue: boolean) => Promise<void>;
  onCloseMobile?: () => void;
}

export const CartPanel: React.FC<Props> = ({
  user,
  cart,
  preview,
  onUpdateQty,
  onClearCart,
  onGeneratePreview,
  onConfirmOrder,
  onCloseMobile,
}) => {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const hasItems = cart && cart.items.length > 0;

  const handlePreview = async () => {
    setBusy(true);
    setError(null);
    try {
      await onGeneratePreview();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to preview order');
    } finally {
      setBusy(false);
    }
  };

  return (
    <aside className="flex flex-col h-full bg-[#FFFBF5] border-l border-[#ECE4D8]">
      <div className="px-5 py-4 bg-white border-b border-[#ECE4D8] flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className={`h-9 w-9 rounded-xl bg-[#FFF2EC] border border-[#FFD5C2] text-[#FF5A1F] flex items-center justify-center shrink-0 ${hasItems ? 'animate-cart-pop' : ''}`} key={cart?.item_count ?? 0}>
            <ShoppingBag className="h-4 w-4" />
          </div>
          <div className="min-w-0">
            <h2 className="font-display text-sm font-bold text-[#14151A]">Live Cart</h2>
            <p className="text-[11px] text-[#646978] truncate">
              {hasItems ? `${cart.item_count} item(s) · ${cart.restaurant_name}` : 'Empty cart'}
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          {hasItems && (
            <button
              type="button"
              onClick={onClearCart}
              className="text-[11px] font-medium text-[#646978] hover:text-rose-600 inline-flex items-center gap-1 cursor-pointer"
              title="Clear cart"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Clear</span>
            </button>
          )}
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close cart"
              className="h-8 w-8 rounded-full border border-[#ECE4D8] bg-[#FFFBF5] hover:border-[#FF5A1F] hover:text-[#FF5A1F] flex items-center justify-center text-[#14151A] transition cursor-pointer"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Active Safety Profile Banner */}
      <div className="px-5 py-2.5 bg-[#FFFBF5] border-b border-[#ECE4D8] flex flex-wrap items-center gap-1.5 text-[11px]">
        <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
          <ShieldCheck className="h-3.5 w-3.5" />
          Guardrails Active:
        </span>
        <span className="rounded-full bg-white border border-[#ECE4D8] px-2 py-0.5 font-medium capitalize text-[#14151A]">
          {user.diet}
        </span>
        {user.allergens.length > 0 ? (
          user.allergens.map((a) => (
            <span
              key={a}
              className="rounded-full bg-rose-50 text-rose-700 border border-rose-200 px-2 py-0.5 font-medium"
            >
              No {a.replace('_', ' ')}
            </span>
          ))
        ) : (
          <span className="text-[#8B91A1]">No allergens set</span>
        )}
        {user.budget && (
          <span className="rounded-full bg-white border border-[#ECE4D8] px-2 py-0.5 font-medium text-[#14151A]">
            Budget ₹{user.budget}
          </span>
        )}
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-3">
        {!hasItems ? (
          <div className="h-full flex flex-col items-center justify-center text-center py-12 text-[#8B91A1]">
            <div className="h-14 w-14 rounded-2xl bg-[#FFF2EC] border border-[#FFD5C2] flex items-center justify-center mb-3">
              <ShoppingBag className="h-6 w-6 text-[#FF8A5C]" />
            </div>
            <p className="text-sm font-semibold text-[#14151A]">Your cart is waiting</p>
            <p className="text-xs mt-1 max-w-[210px] text-[#646978]">
              Tell Genie what you're craving or add safe dishes from Explore Menu.
            </p>
          </div>
        ) : (
          <>
            {cart.estimated_eta_minutes && (
              <div className="rounded-2xl bg-white border border-[#ECE4D8] px-3.5 py-2.5 flex items-center justify-between text-[11px] text-[#14151A] shadow-2xs">
                <span className="inline-flex items-center gap-1.5 font-semibold">
                  <Clock className="h-3.5 w-3.5 text-[#FF5A1F]" />
                  ETA ~{cart.estimated_eta_minutes} min
                </span>
                <span className="text-[#646978]">
                  {cart.prep_minutes}m prep + {cart.travel_minutes}m travel ({cart.distance_km} km)
                </span>
              </div>
            )}

            {cart.safety_warnings.length > 0 && (
              <div className="rounded-2xl bg-amber-50 border border-amber-200 p-3 space-y-1">
                {cart.safety_warnings.map((w, i) => (
                  <div key={i} className="flex items-start gap-1.5 text-[11px] text-amber-900">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-600 shrink-0 mt-0.5" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="divide-y divide-[#ECE4D8] rounded-2xl border border-[#ECE4D8] bg-white overflow-hidden shadow-2xs">
              {cart.items.map((item) => (
                <div key={item.dish_id} className="p-3.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 mb-1">
                        <DietBadge vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                      </div>
                      <h4 className="text-xs font-semibold text-[#14151A] leading-snug">{item.dish_name}</h4>
                      <p className="text-[11px] text-[#646978] mt-0.5">₹{item.unit_price.toFixed(0)} each</p>
                    </div>
                    <div className="text-right shrink-0">
                      <div className="text-xs font-bold text-[#14151A]">₹{item.line_total.toFixed(0)}</div>
                      <div className="inline-flex items-center mt-2 rounded-full border border-[#ECE4D8] bg-[#FFFBF5] shadow-2xs overflow-hidden">
                        <button
                          type="button"
                          aria-label={`Decrease quantity of ${item.dish_name}`}
                          onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                          className="h-7 w-7 flex items-center justify-center text-[#FF5A1F] hover:bg-[#FFF2EC] transition cursor-pointer"
                        >
                          <Minus className="h-3.5 w-3.5 stroke-[2.5]" />
                        </button>
                        <span className="w-6 text-center text-xs font-extrabold text-[#14151A] tabular-nums">
                          {item.quantity}
                        </span>
                        <button
                          type="button"
                          aria-label={`Increase quantity of ${item.dish_name}`}
                          onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                          className="h-7 w-7 flex items-center justify-center text-[#FF5A1F] hover:bg-[#FFF2EC] transition cursor-pointer"
                        >
                          <Plus className="h-3.5 w-3.5 stroke-[2.5]" />
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              ))}
            </div>

            {preview && (
              <OrderPreviewCard preview={preview} onConfirm={onConfirmOrder} />
            )}
          </>
        )}
      </div>

      {/* Footer Totals */}
      {hasItems && (() => {
        const remaining = Math.max(0, FREE_DELIVERY_THRESHOLD - cart.subtotal);
        const pct = Math.min(100, Math.round((cart.subtotal / FREE_DELIVERY_THRESHOLD) * 100));
        const unlocked = cart.subtotal >= FREE_DELIVERY_THRESHOLD || cart.delivery_fee === 0;
        return (
          <div className="p-5 border-t border-[#ECE4D8] bg-white space-y-3">
            {/* Free-delivery progress bar */}
            <div
              className={`rounded-xl px-3 py-2.5 border ${
                unlocked
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                  : 'bg-[#FFF7F3] border-[#FFD8C7] text-[#7C2D12]'
              }`}
            >
              <div className="flex items-center justify-between gap-2 text-[11px] font-bold">
                <span className="inline-flex items-center gap-1.5">
                  {unlocked ? (
                    <>
                      <CheckCircle2 className="h-3.5 w-3.5 text-[#0F8A43] shrink-0" />
                      FREE delivery unlocked!
                    </>
                  ) : (
                    <>
                      <Truck className="h-3.5 w-3.5 text-[#FF5A1F] shrink-0" />
                      Add ₹{Math.ceil(remaining)} more for FREE delivery
                    </>
                  )}
                </span>
                <span className="text-[10px] font-semibold opacity-75 tabular-nums">{pct}%</span>
              </div>
              <div className={`mt-1.5 h-1.5 w-full rounded-full overflow-hidden ${unlocked ? 'bg-emerald-200/70' : 'bg-[#FFE0D1]'}`}>
                <div
                  className={`h-full rounded-full transition-all duration-500 ease-out ${unlocked ? 'bg-[#0F8A43]' : 'bg-[#FF5A1F]'}`}
                  style={{ width: `${pct}%` }}
                />
              </div>
            </div>

            {/* Swiggy-style Bill Breakdown */}
            <div className="space-y-1.5 text-xs text-[#4B5563]">
              <div className="flex justify-between">
                <span>Item Total</span>
                <span className="font-medium text-[#14151A] tabular-nums">₹{cart.subtotal.toFixed(2)}</span>
              </div>
              <div className="flex justify-between">
                <span>Delivery Fee</span>
                <span className="tabular-nums">
                  {cart.delivery_fee === 0 ? (
                    <span className="inline-flex items-center gap-1.5">
                      <span className="line-through text-[#9CA3AF] text-[11px]">₹35</span>
                      <span className="font-bold text-[#0F8A43]">FREE</span>
                    </span>
                  ) : (
                    <span className="font-medium text-[#14151A]">₹{cart.delivery_fee.toFixed(2)}</span>
                  )}
                </span>
              </div>
              <div className="flex justify-between">
                <span>GST (5%)</span>
                <span className="font-medium text-[#14151A] tabular-nums">₹{cart.tax.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-sm font-extrabold text-[#14151A] pt-2 border-t border-dashed border-[#D6D9E2]">
                <span>To Pay</span>
                <span className="tabular-nums">₹{cart.total.toFixed(2)}</span>
              </div>
            </div>

            {error && (
              <div className="rounded-lg bg-rose-50 border border-rose-200 px-2.5 py-1.5 text-[11px] text-rose-700">
                {error}
              </div>
            )}

            {!preview && (
              <button
                type="button"
                onClick={handlePreview}
                disabled={busy || cart.restaurant_is_open === false}
                className="w-full py-3 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white text-xs font-bold shadow-md shadow-[#FF5A1F]/25 transition disabled:opacity-50 cursor-pointer"
              >
                {busy ? 'Validating & Generating Preview...' : 'Preview Order & Confirm'}
              </button>
            )}
          </div>
        );
      })()}
    </aside>
  );
};
