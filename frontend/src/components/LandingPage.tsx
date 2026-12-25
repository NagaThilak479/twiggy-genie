import React, { useEffect, useState } from 'react';
import {
  ArrowRight,
  Clock,
  Lock,
  MessageSquare,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Star,
  Store,
  Terminal,
  UtensilsCrossed,
} from 'lucide-react';
import { FloatingFoodHero, type FloatingImage } from '@/components/ui/hero-section-7';
import { DishOrbitCarousel, type Dish as OrbitDish } from '@/components/ui/dish-orbit-carousel';
import { api } from '@/services/api';
import type { Restaurant, UserProfile } from '@/types';

const SHOWCASE_ORBIT_DISHES: OrbitDish[] = [
  {
    title: 'Charred',
    subtitle: 'Paneer Tikka',
    image: 'https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?auto=format&fit=crop&w=700&h=700&q=85',
    alt: 'Grilled Paneer Tikka with peppers and spices',
    eyebrow: 'Catalog #D2727 · Veg · Dairy',
    label: 'Paneer\nTikka',
    rating: 4.8,
    chef: 'Urban Darbar 110',
    kitchen: 'Mumbai · Healthy (Catalog Rating)',
    description:
      'Smoky cottage cheese inspired by our catalog pick Paneer Tikka Salad (₹270, spice 2/5). Illustrative showcase photo.',
    likes: 0,
    ingredients: ['Paneer (dairy)', 'Bell peppers', 'Curd marinade', 'Garam masala', 'Mint chutney'],
    accent: '#FF8A5C',
  },
  {
    title: 'Hyderabadi',
    subtitle: 'Biryani',
    image: 'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=700&h=700&q=85',
    alt: 'Aromatic Hyderabadi Biryani served in a bowl',
    eyebrow: 'Catalog #D1676 · Veg · Tree Nut',
    label: 'Hyderabadi\nBiryani',
    rating: 4.9,
    chef: 'Masala Cafe 68',
    kitchen: 'Mumbai · Biryani (Catalog Rating)',
    description:
      'Layered aromatic rice inspired by our catalog pick Veg Dum Biryani (₹231, spice 3/5). Illustrative showcase photo.',
    likes: 0,
    ingredients: ['Basmati rice', 'Saffron', 'Whole spices', 'Tree nuts', 'Fried onions'],
    accent: '#F59E0B',
  },
  {
    title: 'Crispy',
    subtitle: 'Masala Dosa',
    image: 'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=700&h=700&q=85',
    alt: 'Golden crispy Masala Dosa with chutneys and sambar',
    eyebrow: 'Catalog #D0446 · Veg · Allergen-Free',
    label: 'Masala\nDosa',
    rating: 4.9,
    chef: 'Masala Junction 18',
    kitchen: 'Chennai · South Indian (Catalog Rating)',
    description:
      'Crisp fermented crepe inspired by our catalog pick Masala Dosa (Large) (₹341, mild spice 1/5). Illustrative showcase photo.',
    likes: 0,
    ingredients: ['Fermented rice', 'Urad dal', 'Potato masala', 'Coconut chutney', 'Sambar'],
    accent: '#F97316',
  },
  {
    title: 'Steamed',
    subtitle: 'Veg Momos',
    image: 'https://images.unsplash.com/photo-1625220194771-7ebdea0b70b9?auto=format&fit=crop&w=700&h=700&q=85',
    alt: 'Steamed vegetable momos with red chilli chutney',
    eyebrow: 'Showcase Preview · Veg',
    label: 'Veg\nMomos',
    rating: 0,
    chef: 'Showcase Preview',
    kitchen: 'Curated illustration (not yet in live catalog)',
    description:
      'Delicate steamed vegetable dumplings paired with tangy chilli chutney. Illustrative showcase item — sign in to explore all 3,000 live dishes.',
    likes: 0,
    ingredients: ['Cabbage', 'Carrot', 'Ginger & garlic', 'Refined flour', 'Chilli dip'],
    accent: '#FB7185',
  },
];

