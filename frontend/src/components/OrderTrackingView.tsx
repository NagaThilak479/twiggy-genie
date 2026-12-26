import React, { useEffect, useRef, useState } from 'react';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import 'maplibre-gl/dist/maplibre-gl.css';
import maplibreGL from '@maplibre/maplibre-gl-leaflet';
import {
  ArrowLeft,
  Bike,
  CheckCircle2,
  Clock,
  FlaskConical,
  Home,
  LocateFixed,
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

const OPENFREEMAP_LIBERTY_STYLE = 'https://tiles.openfreemap.org/styles/liberty';
const OSM_TILE_URL = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const LIBERTY_ATTRIBUTION =
  '<a href="https://openfreemap.org" target="_blank" rel="noreferrer">OpenFreeMap</a> &copy; <a href="https://www.openmaptiles.org/" target="_blank" rel="noreferrer">OpenMapTiles</a> &copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors';
const OSM_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors';

function makePopupNode(title: string, subtitle: string): HTMLElement {
  const container = document.createElement('div');
  const strong = document.createElement('strong');
  strong.textContent = title;
  container.appendChild(strong);
  container.appendChild(document.createElement('br'));
  const sub = document.createElement('span');
  sub.textContent = subtitle;
  container.appendChild(sub);
  return container;
}

function makeLabeledPinIcon(
  label: string,
  svgInner: string,
  bg: string,
  ringColor: string,
  options?: {
    size?: number;
    anchorOffsetX?: number;
    anchorOffsetY?: number;
    labelPosition?: 'top' | 'bottom';
  }
): L.DivIcon {
  const size = options?.size ?? 34;
  const offsetX = options?.anchorOffsetX ?? 0;
  const offsetY = options?.anchorOffsetY ?? 0;
  const labelPosition = options?.labelPosition ?? 'bottom';

  const wrap = document.createElement('div');
  wrap.style.cssText =
    'display:flex;flex-direction:column;align-items:center;gap:3px;pointer-events:auto;transform:translate(-50%,-50%);width:max-content;';

  const chip = document.createElement('span');
  chip.textContent = label;
  chip.style.cssText =
    'max-width:136px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding:2px 8px;border-radius:9999px;background:rgba(255,255,255,0.96);color:#14151A;font-size:11px;font-weight:700;line-height:1.25;border:1px solid #ECE4D8;box-shadow:0 2px 8px rgba(20,21,26,0.16);';

  const dot = document.createElement('div');
  dot.style.cssText = `width:${size}px;height:${size}px;border-radius:9999px;background:${bg};border:3px solid #fff;box-shadow:0 4px 14px rgba(20,21,26,0.28),0 0 0 3px ${ringColor};display:flex;align-items:center;justify-content:center;color:#fff;flex-shrink:0;`;
  dot.innerHTML = svgInner;

  if (labelPosition === 'top') {
    wrap.appendChild(chip);
    wrap.appendChild(dot);
  } else {
    wrap.appendChild(dot);
    wrap.appendChild(chip);
  }

  return L.divIcon({
    className: 'twiggy-labeled-pin',
    html: wrap,
    iconSize: [0, 0],
    iconAnchor: [-offsetX, -offsetY],
  });
}

const RESTAURANT_SVG =
  '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>';

const HOME_SVG =
  '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 10c0 7-9 13-9 13s-9-6-9-13a9 9 0 0 1 18 0z"/><circle cx="12" cy="10" r="3"/></svg>';

const COURIER_SVG =
  '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><circle cx="18.5" cy="17.5" r="3.5"/><circle cx="5.5" cy="17.5" r="3.5"/><circle cx="15" cy="5" r="1"/><path d="M12 17.5V14l-3-3 4-3 2 3h2"/></svg>';

function isNearPoint(a: [number, number], b: [number, number], thresholdDeg = 0.0014): boolean {
  return Math.abs(a[0] - b[0]) < thresholdDeg && Math.abs(a[1] - b[1]) < thresholdDeg;
}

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

    if (snap.order_status === 'DELIVERED') {
      bounds.extend(custLatLng);
    } else if (snap.courier_location) {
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
      map.fitBounds(bounds, { padding: [58, 58], maxZoom: 15, animate: true });
    } else {
      try {
        map.fitBounds(bounds, { padding: [58, 58], maxZoom: 15, animate: false });
      } finally {
        programmaticMoveRef.current = false;
      }
    }
    fittedRef.current = true;
    if (snap.order_status === 'DELIVERED' || snap.courier_location || courierPosRef.current) {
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
            const deliveredNow = ev.order_status === 'DELIVERED';
            return {
              ...prev,
              courier_location: {
                id: ev.id,
                partner_id: ev.partner_id,
                lat: deliveredNow ? prev.customer_location.lat : ev.lat,
                lng: deliveredNow ? prev.customer_location.lng : ev.lng,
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
              progress: deliveredNow ? 1 : ev.progress,
              remaining_distance_km: deliveredNow ? 0 : ev.remaining_distance_km,
              eta_minutes: deliveredNow ? 0 : ev.eta_minutes,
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

  // Initialize Leaflet map with OpenFreeMap "liberty" vector style + OSM raster fallback
  useEffect(() => {
    const container = mapContainerRef.current;
    if (!container || mapRef.current) return;

    const map = L.map(container, {
      zoomControl: true,
      scrollWheelZoom: false,
      attributionControl: true,
    }).setView([12.9716, 77.5946], 13);

    let fallbackApplied = false;
    let glLayer: L.MaplibreGL | null = null;
    let osmLayer: L.TileLayer | null = null;

    const useOsmFallback = () => {
      if (fallbackApplied || mapRef.current !== map) return;
      fallbackApplied = true;
      try {
        if (glLayer && map.hasLayer(glLayer)) {
          map.removeLayer(glLayer);
        }
      } catch {
        // Ignore teardown issues during fallback swap
      }
      glLayer = null;
      map.attributionControl?.setPrefix('');
      osmLayer = L.tileLayer(OSM_TILE_URL, {
        attribution: OSM_ATTRIBUTION,
        maxZoom: 19,
      }).addTo(map);
    };

    try {
      map.attributionControl?.setPrefix('');
      map.attributionControl?.addAttribution(LIBERTY_ATTRIBUTION);
      glLayer = maplibreGL({
        style: OPENFREEMAP_LIBERTY_STYLE,
        interactive: false,
      }).addTo(map);

      const glMap = glLayer.getMaplibreMap();
      if (glMap) {
        let styleLoaded = false;
        glMap.once('load', () => {
          styleLoaded = true;
        });
        glMap.on('error', () => {
          // If style JSON fails to load (CORS/network/WebGL), swap cleanly to OpenStreetMap tiles
          if (!styleLoaded) {
            useOsmFallback();
          }
        });
        // Safety fallback if vector style never emits load within 6s
        window.setTimeout(() => {
          if (!styleLoaded && !fallbackApplied && mapRef.current === map) {
            useOsmFallback();
          }
        }, 6000);
      } else {
        useOsmFallback();
      }
    } catch {
      useOsmFallback();
    }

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
      if (osmLayer && map.hasLayer(osmLayer)) {
        map.removeLayer(osmLayer);
      }
      if (glLayer && map.hasLayer(glLayer)) {
        try {
          map.removeLayer(glLayer);
        } catch {
          // Ignore MapLibre cleanup issues on unmount
        }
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
    const isDelivered = snapshot.order_status === 'DELIVERED';

    const restIcon = makeLabeledPinIcon(
      snapshot.restaurant_name,
      RESTAURANT_SVG,
      '#14151A',
      'rgba(20,21,26,0.18)',
      { size: 34, labelPosition: 'bottom' }
    );
    const homeIcon = makeLabeledPinIcon(
      'Home',
      HOME_SVG,
      '#10B981',
      'rgba(16,185,129,0.28)',
      { size: 34, labelPosition: 'bottom' }
    );

    if (!restMarkerRef.current) {
      restMarkerRef.current = L.marker(restLatLng, { icon: restIcon, zIndexOffset: 600 })
        .addTo(map)
        .bindPopup(makePopupNode(snapshot.restaurant_name, 'Restaurant'));
    } else {
      restMarkerRef.current.setLatLng(restLatLng);
      restMarkerRef.current.setIcon(restIcon);
    }

    if (!custMarkerRef.current) {
      custMarkerRef.current = L.marker(custLatLng, { icon: homeIcon, zIndexOffset: 650 })
        .addTo(map)
        .bindPopup(makePopupNode('Home', snapshot.delivery_address || snapshot.city));
    } else {
      custMarkerRef.current.setLatLng(custLatLng);
      custMarkerRef.current.setIcon(homeIcon);
    }

    const fullRoute: [number, number][] = snapshot.route.map((p) => [p.lat, p.lng]);
    if (fullRoute.length >= 2) {
      const splitIdx = isDelivered
        ? fullRoute.length - 1
        : Math.max(0, Math.min(fullRoute.length - 1, Math.round(snapshot.progress * (fullRoute.length - 1))));
      const completedPts = isDelivered
        ? fullRoute
        : snapshot.courier_location
          ? fullRoute.slice(0, splitIdx + 1)
          : [];
      const remainingPts = isDelivered ? [] : fullRoute.slice(splitIdx);

      if (!routeHaloRef.current) {
        routeHaloRef.current = L.polyline(fullRoute, {
          color: '#14151A',
          weight: 9,
          opacity: 0.14,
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

    // When DELIVERED, ALWAYS place courier at Home (never stuck at the restaurant end).
    const rawCourier: [number, number] | null = isDelivered
      ? custLatLng
      : snapshot.courier_location
        ? [snapshot.courier_location.lat, snapshot.courier_location.lng]
        : null;

    if (rawCourier) {
      // Offset courier marker visually when near Restaurant or Home so it never hides either pin or label.
      const nearHome = isDelivered || isNearPoint(rawCourier, custLatLng);
      const nearRest = !nearHome && isNearPoint(rawCourier, restLatLng);
      const offsetX = nearHome ? 42 : nearRest ? -42 : 0;
      const offsetY = nearHome || nearRest ? -30 : 0;

      const courierIcon = makeLabeledPinIcon(
        'Courier',
        COURIER_SVG,
        '#FF5A1F',
        'rgba(255,90,31,0.3)',
        {
          size: 38,
          anchorOffsetX: offsetX,
          anchorOffsetY: offsetY,
          labelPosition: 'top',
        }
      );

      const label = isDelivered
        ? 'Delivered at Home'
        : snapshot.courier_location?.source === 'LIVE_GPS'
          ? 'Live GPS Courier'
          : 'Demo simulation courier';

      if (!courierMarkerRef.current) {
        courierMarkerRef.current = L.marker(rawCourier, { icon: courierIcon, zIndexOffset: 500 })
          .addTo(map)
          .bindPopup(makePopupNode(snapshot.partner_name || snapshot.partner_id || 'Courier', label));
        courierPosRef.current = rawCourier;
      } else {
        courierMarkerRef.current.setIcon(courierIcon);
        if (isDelivered) {
          if (animFrameRef.current !== null) {
            cancelAnimationFrame(animFrameRef.current);
            animFrameRef.current = null;
          }
          courierMarkerRef.current.setLatLng(rawCourier);
          courierPosRef.current = rawCourier;
        } else {
          const start = courierPosRef.current || rawCourier;
          const distChanged =
            Math.abs(start[0] - rawCourier[0]) > 1e-6 ||
            Math.abs(start[1] - rawCourier[1]) > 1e-6;
          if (distChanged) {
            if (animFrameRef.current !== null) cancelAnimationFrame(animFrameRef.current);
            const durationMs = 850;
            const startedAt = performance.now();
            const animate = (now: number) => {
              const t = Math.min(1, (now - startedAt) / durationMs);
              const eased = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
              const lat = start[0] + (rawCourier[0] - start[0]) * eased;
              const lng = start[1] + (rawCourier[1] - start[1]) * eased;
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
        }
        courierMarkerRef.current.setPopupContent(
          makePopupNode(snapshot.partner_name || snapshot.partner_id || 'Courier', label)
        );
      }
    }

    if (!fittedRef.current || ((rawCourier || snapshot.courier_location) && !courierFittedRef.current && !userInteractedRef.current)) {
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
      <div className="h-full flex items-center justify-center bg-[#FFFBF5] text-sm text-[#646978]">
        <RefreshCw className="h-4 w-4 animate-spin text-[#FF5A1F] mr-2" />
        Loading order tracking...
      </div>
    );
  }

  if (error && !snapshot) {
    return (
      <div className="h-full flex flex-col items-center justify-center bg-[#FFFBF5] px-6 text-center">
        <div className="h-14 w-14 rounded-2xl bg-rose-50 border border-rose-200 flex items-center justify-center mb-4">
          <ShieldAlert className="h-7 w-7 text-rose-600" />
        </div>
        <h2 className="font-display text-xl font-bold text-[#14151A]">Unable to open tracking</h2>
        <p className="text-sm text-[#646978] mt-1.5 max-w-md">{error}</p>
        <button
          type="button"
          onClick={onBack}
          className="mt-5 inline-flex items-center gap-2 rounded-full bg-white hover:bg-[#FFF2EC] text-[#FF5A1F] border border-[#FF5A1F] px-5 py-2.5 text-xs font-bold cursor-pointer"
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

  const statusHeadline = isCancelled
    ? 'Order cancelled'
    : isDelivered
      ? 'Delivered — enjoy your meal!'
      : snapshot.order_status === 'OUT_FOR_DELIVERY'
        ? `Arriving in ~${snapshot.eta_minutes} min`
        : snapshot.order_status === 'PREPARING'
          ? `Preparing · ~${snapshot.eta_minutes} min`
          : snapshot.order_status === 'ACCEPTED'
            ? `Confirmed · ~${snapshot.eta_minutes} min`
            : `Order placed · ~${snapshot.eta_minutes} min`;

  return (
    <div className="h-full overflow-y-auto bg-[#FFFBF5]">
      <div className="max-w-5xl mx-auto px-4 sm:px-6 py-5 space-y-4">
        {/* Clean Header */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={onBack}
              className="h-10 w-10 rounded-full bg-white border border-[#ECE4D8] hover:border-[#FF5A1F] flex items-center justify-center text-[#14151A] transition cursor-pointer shrink-0"
              aria-label="Back to My Orders"
            >
              <ArrowLeft className="h-4 w-4" />
            </button>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="font-display text-lg sm:text-xl font-extrabold text-[#14151A] truncate">
                  {snapshot.restaurant_name}
                </h1>
                <span className="font-mono text-[11px] font-semibold bg-white border border-[#ECE4D8] px-2 py-0.5 rounded-full text-[#646978]">
                  {snapshot.order_id}
                </span>
              </div>
              <p className="text-xs text-[#646978] truncate">
                {snapshot.delivery_address || snapshot.city}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            {isLiveGps ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#FFF2EC] border border-[#FFD5C2] px-2.5 py-1 text-[11px] font-bold text-[#E04610]">
                <Radio className="h-3 w-3 text-[#FF5A1F] animate-pulse" />
                Live GPS
              </span>
            ) : isDemo ? (
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#ECE4D8] px-2.5 py-1 text-[11px] font-semibold text-[#646978]">
                <FlaskConical className="h-3 w-3 text-[#FF5A1F]" />
                Demo simulation
              </span>
            ) : null}

            <button
              type="button"
              onClick={() => loadSnapshot()}
              aria-label="Refresh tracking"
              title="Refresh tracking"
              className="h-8 w-8 rounded-full bg-white border border-[#ECE4D8] hover:border-[#FF5A1F] flex items-center justify-center text-[#14151A] transition cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${sseState === 'connected' ? 'text-[#FF5A1F]' : 'text-[#646978]'}`} />
            </button>
          </div>
        </div>

        {error && (
          <div className="rounded-2xl bg-rose-50 border border-rose-200 px-4 py-2.5 text-xs font-medium text-rose-700">
            {error}
          </div>
        )}

        {/* Main Card: Status + ETA + Map */}
        <div className="rounded-3xl overflow-hidden bg-white border border-[#ECE4D8] shadow-[0_1px_2px_rgba(20,21,26,0.06),0_12px_32px_rgba(20,21,26,0.10)]">
          {/* Status & ETA Strip — Light Card */}
          <div className="px-5 py-4 bg-white text-[#14151A] border-b border-[#ECE4D8] flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <div
                className={`h-11 w-11 rounded-2xl flex items-center justify-center shrink-0 ${
                  isCancelled ? 'bg-rose-600 text-white' : 'bg-[#FF5A1F] text-white shadow-sm shadow-[#FF5A1F]/25'
                }`}
              >
                {isDelivered ? (
                  <CheckCircle2 className="h-5 w-5 text-white" />
                ) : isCancelled ? (
                  <XCircle className="h-5 w-5 text-white" />
                ) : snapshot.order_status === 'OUT_FOR_DELIVERY' ? (
                  <Bike className="h-5 w-5 text-white" />
                ) : (
                  <Clock className="h-5 w-5 text-white" />
                )}
              </div>
              <div>
                <div className="text-[11px] font-bold uppercase tracking-wider text-[#FF5A1F]">
                  {snapshot.tracking_stage_label}
                </div>
                <div className="font-display text-lg sm:text-xl font-extrabold leading-tight text-[#14151A]">
                  {statusHeadline}
                </div>
              </div>
            </div>

            {!isCancelled && (
              <div className="text-right text-xs">
                <div className="text-[#646978] text-[10px] font-semibold uppercase tracking-wide">
                  {isDelivered ? 'Distance' : 'Remaining'}
                </div>
                <div className="font-bold text-sm tabular-nums text-[#14151A]">
                  {isDelivered ? `${snapshot.total_distance_km.toFixed(1)} km` : `${snapshot.remaining_distance_km.toFixed(1)} km`}
                </div>
              </div>
            )}
          </div>

          {/* Clean Map */}
          <div className="relative h-[360px] sm:h-[440px] w-full bg-[#EFEAE2]">
            <div ref={mapContainerRef} className="w-full h-full z-0" />
            <button
              type="button"
              onClick={handleRecenter}
              aria-label="Recenter map to show restaurant, courier, and home"
              className="absolute top-3 right-3 z-[400] inline-flex items-center gap-1.5 rounded-full bg-white/95 hover:bg-white border border-[#ECE4D8] hover:border-[#FF5A1F] shadow-md px-3 py-1.5 text-[11px] font-bold text-[#14151A] transition cursor-pointer"
            >
              <LocateFixed className="h-3.5 w-3.5 text-[#FF5A1F]" />
              Recenter
            </button>

            <div className="absolute bottom-3 left-3 z-[400] rounded-full bg-white/95 border border-[#ECE4D8] shadow-md px-3 py-1.5 flex items-center gap-3 text-[11px] font-semibold text-[#14151A]">
              <span className="inline-flex items-center gap-1">
                <Store className="h-3.5 w-3.5 text-[#14151A]" /> Restaurant
              </span>
              <span className="inline-flex items-center gap-1">
                <Bike className="h-3.5 w-3.5 text-[#FF5A1F]" /> Courier
              </span>
              <span className="inline-flex items-center gap-1">
                <Home className="h-3.5 w-3.5 text-[#FF5A1F]" /> Home
              </span>
            </div>
          </div>

          {/* Compact Demo Controls (only while active) */}
          {!isCancelled && !isDelivered && (
            <div className="px-4 py-3 bg-[#FFFBF5] border-t border-[#ECE4D8] flex flex-wrap items-center justify-between gap-2">
              <div className="min-w-[200px]">
                <span className="block text-[11px] font-semibold text-[#14151A]">
                  {snapshot.partner_name ? `${snapshot.partner_name}` : 'Demo delivery'}
                </span>
                <span className="block text-[11px] text-[#646978]">
                  Tap Start demo to watch the courier move along the route, or Step to move one stop at a time.
                </span>
              </div>
              <div className="flex items-center gap-2">
                {snapshot.demo_running ? (
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => handleDemoAction('stop')}
                    className="inline-flex items-center gap-1.5 rounded-full bg-white hover:bg-[#FFF2EC] text-[#FF5A1F] border border-[#FF5A1F] px-3.5 py-1.5 text-xs font-bold transition cursor-pointer disabled:opacity-60"
                  >
                    <Pause className="h-3.5 w-3.5" />
                    Pause
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={actionBusy}
                    onClick={() => handleDemoAction('start')}
                    className="btn-orange inline-flex items-center gap-1.5 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-3.5 py-1.5 text-xs font-bold cursor-pointer disabled:opacity-60"
                  >
                    <Play className="h-3.5 w-3.5" />
                    {(snapshot.demo_step_count || 0) > 0 ? 'Resume' : 'Start demo'}
                  </button>
                )}
                <button
                  type="button"
                  disabled={actionBusy}
                  onClick={() => handleDemoAction('step')}
                  className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#ECE4D8] hover:border-[#FF5A1F] text-[#14151A] px-3 py-1.5 text-xs font-semibold transition cursor-pointer disabled:opacity-60"
                >
                  <StepForward className="h-3.5 w-3.5 text-[#FF5A1F]" />
                  Step
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Short Timeline + Compact Order Actions */}
        <div className="card-elevated rounded-3xl bg-white border border-[#ECE4D8] p-5 space-y-4">
          {!isCancelled ? (
            <div className="grid grid-cols-5 gap-2" aria-label="Order timeline">
              {FIVE_STAGES.map((stage, i) => {
                const done = fiveStageIdx >= 0 && i < fiveStageIdx;
                const current = fiveStageIdx === i;
                return (
                  <div key={stage.key} className="space-y-1.5 text-center">
                    <div className="flex items-center justify-center">
                      <span
                        className={`h-6 w-6 rounded-full flex items-center justify-center text-[10px] font-bold transition ${
                          done || (current && isDelivered)
                            ? 'bg-[#FF5A1F] text-white'
                            : current
                              ? 'bg-[#FF5A1F] text-white ring-4 ring-[#FF5A1F]/15'
                              : 'bg-[#ECE4D8] text-[#646978]'
                        }`}
                      >
                        {done || (current && isDelivered) ? <CheckCircle2 className="h-3.5 w-3.5" /> : i + 1}
                      </span>
                    </div>
                    <div
                      className={`h-1 rounded-full ${
                        done || (current && isDelivered) || current
                          ? 'bg-[#FF5A1F]'
                          : 'bg-[#ECE4D8]'
                      }`}
                    />
                    <div
                      className={`text-[10px] sm:text-xs font-semibold truncate ${
                        current
                          ? 'text-[#E04610]'
                          : done
                            ? 'text-[#14151A]'
                            : 'text-[#8B91A1]'
                      }`}
                    >
                      {stage.label}
                    </div>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="rounded-2xl bg-rose-50 border border-rose-200 px-4 py-3 text-xs font-semibold text-rose-700 flex items-center gap-2">
              <XCircle className="h-4 w-4 shrink-0" />
              This order was cancelled.
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-[#ECE4D8] text-xs">
            <div className="text-[#646978]">
              <span className="font-bold text-[#14151A]">{snapshot.items.length} item(s)</span>
              {' · '}
              <span className="font-bold text-[#14151A]">₹{snapshot.total.toFixed(2)}</span>
              {snapshot.partner_name ? ` · ${snapshot.partner_name}` : ''}
            </div>

            {snapshot.can_cancel && (
              <button
                type="button"
                disabled={actionBusy}
                onClick={handleCancelOrder}
                className="inline-flex items-center gap-1.5 rounded-full border border-rose-200 hover:bg-rose-50 text-rose-700 px-4 py-1.5 text-xs font-semibold transition cursor-pointer disabled:opacity-60"
              >
                <XCircle className="h-3.5 w-3.5" />
                Cancel Order
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
