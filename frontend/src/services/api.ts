import type {
  Cart,
  ChatMessageUI,
  DietType,
  MenuResponse,
  Order,
  OrderPreview,
  OrderTrack,
  OrderTrackingSnapshot,
  Restaurant,
  ToolTraceItem,
  TrackingLocationEvent,
  UserProfile,
} from '../types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

const TOKEN_KEY = 'twiggy_genie_token';
const DEFAULT_REQUEST_TIMEOUT_MS = 20_000;
const CHAT_OVERALL_TIMEOUT_MS = 50_000;
const CHAT_READ_STALL_TIMEOUT_MS = 25_000;

export function makeClientRequestId(): string {
  try {
    if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
      return crypto.randomUUID();
    }
  } catch {
    // Fallback for older Safari contexts
  }
  return `req_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
}

export function getStoredToken(): string | null {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setStoredToken(token: string | null): void {
  try {
    if (token) {
      window.localStorage.setItem(TOKEN_KEY, token);
    } else {
      window.localStorage.removeItem(TOKEN_KEY);
    }
  } catch {
    // Ignore storage restrictions (e.g., iOS private mode / strict WebView)
  }
}

export function getApiBase(): string {
  return API_BASE || window.location.origin;
}

class ApiError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  timeoutMs: number = DEFAULT_REQUEST_TIMEOUT_MS
): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeoutMs);
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
      signal: options.signal || controller.signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      throw new ApiError('Request timed out. Please check your connection and try again.', 408, 'timeout');
    }
    throw new ApiError('Network error. Please check your connection and try again.', 0, 'network_error');
  } finally {
    window.clearTimeout(timer);
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    let code: string | undefined;
    try {
      const data = await res.json();
      if (typeof data.detail === 'string') {
        msg = data.detail;
      } else if (data.detail && typeof data.detail === 'object') {
        msg = data.detail.message || msg;
        code = data.detail.code;
      } else if (data.error) {
        msg = data.error;
      }
    } catch {
      // ignore non-json error body
    }
    throw new ApiError(msg, res.status, code);
  }
  return res.json();
}

export const api = {
  health: () => request<{ status: string; restaurants: number; dishes: number; llm_provider: string; mcp_tools: string[] }>('/health'),

  register: (payload: {
    email: string;
    password: string;
    name: string;
    city: string;
    diet: DietType;
    allergens: string[];
    budget?: number;
    address?: string;
  }) => request<{ token: string; user: UserProfile }>('/api/auth/register', { method: 'POST', body: JSON.stringify(payload) }),

  login: (email: string, password: string) =>
    request<{ token: string; user: UserProfile }>('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),

  logout: () =>
    request<{ ok: boolean; message: string }>('/api/auth/logout', { method: 'POST' }),

  evalToken: (payload: { diet: DietType; allergens: string[]; city: string; budget?: number }) =>
    request<{ token: string }>('/api/eval/token', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  getProfile: () => request<UserProfile>('/api/profile'),

  updateProfile: (payload: Partial<Pick<UserProfile, 'name' | 'address' | 'city' | 'diet' | 'allergens' | 'budget'>>) =>
    request<UserProfile>('/api/profile', { method: 'PUT', body: JSON.stringify(payload) }),

  searchRestaurants: (params: Record<string, string | number | boolean | undefined>) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== null) qs.set(k, String(v));
    });
    return request<{ count: number; restaurants: Restaurant[] }>(`/api/restaurants?${qs.toString()}`);
  },

  getMenu: (restaurantId: string, onlyEligible = false) =>
    request<MenuResponse>(`/api/restaurants/${encodeURIComponent(restaurantId)}/menu?only_eligible=${onlyEligible}`),

  getCart: () => request<Cart>('/api/cart'),

  addToCart: (dishId: string, quantity = 1, replaceCart = false) =>
    request<Cart>(`/api/cart/items?replace_cart=${replaceCart}`, {
      method: 'POST',
      body: JSON.stringify({ dish_id: dishId, quantity }),
    }),

  updateCartItem: (dishId: string, quantity: number) =>
    request<Cart>(`/api/cart/items/${encodeURIComponent(dishId)}`, {
      method: 'PUT',
      body: JSON.stringify({ quantity }),
    }),

  clearCart: () => request<Cart>('/api/cart', { method: 'DELETE' }),

  previewOrder: (payload: { delivery_address?: string; override_budget?: boolean } = {}) =>
    request<OrderPreview>('/api/orders/preview', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  placeOrder: (confirmationId: string, confirmHighValue = false, notes?: string) =>
    request<Order>('/api/orders', {
      method: 'POST',
      body: JSON.stringify({
        confirmation_id: confirmationId,
        confirm_high_value: confirmHighValue,
        notes,
      }),
    }),

  listOrders: () => request<Order[]>('/api/orders'),

  trackOrder: (orderId: string) => request<OrderTrack>(`/api/orders/${encodeURIComponent(orderId)}/track`),

  advanceOrder: (orderId: string) =>
    request<OrderTrack>(`/api/orders/${encodeURIComponent(orderId)}/advance`, { method: 'POST' }),

  cancelOrder: (orderId: string, reason?: string) =>
    request<{ order_id: string; status: string; refund_amount: number; message: string }>(
      `/api/orders/${encodeURIComponent(orderId)}/cancel`,
      { method: 'POST', body: JSON.stringify({ reason }) }
    ),

  getOrderTracking: (orderId: string) =>
    request<OrderTrackingSnapshot>(`/api/orders/${encodeURIComponent(orderId)}/tracking`),

  controlDemoTracking: (orderId: string, action: 'start' | 'step' | 'stop', stepSeconds = 2.0) =>
    request<{
      ok: boolean;
      action: string;
      source: 'DEMO_SIMULATION';
      location?: TrackingLocationEvent;
      snapshot: OrderTrackingSnapshot;
    }>(`/api/orders/${encodeURIComponent(orderId)}/tracking/demo`, {
      method: 'POST',
      body: JSON.stringify({ action, step_seconds: stepSeconds }),
    }),

  callMcpRaw: async (method: string, params: Record<string, unknown> = {}) => {
    const token = getStoredToken();
    const res = await fetch(`${API_BASE}/mcp`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json, text/event-stream',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({
        jsonrpc: '2.0',
        id: Date.now(),
        method,
        params,
      }),
    });
    const text = await res.text();
    try {
      return { status: res.status, data: JSON.parse(text) };
    } catch {
      return { status: res.status, data: { raw: text } };
    }
  },

  monitoringConfig: () =>
    request<{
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
        expect: Record<string, unknown>;
      }>;
    }>('/api/monitoring/config'),

  monitoringRuns: () => request<MonitoringRun[]>('/api/monitoring/runs'),

  monitoringRun: (runId: string) => request<MonitoringRun>(`/api/monitoring/runs/${encodeURIComponent(runId)}`),

  startMonitoringRun: (payload: {
    mode: 'single' | 'group' | 'full';
    provider: string;
    model?: string;
    intent_id?: number;
    group_name?: string;
    custom_prompt?: string;
  }) =>
    request<MonitoringRun>('/api/monitoring/runs/start', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  cancelMonitoringRun: (runId: string) =>
    request<{ run_id: string; cancel_requested: boolean }>(
      `/api/monitoring/runs/${encodeURIComponent(runId)}/cancel`,
      { method: 'POST' }
    ),
};

export interface MonitoringEvent {
  id: number;
  run_id: string;
  request_id: string;
  owner_user_id: string;
  event_type: string;
  severity: 'info' | 'success' | 'warning' | 'error';
  timestamp: string;
  payload: Record<string, unknown>;
}

export interface MonitoringMetrics {
  completed: number;
  passed: number;
  failed: number;
  blocked: number;
  fallback_count: number;
  fallback_rate_pct?: number | null;
  provider_mismatch_count: number;
  safety_violations: number;
  avg_latency_ms?: number | null;
  p50_latency_ms?: number | null;
  p95_latency_ms?: number | null;
  input_tokens?: number | null;
  output_tokens?: number | null;
  estimated_cost_usd: number;
  cost_is_estimate?: boolean;
  http_429_count: number;
  http_503_count: number;
  timeout_count: number;
  retry_count: number;
}

export interface MonitoringRun {
  id: string;
  mode: 'single' | 'group' | 'full';
  group_name?: string | null;
  requested_provider: string;
  requested_model?: string | null;
  status: string;
  total_tests: number;
  completed_tests: number;
  summary: {
    results?: Array<Record<string, unknown>>;
    metrics?: MonitoringMetrics;
    error?: string;
  };
  created_at: string;
  updated_at: string;
}

export function subscribeMonitoringSSE(
  path: string,
  afterId: number,
  onEvent: (ev: MonitoringEvent) => void,
  onStateChange: (state: 'connected' | 'reconnecting' | 'closed') => void
): () => void {
  let cancelled = false;
  let lastId = afterId;
  let controller: AbortController | null = null;
  let retryTimer: number | null = null;

  const connect = async () => {
    if (cancelled) return;
    controller = new AbortController();
    const token = getStoredToken();
    const sep = path.includes('?') ? '&' : '?';
    try {
      const res = await fetch(`${API_BASE}${path}${sep}after_id=${lastId}`, {
        headers: {
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
          ...(lastId > 0 ? { 'Last-Event-ID': String(lastId) } : {}),
        },
        signal: controller.signal,
      });
      if (!res.ok || !res.body) {
        if (!cancelled) {
          onStateChange('reconnecting');
          retryTimer = window.setTimeout(connect, 2500);
        }
        return;
      }
      onStateChange('connected');

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (!cancelled) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split('\n\n');
        buffer = blocks.pop() || '';

        for (const block of blocks) {
          if (!block.trim() || block.trim().startsWith(':')) continue;
          let dataStr = '';
          for (const line of block.split('\n')) {
            if (line.startsWith('data:')) dataStr += line.slice(5).trim();
          }
          if (!dataStr) continue;
          try {
            const parsed = JSON.parse(dataStr) as MonitoringEvent;
            if (parsed.id > lastId) {
              lastId = parsed.id;
              onEvent(parsed);
            }
          } catch {
            // ignore malformed event
          }
        }
      }
      if (!cancelled) {
        onStateChange('reconnecting');
        retryTimer = window.setTimeout(connect, 2000);
      }
    } catch {
      if (!cancelled) {
        onStateChange('reconnecting');
        retryTimer = window.setTimeout(connect, 2500);
      }
    }
  };

  connect();

  return () => {
    cancelled = true;
    if (retryTimer !== null) window.clearTimeout(retryTimer);
    controller?.abort();
    onStateChange('closed');
  };
}

export interface StreamCallbacks {
  onToolCall?: (tool: string, args: Record<string, unknown>) => void;
  onToolResult?: (item: ToolTraceItem) => void;
  onToken?: (text: string) => void;
  onCartUpdated?: (cart: Cart) => void;
  onOrderPreview?: (preview: OrderPreview) => void;
  onDone?: (payload: {
    session_id: string;
    reply: string;
    provider: string;
    tool_trace: ToolTraceItem[];
    recommended_restaurants: Restaurant[];
    recommended_dishes: ChatMessageUI['recommended_dishes'];
    cart?: Cart;
    order_preview?: OrderPreview | null;
    active_order?: Partial<Order & OrderTrack> | null;
    needs_clarification?: boolean;
    requires_confirmation?: boolean;
    requires_high_value_confirmation?: boolean;
    updated_user?: UserProfile | null;
    active_budget?: number | null;
    latency_ms?: number;
  }) => void;
  onError?: (message: string) => void;
}

function readChunkWithTimeout<T>(promise: Promise<T>, timeoutMs: number): Promise<T> {
  return new Promise<T>((resolve, reject) => {
    const timer = window.setTimeout(() => {
      reject(new Error('stream_stall_timeout'));
    }, timeoutMs);
    promise.then(
      (val) => {
        window.clearTimeout(timer);
        resolve(val);
      },
      (err) => {
        window.clearTimeout(timer);
        reject(err);
      }
    );
  });
}

export async function streamGenieChat(
  message: string,
  sessionId: string | null,
  confirmHighValue: boolean,
  callbacks: StreamCallbacks,
  clientRequestId?: string
): Promise<void> {
  const token = getStoredToken();
  const reqBody = JSON.stringify({
    message,
    session_id: sessionId,
    confirm_high_value: confirmHighValue,
    ...(clientRequestId ? { client_request_id: clientRequestId } : {}),
  });

  const controller = new AbortController();
  const overallTimer = window.setTimeout(() => controller.abort(), CHAT_OVERALL_TIMEOUT_MS);
  let sawDone = false;
  let sawError = false;

  const emitErrorOnce = (msg: string) => {
    if (sawDone || sawError) return;
    sawError = true;
    callbacks.onError?.(msg);
  };

  try {
    const res = await fetch(`${API_BASE}/api/agent/chat/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: reqBody,
      signal: controller.signal,
    });

    if (!res.ok) {
      let detail = `Chat request failed (${res.status})`;
      try {
        const errJson = await res.json();
        if (typeof errJson?.detail === 'string') detail = errJson.detail;
      } catch {
        // ignore non-json error body
      }
      emitErrorOnce(detail);
      return;
    }

    // Fallback for older iOS Safari or proxies where streaming body reader is unavailable
    if (!res.body || typeof res.body.getReader !== 'function') {
      const jsonRes = await request<Parameters<NonNullable<StreamCallbacks['onDone']>>[0]>(
        '/api/agent/chat',
        { method: 'POST', body: reqBody, signal: controller.signal },
        CHAT_OVERALL_TIMEOUT_MS
      );
      sawDone = true;
      callbacks.onDone?.(jsonRes);
      return;
    }

    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = '';

    while (true) {
      const { done, value } = await readChunkWithTimeout(reader.read(), CHAT_READ_STALL_TIMEOUT_MS);
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const blocks = buffer.split('\n\n');
      buffer = blocks.pop() || '';

      for (const block of blocks) {
        const lines = block.split('\n');
        let event = 'message';
        let dataStr = '';
        for (const line of lines) {
          if (line.startsWith('event:')) event = line.slice(6).trim();
          if (line.startsWith('data:')) dataStr += line.slice(5).trim();
        }
        if (!dataStr) continue;
        try {
          const data = JSON.parse(dataStr);
          if (event === 'tool_call') callbacks.onToolCall?.(data.tool, data.arguments || {});
          else if (event === 'tool_result') callbacks.onToolResult?.(data as ToolTraceItem);
          else if (event === 'token') callbacks.onToken?.(data.text || '');
          else if (event === 'cart_updated') callbacks.onCartUpdated?.(data as Cart);
          else if (event === 'order_preview') callbacks.onOrderPreview?.(data as OrderPreview);
          else if (event === 'done') {
            sawDone = true;
            callbacks.onDone?.(data);
          } else if (event === 'error') {
            emitErrorOnce(data.message || 'Something went wrong. Please try again.');
          }
        } catch {
          // ignore malformed SSE chunk
        }
      }
    }

    if (!sawDone && !sawError) {
      emitErrorOnce('The response ended before finishing. Please try again.');
    }
  } catch (err) {
    if (err instanceof DOMException && err.name === 'AbortError') {
      emitErrorOnce('This is taking too long. Please try again.');
    } else if (err instanceof Error && err.message === 'stream_stall_timeout') {
      emitErrorOnce('Connection stalled while waiting for recommendations. Please try again.');
    } else if (err instanceof ApiError) {
      emitErrorOnce(err.message);
    } else {
      emitErrorOnce('Network error while waiting for Genie. Please try again.');
    }
  } finally {
    window.clearTimeout(overallTimer);
    try {
      controller.abort();
    } catch {
      // ignore
    }
  }
}