const HERO_IMAGES: FloatingImage[] = [
  {
    src: 'https://cdn.21st.dev/assets/mirror/cc/cc7d7fbb538d93322e189b55ae4c6eed95aab7da267a9a095b39216070ef65b0.png',
    alt: 'A delicious cheeseburger',
    className:
      'w-24 sm:w-44 md:w-56 lg:w-68 top-2 -left-5 sm:top-10 sm:left-2 md:top-16 md:left-6 lg:left-14 animate-float',
    animationDelay: '0s',
  },
  {
    src: 'https://cdn.21st.dev/assets/mirror/95/95bc0d9d69e76d3729ca42f9525bafd449fd27fa41c9393d1deccb85d79b0639.png',
    alt: 'A bamboo steamer with dumplings',
    className:
      'w-20 sm:w-36 md:w-48 lg:w-52 top-2 -right-3 sm:top-10 sm:right-4 md:top-14 md:right-8 lg:right-14 animate-float',
    animationDelay: '1.2s',
  },
  {
    src: 'https://cdn.21st.dev/assets/mirror/6e/6e4600ac05444d9dc0396906da4174dcfe42a64c14082d939f0f57cb2ed8113d.png',
    alt: 'A slice of pizza',
    className:
      'w-24 sm:w-36 md:w-48 lg:w-56 bottom-2 -right-4 sm:bottom-6 sm:right-6 md:bottom-12 md:right-12 lg:right-20 animate-float',
    animationDelay: '0.6s',
  },
  {
    src: 'https://cdn.21st.dev/assets/mirror/8e/8ec4fbab8445c1769d3200d674cd3731a0550b21c87bb8bc6938cb3a05932e5b.png',
    alt: 'A fresh basil leaf',
    className: 'w-9 sm:w-10 md:w-12 top-12 sm:top-[13%] left-[44%] sm:left-[24%] md:left-[27%] opacity-90 animate-float hidden md:block',
    animationDelay: '1.8s',
  },
  {
    src: 'https://cdn.21st.dev/assets/mirror/e7/e758e9c35a8360f201c40d0bf3e3433c2b6ff3f759763eb697cbc3803af80e18.png',
    alt: 'A slice of tomato',
    className: 'w-8 sm:w-10 top-[56%] right-[14%] sm:right-[20%] hidden sm:block opacity-90 animate-float',
    animationDelay: '2.4s',
  },
  {
    src: 'https://cdn.21st.dev/assets/mirror/e7/e758e9c35a8360f201c40d0bf3e3433c2b6ff3f759763eb697cbc3803af80e18.png',
    alt: 'A slice of tomato',
    className: 'w-12 sm:w-16 md:w-20 bottom-6 left-4 sm:bottom-12 sm:left-16 lg:left-24 opacity-95 animate-float',
    animationDelay: '3s',
  },
];

const CATEGORIES = [
  { name: 'South Indian', desc: 'Dosas, idlis & coastal bowls', accent: 'from-amber-50 to-orange-50' },
  { name: 'North Indian', desc: 'Curries, dals & tandoor breads', accent: 'from-orange-50 to-rose-50' },
  { name: 'Biryani', desc: 'Fragrant rice pots & raita', accent: 'from-yellow-50 to-amber-50' },
  { name: 'Chinese', desc: 'Wok noodles, momos & rice', accent: 'from-rose-50 to-orange-50' },
  { name: 'Street Food', desc: 'Chaat, rolls & crispy snacks', accent: 'from-amber-50 to-yellow-50' },
  { name: 'Healthy', desc: 'Light salads & protein bowls', accent: 'from-emerald-50 to-teal-50' },
  { name: 'Desserts', desc: 'Rasmalai, cakes & mithai', accent: 'from-pink-50 to-rose-50' },
  { name: 'Seafood', desc: 'Spiced prawns & grilled fish', accent: 'from-sky-50 to-cyan-50' },
];

// Exact verified open catalog rows from Twiggy Genie's database (one per city)
// used for unauthenticated public preview without modifying backend auth rules.
const CATALOG_PREVIEW: Array<
  Pick<Restaurant, 'id' | 'name' | 'city' | 'cuisine' | 'rating' | 'price_band' | 'open_hours'> & {
    estimated_eta_minutes?: number;
  }
