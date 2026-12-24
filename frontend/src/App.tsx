import React, { useEffect, useRef, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  Clock,
  LogOut,
  MessageSquare,
  Package,
  Plus,
  Send,
  ShieldCheck,
  Sparkles,
  Star,
  Store,
  Terminal,
  User as UserIcon,
} from 'lucide-react';
import type {
  Cart,
  ChatMessageUI,
  Dish,
  OrderPreview,
  ToolTraceItem,
  UserProfile,
} from './types';
import { api, getStoredToken, setStoredToken, streamGenieChat } from './services/api';
import { AuthModal } from './components/AuthModal';
import { ProfileModal } from './components/ProfileModal';
import { CartPanel } from './components/CartPanel';
import { ToolTracePanel } from './components/ToolTracePanel';
import { OrderPreviewCard } from './components/OrderPreviewCard';
import { ExploreView } from './components/ExploreView';
import { OrdersView } from './components/OrdersView';
import { McpInspectorView } from './components/McpInspectorView';
import { LiveTestingView } from './components/LiveTestingView';
import { DietBadge, SpiceMeter } from './components/Badges';
import { SimpleMarkdown } from './components/SimpleMarkdown';

type Tab = 'genie' | 'explore' | 'orders' | 'mcp' | 'live';

const QUICK_PROMPTS = [
  'Order something spicy under ₹300 that arrives in 30 minutes',
  'Get me a light Jain lunch',
  'Order 10 paneer biryanis for the office',
  'Something nice',
  'Make it two',
  'Swap for something less spicy',
];

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [initializing, setInitializing] = useState(true);
  const [tab, setTab] = useState<Tab>('genie');
  const [profileOpen, setProfileOpen] = useState(false);

  const [cart, setCart] = useState<Cart | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [messages, setMessages] = useState<ChatMessageUI[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [activeOrderBanner, setActiveOrderBanner] = useState<string | null>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setInitializing(false);
      return;
    }
    api
      .getProfile()
      .then(async (profile) => {
        setUser(profile);
        const c = await api.getCart();
        setCart(c);
      })
      .catch(() => {
        setStoredToken(null);
      })
      .finally(() => setInitializing(false));
  }, []);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, sending]);

  const refreshCart = async () => {
    const c = await api.getCart();
    setCart(c);
    if (!c.items.length) setPreview(null);
  };

  const handleAuthenticated = async (u: UserProfile) => {
    setUser(u);
    setMessages([]);
    setSessionId(null);
    setPreview(null);
    setActiveOrderBanner(null);
    await refreshCart();
  };

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    setCart(null);
    setPreview(null);
    setMessages([]);
    setSessionId(null);
  };

  const handleAddToCart = async (dish: Dish) => {
    try {
      const updated = await api.addToCart(dish.id, 1, false);
      setCart(updated);
      setPreview(null);
    } catch (err) {
      // Offer automatic cart switch on restaurant conflict
      if (err instanceof Error && err.message.includes('already contains items')) {
        const updated = await api.addToCart(dish.id, 1, true);
        setCart(updated);
        setPreview(null);
        return;
      }
      throw err;
    }
  };

  const handleUpdateQty = async (dishId: string, qty: number) => {
    const updated = await api.updateCartItem(dishId, Math.max(0, qty));
    setCart(updated);
    setPreview(null);
  };

  const handleClearCart = async () => {
    const updated = await api.clearCart();
    setCart(updated);
    setPreview(null);
  };

  const handleGeneratePreview = async () => {
    const p = await api.previewOrder({ override_budget: true });
    setPreview(p);
  };

  const handleConfirmOrder = async (confirmationId: string, confirmHighValue: boolean) => {
    const order = await api.placeOrder(confirmationId, confirmHighValue);
    setPreview(null);
    await refreshCart();
    setActiveOrderBanner(order.id);
    setMessages((prev) => [
      ...prev,
      {
        id: `ord-${Date.now()}`,
        role: 'assistant',
        content: `Order **${order.id}** placed with **${order.restaurant_name}** for **₹${order.total.toFixed(2)}**! Estimated delivery in **~${order.eta_minutes} min**. Track live status in the Orders tab.`,
        active_order: order,
      },
    ]);
  };

  const sendMessage = async (textOverride?: string) => {
    const msg = (textOverride ?? input).trim();
    if (!msg || sending) return;
    setInput('');
    setSending(true);
    setTab('genie');

    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = `a-${Date.now() + 1}`;

    setMessages((prev) => [
      ...prev,
      { id: userMsgId, role: 'user', content: msg },
      { id: assistantMsgId, role: 'assistant', content: '', tool_trace: [], streaming: true },
    ]);

    const traces: ToolTraceItem[] = [];
    let streamedText = '';

    await streamGenieChat(msg, sessionId, false, {
      onToolResult: (item) => {
        traces.push(item);
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantMsgId ? { ...m, tool_trace: [...traces] } : m))
        );
      },
      onToken: (chunk) => {
        streamedText += chunk;
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantMsgId ? { ...m, content: streamedText } : m))
        );
      },
      onCartUpdated: (c) => {
        setCart(c);
      },
      onOrderPreview: (p) => {
        setPreview(p);
      },
      onDone: (payload) => {
        setSessionId(payload.session_id);
        if (payload.cart) setCart(payload.cart);
        if (payload.order_preview) setPreview(payload.order_preview);
        if (payload.active_order && 'id' in payload.active_order && payload.active_order.id) {
          setPreview(null);
          setActiveOrderBanner(payload.active_order.id);
        }
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? {
                  ...m,
                  content: payload.reply,
                  provider: payload.provider,
                  tool_trace: payload.tool_trace,
                  recommended_restaurants: payload.recommended_restaurants,
                  recommended_dishes: payload.recommended_dishes || [],
                  order_preview: payload.order_preview,
                  active_order: payload.active_order,
                  needs_clarification: payload.needs_clarification,
                  requires_confirmation: payload.requires_confirmation,
                  requires_high_value_confirmation: payload.requires_high_value_confirmation,
                  streaming: false,
                  latency_ms: payload.latency_ms,
                }
              : m
          )
        );
      },
      onError: (errMsg) => {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === assistantMsgId
              ? { ...m, content: `Something went wrong: ${errMsg}`, streaming: false }
              : m
          )
        );
      },
    });

    setSending(false);
  };

  if (initializing) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F7F7F5]">
        <div className="flex items-center gap-2.5 text-sm font-medium text-[#4B5563]">
          <Sparkles className="h-5 w-5 text-[#FF5A1F] animate-pulse" />
          Loading Twiggy Genie...
        </div>
      </div>
    );
  }

  if (!user) {
    return <AuthModal onAuthenticated={handleAuthenticated} />;
  }

  return (
    <div className="h-screen flex flex-col bg-[#F7F7F5] overflow-hidden">
      {/* Top Navbar */}
      <header className="h-15 shrink-0 bg-white border-b border-[#E7E9EE] px-4 md:px-6 flex items-center justify-between gap-4">
        <div className="flex items-center gap-6">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-xl bg-[#FF5A1F] flex items-center justify-center shadow-sm shadow-[#FF5A1F]/25">
              <Sparkles className="h-4.5 w-4.5 text-white" />
            </div>
            <div className="leading-tight">
              <div className="font-display font-bold text-[15px] text-[#14151A]">Twiggy Genie</div>
              <div className="text-[10px] font-medium text-[#8B91A1] hidden sm:block">
                AI Food Ordering · MCP
              </div>
            </div>
          </div>

          <nav className="flex items-center gap-1 bg-[#F4F5F8] p-1 rounded-xl">
            {[
              { id: 'genie' as Tab, label: 'Genie', icon: MessageSquare },
              { id: 'explore' as Tab, label: 'Explore', icon: Store },
              { id: 'orders' as Tab, label: 'Orders', icon: Package },
              { id: 'mcp' as Tab, label: 'MCP', icon: Terminal },
              { id: 'live' as Tab, label: 'Live Testing', icon: Activity },
            ].map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => setTab(id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold transition cursor-pointer ${
                  tab === id ? 'bg-white text-[#14151A] shadow-xs' : 'text-[#646978] hover:text-[#14151A]'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                <span className="hidden sm:inline">{label}</span>
              </button>
            ))}
          </nav>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setProfileOpen(true)}
            className="inline-flex items-center gap-2 rounded-full border border-[#E2E5EC] bg-[#FAFAFC] hover:bg-white px-3 py-1.5 text-xs transition cursor-pointer"
          >
            <UserIcon className="h-3.5 w-3.5 text-[#FF5A1F]" />
            <span className="font-semibold text-[#14151A] hidden md:inline">{user.city}</span>
            <span className="text-[#D1D5DB] hidden md:inline">·</span>
            <span className="capitalize font-medium text-emerald-700">{user.diet}</span>
            {user.allergens.length > 0 && (
              <span className="rounded-full bg-rose-50 text-rose-700 px-1.5 py-0.5 text-[10px] font-semibold">
                {user.allergens.length} allergy
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={handleLogout}
            className="p-2 rounded-xl text-[#646978] hover:text-[#14151A] hover:bg-[#F3F4F6] transition cursor-pointer"
            title="Sign out"
          >
            <LogOut className="h-4 w-4" />
          </button>
        </div>
      </header>

      {/* Main Content */}
      <div className="flex-1 min-h-0 overflow-hidden">
        {tab === 'genie' && (
          <div className="h-full grid grid-cols-1 lg:grid-cols-12">
            {/* Conversational Workspace */}
            <main className="lg:col-span-8 flex flex-col h-full min-h-0">
              {activeOrderBanner && (
                <div className="mx-4 md:mx-6 mt-3 rounded-xl bg-emerald-50 border border-emerald-200 px-3.5 py-2 flex items-center justify-between text-xs text-emerald-900">
                  <span className="inline-flex items-center gap-1.5 font-medium">
                    <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                    Order <strong>{activeOrderBanner}</strong> is live and being tracked!
                  </span>
                  <button
                    type="button"
                    onClick={() => setTab('orders')}
                    className="font-semibold text-emerald-800 hover:underline cursor-pointer"
                  >
                    Track Order →
                  </button>
                </div>
              )}

              {/* Messages */}
              <div className="flex-1 overflow-y-auto px-4 md:px-6 py-5 space-y-5">
                {messages.length === 0 ? (
                  <div className="h-full flex flex-col items-center justify-center max-w-2xl mx-auto text-center py-8">
                    <div className="h-14 w-14 rounded-2xl bg-[#FFF2EC] border border-[#FFD8C7] flex items-center justify-center mb-4">
                      <Sparkles className="h-7 w-7 text-[#FF5A1F]" />
                    </div>
                    <h2 className="font-display text-2xl font-bold text-[#14151A]">
                      What are you craving in {user.city}?
                    </h2>
                    <p className="text-sm text-[#646978] mt-2 max-w-md">
                      Describe spice level, budget, delivery ETA, or dishes. Genie enforces your{' '}
                      <strong className="capitalize text-[#14151A]">{user.diet}</strong> diet
                      {user.allergens.length > 0
                        ? ` and blocks ${user.allergens.join(', ')}`
                        : ''}{' '}
                      through authenticated MCP tools.
                    </p>

                    <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 gap-2.5 w-full">
                      {QUICK_PROMPTS.map((q) => (
                        <button
                          key={q}
                          type="button"
                          onClick={() => sendMessage(q)}
                          className="text-left rounded-2xl border border-[#E7E9EE] bg-white hover:border-[#FF5A1F]/50 hover:shadow-xs px-4 py-3 text-xs font-medium text-[#252833] transition cursor-pointer"
                        >
                          “{q}”
                        </button>
                      ))}
                    </div>
                  </div>
                ) : (
                  <div className="max-w-3xl mx-auto space-y-5">
                    {messages.map((m) => (
                      <div
                        key={m.id}
                        className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'} animate-fade-up`}
                      >
                        {m.role === 'user' ? (
                          <div className="max-w-[82%] rounded-2xl rounded-tr-sm bg-[#14151A] text-white px-4 py-2.5 text-sm shadow-xs">
                            {m.content}
                          </div>
                        ) : (
                          <div className="w-full max-w-[92%] space-y-2">
                            <div className="flex items-center gap-2 text-[11px] font-semibold text-[#646978]">
                              <span className="h-5 w-5 rounded-md bg-[#FF5A1F] text-white flex items-center justify-center">
                                <Sparkles className="h-3 w-3" />
                              </span>
                              Genie
                              {m.provider && (
                                <span className="font-normal text-[#9CA3AF]">
                                  · {m.provider} {m.latency_ms ? `(${m.latency_ms}ms)` : ''}
                                </span>
                              )}
                            </div>

                            <div className="rounded-2xl rounded-tl-sm bg-white border border-[#E7E9EE] p-4 shadow-xs">
                              {m.tool_trace && m.tool_trace.length > 0 && (
                                <ToolTracePanel traces={m.tool_trace} />
                              )}

                              {m.streaming && !m.content ? (
                                <div className="flex items-center gap-1 py-1">
                                  <span className="h-2 w-2 rounded-full bg-[#FF5A1F] typing-dot" />
                                  <span className="h-2 w-2 rounded-full bg-[#FF5A1F] typing-dot" />
                                  <span className="h-2 w-2 rounded-full bg-[#FF5A1F] typing-dot" />
                                </div>
                              ) : (
                                <SimpleMarkdown text={m.content} />
                              )}

                              {/* Inline dish cards */}
                              {m.recommended_dishes && m.recommended_dishes.length > 0 && (
                                <div className="mt-3 pt-3 border-t border-[#F0F1F5]">
                                  <div className="text-[11px] font-semibold uppercase tracking-wider text-[#8B91A1] mb-2">
                                    Safe Matching Dishes
                                  </div>
                                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                                    {m.recommended_dishes.slice(0, 4).map((d) => (
                                      <div
                                        key={d.id}
                                        className="rounded-xl border border-[#ECEEF2] bg-[#FAFAFC] p-3 flex flex-col justify-between gap-2"
                                      >
                                        <div>
                                          <div className="flex items-center justify-between gap-1 mb-1">
                                            <DietBadge vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                                            <span className="text-[10px] font-mono text-[#9CA3AF]">{d.id}</span>
                                          </div>
                                          <div className="text-xs font-bold text-[#14151A]">{d.name}</div>
                                          {d.restaurant_name && (
                                            <div className="text-[11px] text-[#646978]">{d.restaurant_name}</div>
                                          )}
                                          <div className="flex items-center gap-2 mt-1 text-[11px] text-[#646978]">
                                            <SpiceMeter level={d.spice_level} />
                                            {d.estimated_eta_minutes && (
                                              <span className="inline-flex items-center gap-0.5">
                                                <Clock className="h-3 w-3" />
                                                {d.estimated_eta_minutes}m
                                              </span>
                                            )}
                                          </div>
                                        </div>
                                        <div className="flex items-center justify-between pt-1.5 border-t border-[#E8EAEF]">
                                          <span className="font-bold text-xs text-[#14151A]">
                                            ₹{Number(d.price).toFixed(0)}
                                          </span>
                                          <button
                                            type="button"
                                            onClick={() => handleAddToCart(d).catch(() => {})}
                                            className="inline-flex items-center gap-1 rounded-lg bg-white border border-[#DCE0E8] hover:border-[#FF5A1F] hover:text-[#FF5A1F] px-2.5 py-1 text-[11px] font-semibold cursor-pointer"
                                          >
                                            <Plus className="h-3 w-3" />
                                            Add
                                          </button>
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                </div>
                              )}

                              {/* Inline restaurant chips */}
                              {m.recommended_restaurants &&
                                m.recommended_restaurants.length > 0 &&
                                (!m.recommended_dishes || m.recommended_dishes.length === 0) && (
                                  <div className="mt-3 flex flex-wrap gap-2">
                                    {m.recommended_restaurants.slice(0, 4).map((r) => (
                                      <div
                                        key={r.id}
                                        className="rounded-xl border border-[#ECEEF2] bg-[#FAFAFC] px-3 py-1.5 text-[11px] inline-flex items-center gap-1.5"
                                      >
                                        <Store className="h-3 w-3 text-[#FF5A1F]" />
                                        <span className="font-semibold text-[#14151A]">{r.name}</span>
                                        <span className="text-[#646978] inline-flex items-center gap-0.5">
                                          <Star className="h-3 w-3 fill-amber-400 text-amber-400" />
                                          {r.rating}
                                        </span>
                                      </div>
                                    ))}
                                  </div>
                                )}

                              {/* Inline Order Preview */}
                              {m.order_preview && preview?.confirmation_id === m.order_preview.confirmation_id && (
                                <OrderPreviewCard
                                  preview={m.order_preview}
                                  onConfirm={handleConfirmOrder}
                                />
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    ))}
                    <div ref={chatEndRef} />
                  </div>
                )}
              </div>

              {/* Composer */}
              <div className="p-4 md:px-6 bg-white border-t border-[#E7E9EE]">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    sendMessage();
                  }}
                  className="max-w-3xl mx-auto flex items-center gap-2"
                >
                  <div className="flex-1 flex items-center gap-2 rounded-2xl border border-[#DCE0E8] bg-[#FAFAFC] focus-within:bg-white focus-within:border-[#FF5A1F] focus-within:ring-2 focus-within:ring-[#FF5A1F]/15 px-4 py-2.5 transition">
                    <ShieldCheck className="h-4 w-4 text-emerald-600 shrink-0" />
                    <label htmlFor="genie-chat-input" className="sr-only">
                      Message Genie
                    </label>
                    <input
                      id="genie-chat-input"
                      name="message"
                      type="text"
                      aria-label="Message Genie"
                      value={input}
                      onChange={(e) => setInput(e.target.value)}
                      placeholder="Order spicy veg under ₹300, swap items, confirm, or track..."
                      className="w-full bg-transparent text-sm outline-none text-[#14151A] placeholder:text-[#9CA3AF]"
                      disabled={sending}
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={sending || !input.trim()}
                    className="h-11 px-4 rounded-2xl bg-[#FF5A1F] hover:bg-[#E04610] text-white font-semibold text-xs inline-flex items-center gap-1.5 shadow-sm transition disabled:opacity-50 cursor-pointer"
                  >
                    <Send className="h-4 w-4" />
                    <span className="hidden sm:inline">Send</span>
                  </button>
                </form>
              </div>
            </main>

            {/* Right Live Cart Panel */}
            <div className="hidden lg:block lg:col-span-4 h-full min-h-0">
              <CartPanel
                user={user}
                cart={cart}
                preview={preview}
                onUpdateQty={handleUpdateQty}
                onClearCart={handleClearCart}
                onGeneratePreview={handleGeneratePreview}
                onConfirmOrder={handleConfirmOrder}
              />
            </div>
          </div>
        )}

        {tab === 'explore' && (
          <div className="h-full grid grid-cols-1 lg:grid-cols-12">
            <div className="lg:col-span-8 h-full min-h-0">
              <ExploreView user={user} onAddToCart={handleAddToCart} />
            </div>
            <div className="hidden lg:block lg:col-span-4 h-full min-h-0">
              <CartPanel
                user={user}
                cart={cart}
                preview={preview}
                onUpdateQty={handleUpdateQty}
                onClearCart={handleClearCart}
                onGeneratePreview={handleGeneratePreview}
                onConfirmOrder={handleConfirmOrder}
              />
            </div>
          </div>
        )}

        {tab === 'orders' && <OrdersView />}
        {tab === 'mcp' && <McpInspectorView />}
        {tab === 'live' && <LiveTestingView />}
      </div>

      {profileOpen && (
        <ProfileModal
          user={user}
          onClose={() => setProfileOpen(false)}
          onUpdated={async (u) => {
            setUser(u);
            await refreshCart();
          }}
        />
      )}
    </div>
  );
}
