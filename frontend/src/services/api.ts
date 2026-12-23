import type {
  Cart,
  ChatMessageUI,
  DietType,
  MenuResponse,
  Order,
  OrderPreview,
  OrderTrack,
  Restaurant,
  ToolTraceItem,
  UserProfile,
} from '../types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

const TOKEN_KEY = 'twiggy_genie_token';

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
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

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...((options.headers as Record<string, string>) || {}),
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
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
};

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
    latency_ms?: number;
  }) => void;
  onError?: (message: string) => void;
}

export async function streamGenieChat(
  message: string,
  sessionId: string | null,
  confirmHighValue: boolean,
  callbacks: StreamCallbacks
): Promise<void> {
  const token = getStoredToken();
  const res = await fetch(`${API_BASE}/api/agent/chat/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      message,
      session_id: sessionId,
      confirm_high_value: confirmHighValue,
    }),
  });

  if (!res.ok || !res.body) {
    callbacks.onError?.(`Chat request failed (${res.status})`);
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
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
        else if (event === 'done') callbacks.onDone?.(data);
        else if (event === 'error') callbacks.onError?.(data.message || 'Unknown error');
      } catch {
        // ignore malformed SSE chunk
      }
    }
  }
}

export { ApiError };