> = [
  { id: 'R001', name: 'Chaat Hub 1', city: 'Bengaluru', cuisine: 'South Indian', rating: 4.7, price_band: 2, open_hours: '10:00-23:00' },
  { id: 'R068', name: 'Masala Cafe 68', city: 'Mumbai', cuisine: 'Biryani', rating: 4.6, price_band: 1, open_hours: '10:00-23:00' },
  { id: 'R009', name: 'Dragon Express 9', city: 'Delhi', cuisine: 'North Indian', rating: 4.7, price_band: 3, open_hours: '10:00-23:00' },
  { id: 'R040', name: 'Sweet Express 40', city: 'Hyderabad', cuisine: 'Seafood', rating: 4.8, price_band: 1, open_hours: '18:00-02:00' },
  { id: 'R018', name: 'Masala Junction 18', city: 'Chennai', cuisine: 'South Indian', rating: 4.7, price_band: 3, open_hours: '10:00-23:00' },
  { id: 'R047', name: 'Coastal Point 47', city: 'Pune', cuisine: 'Desserts', rating: 4.8, price_band: 1, open_hours: '10:00-23:00' },
];

const HOW_IT_WORKS = [
  {
    step: '01',
    icon: MessageSquare,
    title: 'Tell Genie what you crave',
    body: 'Describe mood, spice level, budget, or ETA naturally — like “spicy veg under ₹300 arriving in 30 minutes.”',
  },
  {
    step: '02',
    icon: ShieldCheck,
    title: 'Filtered by real backend safety',
    body: 'Every dish is checked against your veg, Jain, eggetarian, allergen, and open-restaurant rules before hitting your cart.',
  },
  {
    step: '03',
    icon: Lock,
    title: 'Preview first, confirm explicitly',
    body: 'Genie generates a single-use expiring confirmation ID bound to your exact cart. Nothing is ever ordered without your yes.',
  },
];

const SAFETY_FEATURES = [
  {
    icon: ShieldCheck,
    title: 'Strict Diet & Allergen Guardrails',
    desc: 'Hard backend enforcement for veg, Jain, eggetarian, and nonveg diets plus 7 allergen families — never trusted to the LLM prompt alone.',
  },
  {
    icon: Lock,
    title: 'Single-Use Order Confirmation',
    desc: 'Cryptographic confirmation IDs bound to your user ID and cart snapshot expire automatically and reject replay or tampering.',
  },
  {
    icon: ShieldAlert,
    title: '₹2,000 High-Value & Injection Safety',
    desc: 'Orders over ₹2,000 require extra explicit confirmation, and untrusted restaurant text is sanitized and isolated from tool instructions.',
  },
  {
    icon: Terminal,
    title: '8 Authenticated MCP Tools',
    desc: 'Connect external assistants or use Genie via the exact same Streamable HTTP /mcp commerce layer with full live observability.',
  },
];

interface Props {
  user: UserProfile | null;
  onStartOrdering: () => void;
  onExploreRestaurants: (cuisine?: string) => void;
  onOpenSignIn: () => void;
  onOpenTab?: (tab: 'genie' | 'explore' | 'orders') => void;
}

