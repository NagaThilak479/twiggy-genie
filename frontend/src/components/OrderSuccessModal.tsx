import React from 'react';
import {
  CheckCircle2,
  Clock,
  MapPin,
  Navigation,
  ShieldCheck,
  Store,
  X,
} from 'lucide-react';
import type { Order } from '@/types';

interface Props {
  order: Order;
  onTrackOrder: (orderId: string) => void;
  onClose: () => void;
}

export const OrderSuccessModal: React.FC<Props> = ({ order, onTrackOrder, onClose }) => {
  return (
    <div
      className="fixed inset-0 z-50 bg-black/50 backdrop-blur-xs flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="order-success-title"
    >
      <div className="w-full max-w-md rounded-3xl bg-[#FFFBF5] border border-[#ECE4D8] shadow-2xl overflow-hidden animate-fade-up">
        {/* Light Confirmation Header */}
        <div className="relative bg-white text-[#14151A] border-b border-[#ECE4D8] px-6 pt-7 pb-6 text-center">
          <button
            type="button"
            onClick={onClose}
            aria-label="Close confirmation"
            className="absolute top-4 right-4 h-8 w-8 rounded-full bg-[#FFFBF5] border border-[#ECE4D8] hover:border-[#FF5A1F] flex items-center justify-center text-[#646978] hover:text-[#FF5A1F] cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>

          <div className="h-14 w-14 mx-auto rounded-2xl bg-[#FF5A1F] flex items-center justify-center shadow-lg shadow-[#FF5A1F]/25 mb-3">
            <CheckCircle2 className="h-8 w-8 text-white" />
          </div>
          <h2 id="order-success-title" className="font-display text-2xl font-extrabold text-[#14151A]">
            Order confirmed!
          </h2>
          <p className="text-xs text-[#646978] mt-1">
            Verified with your single-use confirmation token
          </p>
          <div className="mt-3 inline-flex items-center gap-1.5 rounded-full bg-[#FFF2EC] border border-[#FFD5C2] px-3 py-1 font-mono text-xs font-semibold text-[#E04610]">
            {order.id}
          </div>
        </div>

        {/* Summary Card */}
        <div className="p-6 space-y-4">
          <div className="rounded-2xl bg-white border border-[#E5DDD2] p-4 space-y-3">
            <div className="flex items-start justify-between gap-2">
              <div>
                <div className="inline-flex items-center gap-1.5 font-display font-bold text-sm text-[#14151A]">
                  <Store className="h-4 w-4 text-[#FF5A1F]" />
                  {order.restaurant_name}
                </div>
                <div className="text-xs text-[#646978] mt-1 flex items-center gap-1.5">
                  <Clock className="h-3.5 w-3.5" />
                  Estimated delivery: ~{order.eta_minutes} min ({order.distance_km} km)
                </div>
              </div>
              <span className="inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full bg-[#FFF2EC] text-[#E04610] border border-[#FFD5C2]">
                <ShieldCheck className="h-3 w-3" />
                Verified
              </span>
            </div>

            <div className="border-t border-[#F0EAE0] pt-2.5 space-y-1.5 text-xs">
              {order.items.map((item) => (
                <div key={item.dish_id} className="flex justify-between text-[#252833]">
                  <span>
                    {item.quantity}× {item.dish_name}
                  </span>
                  <span className="font-semibold">₹{item.line_total.toFixed(0)}</span>
                </div>
              ))}
              <div className="flex justify-between pt-2 border-t border-[#EAE2D6] font-display font-bold text-sm text-[#14151A]">
                <span>Total</span>
                <span>₹{order.total.toFixed(2)}</span>
              </div>
            </div>

            {order.delivery_address && (
              <div className="pt-2 border-t border-[#F0EAE0] text-[11px] text-[#646978] flex items-start gap-1.5">
                <MapPin className="h-3.5 w-3.5 text-[#FF5A1F] shrink-0 mt-0.5" />
                <span>{order.delivery_address}</span>
              </div>
            )}
          </div>

          <div className="flex flex-col gap-2">
            <button
              type="button"
              onClick={() => onTrackOrder(order.id)}
              className="w-full inline-flex items-center justify-center gap-2 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white py-3 text-sm font-semibold shadow-lg shadow-[#FF5A1F]/25 transition cursor-pointer"
            >
              <Navigation className="h-4 w-4" />
              Track Order Live
            </button>
            <button
              type="button"
              onClick={onClose}
              className="w-full rounded-full border border-[#FF5A1F] bg-white hover:bg-[#FFF2EC] text-[#FF5A1F] py-2.5 text-xs font-bold transition cursor-pointer"
            >
              Back to Genie
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};
