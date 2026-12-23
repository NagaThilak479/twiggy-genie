import React, { useState } from 'react';
import {
  AlertTriangle,
  Clock,
  Minus,
  Plus,
  ShieldCheck,
  ShoppingBag,
  Trash2,
} from 'lucide-react';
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
}

export const CartPanel: React.FC<Props> = ({
  user,
  cart,
  preview,
  onUpdateQty,
  onClearCart,
  onGeneratePreview,
  onConfirmOrder,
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
    <aside className="flex flex-col h-full bg-white border-l border-[#E7E9EE]">
      <div className="px-5 py-4 border-b border-[#E7E9EE] flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className="h-8 w-8 rounded-lg bg-[#FFF2EC] text-[#FF5A1F] flex items-center justify-center">
            <ShoppingBag className="h-4 w-4" />
          </div>
          <div>
            <h2 className="font-display text-sm font-bold text-[#14151A]">Live Cart</h2>
            <p className="text-[11px] text-[#646978]">
              {hasItems ? `${cart.item_count} item(s) · ${cart.restaurant_name}` : 'Empty cart'}
            </p>
          </div>
        </div>
        {hasItems && (
          <button
            type="button"
            onClick={onClearCart}
            className="text-[11px] text-[#646978] hover:text-rose-600 inline-flex items-center gap-1 cursor-pointer"
            title="Clear cart"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Clear
          </button>
        )}
      </div>

      {/* Active Safety Profile Banner */}
      <div className="px-5 py-2.5 bg-[#FAFAFC] border-b border-[#E7E9EE] flex flex-wrap items-center gap-1.5 text-[11px]">
        <span className="inline-flex items-center gap-1 font-semibold text-emerald-700">
          <ShieldCheck className="h-3.5 w-3.5" />
          Guardrails Active:
        </span>
        <span className="rounded-full bg-white border border-[#E2E5EC] px-2 py-0.5 font-medium capitalize">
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
          <span className="rounded-full bg-white border border-[#E2E5EC] px-2 py-0.5 font-medium">
            Budget ₹{user.budget}
          </span>
        )}
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-3">
        {!hasItems ? (
          <div className="h-full flex flex-col items-center justify-center text-center py-12 text-[#8B91A1]">
            <div className="h-14 w-14 rounded-2xl bg-[#F4F5F8] flex items-center justify-center mb-3">
              <ShoppingBag className="h-6 w-6 text-[#B5BAC7]" />
            </div>
            <p className="text-sm font-medium text-[#374151]">Your cart is waiting</p>
            <p className="text-xs mt-1 max-w-[210px]">
              Tell Genie what you're craving or add safe dishes from Explore Menu.
            </p>
          </div>
        ) : (
          <>
            {cart.estimated_eta_minutes && (
              <div className="rounded-xl bg-[#F5F7FA] px-3 py-2 flex items-center justify-between text-[11px] text-[#374151]">
                <span className="inline-flex items-center gap-1.5 font-medium">
                  <Clock className="h-3.5 w-3.5 text-[#FF5A1F]" />
                  ETA ~{cart.estimated_eta_minutes} min
                </span>
                <span className="text-[#646978]">
                  {cart.prep_minutes}m prep + {cart.travel_minutes}m travel ({cart.distance_km} km)
                </span>
              </div>
            )}

            {cart.safety_warnings.length > 0 && (
              <div className="rounded-xl bg-amber-50 border border-amber-200 p-3 space-y-1">
                {cart.safety_warnings.map((w, i) => (
                  <div key={i} className="flex items-start gap-1.5 text-[11px] text-amber-900">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-600 shrink-0 mt-0.5" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}

            <div className="divide-y divide-[#ECEEF2] rounded-2xl border border-[#E7E9EE] bg-white overflow-hidden">
              {cart.items.map((item) => (
                <div key={item.dish_id} className="p-3.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 mb-1">
                        <DietBadge vegType={item.veg_type} jainFriendly={item.jain_friendly} />
                        <span className="text-[10px] font-mono text-[#9CA3AF]">{item.dish_id}</span>
                      </div>
                      <h4 className="text-xs font-semibold text-[#14151A] leading-snug">{item.dish_name}</h4>
                      <p className="text-[11px] text-[#646978] mt-0.5">₹{item.unit_price.toFixed(0)} each</p>
                    </div>
                    <div className="text-right shrink-0">
                      <div className="text-xs font-bold text-[#14151A]">₹{item.line_total.toFixed(0)}</div>
                      <div className="inline-flex items-center gap-1 mt-2 rounded-lg border border-[#E2E5EC] bg-[#FAFAFC] p-0.5">
                        <button
                          type="button"
                          onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                          className="h-6 w-6 rounded-md flex items-center justify-center hover:bg-white cursor-pointer"
                        >
                          <Minus className="h-3 w-3" />
                        </button>
                        <span className="w-5 text-center text-xs font-semibold">{item.quantity}</span>
                        <button
                          type="button"
                          onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                          className="h-6 w-6 rounded-md flex items-center justify-center hover:bg-white cursor-pointer"
                        >
                          <Plus className="h-3 w-3" />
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
      {hasItems && (
        <div className="p-5 border-t border-[#E7E9EE] bg-[#FAFAFC] space-y-2">
          <div className="space-y-1 text-xs text-[#646978]">
            <div className="flex justify-between">
              <span>Subtotal</span>
              <span>₹{cart.subtotal.toFixed(2)}</span>
            </div>
            <div className="flex justify-between">
              <span>GST (5%)</span>
              <span>₹{cart.tax.toFixed(2)}</span>
            </div>
            <div className="flex justify-between">
              <span>Delivery Fee</span>
              <span>{cart.delivery_fee === 0 ? 'FREE' : `₹${cart.delivery_fee.toFixed(2)}`}</span>
            </div>
            <div className="flex justify-between text-sm font-bold text-[#14151A] pt-1.5 border-t border-[#E2E5EC]">
              <span>Total</span>
              <span>₹{cart.total.toFixed(2)}</span>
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
              className="w-full py-2.5 rounded-xl bg-[#14151A] hover:bg-[#262933] text-white text-xs font-semibold transition disabled:opacity-50 cursor-pointer"
            >
              {busy ? 'Validating & Generating Preview...' : 'Preview Order & Get Confirmation ID'}
            </button>
          )}
        </div>
      )}
    </aside>
  );
};
