import React, { Suspense, lazy, useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  ChevronRight,
  Clock,
  CloudSun,
  Home,
  Lock,
  LogOut,
  Mic,
  MicOff,
  Package,
  Plus,
  Send,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Star,
  Store,
  User as UserIcon,
  Volume2,
  VolumeX,
} from 'lucide-react';
import type {
  Cart,
  ChatMessageUI,
  Dish,
  Order,
  OrderPreview,
  ToolTraceItem,
  UserProfile,
} from './types';
import {
  api,
  fetchAgentSuggestions,
  getStoredToken,
  makeClientRequestId,
  setStoredToken,
  streamGenieChat,
  subscribeTrackingSSE,
} from './services/api';
import type { AgentSuggestions } from './services/api';
import { AuthModal } from './components/AuthModal';
import { ProfileModal } from './components/ProfileModal';
import { CartPanel } from './components/CartPanel';
import { ToolTracePanel, formatActiveToolStatus } from './components/ToolTracePanel';
import { OrderPreviewCard } from './components/OrderPreviewCard';
import { OrderSuccessModal } from './components/OrderSuccessModal';
import { ExploreView } from './components/ExploreView';
import { OrdersView } from './components/OrdersView';
import { McpInspectorView } from './components/McpInspectorView';
import { LiveTestingView } from './components/LiveTestingView';
import { LandingPage } from './components/LandingPage';
import { DietBadge, SpiceMeter } from './components/Badges';
import { SimpleMarkdown } from './components/SimpleMarkdown';

const OrderTrackingView = lazy(() =>
  import('./components/OrderTrackingView').then((m) => ({ default: m.OrderTrackingView }))
);

type Tab = 'genie' | 'explore' | 'orders' | 'track' | 'mcp' | 'live';
type Route = 'landing' | 'auth' | 'app';

function readInitialRoute(): Route {
  const h = window.location.hash.toLowerCase();
  if (h === '#auth' || h === '#/auth') return 'auth';
  if (
    h === '#app' ||
    h === '#/app' ||
    h === '#explore' ||
    h === '#genie' ||
    h === '#orders' ||
    h.startsWith('#track/') ||
    h === '#dev/mcp' ||
    h === '#dev/live' ||
    h === '#mcp' ||
    h === '#live'
  ) {
    return 'app';
  }
  return 'landing';
}

function readInitialTab(): Tab {
  const h = window.location.hash.toLowerCase();
  if (h === '#explore') return 'explore';
  if (h === '#orders') return 'orders';
  if (h.startsWith('#track/')) return 'track';
  if (h === '#dev/mcp' || h === '#mcp') return 'mcp';
  if (h === '#dev/live' || h === '#live') return 'live';
  return 'genie';
}

function readTrackOrderId(): string | null {
  const raw = window.location.hash;
  if (raw.toLowerCase().startsWith('#track/')) {
    const id = raw.slice('#track/'.length).trim();
    return id ? decodeURIComponent(id) : null;
  }
  return null;
}

function isDeveloperUser(user: UserProfile | null): boolean {
  return !!user && (user.role === 'developer' || user.role === 'admin');
}

const QUICK_PROMPTS = [
  'Order something spicy under ₹300 that arrives in 30 minutes',
  'Kuch spicy veg bhejo under ₹300',
  'Get me a light Jain lunch',
  'Something nice',
];

const CHAT_EMPTY_FOOD_IMAGES = [
  {
    src: 'https://cdn.21st.dev/assets/mirror/cc/cc7d7fbb538d93322e189b55ae4c6eed95aab7da267a9a095b39216070ef65b0.png',
    alt: 'Cheeseburger',
  },
  {
    src: 'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=400&h=400&q=80',
    alt: 'Hyderabadi Biryani',
  },
  {
    src: 'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=400&h=400&q=80',
    alt: 'Masala Dosa',
  },
  {
    src: 'https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?auto=format&fit=crop&w=400&h=400&q=80',
    alt: 'Paneer Tikka',
  },
];

function stripMarkdownForSpeech(text: string): string {
  return text
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\*\*([^*]+)\*\*/g, '$1')
    .replace(/\*([^*]+)\*/g, '$1')
    .replace(/^#{1,6}\s+/gm, '')
    .replace(/^\s*[-*•]\s+/gm, '')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/₹/g, 'rupees ')
    .replace(/\s+/g, ' ')
    .trim();
}

