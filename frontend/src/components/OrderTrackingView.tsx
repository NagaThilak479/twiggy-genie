import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import {
  ArrowLeft,
  Bike,
  CheckCircle2,
  Clock,
  FlaskConical,
  LocateFixed,
  MapPin,
  Navigation,
  Pause,
  Play,
  Radio,
  RefreshCw,
  ShieldAlert,
  StepForward,
  Store,
  XCircle,
} from 'lucide-react';
import { api, subscribeTrackingSSE } from '@/services/api';
import type { OrderTrackingSnapshot, TrackingLocationEvent } from '@/types';

function makeMarkerIcon(svgInner: string, bg: string, ringColor: string, size = 38) {
  return L.divIcon({
    className: 'twiggy-map-marker',
    html: `<div style="width:${size}px;height:${size}px;border-radius:9999px;background:${bg};border:3px solid #fff;box-shadow:0 4px 14px rgba(20,21,26,0.28),0 0 0 3px ${ringColor};display:flex;align-items:center;justify-content:center;color:#fff;">${svgInner}</div>`,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

const RESTAURANT_ICON = makeMarkerIcon(
  '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>',
  '#14151A',
  'rgba(20,21,26,0.18)',
  36
);

const CUSTOMER_ICON = makeMarkerIcon(
  '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>',
  '#10B981',
  'rgba(16,185,129,0.25)',
  36
);

const COURIER_ICON = makeMarkerIcon(
  '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="18.5" cy="17.5" r="3.5"/><circle cx="5.5" cy="17.5" r="3.5"/><circle cx="15" cy="5" r="1"/><path d="M12 17.5V14l-3-3 4-3 2 3h2"/></svg>',
  '#FF5A1F',
  'rgba(255,90,31,0.32)',
  42
);

interface Props {
  orderId: string;
  onBack: () => void;
}

export const OrderTrackingView: React.FC<Props> = ({ orderId, onBack }) => {
  const [snapshot, setSnapshot] = useState<OrderTrackingSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sseState, setSseState] = useState<'connected' | 'reconnecting' | 'closed'>('closed');
  const [actionBusy, setActionBusy] = useState(false);

  const mapContainerRef = useRef<HTMLDivElement>(null);
  const mapRef = useRef<L.Map | null>(null);
  const restMarkerRef = useRef<L.Marker | null>(null);
  const custMarkerRef = useRef<L.Marker | null>(null);
  const courierMarkerRef = useRef<L.Marker | null>(null);
  const routeHaloRef = useRef<L.Polyline | null>(null);
  const remainingLineRef = useRef<L.Polyline | null>(null);
  const completedLineRef = useRef<L.Polyline | null>(null);
  const fittedRef = useRef(false);
  const courierFittedRef = useRef(false);
  const userInteractedRef = useRef(false);
  const programmaticMoveRef = useRef(false);
  const snapshotRef = useRef<OrderTrackingSnapshot | null>(null);
  const animFrameRef = useRef<number | null>(null);
  const courierPosRef = useRef<[number, number] | null>(null);

  snapshotRef.current = snapshot;

  const fitAllMarkers = (animate = false) => {
    const map = mapRef.current;
    const snap = snapshotRef.current;
    if (!map || !snap) return;

    const restLatLng: [number, number] = [snap.restaurant_location.lat, snap.restaurant_location.lng];
    const custLatLng: [number, number] = [snap.customer_location.lat, snap.customer_location.lng];
    const bounds = L.latLngBounds([restLatLng, custLatLng]);

    if (snap.courier_location) {
      bounds.extend([snap.courier_location.lat, snap.courier_location.lng]);
    } else if (courierPosRef.current) {
      bounds.extend(courierPosRef.current);
    }

    snap.route.forEach((pt) => bounds.extend([pt.lat, pt.lng]));

    map.invalidateSize();
    programmaticMoveRef.current = true;
    if (animate) {
      let timer: number | null = null;
      const clearProgrammatic = () => {
        if (timer !== null) {
          window.clearTimeout(timer);
          timer = null;
        }
        programmaticMoveRef.current = false;
      };
      map.once('moveend', clearProgrammatic);
      timer = window.setTimeout(() => {
        map.off('moveend', clearProgrammatic);
        clearProgrammatic();
      }, 600);
      map.fitBounds(bounds, { padding: [44, 44], maxZoom: 15, animate: true });
    } else {
      try {
        map.fitBounds(bounds, { padding: [44, 44], maxZoom: 15, animate: false });
      } finally {
        programmaticMoveRef.current = false;
      }
    }
    fittedRef.current = true;
    if (snap.courier_location || courierPosRef.current) {
      courierFittedRef.current = true;
    }
  };

  const handleRecenter = () => {
    userInteractedRef.current = false;
    fitAllMarkers(true);
  };

  const loadSnapshot = async () => {
    try {
      const data = await api.getOrderTracking(orderId);
      setSnapshot(data);
      setError(null);
      return data;
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load order tracking');
      return null;
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fittedRef.current = false;
    courierFittedRef.current = false;
    userInteractedRef.current = false;
    setLoading(true);
    let unsubscribe: (() => void) | null = null;
    let active = true;

    loadSnapshot().then((data) => {
      if (!active || !data) return;
      unsubscribe = subscribeTrackingSSE(
        orderId,
        data.latest_event_id || 0,
        (ev: TrackingLocationEvent) => {
          setSnapshot((prev) => {
            if (!prev) return prev;
            return {
              ...prev,
              courier_location: {
                id: ev.id,
                partner_id: ev.partner_id,
                lat: ev.lat,
                lng: ev.lng,
                source: ev.source,
                recorded_at: ev.recorded_at,
              },
              partner_id: ev.partner_id,
              partner_name: ev.partner_name,
              source_mode: ev.source,
              is_simulated: ev.source === 'DEMO_SIMULATION',
              demo_running: ev.demo_running,
              order_status: ev.order_status,
              tracking_stage: ev.tracking_stage,
              tracking_stage_index: ev.tracking_stage_index,
              tracking_stage_label: ev.tracking_stage_label,
              progress: ev.progress,
              remaining_distance_km: ev.remaining_distance_km,
              eta_minutes: ev.eta_minutes,
              can_cancel: ['PLACED', 'ACCEPTED', 'PREPARING'].includes(ev.order_status),
              latest_event_id: Math.max(prev.latest_event_id, ev.id),
            };
          });
        },
        (state) => setSseState(state)
      );
    });

    return () => {
      active = false;
      unsubscribe?.();
    };
  }, [orderId]);

  // Initialize Leaflet map once container & snapshot exist
  useEffect(() => {
    const container = mapContainerRef.current;
    if (!container || mapRef.current) return;
    const map = L.map(container, {
      zoomControl: true,
      scrollWheelZoom: false,
    }).setView([12.9716, 77.5946], 13);

    L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19,
    }).addTo(map);

    const markUserInteracted = () => {
      if (!programmaticMoveRef.current) {
        userInteractedRef.current = true;
      }
    };
    map.on('dragstart', markUserInteracted);
    map.on('zoomstart', markUserInteracted);

    const resizeObserver = new ResizeObserver((entries) => {
      const rect = entries[0]?.contentRect;
      if (!rect || rect.width === 0 || rect.height === 0) return;
      if (!userInteractedRef.current && snapshotRef.current) {
        fitAllMarkers(false);
      } else {
        map.invalidateSize();
      }
    });
    resizeObserver.observe(container);

    mapRef.current = map;
    return () => {
      resizeObserver.disconnect();
      map.off('dragstart', markUserInteracted);
      map.off('zoomstart', markUserInteracted);
      if (animFrameRef.current !== null) {
        cancelAnimationFrame(animFrameRef.current);
        animFrameRef.current = null;
      }
      map.remove();
      mapRef.current = null;
      restMarkerRef.current = null;
      custMarkerRef.current = null;
      courierMarkerRef.current = null;
      courierPosRef.current = null;
      routeHaloRef.current = null;
      remainingLineRef.current = null;
      completedLineRef.current = null;
      fittedRef.current = false;
      courierFittedRef.current = false;
      userInteractedRef.current = false;
      programmaticMoveRef.current = false;
    };
  }, [loading]);

  // Sync markers and route polyline with snapshot
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !snapshot) return;

    const restLatLng: [number, number] = [snapshot.restaurant_location.lat, snapshot.restaurant_location.lng];
    const custLatLng: [number, number] = [snapshot.customer_location.lat, snapshot.customer_location.lng];

    if (!restMarkerRef.current) {
      restMarkerRef.current = L.marker(restLatLng, { icon: RESTAURANT_ICON })
        .addTo(map)
        .bindPopup(`<strong>${snapshot.restaurant_name}</strong><br/>Restaurant`);
    } else {
      restMarkerRef.current.setLatLng(restLatLng);
    }

    if (!custMarkerRef.current) {
      custMarkerRef.current = L.marker(custLatLng, { icon: CUSTOMER_ICON })
        .addTo(map)
        .bindPopup(`<strong>Delivery Destination</strong><br/>${snapshot.delivery_address || snapshot.city}`);
    } else {
      custMarkerRef.current.setLatLng(custLatLng);
    }

    const fullRoute: [number, number][] = snapshot.route.map((p) => [p.lat, p.lng]);
    if (fullRoute.length >= 2) {
      const splitIdx = Math.max(
        0,
        Math.min(fullRoute.length - 1, Math.round(snapshot.progress * (fullRoute.length - 1)))
      );
      const completedPts = snapshot.courier_location ? fullRoute.slice(0, splitIdx + 1) : [];
      const remainingPts = fullRoute.slice(splitIdx);

      if (!routeHaloRef.current) {
        routeHaloRef.current = L.polyline(fullRoute, {
          color: '#14151A',
          weight: 9,
          opacity: 0.16,
          lineCap: 'round',
          lineJoin: 'round',
        }).addTo(map);
      } else {
        routeHaloRef.current.setLatLngs(fullRoute);
      }

      if (!remainingLineRef.current) {
        remainingLineRef.current = L.polyline(remainingPts, {
          color: '#FF5A1F',
          weight: 4,
          opacity: 0.55,
          dashArray: '8 8',
          lineCap: 'round',
          lineJoin: 'round',
        }).addTo(map);
      } else {
        remainingLineRef.current.setLatLngs(remainingPts);
      }

      if (!completedLineRef.current) {
        completedLineRef.current = L.polyline(completedPts, {
          color: '#FF5A1F',
          weight: 5,
          opacity: 0.98,
          lineCap: 'round',
          lineJoin: 'round',
        }).addTo(map);
      } else {
        completedLineRef.current.setLatLngs(completedPts);
      }
    }

    if (snapshot.courier_location) {
      const targetLatLng: [number, number] = [snapshot.courier_location.lat, snapshot.courier_location.lng];
      const label =
        snapshot.courier_location.source === 'LIVE_GPS'
          ? 'LIVE GPS Courier'
          : 'DEMO SIMULATION Courier';
      if (!courierMarkerRef.current) {
        courierMarkerRef.current = L.marker(targetLatLng, { icon: COURIER_ICON, zIndexOffset: 1000 })
          .addTo(map)
          .bindPopup(`<strong>${snapshot.partner_name || snapshot.partner_id}</strong><br/>${label}`);
        courierPosRef.current = targetLatLng;
      } else {
        const start = courierPosRef.current || targetLatLng;
        const distChanged =
          Math.abs(start[0] - targetLatLng[0]) > 1e-6 ||
          Math.abs(start[1] - targetLatLng[1]) > 1e-6;
        if (distChanged) {
          if (animFrameRef.current !== null) cancelAnimationFrame(animFrameRef.current);
          const durationMs = 850;
          const startedAt = performance.now();
          const animate = (now: number) => {
            const t = Math.min(1, (now - startedAt) / durationMs);
            // Smooth ease-in-out glide along segment
            const eased = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
            const lat = start[0] + (targetLatLng[0] - start[0]) * eased;
            const lng = start[1] + (targetLatLng[1] - start[1]) * eased;
            courierMarkerRef.current?.setLatLng([lat, lng]);
            courierPosRef.current = [lat, lng];
            if (t < 1) {
              animFrameRef.current = requestAnimationFrame(animate);
            } else {
              animFrameRef.current = null;
            }
          };
          animFrameRef.current = requestAnimationFrame(animate);
        }
        courierMarkerRef.current.setPopupContent(
          `<strong>${snapshot.partner_name || snapshot.partner_id}</strong><br/>${label}`
        );
      }
    }

    if (!fittedRef.current || (snapshot.courier_location && !courierFittedRef.current && !userInteractedRef.current)) {
      fitAllMarkers(false);
    }
  }, [snapshot]);

  const handleDemoAction = async (action: 'start' | 'step' | 'stop') => {
    setActionBusy(true);
    setError(null);
    try {
      const res = await api.controlDemoTracking(orderId, action, 1.8);
      setSnapshot(res.snapshot);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Demo tracking control failed');
    } finally {
      setActionBusy(false);
    }
  };

  const handleCancelOrder = async () => {
    setActionBusy(true);
    setError(null);
    try {
      await api.cancelOrder(orderId, 'Cancelled from live tracking screen');
      await loadSnapshot();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cannot cancel order at this stage');
    } finally {
      setActionBusy(false);
    }
  };

  if (loading && !snapshot) {
    return (
      <div className="h-full flex items-center justify-center bg-[#FAF6F0] text-sm text-[#5A5E6C]">
        <RefreshCw className="h-4 w-4 animate-spin text-[#FF5A1F] mr-2" />
        Loading live delivery tracking...
      </div>
    );
  }

  if (error && !snapshot) {
    return (
      <div className="h-full flex flex-col items-center justify-center bg-[#FAF6F0] px-6 text-center">
        <div className="h-14 w-14 rounded-2xl bg-rose-50 border border-rose-200 flex items-center justify-center mb-4">
          <ShieldAlert className="h-7 w-7 text-rose-600" />
        </div>
        <h2 className="font-display text-xl font-bold text-[#14151A]">Unable to open tracking</h2>
        <p className="text-sm text-[#646978] mt-1.5 max-w-md">{error}</p>
        <button
          type="button"
          onClick={onBack}
          className="mt-5 inline-flex items-center gap-2 rounded-full bg-[#14151A] text-white px-5 py-2.5 text-xs font-semibold cursor-pointer"
        >
          <ArrowLeft className="h-4 w-4" />
          Back to My Orders
        </button>
      </div>
    );
  }

  if (!snapshot) return null;

  const isCancelled = snapshot.order_status === 'CANCELLED';
  const isDelivered = snapshot.order_status === 'DELIVERED';
  const isLiveGps = snapshot.source_mode === 'LIVE_GPS';
  const isDemo = snapshot.source_mode === 'DEMO_SIMULATION';

  const FIVE_STAGES = [
    { key: 'PLACED', label: 'Placed' },
    { key: 'ACCEPTED', label: 'Accepted' },
    { key: 'PREPARING', label: 'Preparing' },
    { key: 'OUT_FOR_DELIVERY', label: 'On the way' },
    { key: 'DELIVERED', label: 'Delivered' },
  ];
  const fiveStageIdx = FIVE_STAGES.findIndex((s) => s.key === snapshot.order_status);
  const bannerHeadline = isCancelled
    ? 'Order cancelled'
    : isDelivered
    ? 'Delivered — enjoy your meal!'
    : snapshot.order_status === 'OUT_FOR_DELIVERY'
    ? `On the way · ~${snapshot.eta_minutes} mins`
    : snapshot.order_status === 'PREPARING'
    ? `Preparing your order · ~${snapshot.eta_minutes} mins`
    : snapshot.order_status === 'ACCEPTED'
    ? `Kitchen confirmed · ~${snapshot.eta_minutes} mins`
    : `Order placed · ~${snapshot.eta_minutes} mins`;

  return (
    <div className="h-full overflow-y-auto bg-[#FAF6F0]">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-5 sm:py-6 space-y-5">
        {/* Top Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onBack}
              className="h-10 w-10 rounded-full bg-white border border-[#E5DDD2] hover:border-[#FF5A1F] flex items-center justify-center text-[#14151A] transition cursor-pointer"
              aria-label="Back to My Orders"
            >
              <ArrowLeft className="h-4 w-4" />
            </button>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-display text-lg sm:text-xl font-bold text-[#14151A]">
                  {isCancelled
                    ? 'Order Cancelled'
                    : isDelivered
                    ? 'Order Delivered'
                    : snapshot.tracking_stage_label}
                </h1>
                <span className="font-mono text-[11px] font-semibold bg-white border border-[#E5DDD2] px-2 py-0.5 rounded-full text-[#5A5E6C]">
                  {snapshot.order_id}
                </span>
              </div>
              <p className="text-xs text-[#646978] mt-0.5">
                {snapshot.restaurant_name} · {snapshot.restaurant_cuisine}
              </p>
            </div>
          </div>

          {/* Honest Location Source Badge */}
          <div className="flex flex-wrap items-center gap-2">
            {isLiveGps ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 border border-emerald-300 px-3 py-1.5 text-[11px] font-bold text-emerald-800">
                <Radio className="h-3.5 w-3.5 text-emerald-600 animate-pulse" />
                LIVE GPS
              </span>
            ) : isDemo ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-50 border border-amber-300 px-3 py-1.5 text-[11px] font-bold text-amber-900">
                <FlaskConical className="h-3.5 w-3.5 text-amber-600" />
                DEMO SIMULATION
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#E5DDD2] px-3 py-1.5 text-[11px] font-semibold text-[#646978]">
                <Navigation className="h-3.5 w-3.5" />
                AWAITING LOCATION
              </span>
            )}

            <span
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1.5 text-[10px] font-semibold border ${
                sseState === 'connected'
                  ? 'bg-white border-emerald-200 text-emerald-700'
                  : 'bg-white border-[#E5DDD2] text-[#8B91A1]'
              }`}
            >
              <span
                className={`h-2 w-2 rounded-full ${
                  sseState === 'connected' ? 'bg-emerald-500 animate-pulse' : 'bg-amber-400'
                }`}
              />
              {sseState === 'connected' ? 'Stream live' : 'Reconnecting'}
            </span>
            <button
              type="button"
              onClick={() => loadSnapshot()}
              className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#E5DDD2] hover:border-[#FF5A1F] px-3 py-1.5 text-[10px] font-semibold text-[#252833] cursor-pointer transition"
              title="Refresh tracking snapshot"
            >
              <RefreshCw className="h-3 w-3" />
              Refresh
            </button>
          </div>
        </div>

        {/* Explicit Demo Simulation Banner */}
        {isDemo && (
          <div className="rounded-2xl bg-amber-50 border border-amber-300 px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-amber-950">
            <span className="inline-flex items-center gap-2 font-semibold">
              <FlaskConical className="h-4 w-4 text-amber-700 shrink-0" />
              DEMO SIMULATION active — courier position is generated along a route for demonstration, not live device GPS.
            </span>
            <span className="font-mono text-[11px] font-bold text-amber-800">
              {Math.round(snapshot.progress * 100)}% route complete
            </span>
          </div>
        )}

        {error && (
          <div className="rounded-2xl bg-rose-50 border border-rose-200 px-4 py-2.5 text-xs text-rose-700">
            {error}
          </div>
        )}

        {/* Main Grid: Map + Details */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Left: Interactive Leaflet Map & ETA strip */}
          <div className="lg:col-span-7 space-y-4">
            <div className="rounded-3xl overflow-hidden bg-white border border-[#E5DDD2] shadow-sm">
              {/* ETA Hero Banner (Swiggy-style) */}
              <div className="px-5 py-4 bg-[#14151A] text-white space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-center gap-3.5">
                    <div className="h-12 w-12 rounded-2xl bg-[#FF5A1F] flex items-center justify-center shrink-0 shadow-md shadow-[#FF5A1F]/25">
                      {isDelivered ? (
                        <CheckCircle2 className="h-6 w-6 text-white" />
                      ) : isCancelled ? (
                        <XCircle className="h-6 w-6 text-white" />
                      ) : snapshot.order_status === 'OUT_FOR_DELIVERY' ? (
                        <Bike className="h-6 w-6 text-white" />
                      ) : (
                        <Clock className="h-6 w-6 text-white" />
                      )}
                    </div>
                    <div>
                      <div className="text-[11px] uppercase tracking-wider text-[#FF8A5C] font-bold">
                        {isCancelled
                          ? 'Cancelled'
                          : isDelivered
                          ? 'Completed'
                          : isLiveGps
                          ? 'Live Delivery ETA'
                          : isDemo
                          ? 'Demo Simulation ETA'
                          : 'Estimated Arrival'}
                      </div>
                      <div className="font-display text-xl sm:text-2xl font-extrabold leading-tight tracking-tight">
                        {bannerHeadline}
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-5 text-xs">
                    <div>
                      <div className="text-white/55 text-[10px] uppercase tracking-wide">Remaining</div>
                      <div className="font-bold text-sm tabular-nums">{snapshot.remaining_distance_km.toFixed(2)} km</div>
                    </div>
                    <div>
                      <div className="text-white/55 text-[10px] uppercase tracking-wide">Total Route</div>
                      <div className="font-bold text-sm tabular-nums">{snapshot.total_distance_km.toFixed(2)} km</div>
                    </div>
                  </div>
                </div>

                {/* 5-Stage Progress Bar */}
                {!isCancelled && (
                  <div className="grid grid-cols-5 gap-1.5" aria-label="Order lifecycle progress">
                    {FIVE_STAGES.map((stage, i) => {
                      const active = fiveStageIdx >= 0 && i <= fiveStageIdx;
                      const current = fiveStageIdx === i;
                      return (
                        <div key={stage.key} className="space-y-1">
                          <div
                            className={`h-1.5 rounded-full transition-colors ${
                              active
                                ? current
                                  ? 'bg-[#FF5A1F]'
                                  : 'bg-emerald-400'
                                : 'bg-white/15'
                            }`}
                          />
                          <div
                            className={`text-[10px] font-semibold truncate ${
                              active ? 'text-white' : 'text-white/40'
                            }`}
                          >
                            {stage.label}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </div>

              {/* Route Progress Bar */}
              <div className="h-1.5 w-full bg-[#2A2D38]">
                <div
                  className="h-full bg-[#FF5A1F] transition-all duration-700 ease-out"
                  style={{ width: `${Math.min(100, Math.max(0, Math.round(snapshot.progress * 100)))}%` }}
                />
              </div>

              {/* Leaflet Map Container */}
              <div className="relative h-[320px] sm:h-[400px] w-full bg-[#EFEAE2]">
                <div ref={mapContainerRef} className="w-full h-full z-0" />
                {/* Recenter Button */}
                <button
                  type="button"
                  onClick={handleRecenter}
                  aria-label="Recenter map to show restaurant, courier, and home"
                  className="absolute top-3 right-3 z-[400] inline-flex items-center gap-1.5 rounded-full bg-white/95 hover:bg-white backdrop-blur-sm border border-[#E5DDD2] hover:border-[#FF5A1F] shadow-md px-3 py-1.5 text-[11px] font-semibold text-[#252833] transition cursor-pointer"
                >
                  <LocateFixed className="h-3.5 w-3.5 text-[#FF5A1F]" />
                  Recenter
                </button>
                {/* Compact Legend */}
                <div className="absolute bottom-3 left-3 z-[400] rounded-2xl bg-white/95 backdrop-blur-sm border border-[#E5DDD2] shadow-md px-3 py-2 flex flex-wrap items-center gap-3 text-[11px] font-semibold text-[#252833]">
                  <span className="inline-flex items-center gap-1.5">
                    <Store className="h-3.5 w-3.5 text-[#14151A]" /> Restaurant
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <Bike className="h-3.5 w-3.5 text-[#FF5A1F]" /> Partner
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <MapPin className="h-3.5 w-3.5 text-emerald-600" /> You
                  </span>
                </div>
              </div>

              {/* Demo Mode Controls */}
              {!isCancelled && !isDelivered && (
                <div className="px-5 py-4 bg-[#FFF8F2] border-t border-[#F1DFCE] flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-[200px]">
                    <div className="flex items-center gap-1.5 text-xs font-bold text-[#9A3412]">
                      <FlaskConical className="h-3.5 w-3.5" />
                      Demo Delivery Mode (Simulated Coordinates)
                    </div>
                    <p className="text-[11px] text-[#7C2D12]/80 mt-0.5">
                      Generates test courier waypoints along the route. Never labeled as live GPS.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    {snapshot.demo_running ? (
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() => handleDemoAction('stop')}
                        className="inline-flex items-center gap-1.5 rounded-full bg-[#14151A] hover:bg-[#2A2E3A] text-white px-4 py-2 text-xs font-semibold transition cursor-pointer disabled:opacity-60"
                      >
                        <Pause className="h-3.5 w-3.5" />
                        Pause Demo
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={actionBusy}
                        onClick={() => handleDemoAction('start')}
                        className="inline-flex items-center gap-1.5 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-4 py-2 text-xs font-semibold shadow-sm transition cursor-pointer disabled:opacity-60"
                      >
                        <Play className="h-3.5 w-3.5" />
                        {(snapshot.demo_step_count || 0) > 0 ? 'Resume Demo' : 'Start Demo Delivery'}
                      </button>
                    )}
                    <button
                      type="button"
                      disabled={actionBusy}
                      onClick={() => handleDemoAction('step')}
                      className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#E5C9B0] hover:border-[#FF5A1F] text-[#9A3412] px-3.5 py-2 text-xs font-semibold transition cursor-pointer disabled:opacity-60"
                    >
                      <StepForward className="h-3.5 w-3.5" />
                      Step Courier
                    </button>
                  </div>
                </div>
              )}
            </div>

            {/* Partner Info Card */}
            <div className="rounded-3xl bg-white border border-[#E5DDD2] p-5 flex flex-wrap items-center justify-between gap-4 shadow-2xs">
              <div className="flex items-center gap-3.5">
                <div className="relative h-12 w-12 rounded-2xl bg-[#FFF2EC] border border-[#FFD8C7] flex items-center justify-center shrink-0">
                  <Bike className="h-6 w-6 text-[#FF5A1F]" />
                  {snapshot.partner_id && (
                    <span
                      className={`absolute -bottom-1 -right-1 h-3.5 w-3.5 rounded-full border-2 border-white ${
                        isLiveGps ? 'bg-emerald-500' : 'bg-amber-400'
                      }`}
                    />
                  )}
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-display font-bold text-sm text-[#14151A]">
                      {snapshot.partner_name || 'Assigning delivery partner...'}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        isLiveGps
                          ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                          : isDemo
                          ? 'bg-amber-50 text-amber-800 border border-amber-200'
                          : 'bg-[#FAF6F0] text-[#646978] border border-[#E5DDD2]'
                      }`}
                    >
                      {isLiveGps ? 'Live GPS' : isDemo ? 'Demo Courier' : 'Pending'}
                    </span>
                  </div>
                  <div className="text-xs text-[#646978] mt-0.5">
                    {snapshot.courier_location
                      ? isLiveGps
                        ? `Live GPS ping · ${snapshot.courier_location.lat.toFixed(4)}, ${snapshot.courier_location.lng.toFixed(4)}`
                        : `Simulated route coord · ${snapshot.courier_location.lat.toFixed(4)}, ${snapshot.courier_location.lng.toFixed(4)}`
                      : 'Waiting for first location update'}
                  </div>
                </div>
              </div>
              {snapshot.partner_id && (
                <div className="text-right shrink-0">
                  <div className="text-[10px] font-semibold uppercase tracking-wider text-[#8B91A1]">Partner ID</div>
                  <span className="font-mono text-[11px] font-bold bg-[#FAF6F0] border border-[#E5DDD2] px-2.5 py-1 rounded-full text-[#14151A] whitespace-nowrap inline-block mt-0.5">
                    {snapshot.partner_id}
                  </span>
                </div>
              )}
            </div>
          </div>

          {/* Right: 7-Stage Progress Timeline & Order Summary */}
          <div className="lg:col-span-5 space-y-4">
            <div className="rounded-3xl bg-white border border-[#E5DDD2] p-5">
              <div className="flex items-center justify-between mb-4">
                <h2 className="font-display font-bold text-base text-[#14151A]">Delivery Progress</h2>
                <span className="text-[11px] font-semibold text-[#FF5A1F]">
                  {isCancelled
                    ? 'Stopped'
                    : `${Math.max(1, snapshot.tracking_stage_index + 1)} / ${snapshot.stages.length}`}
                </span>
              </div>

              <div className="space-y-0">
                {snapshot.stages.map((st, idx) => {
                  const completed = !isCancelled && idx < snapshot.tracking_stage_index;
                  const current = !isCancelled && idx === snapshot.tracking_stage_index;
                  const isLast = idx === snapshot.stages.length - 1;
                  return (
                    <div key={st.key} className="flex gap-3">
                      <div className="flex flex-col items-center">
                        <div
                          className={`h-6 w-6 rounded-full flex items-center justify-center border-2 transition ${
                            completed
                              ? 'bg-emerald-500 border-emerald-500 text-white'
                              : current
                              ? 'bg-[#FF5A1F] border-[#FF5A1F] text-white ring-4 ring-[#FF5A1F]/15'
                              : 'bg-white border-[#D6D0C6] text-transparent'
                          }`}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                        </div>
                        {!isLast && (
                          <div
                            className={`w-0.5 flex-1 min-h-[24px] my-1 rounded-full ${
                              completed ? 'bg-emerald-400' : 'bg-[#EAE2D6]'
                            }`}
                          />
                        )}
                      </div>
                      <div className={`pb-4 ${isLast ? 'pb-0' : ''}`}>
                        <div
                          className={`text-xs font-bold leading-snug ${
                            current
                              ? 'text-[#FF5A1F]'
                              : completed
                              ? 'text-[#14151A]'
                              : 'text-[#9CA3AF]'
                          }`}
                        >
                          {st.label}
                        </div>
                        <div className="text-[11px] text-[#646978] mt-0.5">{st.subtitle}</div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Order Summary */}
            <div className="rounded-3xl bg-white border border-[#E5DDD2] p-5 space-y-3">
              <h2 className="font-display font-bold text-base text-[#14151A]">Order Summary</h2>
              <div className="text-xs text-[#646978] flex items-start gap-2">
                <MapPin className="h-3.5 w-3.5 text-emerald-600 shrink-0 mt-0.5" />
                <div>
                  <span>{snapshot.delivery_address || snapshot.city}</span>
                  {snapshot.destination_is_estimated && (
                    <div className="text-[10px] text-amber-700 mt-0.5 font-medium">
                      Pin uses city-level fallback coordinates (no exact lat/lng saved on profile).
                    </div>
                  )}
                </div>
              </div>

              <div className="divide-y divide-[#F0EAE0] border-y border-[#F0EAE0] py-1">
                {snapshot.items.map((item) => (
                  <div key={item.dish_id} className="py-2 flex justify-between text-xs text-[#252833]">
                    <span>
                      {item.quantity}× {item.dish_name}
                    </span>
                    <span className="font-semibold">₹{item.line_total.toFixed(0)}</span>
                  </div>
                ))}
              </div>

              <div className="space-y-1 text-xs text-[#5A5E6C]">
                <div className="flex justify-between">
                  <span>Subtotal</span>
                  <span>₹{snapshot.subtotal.toFixed(2)}</span>
                </div>
                <div className="flex justify-between">
                  <span>GST (5%)</span>
                  <span>₹{snapshot.tax.toFixed(2)}</span>
                </div>
                <div className="flex justify-between">
                  <span>Delivery fee</span>
                  <span>{snapshot.delivery_fee === 0 ? 'FREE' : `₹${snapshot.delivery_fee.toFixed(2)}`}</span>
                </div>
                <div className="flex justify-between pt-2 border-t border-[#EAE2D6] font-display font-bold text-sm text-[#14151A]">
                  <span>Total Paid</span>
                  <span>₹{snapshot.total.toFixed(2)}</span>
                </div>
              </div>

              {snapshot.can_cancel && (
                <button
                  type="button"
                  disabled={actionBusy}
                  onClick={handleCancelOrder}
                  className="w-full mt-2 inline-flex items-center justify-center gap-1.5 rounded-2xl border border-rose-200 hover:bg-rose-50 text-rose-700 py-2.5 text-xs font-semibold transition cursor-pointer disabled:opacity-60"
                >
                  <XCircle className="h-3.5 w-3.5" />
                  Cancel Order
                </button>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
