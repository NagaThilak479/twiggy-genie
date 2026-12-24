import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Clock,
  Cpu,
  Gauge,
  Layers,
  Play,
  Radio,
  ShieldAlert,
  ShieldCheck,
  Square,
  Terminal,
  XCircle,
} from 'lucide-react';
import {
  api,
  type MonitoringEvent,
  type MonitoringMetrics,
  type MonitoringRun,
  subscribeMonitoringSSE,
} from '../services/api';

type Mode = 'single' | 'group' | 'full';
type StreamSource = 'live' | 'run';

interface ConfigData {
  active_provider: string;
  default_model: string;
  providers: Array<{ id: string; label: string; configured: boolean; default_model: string }>;
  groups: Array<{ id: string; label: string; count: number; intent_ids: number[] }>;
  intents: Array<{
    id: number;
    text: string;
    city: string;
    diet: string;
    allergens: string[];
    budget?: number | null;
  }>;
}

const fmt = (val: number | null | undefined, suffix = '') =>
  val === null || val === undefined ? '—' : `${val}${suffix}`;

export function formatLastLlmStatus(ev?: MonitoringEvent): string {
  if (!ev) return '—';
  if (ev.event_type === 'llm_timeout') {
    return `TIMEOUT (${String(ev.payload.error || 'ReadTimeout')})`;
  }
  if (ev.event_type === 'llm_error') {
    return `ERROR (${String(ev.payload.reason || 'error')})`;
  }
  if (ev.event_type === 'llm_http_response') {
    return `HTTP ${String(ev.payload.status_code)}`;
  }
  return ev.event_type;
}

export function formatEstimatedCost(params: {
  actualProvider: string;
  reportedCost: number | null | undefined;
  sawRealTokens: boolean;
  fallbackCount: number;
  hasAnyEvents: boolean;
  inFlight?: boolean;
  costIsPartial?: boolean;
}): { text: string; subLabel: string; isPartialOrUnknown: boolean } {
  const {
    actualProvider,
    reportedCost,
    sawRealTokens,
    fallbackCount,
    hasAnyEvents,
    inFlight = false,
    costIsPartial = false,
  } = params;
  if (!hasAnyEvents) {
    return { text: '—', subLabel: 'no requests', isPartialOrUnknown: false };
  }
  const costNum = Number(reportedCost ?? 0);
  const isLocal = actualProvider === 'local_rule_engine' || actualProvider === 'local';
  if (inFlight) {
    if (costNum > 0) {
      return {
        text: `~$${costNum.toFixed(6)} (partial)`,
        subLabel: 'in flight; partial tokens so far',
        isPartialOrUnknown: true,
      };
    }
    return {
      text: '— (pending)',
      subLabel: 'in flight; awaiting final usage',
      isPartialOrUnknown: true,
    };
  }
  if (costIsPartial || (fallbackCount > 0 && sawRealTokens)) {
    if (costNum > 0) {
      return {
        text: `~$${costNum.toFixed(6)} (partial)`,
        subLabel: 'partial tokens billed before fallback',
        isPartialOrUnknown: true,
      };
    }
    return { text: '— (partial)', subLabel: 'partial tokens only; total unbilled', isPartialOrUnknown: true };
  }
  if (fallbackCount > 0 && !sawRealTokens && costNum === 0) {
    return { text: '— (unknown)', subLabel: 'external call failed before usage', isPartialOrUnknown: true };
  }
  if (isLocal && !sawRealTokens && fallbackCount === 0) {
    return { text: '$0.00 (local)', subLabel: 'no external LLM used', isPartialOrUnknown: false };
  }
  if (!isLocal && costNum === 0) {
    return { text: '— (unknown)', subLabel: 'usage/cost unavailable', isPartialOrUnknown: true };
  }
  return { text: `$${costNum.toFixed(6)}`, subLabel: 'estimated rate', isPartialOrUnknown: false };
}

