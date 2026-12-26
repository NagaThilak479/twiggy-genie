import React, { useEffect, useState } from 'react';
import {
  Bike,
  CheckCircle2,
  Clock,
  FastForward,
  Navigation,
  Package,
  RefreshCw,
  XCircle,
} from 'lucide-react';
import type { Order } from '../types';
import { api } from '../services/api';

const LIFECYCLE = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'];

const STAGE_HEADLINE: Record<string, string> = {
  PLACED: 'Order received',
  ACCEPTED: 'Kitchen confirmed your order',
  PREPARING: 'Preparing your order',
  OUT_FOR_DELIVERY: 'On the way to you',
  DELIVERED: 'Delivered — enjoy your meal!',
  CANCELLED: 'Order cancelled',
};

interface OrdersViewProps {
  onTrackOrder: (orderId: string) => void;
}

export const OrdersView: React.FC<OrdersViewProps> = ({ onTrackOrder }) => {
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    try {
      const list = await api.listOrders();
      setOrders(list);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load orders');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, []);

  const handleAdvance = async (orderId: string) => {
    try {
      await api.advanceOrder(orderId);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to advance');
    }
  };

  const handleCancel = async (orderId: string) => {
    try {
      await api.cancelOrder(orderId, 'Cancelled from Orders panel');
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cannot cancel order');
    }
  };

  return (
    <div className="h-full overflow-y-auto bg-[#FAF6F0] p-4 sm:p-6">
      <div className="max-w-4xl mx-auto space-y-5">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="font-display text-xl font-bold text-[#14151A]">My Orders</h2>
            <p className="text-xs text-[#646978]">
              Track active deliveries live on the map or review past orders.
            </p>
          </div>
          <button
            type="button"
            onClick={load}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full border border-[#E5DDD2] bg-white text-xs font-semibold hover:border-[#FF5A1F] cursor-pointer"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>

        {error && (
          <div className="rounded-xl bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs text-rose-700">
            {error}
          </div>
        )}

        {loading && orders.length === 0 ? (
          <div className="py-20 text-center text-sm text-[#646978]">Loading orders...</div>
        ) : orders.length === 0 ? (
          <div className="rounded-2xl bg-white border border-[#E7E9EE] py-20 text-center">
            <Package className="h-10 w-10 text-[#C1C5D0] mx-auto mb-3" />
            <p className="text-sm font-semibold text-[#374151]">No orders yet</p>
            <p className="text-xs text-[#8B91A1] mt-1">
              Ask Genie to prepare an order and confirm it to watch live tracking here.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            {orders.map((o) => {
              const isCancelled = o.status === 'CANCELLED';
              const idx = LIFECYCLE.indexOf(o.status);
              const canCancel = ['PLACED', 'ACCEPTED', 'PREPARING'].includes(o.status);
              const canAdvance = !isCancelled && o.status !== 'DELIVERED';

              return (
                <div key={o.id} className="rounded-2xl bg-white border border-[#E7E9EE] overflow-hidden shadow-2xs space-y-0">
                  {/* Bold Swiggy-style ETA Banner for active orders */}
                  {!isCancelled && o.status !== 'DELIVERED' && (
                    <div className="bg-[#14151A] text-white px-5 py-3 flex flex-wrap items-center justify-between gap-3">
                      <div className="flex items-center gap-2.5">
                        <span className="h-8 w-8 rounded-xl bg-[#FF5A1F] flex items-center justify-center shrink-0">
                          {o.status === 'OUT_FOR_DELIVERY' ? (
                            <Bike className="h-4 w-4 text-white" />
                          ) : (
                            <Clock className="h-4 w-4 text-white" />
                          )}
                        </span>
                        <div className="leading-tight">
                          <div className="font-display font-bold text-sm">
                            {STAGE_HEADLINE[o.status] || o.status.replace(/_/g, ' ')} · ~{o.eta_minutes} mins
                          </div>
                          <div className="text-[11px] text-white/65">
                            {o.restaurant_name} · {o.distance_km} km away
                          </div>
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => onTrackOrder(o.id)}
                        className="inline-flex items-center gap-1.5 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-3.5 py-1.5 text-[11px] font-bold shadow-xs cursor-pointer transition"
                      >
                        <Navigation className="h-3 w-3" />
                        Live Map
                      </button>
                    </div>
                  )}

                  <div className="p-5 space-y-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="font-mono text-xs font-bold text-[#14151A]">{o.id}</span>
                        <span
                          className={`text-[10px] font-bold px-2.5 py-0.5 rounded-full ${
                            isCancelled
                              ? 'bg-rose-50 text-rose-700'
                              : o.status === 'DELIVERED'
                              ? 'bg-emerald-50 text-emerald-700'
                              : 'bg-[#FFF2EC] text-[#E04610]'
                          }`}
                        >
                          {o.status.replace(/_/g, ' ')}
                        </span>
                        {o.high_value_confirmed && (
                          <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-amber-50 text-amber-800 border border-amber-200">
                            High-Value Verified
                          </span>
                        )}
                      </div>
                      <h3 className="font-display font-bold text-base text-[#14151A] mt-1">{o.restaurant_name}</h3>
                      <p className="text-xs text-[#646978] mt-0.5 inline-flex items-center gap-2">
                        <Clock className="h-3.5 w-3.5" />
                        ETA {o.eta_minutes} min ({o.distance_km} km) · {o.delivery_address}
                      </p>
                    </div>

                    <div className="text-right">
                      <div className="font-display text-lg font-bold text-[#14151A]">₹{o.total.toFixed(2)}</div>
                      <div className="flex flex-wrap items-center justify-end gap-2 mt-2">
                        <button
                          type="button"
                          onClick={() => onTrackOrder(o.id)}
                          className="inline-flex items-center gap-1.5 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-3.5 py-1.5 text-[11px] font-semibold shadow-xs cursor-pointer"
                        >
                          <Navigation className="h-3 w-3" />
                          Track Order
                        </button>
                        {canAdvance && (
                          <button
                            type="button"
                            onClick={() => handleAdvance(o.id)}
                            className="inline-flex items-center gap-1 rounded-full bg-[#14151A] hover:bg-[#2A2E3A] text-white px-2.5 py-1.5 text-[11px] font-semibold cursor-pointer"
                          >
                            <FastForward className="h-3 w-3" />
                            Next Stage
                          </button>
                        )}
                        {canCancel && (
                          <button
                            type="button"
                            onClick={() => handleCancel(o.id)}
                            className="inline-flex items-center gap-1 rounded-full border border-rose-200 text-rose-700 hover:bg-rose-50 px-2.5 py-1.5 text-[11px] font-semibold cursor-pointer"
                          >
                            <XCircle className="h-3 w-3" />
                            Cancel
                          </button>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Lifecycle bar — semantic green for completed steps, brand orange for current */}
                  {!isCancelled && (
                    <div className="grid grid-cols-5 gap-1.5 pt-2">
                      {LIFECYCLE.map((step, i) => {
                        const done = i < idx;
                        const current = i === idx;
                        return (
                          <div key={step} className="space-y-1">
                            <div
                              className={`h-2 rounded-full transition-all duration-500 ${
                                done
                                  ? 'bg-emerald-600'
                                  : current
                                  ? 'bg-[#FF5A1F] animate-pulse'
                                  : 'bg-[#ECE4D8]'
                              }`}
                            />
                            <div
                              className={`text-[10px] font-semibold truncate ${
                                current
                                  ? 'text-[#E04610]'
                                  : done
                                  ? 'text-emerald-700'
                                  : 'text-[#8C8378]'
                              }`}
                            >
                              {step === 'OUT_FOR_DELIVERY' ? (
                                <>
                                  <span className="sm:hidden">ON WAY</span>
                                  <span className="hidden sm:inline">OUT FOR DELIVERY</span>
                                </>
                              ) : (
                                step.replace(/_/g, ' ')
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {/* Items & Events */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2 border-t border-[#F0F1F5] text-xs">
                    <div className="space-y-1">
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8B91A1]">Items</div>
                      {o.items.map((item) => (
                        <div key={item.dish_id} className="flex justify-between text-[#252833]">
                          <span>
                            {item.quantity}× {item.dish_name}
                          </span>
                          <span className="font-medium">₹{item.line_total.toFixed(0)}</span>
                        </div>
                      ))}
                    </div>
                    <div className="space-y-1.5">
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8B91A1]">Timeline</div>
                      {o.events.map((ev, i) => (
                        <div key={i} className="flex items-start gap-1.5 text-[11px] text-[#4B5563]">
                          <CheckCircle2
                            className={`h-3.5 w-3.5 shrink-0 mt-0.5 ${
                              ev.status === 'CANCELLED' ? 'text-rose-500' : 'text-emerald-600'
                            }`}
                          />
                          <span>
                            <strong className="text-[#14151A]">{ev.status}</strong> — {ev.message}
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