export function subscribeTrackingSSE(
  orderId: string,
  afterId: number,
  onLocation: (ev: TrackingLocationEvent) => void,
  onStateChange: (state: 'connected' | 'reconnecting' | 'closed') => void
): () => void {
  let cancelled = false;
  let lastId = afterId;
  let controller: AbortController | null = null;
  let retryTimer: number | null = null;

  const connect = async () => {
    if (cancelled) return;
    controller = new AbortController();
    const token = getStoredToken();
    try {
      const res = await fetch(
        `${API_BASE}/api/orders/${encodeURIComponent(orderId)}/tracking/stream?after_id=${lastId}`,
        {
          headers: {
            ...(token ? { Authorization: `Bearer ${token}` } : {}),
            ...(lastId > 0 ? { 'Last-Event-ID': String(lastId) } : {}),
          },
          signal: controller.signal,
        }
      );
      if (!res.ok || !res.body) {
        if (!cancelled) {
          onStateChange('reconnecting');
          retryTimer = window.setTimeout(connect, 2500);
        }
        return;
      }
      onStateChange('connected');

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (!cancelled) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split('\n\n');
        buffer = blocks.pop() || '';

        for (const block of blocks) {
          if (!block.trim() || block.trim().startsWith(':')) continue;
          let dataStr = '';
          for (const line of block.split('\n')) {
            if (line.startsWith('data:')) dataStr += line.slice(5).trim();
          }
          if (!dataStr) continue;
          try {
            const parsed = JSON.parse(dataStr) as TrackingLocationEvent;
            if (parsed.id > lastId) {
              lastId = parsed.id;
              onLocation(parsed);
            }
          } catch {
            // ignore malformed chunk
          }
        }
      }
      if (!cancelled) {
        onStateChange('reconnecting');
        retryTimer = window.setTimeout(connect, 2000);
      }
    } catch {
      if (!cancelled) {
        onStateChange('reconnecting');
        retryTimer = window.setTimeout(connect, 2500);
      }
    }
  };

  connect();

  return () => {
    cancelled = true;
    if (retryTimer !== null) window.clearTimeout(retryTimer);
    controller?.abort();
    onStateChange('closed');
  };
}

export interface AgentSuggestions {
  city: string;
  time_slot: string;
  temp_c: number | null;
  condition: string | null;
  is_rainy: boolean;
  weather_available: boolean;
  headline: string;
  prompts: string[];
}

export function fetchAgentSuggestions(): Promise<AgentSuggestions> {
  return request<AgentSuggestions>('/api/agent/suggestions');
}

export { ApiError };