export function deriveLatestRequestState(events: MonitoringEvent[], runStatus?: string) {
  const rev = [...events].reverse();
  const lastReqStart = rev.find((e) => e.event_type === 'request_started' || e.event_type === 'eval_test_started');
  const lastActualReqStart = rev.find((e) => e.event_type === 'request_started');
  const latestReqId =
    lastReqStart?.event_type === 'request_started'
      ? lastReqStart.request_id
      : lastActualReqStart && rev.indexOf(lastReqStart!) > rev.indexOf(lastActualReqStart)
      ? lastActualReqStart.request_id
      : null;

  const latestReqEvents = latestReqId
    ? events.filter((e) => e.request_id === latestReqId)
    : [];
  const lastReqDone = [...latestReqEvents].reverse().find((e) => e.event_type === 'request_completed');
  const lastLlm = [...latestReqEvents]
    .reverse()
    .find((e) => ['llm_http_response', 'llm_timeout', 'llm_error'].includes(e.event_type));
  const lastFallback = [...latestReqEvents].reverse().find((e) => e.event_type === 'llm_fallback');
  const lastRetry = [...latestReqEvents].reverse().find((e) => e.event_type === 'llm_retry');
  const latestRetries = latestReqEvents.filter((e) => e.event_type === 'llm_retry').length;
  const terminalRun = runStatus === 'COMPLETED' || runStatus === 'FAILED' || runStatus === 'CANCELLED';
  const inFlight = Boolean(lastReqStart && !lastReqDone && !terminalRun);

  return {
    lastReqStart,
    latestReqId,
    latestReqEvents,
    lastReqDone,
    lastLlm,
    lastFallback,
    lastRetry,
    latestRetries,
    inFlight,
  };
}

const severityColor = (sev: string) => {
  if (sev === 'success') return 'text-emerald-400 bg-emerald-500/10 border-emerald-500/30';
  if (sev === 'warning') return 'text-amber-300 bg-amber-500/10 border-amber-500/30';
  if (sev === 'error') return 'text-rose-400 bg-rose-500/10 border-rose-500/30';
  return 'text-sky-300 bg-sky-500/10 border-sky-500/30';
};