type SpeechRecognitionInstance = {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onresult: ((ev: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
};

function getSpeechRecognitionCtor(): (new () => SpeechRecognitionInstance) | null {
  if (typeof window === 'undefined') return null;
  const w = window as unknown as Record<string, unknown>;
  return (w.SpeechRecognition || w.webkitSpeechRecognition || null) as
    | (new () => SpeechRecognitionInstance)
    | null;
}

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [activeBudget, setActiveBudget] = useState<number | null>(null);
  const [initializing, setInitializing] = useState(true);
  const [route, setRoute] = useState<Route>(readInitialRoute);
  const [tab, setTab] = useState<Tab>(readInitialTab);
  const [pendingTab, setPendingTab] = useState<Tab>('genie');
  const [exploreCuisine, setExploreCuisine] = useState<string | undefined>(undefined);
  const [exploreCity, setExploreCity] = useState<string | undefined>(undefined);
  const [authNotice, setAuthNotice] = useState<string | null>(null);
  const [contextSuggestions, setContextSuggestions] = useState<AgentSuggestions | null>(null);
  const [voiceReplies, setVoiceReplies] = useState(false);
  const [voiceLang, setVoiceLang] = useState<'en-IN' | 'hi-IN'>('en-IN');
  const [listening, setListening] = useState(false);
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);
  const voiceSupported = typeof window !== 'undefined' && !!getSpeechRecognitionCtor();
  const ttsSupported = typeof window !== 'undefined' && 'speechSynthesis' in window;

  const stopSpeaking = () => {
    if (ttsSupported) {
      window.speechSynthesis.cancel();
    }
    setSpeakingMsgId(null);
  };

  const speakReply = (text: string, msgId?: string) => {
    if (!ttsSupported) return;
    const clean = stripMarkdownForSpeech(text);
    if (!clean) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(clean);
    utter.lang = voiceLang;
    utter.rate = 1.0;
    utter.onend = () => setSpeakingMsgId(null);
    utter.onerror = () => setSpeakingMsgId(null);
    if (msgId) setSpeakingMsgId(msgId);
    window.speechSynthesis.speak(utter);
  };

  const toggleVoiceInput = () => {
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    const Ctor = getSpeechRecognitionCtor();
    if (!Ctor) return;
    const rec = new Ctor();
    rec.lang = voiceLang;
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.onresult = (ev) => {
      const transcript = ev.results?.[0]?.[0]?.transcript?.trim();
      if (transcript) {
        setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
      }
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    try {
      rec.start();
    } catch {
      setListening(false);
    }
  };

  useEffect(() => {
    if (!user) {
      setContextSuggestions(null);
      return;
    }
    let active = true;
    fetchAgentSuggestions()
      .then((res) => {
        if (active) setContextSuggestions(res);
      })
      .catch(() => {
        // Silent fallback: contextual pill is purely additive
      });
    return () => {
      active = false;
    };
  }, [user?.id, user?.city, user?.diet]);

  useEffect(() => {
    return () => {
      recognitionRef.current?.abort();
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);
  const [profileOpen, setProfileOpen] = useState(false);
  const [mobileCartOpen, setMobileCartOpen] = useState(false);
  const [trackOrderId, setTrackOrderId] = useState<string | null>(readTrackOrderId);
  const [successOrder, setSuccessOrder] = useState<Order | null>(null);

  const [cart, setCart] = useState<Cart | null>(null);
  const [preview, setPreview] = useState<OrderPreview | null>(null);
  const [messages, setMessages] = useState<ChatMessageUI[]>([]);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [activeOrderBanner, setActiveOrderBanner] = useState<string | null>(null);
  const chatEndRef = useRef<HTMLDivElement>(null);
  const seenOrderStatusesRef = useRef<Set<string>>(new Set());

  // G3: Push live SSE order status transitions as compact milestone messages into Genie chat
  useEffect(() => {
    if (!user || !activeOrderBanner) return;
    const orderId = activeOrderBanner;
    const MILESTONE_COPY: Record<string, string> = {
      ACCEPTED: 'Restaurant confirmed your order',
      PREPARING: 'Kitchen is now preparing your food',
      OUT_FOR_DELIVERY: 'Delivery partner picked up your order and is on the way',
      DELIVERED: 'Order delivered — enjoy your meal!',
      CANCELLED: 'Order was cancelled',
    };

    let cancelled = false;
    let unsubscribe: (() => void) | null = null;
    unsubscribe = subscribeTrackingSSE(
      orderId,
      0,
      (ev) => {
        if (cancelled) return;
        const key = `${ev.order_id}:${ev.order_status}`;
        if (!seenOrderStatusesRef.current.has(key)) {
          seenOrderStatusesRef.current.add(key);

          const copy = MILESTONE_COPY[ev.order_status];
          if (copy) {
            const sourceNote = ev.source === 'DEMO_SIMULATION' ? ' (DEMO SIMULATION)' : '';
            const etaNote =
              ev.order_status !== 'DELIVERED' && ev.order_status !== 'CANCELLED'
                ? ` · ETA ~${ev.eta_minutes} min (${ev.remaining_distance_km.toFixed(1)} km left)`
                : '';

            setMessages((prev) => [
              ...prev,
              {
                id: `status-${ev.order_id}-${ev.order_status}-${Date.now()}`,
                role: 'assistant',
                content: `**Order update (${ev.order_id})${sourceNote}:** ${copy}${etaNote}.`,
              },
            ]);
          }
        }
        if (ev.order_status === 'DELIVERED' || ev.order_status === 'CANCELLED') {
          cancelled = true;
          unsubscribe?.();
        }
      },
      () => {
        // SSE connection state handled quietly in chat; full indicator lives on Track Order view
      }
    );

    return () => {
      cancelled = true;
      unsubscribe?.();
    };
  }, [user?.id, activeOrderBanner]);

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

  useEffect(() => {
    if (!mobileCartOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setMobileCartOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [mobileCartOpen]);

  useEffect(() => {
    const onHashOrPop = () => {
      setRoute(readInitialRoute());
      setTab(readInitialTab());
      setTrackOrderId(readTrackOrderId());
    };
    window.addEventListener('hashchange', onHashOrPop);
    window.addEventListener('popstate', onHashOrPop);
    return () => {
      window.removeEventListener('hashchange', onHashOrPop);
      window.removeEventListener('popstate', onHashOrPop);
    };
  }, []);

  const navigateTo = (nextRoute: Route, nextTab?: Tab, orderId?: string) => {
    const resolvedTab = nextTab || tab;
    if (nextTab) setTab(nextTab);
    if (orderId) setTrackOrderId(orderId);
    setRoute(nextRoute);
    if (nextRoute === 'landing') {
      window.history.pushState(null, '', '/');
    } else if (nextRoute === 'auth') {
      window.history.pushState(null, '', '#auth');
    } else if (resolvedTab === 'track' && (orderId || trackOrderId)) {
      const targetId = orderId || trackOrderId!;
      window.history.pushState(null, '', `#track/${encodeURIComponent(targetId)}`);
    } else if (resolvedTab === 'mcp') {
      window.history.pushState(null, '', '#dev/mcp');
    } else if (resolvedTab === 'live') {
      window.history.pushState(null, '', '#dev/live');
    } else {
      window.history.pushState(null, '', `#${resolvedTab}`);
    }
  };

  const handleTrackOrder = (orderId: string) => {
    setSuccessOrder(null);
    navigateTo('app', 'track', orderId);
  };

  const handleStartOrdering = () => {
    setAuthNotice(null);
    if (user) {
      navigateTo('app', 'genie');
    } else {
      setPendingTab('genie');
      navigateTo('auth');
    }
  };

  const handleOrderCraving = (prompt: string) => {
    setInput(prompt);
    setAuthNotice(
      user
        ? null
        : `Sign in or use Quick Start — Genie will be ready with "${prompt}".`
    );
    if (user) {
      navigateTo('app', 'genie');
    } else {
      setPendingTab('genie');
      navigateTo('auth');
    }
  };

  const handleExploreRestaurants = (cuisine?: string, city?: string) => {
    if (cuisine) setExploreCuisine(cuisine);
    if (city) setExploreCity(city);
    if (user) {
      setAuthNotice(null);
      navigateTo('app', 'explore');
    } else {
      setPendingTab('explore');
      setAuthNotice('Sign in or use Quick Start to explore live menus, delivery times, and dishes matched to you.');
      navigateTo('auth');
    }
  };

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
    seenOrderStatusesRef.current.clear();
    setAuthNotice(null);
    await refreshCart();
    navigateTo('app', pendingTab);
  };

  const handleLogout = async () => {
    try {
      await api.logout();
    } catch {
      // Ignore network/expiry errors on logout and always clear local session
    }
    setStoredToken(null);
    setUser(null);
    setActiveBudget(null);
    setCart(null);
    setPreview(null);
    setMessages([]);
    setSessionId(null);
    setActiveOrderBanner(null);
    seenOrderStatusesRef.current.clear();
    setAuthNotice(null);
    navigateTo('landing');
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
    setMobileCartOpen(false);
    await refreshCart();
    setActiveOrderBanner(order.id);
    setSuccessOrder(order);
    setMessages((prev) => [
      ...prev,
      {
        id: `ord-${Date.now()}`,
        role: 'assistant',
        content: `Order **${order.id}** placed with **${order.restaurant_name}** for **₹${order.total.toFixed(2)}**! Estimated delivery in **~${order.eta_minutes} min**. Click **Track Order Live** to follow your delivery.`,
        active_order: order,
      },
    ]);
  };

  const sendMessage = async (
    textOverride?: string,
    opts?: { retryRequestId?: string; retryMessageId?: string }
  ) => {
    const msg = (textOverride ?? input).trim();
    if (!msg || sending) return;
    if (!opts?.retryMessageId) setInput('');
    setSending(true);
    setTab('genie');

    const userMsgId = `u-${Date.now()}`;
    const assistantMsgId = opts?.retryMessageId || `a-${Date.now() + 1}`;
    const clientRequestId = opts?.retryRequestId || makeClientRequestId();

    if (opts?.retryMessageId) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantMsgId
            ? { ...m, content: '', tool_trace: [], streaming: true, error: false, active_status: 'Retrying...' }
            : m
        )
      );
    } else {
      setMessages((prev) => [
        ...prev,
        { id: userMsgId, role: 'user', content: msg },
        { id: assistantMsgId, role: 'assistant', content: '', tool_trace: [], streaming: true },
      ]);
    }

    const traces: ToolTraceItem[] = [];
    let streamedText = '';
    let sawMutation = false;

    await streamGenieChat(
      msg,
      sessionId,
      false,
      {
        onToolCall: (toolName) => {
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId ? { ...m, active_status: formatActiveToolStatus(toolName) } : m
            )
          );
        },
        onToolResult: (item) => {
          traces.push(item);
          if (item.ok && ['add_to_cart', 'place_order', 'cancel_order'].includes(item.tool)) {
            sawMutation = true;
          }
          setMessages((prev) =>
            prev.map((m) => (m.id === assistantMsgId ? { ...m, tool_trace: [...traces] } : m))
          );
        },
        onToken: (chunk) => {
          streamedText += chunk;
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId ? { ...m, content: streamedText, active_status: undefined } : m
            )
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
          if (payload.updated_user) setUser(payload.updated_user);
          if (payload.active_budget !== undefined) setActiveBudget(payload.active_budget ?? null);
          if (payload.cart) setCart(payload.cart);
          if (payload.order_preview) setPreview(payload.order_preview);
          if (payload.active_order && 'id' in payload.active_order && payload.active_order.id) {
            setPreview(null);
            setActiveOrderBanner(payload.active_order.id);
          }
          if (voiceReplies && payload.reply) {
            speakReply(payload.reply, assistantMsgId);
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
                    error: false,
                    active_status: undefined,
                    latency_ms: payload.latency_ms,
                    retry_prompt: undefined,
                    retry_request_id: undefined,
                    mutation_seen: false,
                  }
                : m
            )
          );
        },
        onError: (errMsg) => {
          if (sawMutation) {
            refreshCart().catch(() => {});
          }
          setMessages((prev) =>
            prev.map((m) =>
              m.id === assistantMsgId
                ? {
                    ...m,
                    content: sawMutation
                      ? `${errMsg} Your cart may already have been updated — please check Live Cart before sending again.`
                      : errMsg,
                    streaming: false,
                    error: true,
                    active_status: undefined,
                    retry_prompt: msg,
                    retry_request_id: clientRequestId,
                    mutation_seen: sawMutation,
                  }
                : m
            )
          );
        },
      },
      clientRequestId
    );

    setSending(false);
  };

  if (initializing) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#FAF6F0]">
        <div className="flex items-center gap-2.5 text-sm font-medium text-[#4B5563]">
          <Sparkles className="h-5 w-5 text-[#FF5A1F] animate-pulse" />
          Loading Twiggy Genie...
        </div>
      </div>
    );
  }

  // Public landing page is always the default `/` route
  if (route === 'landing') {
    return (
      <LandingPage
        user={user}
        onStartOrdering={handleStartOrdering}
        onExploreRestaurants={handleExploreRestaurants}
        onOrderCraving={handleOrderCraving}
        onOpenSignIn={() => {
          setPendingTab('genie');
          setAuthNotice(null);
          navigateTo('auth');
        }}
        onOpenTab={(t) => navigateTo('app', t)}
      />
    );
  }

  if (!user || route === 'auth') {
    return (
      <AuthModal
        onAuthenticated={handleAuthenticated}
        onBack={() => navigateTo('landing')}
        notice={authNotice}
      />
    );
  }

  return (
    <div className="h-screen h-dvh flex flex-col bg-[#FFFBF5] text-[#14151A] overflow-hidden">
      {/* Top Navbar — matches Landing Page */}
      <header className="h-16 shrink-0 bg-[#FFFBF5]/92 backdrop-blur-md border-b border-[#ECE4D8] px-3 sm:px-6 flex items-center justify-between gap-2 sm:gap-4">
        <div className="flex items-center gap-2 sm:gap-5 min-w-0">
          <button
            type="button"
            onClick={() => navigateTo('landing')}
            className="flex items-center gap-2 text-left cursor-pointer shrink-0"
            title="Back to Twiggy Genie home"
          >
            <div className="h-9 w-9 rounded-xl bg-[#FF5A1F] flex items-center justify-center shadow-sm shadow-[#FF5A1F]/30">
              <Sparkles className="h-4.5 w-4.5 text-white" />
            </div>
            <div className="leading-tight hidden min-[420px]:block">
              <div className="font-display font-bold text-[14px] sm:text-[15px] text-[#14151A]">Twiggy Genie</div>
              <div className="text-[10px] font-medium text-[#7A746C] hidden sm:block">
                AI Food Ordering
              </div>
            </div>
          </button>

          <nav aria-label="Customer navigation" className="flex items-center gap-0.5 sm:gap-1 bg-white border border-[#ECE4D8] p-1 rounded-full shadow-2xs">
            <button
              type="button"
              onClick={() => navigateTo('landing')}
              className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-full text-xs font-semibold text-[#646978] hover:text-[#FF5A1F] hover:bg-[#FFFBF5] transition cursor-pointer"
              aria-label="Home"
            >
              <Home className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Home</span>
            </button>
            <button
              type="button"
              onClick={() => navigateTo('app', 'explore')}
              className={`inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-full text-xs font-semibold transition cursor-pointer ${
                tab === 'explore' ? 'bg-[#FF5A1F] text-white shadow-xs' : 'text-[#646978] hover:text-[#14151A]'
              }`}
              aria-label="Explore"
            >
              <Store className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Explore</span>
            </button>
            <button
              type="button"
              onClick={() => navigateTo('app', 'orders')}
              className={`inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-full text-xs font-semibold transition cursor-pointer ${
                tab === 'orders' || tab === 'track'
                  ? 'bg-[#FF5A1F] text-white shadow-xs'
                  : 'text-[#646978] hover:text-[#14151A]'
              }`}
              aria-label="My Orders"
            >
              <Package className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">My Orders</span>
            </button>
            <button
              type="button"
              onClick={() => setProfileOpen(true)}
              className="inline-flex items-center gap-1.5 px-2.5 sm:px-3 py-1.5 rounded-full text-xs font-semibold text-[#646978] hover:text-[#14151A] hover:bg-[#FFFBF5] transition cursor-pointer"
              aria-label="Profile"
            >
              <UserIcon className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Profile</span>
            </button>
          </nav>
        </div>

        <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
          {ttsSupported && tab === 'genie' && (
            <button
              type="button"
              onClick={() => {
                if (voiceReplies) stopSpeaking();
                setVoiceReplies((v) => !v);
              }}
              aria-pressed={voiceReplies}
              title={voiceReplies ? 'Disable Voice Replies' : 'Enable Voice Replies'}
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 sm:px-3 py-1.5 text-xs font-semibold border transition cursor-pointer ${
                voiceReplies
                  ? 'border-[#FF5A1F] bg-[#FFF2EC] text-[#E04610]'
                  : 'border-[#ECE4D8] bg-white text-[#646978] hover:text-[#14151A]'
              }`}
            >
              {voiceReplies ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
              <span className="hidden lg:inline">Voice Replies</span>
            </button>
          )}

          {/* Mobile Cart Drawer Trigger (never covers composer when closed) */}
          {(tab === 'genie' || tab === 'explore') && (
            <button
              type="button"
              onClick={() => setMobileCartOpen(true)}
              aria-label={`Open cart${cart?.item_count ? ` (${cart.item_count} items)` : ''}`}
              className="lg:hidden relative inline-flex items-center gap-1 rounded-full bg-white hover:bg-[#FFF2EC] text-[#FF5A1F] border border-[#FF5A1F] px-2.5 sm:px-3 py-1.5 text-xs font-bold shadow-2xs transition cursor-pointer"
            >
              <ShoppingBag className="h-3.5 w-3.5 text-[#FF5A1F]" />
              <span className="hidden sm:inline">Cart</span>
              {cart && cart.item_count > 0 && (
                <span className="inline-flex items-center justify-center min-w-[18px] h-[18px] px-1 rounded-full bg-[#FF5A1F] text-white text-[10px] font-extrabold tabular-nums">
                  {cart.item_count}
                </span>
              )}
            </button>
          )}

          <button
            type="button"
            onClick={() => navigateTo('app', 'genie')}
            className={`hidden md:inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-bold transition cursor-pointer ${
              tab === 'genie'
                ? 'bg-[#FF5A1F] text-white shadow-sm shadow-[#FF5A1F]/25'
                : 'border border-[#FFD5C2] bg-[#FFF2EC] text-[#E04610] hover:bg-[#FFE6DA]'
            }`}
          >
            <Sparkles className="h-3.5 w-3.5" />
            Ask Genie
          </button>

          <button
            type="button"
            onClick={() => setProfileOpen(true)}
            className="hidden sm:inline-flex items-center gap-2 rounded-full border border-[#ECE4D8] bg-white hover:border-[#FF5A1F]/50 px-3 py-1.5 text-xs transition cursor-pointer"
          >
            <span className="font-semibold text-[#14151A] hidden md:inline">{user.city}</span>
            <span className="text-[#D1D5DB] hidden md:inline">·</span>
            <span className="capitalize font-semibold text-[#14151A]">{user.diet}</span>
            {user.allergens.length > 0 && (
              <span className="rounded-full bg-rose-50 text-rose-700 px-1.5 py-0.5 text-[10px] font-semibold">
                {user.allergens.length} allergy
              </span>
            )}
          </button>

          <button
            type="button"
            onClick={handleLogout}
            className="p-2 rounded-full text-[#646978] hover:text-[#14151A] hover:bg-[#ECE4D8]/60 transition cursor-pointer"
            title="Sign out"
            aria-label="Sign out"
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
                <div className="mx-4 md:mx-6 mt-3 rounded-2xl bg-white border border-[#ECE4D8] px-3.5 py-2.5 flex items-center justify-between text-xs text-[#14151A] shadow-2xs">
                  <span className="inline-flex items-center gap-1.5 font-medium">
                    <CheckCircle2 className="h-4 w-4 text-[#FF5A1F]" />
                    Order <strong>{activeOrderBanner}</strong> is live and being tracked!
                  </span>
                  <button
                    type="button"
                    onClick={() => handleTrackOrder(activeOrderBanner)}
                    className="font-bold text-[#FF5A1F] hover:text-[#E04610] hover:underline cursor-pointer"
                  >
                    Track Order →
                  </button>
                </div>
              )}

              {/* Messages */}
              <div className="flex-1 overflow-y-auto px-4 md:px-6 py-5 space-y-5">
                {messages.length === 0 ? (
                  <div className="min-h-full flex flex-col items-center justify-center max-w-2xl mx-auto text-center py-6">
                    {/* Food photos row */}
                    <div className="flex items-center justify-center -space-x-3 mb-5" aria-hidden="true">
                      {CHAT_EMPTY_FOOD_IMAGES.map((img, i) => (
                        <div
                          key={img.alt}
                          className={`h-14 w-14 sm:h-16 sm:w-16 rounded-full border-4 border-[#FFFBF5] bg-white shadow-md overflow-hidden animate-card-enter ${
                            i === 0 ? 'p-1 bg-[#FFF2EC]' : ''
                          }`}
                          style={{ animationDelay: `${i * 60}ms` }}
                        >
                          <img
                            src={img.src}
                            alt=""
                            className={`h-full w-full ${i === 0 ? 'object-contain' : 'object-cover'}`}
                          />
                        </div>
                      ))}
                    </div>

                    <h2 className="font-display text-2xl sm:text-3xl font-extrabold tracking-tight text-[#14151A]">
                      What are you craving in {user.city}?
                    </h2>
                    <p className="text-sm text-[#646978] mt-2 max-w-md leading-relaxed">
                      Tell Genie your spice level, budget, or time limit. Your{' '}
                      <strong className="capitalize text-[#14151A]">{user.diet}</strong> diet
                      {user.allergens.length > 0
                        ? ` and ${user.allergens.join(', ')} allergy rules`
                        : ''}{' '}
                      are checked automatically.
                    </p>

                    {contextSuggestions?.headline && (
                      <button
                        type="button"
                        onClick={() => {
                          const p = contextSuggestions.prompts?.[0];
                          if (p) sendMessage(p);
                        }}
                        className="mt-4 inline-flex items-center gap-1.5 rounded-full bg-white border border-[#FFD5C2] hover:border-[#FF5A1F] hover:bg-[#FFF8F4] px-3.5 py-1.5 text-xs font-semibold text-[#5A544E] shadow-xs transition cursor-pointer"
                        title="Click to ask Genie for this suggestion"
                      >
                        <CloudSun className="h-3.5 w-3.5 text-[#FF5A1F] shrink-0" />
                        <span>{contextSuggestions.headline}</span>
                      </button>
                    )}

                    <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 gap-3 w-full auto-rows-fr">
                      {QUICK_PROMPTS.map((q, idx) => (
                        <button
                          key={q}
                          type="button"
                          onClick={() => sendMessage(q)}
                          style={{ animationDelay: `${120 + idx * 55}ms` }}
                          className="animate-card-enter h-full flex items-center justify-between gap-2 text-left rounded-2xl border border-[#ECE4D8] bg-white hover:border-[#FF5A1F]/70 hover:bg-[#FFF8F4] hover:shadow-sm px-4 py-3.5 text-xs font-semibold text-[#14151A] leading-snug transition cursor-pointer"
                        >
                          <span>“{q}”</span>
                          <ChevronRight className="h-3.5 w-3.5 text-[#FF8A5C] shrink-0" />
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
                          <div className="max-w-[82%] rounded-2xl rounded-tr-sm bg-[#FF5A1F] text-white px-4 py-2.5 text-sm font-medium shadow-sm shadow-[#FF5A1F]/20">
                            {m.content}
                          </div>
                        ) : (
                          <div className="w-full max-w-[94%] sm:max-w-[92%] space-y-2">
                            <div className="flex items-center gap-2 text-[11px] font-semibold text-[#646978]">
                              <span className="h-5 w-5 rounded-md bg-[#FF5A1F] text-white flex items-center justify-center shadow-2xs">
                                <Sparkles className="h-3 w-3" />
                              </span>
                              Genie
                              {m.provider && (
                                <span className="font-normal text-[#9CA3AF]">
                                  · {m.provider.startsWith('gemini') ? 'AI Assistant' : 'Quick Assistant'}
                                </span>
                              )}
                              {ttsSupported && m.content && !m.streaming && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    speakingMsgId === m.id ? stopSpeaking() : speakReply(m.content, m.id)
                                  }
                                  title={speakingMsgId === m.id ? 'Stop reading aloud' : 'Read reply aloud'}
                                  aria-label={speakingMsgId === m.id ? 'Stop reading aloud' : 'Read reply aloud'}
                                  className={`ml-1 p-1 rounded-md transition cursor-pointer ${
                                    speakingMsgId === m.id
                                      ? 'text-[#FF5A1F] bg-[#FFF2EC]'
                                      : 'text-[#9CA3AF] hover:text-[#14151A] hover:bg-[#ECE4D8]/60'
                                  }`}
                                >
                                  {speakingMsgId === m.id ? (
                                    <VolumeX className="h-3 w-3" />
                                  ) : (
                                    <Volume2 className="h-3 w-3" />
                                  )}
                                </button>
                              )}
                            </div>

                            <div className="rounded-3xl rounded-tl-md bg-white border border-[#ECE4D8] p-4 shadow-sm shadow-[#14151A]/[0.04]">
                              {((m.tool_trace && m.tool_trace.length > 0) || m.active_status) && (
                                <ToolTracePanel
                                  traces={m.tool_trace || []}
                                  streaming={m.streaming}
                                  activeStatus={m.active_status}
                                />
                              )}

                              {m.streaming && !m.content ? (
                                <div className="flex items-center gap-2 py-1.5 text-xs text-[#646978]" aria-live="polite">
                                  <span className="flex items-center gap-1">
                                    <span className="h-2 w-2 rounded-full bg-[#FF5A1F] typing-dot" />
                                    <span className="h-2 w-2 rounded-full bg-[#FF5A1F] typing-dot" />
                                    <span className="h-2 w-2 rounded-full bg-[#FF5A1F] typing-dot" />
                                  </span>
                                  <span>{m.active_status || 'Finding delicious safe picks...'}</span>
                                </div>
                              ) : m.error ? (
                                <div className="space-y-2.5">
                                  <div
                                    role="alert"
                                    className="rounded-2xl bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs font-medium text-rose-700"
                                  >
                                    {m.content}
                                  </div>
                                  {!m.mutation_seen && m.retry_prompt && (
                                    <button
                                      type="button"
                                      disabled={sending}
                                      onClick={() =>
                                        sendMessage(m.retry_prompt, {
                                          retryRequestId: m.retry_request_id,
                                          retryMessageId: m.id,
                                        })
                                      }
                                      className="inline-flex items-center gap-1.5 rounded-full bg-white hover:bg-[#FFF2EC] text-[#FF5A1F] border border-[#FF5A1F] px-3.5 py-1.5 text-xs font-bold transition cursor-pointer disabled:opacity-50"
                                    >
                                      Retry
                                    </button>
                                  )}
                                </div>
                              ) : (
                                <SimpleMarkdown text={m.content} />
                              )}

                              {/* Inline dish cards — staggered slide-in */}
                              {m.recommended_dishes && m.recommended_dishes.length > 0 && (
                                <div className="mt-3 pt-3 border-t border-[#ECE4D8]/70">
                                  <div className="text-[11px] font-bold uppercase tracking-wider text-[#646978] mb-2">
                                    Safe Matching Dishes
                                  </div>
                                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                                    {m.recommended_dishes.slice(0, 4).map((d, dIdx) => (
                                      <div
                                        key={d.id}
                                        style={{ animationDelay: `${dIdx * 75}ms` }}
                                        className="dish-card-slide-in rounded-2xl border border-[#ECE4D8] bg-[#FFFBF5] p-3 flex flex-col justify-between gap-2 hover:border-[#FF5A1F]/50 transition-colors"
                                      >
                                        <div>
                                          <div className="flex items-center justify-between gap-1 mb-1">
                                            <DietBadge vegType={d.veg_type} jainFriendly={d.jain_friendly} />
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
                                        <div className="flex items-center justify-between pt-2 border-t border-[#ECE4D8]">
                                          <span className="font-bold text-xs text-[#14151A]">
                                            ₹{Number(d.price).toFixed(0)}
                                          </span>
                                          <button
                                            type="button"
                                            onClick={() => handleAddToCart(d).catch(() => {})}
                                            className="inline-flex items-center gap-1 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-3 py-1 text-[11px] font-bold shadow-2xs transition cursor-pointer"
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
                                      <button
                                        key={r.id}
                                        type="button"
                                        disabled={sending}
                                        title={`View safe menu from ${r.name}`}
                                        onClick={() => sendMessage(`Show me safe dishes from ${r.name}`)}
                                        className="group rounded-xl border border-[#ECEEF2] bg-[#FAFAFC] hover:border-[#FF5A1F] hover:bg-[#FFF6F2] disabled:opacity-60 disabled:cursor-not-allowed px-3 py-1.5 text-[11px] inline-flex items-center gap-1.5 transition-colors cursor-pointer"
                                      >
                                        <Store className="h-3 w-3 text-[#FF5A1F] shrink-0" />
                                        <span className="font-semibold text-[#14151A]">{r.name}</span>
                                        <span className="text-[#646978] inline-flex items-center gap-0.5">
                                          <Star className="h-3 w-3 fill-[#FF5A1F] text-[#FF5A1F]" />
                                          {r.rating}
                                        </span>
                                        <ChevronRight className="h-3 w-3 text-[#9CA3AF] group-hover:text-[#FF5A1F] group-hover:translate-x-0.5 transition-all shrink-0" />
                                      </button>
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

              {/* Composer — always pinned & visible */}
              <div className="shrink-0 p-3 sm:p-4 md:px-6 bg-white/95 backdrop-blur-sm border-t border-[#ECE4D8]">
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    sendMessage();
                  }}
                  className="max-w-3xl mx-auto flex items-center gap-2"
                >
                  <div className="flex-1 min-w-0 flex items-center gap-2 rounded-full border border-[#ECE4D8] bg-[#FFFBF5] focus-within:bg-white focus-within:border-[#FF5A1F] focus-within:ring-2 focus-within:ring-[#FF5A1F]/15 px-3.5 sm:px-4 py-2.5 transition">
                    <ShieldCheck className="h-4 w-4 text-[#FF5A1F] shrink-0" />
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
                      placeholder={
                        listening
                          ? `Listening (${voiceLang === 'hi-IN' ? 'Hinglish/Hindi' : 'English IN'})...`
                          : 'Order spicy veg under ₹300, Hinglish OK, swap, or track...'
                      }
                      className="w-full min-w-0 bg-transparent text-sm outline-none text-[#14151A] placeholder:text-[#8B91A1]"
                      disabled={sending}
                    />
                    {voiceSupported && (
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={() => setVoiceLang((l) => (l === 'en-IN' ? 'hi-IN' : 'en-IN'))}
                          title="Switch voice recognition language (English India / Hindi)"
                          className="text-[10px] font-semibold px-1.5 py-0.5 rounded-full border border-[#ECE4D8] text-[#646978] hover:text-[#14151A] hover:border-[#FF5A1F] transition cursor-pointer"
                        >
                          {voiceLang === 'en-IN' ? 'EN' : 'HI'}
                        </button>
                        <button
                          type="button"
                          onClick={toggleVoiceInput}
                          disabled={sending}
                          title={listening ? 'Stop listening' : 'Speak your order'}
                          aria-label={listening ? 'Stop voice input' : 'Start voice input'}
                          className={`p-1.5 rounded-full transition cursor-pointer ${
                            listening
                              ? 'bg-[#FF5A1F] text-white animate-pulse'
                              : 'text-[#646978] hover:text-[#FF5A1F] hover:bg-[#FFF2EC]'
                          }`}
                        >
                          {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
                        </button>
                      </div>
                    )}
                  </div>
                  <button
                    type="submit"
                    disabled={sending || !input.trim()}
                    aria-label="Send message"
                    className="btn-orange h-11 px-4 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white font-bold text-xs inline-flex items-center gap-1.5 disabled:opacity-50 cursor-pointer shrink-0"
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
                activeBudget={activeBudget}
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
              <ExploreView
                user={user}
                onAddToCart={handleAddToCart}
                initialCuisine={exploreCuisine}
                initialCity={exploreCity}
              />
            </div>
            <div className="hidden lg:block lg:col-span-4 h-full min-h-0">
              <CartPanel
                user={user}
                cart={cart}
                preview={preview}
                activeBudget={activeBudget}
                onUpdateQty={handleUpdateQty}
                onClearCart={handleClearCart}
                onGeneratePreview={handleGeneratePreview}
                onConfirmOrder={handleConfirmOrder}
              />
            </div>
          </div>
        )}

        {tab === 'orders' && <OrdersView onTrackOrder={handleTrackOrder} />}
        {tab === 'track' && trackOrderId && (
          <Suspense
            fallback={
              <div className="h-full flex items-center justify-center bg-[#FFFBF5] text-sm text-[#646978]">
                <Sparkles className="h-4 w-4 text-[#FF5A1F] animate-pulse mr-2" />
                Loading tracking map...
              </div>
            }
          >
            <OrderTrackingView
              orderId={trackOrderId}
              onBack={() => navigateTo('app', 'orders')}
            />
          </Suspense>
        )}
        {(tab === 'mcp' || tab === 'live') &&
          (isDeveloperUser(user) ? (
            tab === 'mcp' ? <McpInspectorView /> : <LiveTestingView />
          ) : (
            <div className="h-full flex flex-col items-center justify-center bg-[#FFFBF5] px-6 text-center">
              <div className="h-14 w-14 rounded-2xl bg-[#FFF2EC] border border-[#FFD5C2] text-[#FF5A1F] flex items-center justify-center mb-4">
                <Lock className="h-6 w-6" />
              </div>
              <span className="text-[11px] font-bold uppercase tracking-widest text-[#E04610]">
                403 · Developer Access Required
              </span>
              <h2 className="font-display text-2xl font-bold text-[#14151A] mt-2">
                Access Restricted
              </h2>
              <p className="text-sm text-[#646978] mt-2 max-w-md">
                {tab === 'mcp' ? 'MCP Inspector' : 'Live Testing'} is an internal developer console
                and is not accessible to customer accounts.
              </p>
              <button
                type="button"
                onClick={() => navigateTo('app', 'explore')}
                className="mt-6 inline-flex items-center gap-2 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-6 py-2.5 text-xs font-semibold cursor-pointer"
              >
                Return to Explore
              </button>
            </div>
          ))}
      </div>

      {mobileCartOpen && (tab === 'genie' || tab === 'explore') && (
        <div
          className="fixed inset-0 z-50 lg:hidden flex flex-col justify-end bg-[#14151A]/45 backdrop-blur-[1px]"
          onClick={() => setMobileCartOpen(false)}
        >
          <div
            role="dialog"
            aria-label="Live Cart"
            onClick={(e) => e.stopPropagation()}
            className="w-full h-[86dvh] max-h-[86dvh] rounded-t-3xl overflow-hidden bg-[#FFFBF5] shadow-2xl border-t border-[#ECE4D8] animate-fade-up"
          >
            <CartPanel
              user={user}
              cart={cart}
              preview={preview}
              activeBudget={activeBudget}
              onUpdateQty={handleUpdateQty}
              onClearCart={handleClearCart}
              onGeneratePreview={handleGeneratePreview}
              onConfirmOrder={handleConfirmOrder}
              onCloseMobile={() => setMobileCartOpen(false)}
            />
          </div>
        </div>
      )}

      {successOrder && (
        <OrderSuccessModal
          order={successOrder}
          onTrackOrder={handleTrackOrder}
          onClose={() => setSuccessOrder(null)}
        />
      )}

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