export const LandingPage: React.FC<Props> = ({
  user,
  onStartOrdering,
  onExploreRestaurants,
  onOpenSignIn,
  onOpenTab,
}) => {
  const [liveRestaurants, setLiveRestaurants] = useState<Restaurant[] | null>(null);

  useEffect(() => {
    if (!user) {
      setLiveRestaurants(null);
      return;
    }
    let active = true;
    api
      .searchRestaurants({ city: 'all', open_only: true, respect_user_profile: false, limit: 6 })
      .then((res) => {
        if (active && res.restaurants.length > 0) {
          setLiveRestaurants(res.restaurants.slice(0, 6));
        }
      })
      .catch(() => {
        if (active) setLiveRestaurants(null);
      });
    return () => {
      active = false;
    };
  }, [user]);

  const featured = liveRestaurants ?? CATALOG_PREVIEW;
  const usingLiveFeed = liveRestaurants !== null;

  return (
    <div className="min-h-screen bg-[#FAF6F0] text-[#14151A] flex flex-col">
      {/* Navigation Bar */}
      <header className="sticky top-0 z-40 bg-[#FAF6F0]/90 backdrop-blur-md border-b border-[#EAE2D6]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <a href="#top" className="flex items-center gap-2.5 group">
            <div className="h-9 w-9 rounded-xl bg-[#FF5A1F] flex items-center justify-center shadow-sm shadow-[#FF5A1F]/30 group-hover:scale-105 transition">
              <Sparkles className="h-4.5 w-4.5 text-white" />
            </div>
            <div className="leading-tight">
              <div className="font-display font-bold text-[15px] text-[#14151A]">Twiggy Genie</div>
              <div className="text-[10px] font-medium text-[#7A746C] hidden sm:block">
                AI Food Ordering
              </div>
            </div>
          </a>

          <nav aria-label="Landing sections" className="hidden md:flex items-center gap-7 text-xs font-semibold text-[#525665]">
            <a href="#how-it-works" className="hover:text-[#FF5A1F] transition">How It Works</a>
            <a href="#categories" className="hover:text-[#FF5A1F] transition">Categories</a>
            <a href="#featured" className="hover:text-[#FF5A1F] transition">Featured</a>
            <a href="#safety" className="hover:text-[#FF5A1F] transition">Safety & AI</a>
          </nav>

          <div className="flex items-center gap-2">
            {user ? (
              <button
                type="button"
                onClick={onStartOrdering}
                className="inline-flex items-center gap-1.5 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-4 py-2 text-xs font-semibold shadow-sm shadow-[#FF5A1F]/25 transition cursor-pointer"
              >
                Open App
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={onOpenSignIn}
                  className="rounded-full px-3.5 py-2 text-xs font-semibold text-[#3B3E4A] hover:text-[#14151A] hover:bg-black/5 transition cursor-pointer"
                >
                  Sign In
                </button>
                <button
                  type="button"
                  onClick={onStartOrdering}
                  className="inline-flex items-center gap-1.5 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-4 py-2 text-xs font-semibold shadow-sm shadow-[#FF5A1F]/25 transition cursor-pointer"
                >
                  Start Ordering
                </button>
              </>
            )}
          </div>
        </div>
      </header>

      <main id="top" className="flex-1">
        {/* 2. FloatingFoodHero (21st.dev hero-section-7) */}
        <FloatingFoodHero
          title="Your cravings. One conversation away."
          description="Discover restaurants, explore menus and order your favourite food through the power of AI."
          images={HERO_IMAGES}
          badge={
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/85 border border-[#FFD5C2] px-3.5 py-1 text-[11px] font-semibold text-[#E04610] shadow-xs">
              <Sparkles className="h-3.5 w-3.5 text-[#FF5A1F]" />
              AI-Native Food Commerce · MCP Powered
            </span>
          }
          actions={
            <>
              <button
                type="button"
                onClick={onStartOrdering}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-7 py-3.5 text-sm font-semibold shadow-lg shadow-[#FF5A1F]/25 transition cursor-pointer"
              >
                Start Ordering
                <ArrowRight className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => onExploreRestaurants()}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-full bg-white hover:bg-[#FFF8F4] text-[#14151A] border border-[#DDD4C8] px-7 py-3.5 text-sm font-semibold shadow-xs transition cursor-pointer"
              >
                <Store className="h-4 w-4 text-[#FF5A1F]" />
                Explore Restaurants
              </button>
            </>
          }
          footer={
            <div className="flex flex-wrap items-center justify-center gap-2 text-xs font-medium text-[#6C655D]">
              {['120 restaurants', '3,000 dishes', '6 Indian cities', '8 authenticated MCP tools'].map((item) => (
                <span
                  key={item}
                  className="rounded-full bg-white/75 border border-[#E6DDD0] px-3 py-1"
                >
                  {item}
                </span>
              ))}
            </div>
          }
        />

        {/* 3. Featured Dishes — 21st.dev Dish Orbit Carousel (GSAP ScrollTrigger) */}
        <section id="featured-dishes" className="bg-[#FAF6F0] border-t border-[#ECE4D8]">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 pt-14 sm:pt-16 pb-6 text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#FFD5C2] px-3 py-1 text-[11px] font-bold uppercase tracking-widest text-[#E04610]">
              Featured Dishes · Showcase Preview
            </span>
            <h2 className="font-display text-2xl sm:text-3xl lg:text-4xl font-bold text-[#14151A] mt-3">
              A taste of what&apos;s waiting for you.
            </h2>
            <p className="text-sm sm:text-base text-[#5A5E6C] mt-2 max-w-xl mx-auto">
              Explore delicious picks from restaurants across India. Scroll, use arrows, thumbnails, or arrow keys to orbit each plate.
            </p>
          </div>
          <DishOrbitCarousel
            dishes={SHOWCASE_ORBIT_DISHES}
            height="min(84svh, 640px)"
            loop={false}
            className="twiggy-orbit-carousel"
            onOrder={() => onStartOrdering()}
            onSearch={() => onExploreRestaurants()}
            onMenu={() => onExploreRestaurants()}
          />
        </section>

        {/* 4. How It Works */}
        <section id="how-it-works" className="bg-white border-y border-[#ECE4D8] py-16 sm:py-20">
          <div className="max-w-6xl mx-auto px-4 sm:px-6">
            <div className="text-center max-w-xl mx-auto">
              <span className="text-[11px] font-bold uppercase tracking-widest text-[#FF5A1F]">
                How It Works
              </span>
              <h2 className="font-display text-2xl sm:text-3xl font-bold text-[#14151A] mt-2">
                From craving to confirmed order in three safe steps
              </h2>
            </div>

            <div className="mt-12 grid grid-cols-1 md:grid-cols-3 gap-6">
              {HOW_IT_WORKS.map(({ step, icon: Icon, title, body }) => (
                <div
                  key={step}
                  className="rounded-3xl bg-[#FAF6F0] border border-[#ECE4D8] p-6 flex flex-col gap-4"
                >
                  <div className="flex items-center justify-between">
                    <div className="h-11 w-11 rounded-2xl bg-[#FF5A1F] text-white flex items-center justify-center shadow-sm shadow-[#FF5A1F]/25">
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="font-display text-2xl font-bold text-[#DFD5C7]">{step}</span>
                  </div>
                  <div>
                    <h3 className="font-display font-bold text-lg text-[#14151A]">{title}</h3>
                    <p className="text-sm text-[#5A5E6C] mt-1.5 leading-relaxed">{body}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* 5. Popular Food Categories */}
        <section id="categories" className="py-16 sm:py-20 bg-[#FAF6F0]">
          <div className="max-w-6xl mx-auto px-4 sm:px-6">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-widest text-[#FF5A1F]">
                  Popular Categories
                </span>
                <h2 className="font-display text-2xl sm:text-3xl font-bold text-[#14151A] mt-2">
                  Explore cuisines across six Indian cities
                </h2>
              </div>
              <button
                type="button"
                onClick={() => onExploreRestaurants()}
                className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#E04610] hover:underline cursor-pointer"
              >
                Browse all restaurants
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="mt-8 grid grid-cols-2 sm:grid-cols-4 gap-3.5">
              {CATEGORIES.map((cat) => (
                <button
                  key={cat.name}
                  type="button"
                  onClick={() => onExploreRestaurants(cat.name)}
                  className={`text-left rounded-2xl bg-gradient-to-br ${cat.accent} border border-[#E8DFD2] hover:border-[#FF5A1F]/50 hover:shadow-md p-4 transition cursor-pointer group`}
                >
                  <div className="h-9 w-9 rounded-xl bg-white/90 border border-[#EAE2D6] flex items-center justify-center mb-3 group-hover:scale-105 transition">
                    <UtensilsCrossed className="h-4 w-4 text-[#FF5A1F]" />
                  </div>
                  <div className="font-display font-bold text-sm text-[#14151A]">{cat.name}</div>
                  <div className="text-[11px] text-[#646978] mt-0.5">{cat.desc}</div>
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* 6. Featured Restaurants */}
        <section id="featured" className="py-16 sm:py-20 bg-white border-y border-[#ECE4D8]">
          <div className="max-w-6xl mx-auto px-4 sm:px-6">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <span className="text-[11px] font-bold uppercase tracking-widest text-[#FF5A1F]">
                  Featured Restaurants
                </span>
                <h2 className="font-display text-2xl sm:text-3xl font-bold text-[#14151A] mt-2">
                  Top-rated kitchens from our real catalog
                </h2>
              </div>
              <span className="text-[11px] font-medium text-[#7A746C] bg-[#FAF6F0] border border-[#EAE2D6] px-3 py-1 rounded-full">
                {usingLiveFeed ? 'Live backend feed' : 'Verified catalog preview · Sign in for live ETA'}
              </span>
            </div>

            <div className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {featured.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => onExploreRestaurants(r.cuisine)}
                  className="text-left rounded-2xl border border-[#ECE4D8] bg-[#FAF6F0]/60 hover:bg-white hover:border-[#FF5A1F]/50 hover:shadow-md p-5 transition flex flex-col justify-between cursor-pointer"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-mono font-semibold text-[#646978] bg-white border border-[#EAE2D6] px-2 py-0.5 rounded">
                        {r.id}
                      </span>
                      <span className="text-[10px] font-semibold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-200/70">
                        OPEN
                      </span>
                    </div>
                    <h3 className="font-display font-bold text-base text-[#14151A] mt-3 flex items-center gap-1.5">
                      <Store className="h-4 w-4 text-[#FF5A1F] shrink-0" />
                      <span className="truncate">{r.name}</span>
                    </h3>
                    <p className="text-xs text-[#646978] mt-1">
                      {r.cuisine} · {r.city} · {'₹'.repeat(r.price_band)}
                    </p>
                  </div>

                  <div className="flex items-center justify-between mt-4 pt-3 border-t border-[#EAE2D6] text-xs">
                    <span className="inline-flex items-center gap-1 font-semibold text-[#14151A]">
                      <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                      {r.rating}
                    </span>
                    <span className="text-[#646978] inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" />
                      {r.estimated_eta_minutes ? `~${r.estimated_eta_minutes} min` : r.open_hours}
                    </span>
                    <span className="font-semibold text-[#FF5A1F]">Explore →</span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* 7. Dietary Safety & AI Ordering Features */}
        <section id="safety" className="py-16 sm:py-20 bg-[#14151A] text-white relative overflow-hidden">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -top-28 -right-28 h-80 w-80 rounded-full bg-[#FF5A1F]/20 blur-3xl"
          />
          <div className="max-w-6xl mx-auto px-4 sm:px-6 relative z-10">
            <div className="max-w-2xl">
              <span className="text-[11px] font-bold uppercase tracking-widest text-[#FF8A5C]">
                Dietary Safety & AI Guardrails
              </span>
              <h2 className="font-display text-2xl sm:text-3xl font-bold mt-2 leading-snug">
                Built for conversational convenience. Secured in backend code.
              </h2>
              <p className="text-sm text-white/70 mt-3 leading-relaxed">
                Genie and external MCP assistants share the exact same commerce backend and safety checks,
                so no prompt injection or ambiguous message can violate your diet, allergens, or budget.
              </p>
            </div>

            <div className="mt-10 grid grid-cols-1 sm:grid-cols-2 gap-4">
              {SAFETY_FEATURES.map(({ icon: Icon, title, desc }) => (
                <div
                  key={title}
                  className="rounded-2xl bg-white/5 border border-white/10 p-5 flex items-start gap-4"
                >
                  <div className="h-10 w-10 rounded-xl bg-[#FF5A1F]/15 border border-[#FF5A1F]/30 flex items-center justify-center shrink-0">
                    <Icon className="h-5 w-5 text-[#FF8A5C]" />
                  </div>
                  <div>
                    <h3 className="font-display font-bold text-sm text-white">{title}</h3>
                    <p className="text-xs text-white/70 mt-1 leading-relaxed">{desc}</p>
                  </div>
                </div>
              ))}
            </div>

            <div className="mt-10 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onStartOrdering}
                className="inline-flex items-center gap-2 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-6 py-3 text-sm font-semibold shadow-lg shadow-[#FF5A1F]/25 transition cursor-pointer"
              >
                Start Ordering with Genie
                <ArrowRight className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => onExploreRestaurants()}
                className="inline-flex items-center gap-2 rounded-full bg-white/10 hover:bg-white/15 text-white border border-white/15 px-6 py-3 text-sm font-semibold transition cursor-pointer"
              >
                Explore Restaurants
              </button>
            </div>
          </div>
        </section>
      </main>

      {/* 8. Footer */}
      <footer className="bg-[#0F1014] text-white/60 border-t border-white/10 py-10">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 flex flex-col sm:flex-row items-center justify-between gap-6 text-xs">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-[#FF5A1F] flex items-center justify-center">
              <Sparkles className="h-4 w-4 text-white" />
            </div>
            <div>
              <div className="font-display font-bold text-white text-sm">Twiggy Genie</div>
              <div className="text-[11px] text-white/50">AI-Native Food Ordering · FastAPI + MCP + React</div>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-5">
            <button
              type="button"
              onClick={onStartOrdering}
              className="hover:text-white transition cursor-pointer"
            >
              Genie Chat
            </button>
            <button
              type="button"
              onClick={() => onExploreRestaurants()}
              className="hover:text-white transition cursor-pointer"
            >
              Explore
            </button>
            {user && onOpenTab && (
              <button
                type="button"
                onClick={() => onOpenTab('orders')}
                className="hover:text-white transition cursor-pointer"
              >
                My Orders
              </button>
            )}
          </div>

          <div className="text-[11px] text-white/40">
            © {new Date().getFullYear()} Twiggy Genie · 120 restaurants · 3,000 dishes
          </div>
        </div>
      </footer>
    </div>
  );
};