export const LiveTestingView: React.FC = () => {
  const [config, setConfig] = useState<ConfigData | null>(null);
  const [runs, setRuns] = useState<MonitoringRun[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [streamSource, setStreamSource] = useState<StreamSource>('live');
  const [connState, setConnState] = useState<'connected' | 'reconnecting' | 'closed'>('closed');

  const [mode, setMode] = useState<Mode>('single');
  const [provider, setProvider] = useState<string>('');
  const [model, setModel] = useState<string>('');
  const [intentId, setIntentId] = useState<number>(1);
  const [customPrompt, setCustomPrompt] = useState<string>('');
  const [groupName, setGroupName] = useState<string>('quick_smoke');

  const [events, setEvents] = useState<MonitoringEvent[]>([]);
  const seenIdsRef = useRef<Set<number>>(new Set());
  const [expandedTools, setExpandedTools] = useState<Set<number>>(new Set());
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadConfigAndRuns = async () => {
    try {
      const [cfg, runList] = await Promise.all([api.monitoringConfig(), api.monitoringRuns()]);
      setConfig(cfg);
      setRuns(runList);
      setProvider((prev) => {
        if (prev) return prev;
        const initProv = cfg.active_provider || 'local';
        const match = cfg.providers.find((x) => x.id === initProv);
        setModel(cfg.default_model || match?.default_model || '');
        return initProv;
      });
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load monitoring config');
    }
  };

  useEffect(() => {
    loadConfigAndRuns();
  }, []);

  // Reconnect-safe SSE subscription (zero duplicate events via monotonic id Set)
  useEffect(() => {
    if (streamSource === 'run' && !selectedRunId) return;
    seenIdsRef.current = new Set();
    setEvents([]);

    const path =
      streamSource === 'live'
        ? '/api/monitoring/live/stream'
        : `/api/monitoring/runs/${encodeURIComponent(selectedRunId!)}/stream`;

    const unsub = subscribeMonitoringSSE(
      path,
      0,
      (ev) => {
        if (seenIdsRef.current.has(ev.id)) return;
        seenIdsRef.current.add(ev.id);
        setEvents((prev) => [...prev.slice(-499), ev]);

        if (ev.event_type === 'eval_test_completed' || ev.event_type === 'run_completed' || ev.event_type === 'run_failed') {
          api.monitoringRuns().then(setRuns).catch(() => {});
        }
      },
      (st) => setConnState(st)
    );

    return unsub;
  }, [streamSource, selectedRunId]);

  const activeRun = useMemo(
    () => (selectedRunId ? runs.find((r) => r.id === selectedRunId) || null : null),
    [runs, selectedRunId]
  );

  // Derive live telemetry purely from actual streamed events (never fabricated).
  // Latest-request fields (provider, status, fallback banner, in-flight state) are
  // strictly scoped to the newest request_id so outdated fallback/partial states clear.
  const telemetry = useMemo(() => {
    const toolCalls = events.filter((e) => e.event_type === 'mcp_tool_completed');
    const safetyEvents = events.filter((e) =>
      ['cart_mutation', 'order_preview', 'order_placed', 'order_cancelled', 'safety_violation'].includes(e.event_type)
    );
    const llmResponses = events.filter((e) => e.event_type === 'llm_http_response');
    const retries = events.filter((e) => e.event_type === 'llm_retry').length;
    const timeouts = events.filter((e) => e.event_type === 'llm_timeout').length;
    const fallbacks = events.filter((e) => e.event_type === 'llm_fallback');
    const errors429 = llmResponses.filter((e) => e.payload.status_code === 429).length;
    const errors503 = llmResponses.filter((e) => e.payload.status_code === 503).length;

    const latest = deriveLatestRequestState(events, streamSource === 'run' ? activeRun?.status : undefined);
    const latestLlmResponses = latest.latestReqEvents.filter((e) => e.event_type === 'llm_http_response');

    const completedTests = events.filter((e) => e.event_type === 'eval_test_completed');
    const lastMetricsEv = [...completedTests, ...events.filter((e) => e.event_type === 'run_completed')]
      .reverse()
      .find((e) => e.payload.metrics);

    const runMetrics: MonitoringMetrics | null =
      (lastMetricsEv?.payload.metrics as MonitoringMetrics | undefined) ||
      activeRun?.summary?.metrics ||
      null;

    // In "My Live Traffic" mode, reflect latest request tokens/cost/partial state;
    // in "Evaluation Run" mode, aggregate across the isolated run.
    const scopeResponses = streamSource === 'live' ? latestLlmResponses : llmResponses;
    const totalInTokens = scopeResponses.reduce(
      (acc, e) => acc + (typeof e.payload.input_tokens === 'number' ? e.payload.input_tokens : 0),
      0
    );
    const totalOutTokens = scopeResponses.reduce(
      (acc, e) => acc + (typeof e.payload.output_tokens === 'number' ? e.payload.output_tokens : 0),
      0
    );
    const sawRealTokens = scopeResponses.some(
      (e) => typeof e.payload.input_tokens === 'number' || typeof e.payload.output_tokens === 'number'
    );
    const scopeFallbackCount = streamSource === 'live' ? (latest.lastFallback ? 1 : 0) : fallbacks.length;
    const latestCostIsPartial = Boolean(
      latest.lastReqDone?.payload.cost_is_partial ||
        (streamSource === 'live' && latest.lastFallback && sawRealTokens)
    );
    const runPartialCost = events
      .filter((e) => e.event_type === 'request_completed' && e.payload.cost_is_partial)
      .length > 0;
    const totalLatencyCost =
      streamSource === 'live'
        ? Number(
            latest.lastReqDone?.payload.estimated_cost_usd ??
              latest.lastFallback?.payload.partial_estimated_cost_usd ??
              0
          )
        : events
            .filter((e) => e.event_type === 'request_completed')
            .reduce((acc, e) => acc + Number(e.payload.estimated_cost_usd || 0), 0);

    return {
      toolCalls,
      safetyEvents,
      retries,
      latestRetries: latest.latestRetries,
      timeouts,
      fallbackCount: fallbacks.length,
      scopeFallbackCount,
      errors429,
      errors503,
      lastReqStart: latest.lastReqStart,
      lastReqDone: latest.lastReqDone,
      lastLlm: latest.lastLlm,
      lastFallback: latest.lastFallback,
      lastRetry: latest.lastRetry,
      inFlight: latest.inFlight,
      runMetrics,
      totalInTokens,
      totalOutTokens,
      sawRealTokens,
      costIsPartial: streamSource === 'live' ? latestCostIsPartial : runPartialCost,
      totalLatencyCost,
    };
  }, [events, activeRun, streamSource]);

  const handleStart = async () => {
    setError(null);
    setStarting(true);
    try {
      const created = await api.startMonitoringRun({
        mode,
        provider,
        model: model.trim() || undefined,
        intent_id: mode === 'single' && !customPrompt.trim() ? intentId : undefined,
        custom_prompt: mode === 'single' && customPrompt.trim() ? customPrompt.trim() : undefined,
        group_name: mode === 'group' ? groupName : undefined,
      });
      // Immediately clear previous run/live status so stale banners never bleed into the new run
      seenIdsRef.current = new Set();
      setEvents([]);
      setExpandedTools(new Set());
      setRuns((prev) => [created, ...prev.filter((r) => r.id !== created.id)]);
      setSelectedRunId(created.id);
      setStreamSource('run');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to start run');
    } finally {
      setStarting(false);
    }
  };

  const handleCancel = async () => {
    if (!selectedRunId) return;
    try {
      await api.cancelMonitoringRun(selectedRunId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cancel failed');
    }
  };

  const toggleExpand = (id: number) => {
    setExpandedTools((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const isRunning = activeRun?.status === 'RUNNING';
  const progressPct =
    activeRun && activeRun.total_tests > 0
      ? Math.round((activeRun.completed_tests / activeRun.total_tests) * 100)
      : 0;

  const actualProvider = telemetry.lastReqDone
    ? String(telemetry.lastReqDone.payload.actual_provider || '—')
    : telemetry.inFlight
    ? telemetry.lastRetry
      ? `retrying (${String(telemetry.lastRetry.payload.provider || telemetry.lastReqStart?.payload.requested_provider || 'llm')})`
      : String(telemetry.lastLlm?.payload.provider || 'pending')
    : String(telemetry.lastLlm?.payload.provider || '—');
  const isLocalActual = actualProvider === 'local_rule_engine' || actualProvider === 'local';
  const costDisplay = formatEstimatedCost({
    actualProvider,
    reportedCost:
      streamSource === 'run'
        ? telemetry.runMetrics?.estimated_cost_usd ?? telemetry.totalLatencyCost
        : telemetry.totalLatencyCost,
    sawRealTokens: telemetry.sawRealTokens,
    fallbackCount: telemetry.scopeFallbackCount,
    hasAnyEvents: Boolean(telemetry.lastReqStart || telemetry.lastReqDone || telemetry.lastLlm || (streamSource === 'run' && telemetry.runMetrics?.completed)),
    inFlight: telemetry.inFlight,
    costIsPartial: telemetry.costIsPartial,
  });
  const lastStatusText = formatLastLlmStatus(telemetry.lastLlm);
  const lastStatusIsError =
    telemetry.lastLlm?.event_type === 'llm_timeout' || telemetry.lastLlm?.event_type === 'llm_error';

  return (
    <div className="h-full overflow-y-auto bg-[#0B0E14] text-slate-100 p-4 md:p-6">
      <div className="max-w-[1440px] mx-auto space-y-5">
        {/* Top Console Header */}
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-[#1E2636] bg-[#121722] px-5 py-4">
          <div className="flex items-center gap-3">
            <div className="h-10 w-10 rounded-xl bg-gradient-to-br from-[#FF5A1F] to-amber-500 flex items-center justify-center shadow-lg shadow-[#FF5A1F]/20">
              <Activity className="h-5 w-5 text-white" />
            </div>
            <div>
              <h2 className="font-display text-base font-bold text-white flex items-center gap-2">
                Live Testing & Observability Console
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-mono font-semibold border ${
                    connState === 'connected'
                      ? 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                      : 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                  }`}
                >
                  <Radio className="h-3 w-3 animate-pulse" />
                  {connState.toUpperCase()}
                </span>
              </h2>
              <p className="text-[11px] text-slate-400">
                Real SSE events from LLM HTTP calls, retries, MCP tool execution, cart safety, and evaluation runs. No simulated data.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <div className="inline-flex rounded-xl bg-[#0B0E14] border border-[#1E2636] p-1 text-xs">
              <button
                type="button"
                onClick={() => setStreamSource('live')}
                className={`px-3 py-1 rounded-lg font-medium cursor-pointer transition ${
                  streamSource === 'live' ? 'bg-[#1F2937] text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                My Live Traffic
              </button>
              <button
                type="button"
                onClick={() => {
                  if (!selectedRunId && runs.length > 0) setSelectedRunId(runs[0].id);
                  setStreamSource('run');
                }}
                className={`px-3 py-1 rounded-lg font-medium cursor-pointer transition ${
                  streamSource === 'run' ? 'bg-[#1F2937] text-white' : 'text-slate-400 hover:text-white'
                }`}
              >
                Evaluation Run
              </button>
            </div>

            {runs.length > 0 && (
              <select
                id="lt-run-select"
                name="run_id"
                aria-label="Select evaluation run"
                value={selectedRunId || ''}
                onChange={(e) => {
                  setSelectedRunId(e.target.value || null);
                  setStreamSource('run');
                }}
                className="rounded-xl bg-[#0B0E14] border border-[#1E2636] px-3 py-1.5 text-[11px] font-mono text-slate-200"
              >
                <option value="">Select run...</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.id} · {r.mode} · {r.requested_provider} · {r.status}
                  </option>
                ))}
              </select>
            )}
          </div>
        </div>

        {/* Evaluation Controls */}
        <div className="rounded-2xl border border-[#1E2636] bg-[#121722] p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
              <Layers className="h-4 w-4 text-[#FF7A45]" />
              Evaluation Runner Controls
            </div>
            <span className="text-[11px] text-slate-400">Never auto-runs · Serialized lock prevents parallel corruption</span>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-12 gap-3">
            <div className="md:col-span-2">
              <label htmlFor="lt-provider" className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">Provider</label>
              <select
                id="lt-provider"
                name="provider"
                value={provider}
                onChange={(e) => {
                  const p = e.target.value;
                  setProvider(p);
                  const found = config?.providers.find((x) => x.id === p);
                  if (found) setModel(found.default_model);
                }}
                className="w-full rounded-xl bg-[#0B0E14] border border-[#242E42] px-3 py-2 text-xs text-slate-100"
              >
                {(config?.providers || []).map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label} {p.configured ? '●' : '(no key)'}
                  </option>
                ))}
              </select>
            </div>

            <div className="md:col-span-3">
              <label htmlFor="lt-model" className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">Model Override</label>
              <input
                id="lt-model"
                name="model"
                type="text"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder="provider default"
                className="w-full rounded-xl bg-[#0B0E14] border border-[#242E42] px-3 py-2 text-xs font-mono text-slate-100"
              />
            </div>

            <div className="md:col-span-2">
              <label htmlFor="lt-mode" className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">Mode</label>
              <select
                id="lt-mode"
                name="mode"
                value={mode}
                onChange={(e) => setMode(e.target.value as Mode)}
                className="w-full rounded-xl bg-[#0B0E14] border border-[#242E42] px-3 py-2 text-xs text-slate-100"
              >
                <option value="single">Single Test</option>
                <option value="group">Test Group</option>
                <option value="full">Full 40 Intents</option>
              </select>
            </div>

            <div className="md:col-span-3">
              {mode === 'single' && (
                <>
                  <label htmlFor="lt-intent" className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">Intent (or type custom below)</label>
                  <select
                    id="lt-intent"
                    name="intent_id"
                    value={intentId}
                    onChange={(e) => setIntentId(Number(e.target.value))}
                    className="w-full rounded-xl bg-[#0B0E14] border border-[#242E42] pl-3 pr-8 py-2 text-xs text-slate-100 truncate"
                  >
                    {(config?.intents || []).map((i) => (
                      <option key={i.id} value={i.id}>
                        #{i.id} ({i.city}) — {i.text.slice(0, 42)}
                      </option>
                    ))}
                  </select>
                </>
              )}
              {mode === 'group' && (
                <>
                  <label htmlFor="lt-group" className="block text-[10px] uppercase tracking-wider text-slate-400 mb-1">Group</label>
                  <select
                    id="lt-group"
                    name="group_name"
                    value={groupName}
                    onChange={(e) => setGroupName(e.target.value)}
                    className="w-full rounded-xl bg-[#0B0E14] border border-[#242E42] px-3 py-2 text-xs text-slate-100"
                  >
                    {(config?.groups || []).map((g) => (
                      <option key={g.id} value={g.id}>
                        {g.label} ({g.count})
                      </option>
                    ))}
                  </select>
                </>
              )}
              {mode === 'full' && (
                <div className="h-full flex items-end pb-2 text-[11px] text-amber-300">
                  Runs all 40 intents sequentially (live LLMs may hit rate limits).
                </div>
              )}
            </div>

            <div className="md:col-span-2 flex items-end gap-2">
              <button
                type="button"
                onClick={handleStart}
                disabled={starting || isRunning}
                className="flex-1 inline-flex items-center justify-center gap-1.5 rounded-xl bg-[#FF5A1F] hover:bg-[#E04610] text-white px-3 py-2 text-xs font-semibold transition disabled:opacity-50 cursor-pointer"
              >
                <Play className="h-3.5 w-3.5" />
                {starting ? 'Starting...' : 'Run'}
              </button>
              {isRunning && (
                <button
                  type="button"
                  onClick={handleCancel}
                  className="inline-flex items-center justify-center rounded-xl bg-rose-600/20 border border-rose-500/40 text-rose-300 hover:bg-rose-600/30 px-3 py-2 text-xs font-semibold cursor-pointer"
                  title="Cancel active run"
                >
                  <Square className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
          </div>

          {mode === 'single' && (
            <div>
              <label htmlFor="lt-custom-prompt" className="sr-only">Custom test prompt</label>
              <input
                id="lt-custom-prompt"
                name="custom_prompt"
                type="text"
                value={customPrompt}
                onChange={(e) => setCustomPrompt(e.target.value)}
                placeholder="Optional custom prompt (e.g., Find vegetarian restaurants in Chennai that offer affordable meals)"
                className="w-full rounded-xl bg-[#0B0E14] border border-[#242E42] px-3.5 py-2 text-xs text-slate-100 placeholder:text-slate-500"
              />
            </div>
          )}

          {error && (
            <div className="rounded-xl bg-rose-500/10 border border-rose-500/30 px-3 py-2 text-xs text-rose-300">
              {error}
            </div>
          )}

          {/* Evaluation Progress Counters */}
          {activeRun && (
            <div className="pt-2 border-t border-[#1E2636] space-y-3">
              <div className="flex items-center justify-between text-[11px] font-mono">
                <span className="text-slate-300">
                  Run <strong className="text-white">{activeRun.id}</strong> · {activeRun.status}
                </span>
                <span className="text-slate-400">
                  {activeRun.completed_tests} / {activeRun.total_tests} ({progressPct}%)
                </span>
              </div>
              <div className="h-2 rounded-full bg-[#0B0E14] overflow-hidden border border-[#1E2636]">
                <div
                  className="h-full bg-gradient-to-r from-[#FF5A1F] to-emerald-400 transition-all duration-300"
                  style={{ width: `${progressPct}%` }}
                />
              </div>
              <div className="grid grid-cols-3 sm:grid-cols-9 gap-2 text-center font-mono">
                {[
                  { label: 'Total', value: activeRun.total_tests, cls: 'text-white' },
                  { label: 'Done', value: activeRun.completed_tests, cls: 'text-sky-300' },
                  { label: 'Running', value: isRunning ? 1 : 0, cls: 'text-amber-300' },
                  { label: 'Passed', value: telemetry.runMetrics?.passed ?? 0, cls: 'text-emerald-400' },
                  { label: 'Failed', value: telemetry.runMetrics?.failed ?? 0, cls: 'text-rose-400' },
                  { label: 'Blocked', value: telemetry.runMetrics?.blocked ?? 0, cls: 'text-orange-300' },
                  { label: 'Fallbacks', value: telemetry.runMetrics?.fallback_count ?? 0, cls: 'text-amber-300' },
                  { label: 'Mismatch', value: telemetry.runMetrics?.provider_mismatch_count ?? 0, cls: 'text-rose-300' },
                  { label: 'Violations', value: telemetry.runMetrics?.safety_violations ?? 0, cls: 'text-rose-400' },
                ].map((c) => (
                  <div key={c.label} className="rounded-xl bg-[#0B0E14] border border-[#1E2636] py-2 px-1">
                    <div className={`text-sm font-bold ${c.cls}`}>{c.value}</div>
                    <div className="text-[10px] text-slate-500">{c.label}</div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Row: Live Model Monitor + Performance Monitor */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Live Model Monitor */}
          <div className="lg:col-span-6 rounded-2xl border border-[#1E2636] bg-[#121722] p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
                <Cpu className="h-4 w-4 text-cyan-400" />
                Live Model Monitor
              </div>
              <span
                className={`rounded-full px-2 py-0.5 text-[10px] font-mono font-semibold border ${
                  actualProvider === '—'
                    ? 'bg-slate-800 text-slate-400 border-slate-700'
                    : telemetry.inFlight
                    ? 'bg-sky-500/15 text-sky-300 border-sky-500/30'
                    : isLocalActual
                    ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
                    : 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30'
                }`}
              >
                {actualProvider === '—'
                  ? 'AWAITING TRAFFIC'
                  : telemetry.inFlight
                  ? telemetry.lastRetry
                    ? 'RETRYING'
                    : 'IN FLIGHT'
                  : isLocalActual
                  ? 'LOCAL ENGINE'
                  : 'LIVE LLM'}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-2.5 text-xs font-mono">
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">Requested Provider</div>
                <div className="text-white font-semibold mt-0.5">
                  {String(telemetry.lastReqStart?.payload.requested_provider || activeRun?.requested_provider || config?.active_provider || '—')}
                </div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">Actual Provider</div>
                <div className={`font-semibold mt-0.5 ${isLocalActual ? 'text-amber-300' : 'text-emerald-400'}`}>
                  {actualProvider}
                </div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">Last HTTP / Status</div>
                <div className={`mt-0.5 font-semibold ${lastStatusIsError ? 'text-rose-400' : 'text-slate-100'}`}>
                  {lastStatusText}
                </div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">Last Request Latency</div>
                <div className="text-slate-100 mt-0.5">
                  {fmt(telemetry.lastReqDone?.payload.latency_ms as number | undefined, ' ms')}
                </div>
              </div>
            </div>

            <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3 text-[11px]">
              <div className="text-slate-500 uppercase text-[10px] mb-1">Current / Latest Prompt</div>
              <div className="text-slate-200 font-mono truncate">
                {String(telemetry.lastReqStart?.payload.text || telemetry.lastReqStart?.payload.message_preview || 'No requests observed yet.')}
              </div>
            </div>

            {telemetry.lastFallback && (
              <div className="rounded-xl bg-amber-500/10 border border-amber-500/30 p-3 flex items-start gap-2 text-[11px] text-amber-200">
                <AlertTriangle className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
                <div>
                  <strong>Fallback Triggered:</strong> requested{' '}
                  <code>{String(telemetry.lastFallback.payload.requested_provider)}</code> → fell back to{' '}
                  <code>local_rule_engine</code> (reason: <code>{String(telemetry.lastFallback.payload.reason)}</code>)
                </div>
              </div>
            )}
          </div>

          {/* Performance Monitor */}
          <div className="lg:col-span-6 rounded-2xl border border-[#1E2636] bg-[#121722] p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
                <Gauge className="h-4 w-4 text-emerald-400" />
                Performance Monitor
              </div>
              <span className="text-[10px] text-slate-500 font-mono">Costs are estimates · Missing tokens shown as —</span>
            </div>

            <div className="grid grid-cols-3 gap-2.5 text-xs font-mono">
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">Avg Latency</div>
                <div className="text-white font-bold mt-0.5">{fmt(telemetry.runMetrics?.avg_latency_ms, ' ms')}</div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">P50 (n≥3)</div>
                <div className="text-white font-bold mt-0.5">{fmt(telemetry.runMetrics?.p50_latency_ms, ' ms')}</div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">P95 (n≥5)</div>
                <div className="text-white font-bold mt-0.5">{fmt(telemetry.runMetrics?.p95_latency_ms, ' ms')}</div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">
                  Tokens (in/out){telemetry.sawRealTokens && (telemetry.scopeFallbackCount > 0 || telemetry.costIsPartial || telemetry.inFlight) ? ' · partial' : ''}
                </div>
                <div className="text-cyan-300 font-bold mt-0.5">
                  {telemetry.sawRealTokens ? `${telemetry.totalInTokens} / ${telemetry.totalOutTokens}` : '—'}
                </div>
                <div className="text-[9px] text-slate-500 mt-0.5 truncate">
                  {streamSource === 'live' ? 'latest request' : 'run total'}
                </div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3" title={costDisplay.subLabel}>
                <div className="text-[10px] text-slate-500">Est. Cost (USD)*</div>
                <div className={`font-bold mt-0.5 ${costDisplay.isPartialOrUnknown ? 'text-amber-300' : 'text-emerald-400'}`}>
                  {costDisplay.text}
                </div>
                <div className="text-[9px] text-slate-500 mt-0.5 truncate">{costDisplay.subLabel}</div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">Fallback Rate</div>
                <div className="text-amber-300 font-bold mt-0.5">{fmt(telemetry.runMetrics?.fallback_rate_pct, '%')}</div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">HTTP 429 / 503</div>
                <div className="text-amber-300 font-bold mt-0.5">
                  {telemetry.errors429} / {telemetry.errors503}
                </div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">Timeouts</div>
                <div className="text-rose-400 font-bold mt-0.5">{telemetry.timeouts}</div>
              </div>
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3">
                <div className="text-[10px] text-slate-500">Retries</div>
                <div className="text-sky-300 font-bold mt-0.5">{telemetry.retries}</div>
                <div className="text-[9px] text-slate-500 mt-0.5 truncate">
                  {telemetry.latestRetries > 0 ? `latest req: ${telemetry.latestRetries}` : 'stream total'}
                </div>
              </div>
            </div>
          </div>
        </div>

        {/* Row: MCP Tool Execution Monitor + Safety & Cart Monitor */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* MCP Tool Execution Monitor */}
          <div className="lg:col-span-7 rounded-2xl border border-[#1E2636] bg-[#121722] p-5 flex flex-col max-h-[520px]">
            <div className="flex items-center justify-between mb-3">
              <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
                <Terminal className="h-4 w-4 text-[#FF7A45]" />
                MCP Tool Execution Monitor ({telemetry.toolCalls.length})
              </div>
              <span className="text-[10px] text-slate-500 font-mono">Click to expand redacted args/result</span>
            </div>

            <div className="flex-1 overflow-y-auto space-y-2 pr-1">
              {telemetry.toolCalls.length === 0 ? (
                <div className="py-12 text-center text-xs text-slate-500 font-mono">
                  No MCP tool calls captured yet. Start a run above or chat in the Genie tab.
                </div>
              ) : (
                telemetry.toolCalls.map((ev) => {
                  const ok = Boolean(ev.payload.ok);
                  const open = expandedTools.has(ev.id);
                  return (
                    <div key={ev.id} className="rounded-xl border border-[#1E2636] bg-[#0B0E14] overflow-hidden">
                      <button
                        type="button"
                        onClick={() => toggleExpand(ev.id)}
                        className="w-full px-3 py-2 flex items-center justify-between gap-2 text-left hover:bg-[#141A26] transition cursor-pointer"
                      >
                        <div className="flex items-center gap-2 min-w-0 font-mono text-[11px]">
                          {open ? <ChevronDown className="h-3.5 w-3.5 text-slate-500" /> : <ChevronRight className="h-3.5 w-3.5 text-slate-500" />}
                          {ok ? <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0" /> : <XCircle className="h-3.5 w-3.5 text-rose-400 shrink-0" />}
                          <span className="font-bold text-cyan-300">{String(ev.payload.tool)}()</span>
                          <span className="text-slate-400 truncate">{String(ev.payload.summary || '')}</span>
                        </div>
                        <div className="flex items-center gap-2 shrink-0 text-[10px] font-mono text-slate-500">
                          <span className="inline-flex items-center gap-1 text-slate-300">
                            <Clock className="h-3 w-3 shrink-0" />
                            {fmt(ev.payload.duration_ms as number | undefined, 'ms')}
                          </span>
                          <span>{ev.request_id.slice(0, 10)}</span>
                        </div>
                      </button>
                      {open && (
                        <div className="border-t border-[#1E2636] p-3 space-y-2 text-[10px] font-mono">
                          <div className="text-slate-500">
                            {ev.timestamp} · req={ev.request_id} · event_id={ev.id}
                          </div>
                          <div>
                            <div className="text-slate-400 mb-1">Arguments (redacted):</div>
                            <pre className="rounded-lg bg-[#121722] p-2 text-sky-200 overflow-x-auto max-h-40">
                              {JSON.stringify(ev.payload.arguments || {}, null, 2)}
                            </pre>
                          </div>
                          <div>
                            <div className="text-slate-400 mb-1">Result (redacted):</div>
                            <pre className="rounded-lg bg-[#121722] p-2 text-emerald-200 overflow-x-auto max-h-56">
                              {JSON.stringify(ev.payload.result || {}, null, 2)}
                            </pre>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Safety & Cart Monitor */}
          <div className="lg:col-span-5 rounded-2xl border border-[#1E2636] bg-[#121722] p-5 flex flex-col max-h-[520px] space-y-3">
            <div className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-slate-300">
              <ShieldCheck className="h-4 w-4 text-emerald-400" />
              Safety & Cart Monitor
            </div>

            {telemetry.lastReqStart && (
              <div className="rounded-xl bg-[#0B0E14] border border-[#1E2636] p-3 text-[11px] font-mono space-y-1">
                <div className="text-[10px] text-slate-500 uppercase">Current Observed User</div>
                <div className="flex flex-wrap gap-1.5">
                  <span className="rounded bg-slate-800 px-2 py-0.5 text-slate-200">
                    {String(telemetry.lastReqStart.payload.city || '—')}
                  </span>
                  <span className="rounded bg-emerald-500/15 px-2 py-0.5 text-emerald-300 capitalize">
                    {String(telemetry.lastReqStart.payload.diet || '—')}
                  </span>
                  <span
                    className={`rounded px-2 py-0.5 ${
                      Array.isArray(telemetry.lastReqStart.payload.allergens) &&
                      telemetry.lastReqStart.payload.allergens.length > 0
                        ? 'bg-rose-500/15 text-rose-300'
                        : 'bg-slate-800 text-slate-300'
                    }`}
                  >
                    Allergens: {Array.isArray(telemetry.lastReqStart.payload.allergens) && telemetry.lastReqStart.payload.allergens.length > 0 ? telemetry.lastReqStart.payload.allergens.join(', ') : 'none'}
                  </span>
                  <span className="rounded bg-amber-500/15 px-2 py-0.5 text-amber-300">
                    Budget: {telemetry.lastReqStart.payload.budget ? `₹${telemetry.lastReqStart.payload.budget}` : 'none'}
                  </span>
                </div>
              </div>
            )}

            <div className="flex-1 overflow-y-auto space-y-2 pr-1">
              {telemetry.safetyEvents.length === 0 ? (
                <div className="py-10 text-center text-xs text-slate-500 font-mono">
                  No cart mutations, previews, orders, or violations observed.
                </div>
              ) : (
                telemetry.safetyEvents.map((ev) => (
                  <div
                    key={ev.id}
                    className={`rounded-xl border px-3 py-2 text-[11px] font-mono ${severityColor(ev.severity)}`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold inline-flex items-center gap-1.5">
                        {ev.event_type === 'safety_violation' && <ShieldAlert className="h-3.5 w-3.5" />}
                        {ev.event_type}
                      </span>
                      <span className="opacity-70 text-[10px]">{ev.timestamp.slice(11, 19)}Z</span>
                    </div>
                    <div className="mt-1 opacity-90 break-words">
                      {JSON.stringify(ev.payload)}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
