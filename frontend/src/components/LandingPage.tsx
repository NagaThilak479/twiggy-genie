import React, { useEffect, useState } from 'react';
import {
  ArrowRight,
  Clock,
  Lock,
  MapPin,
  MessageSquare,
  Mic,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Star,
  Store,
  Terminal,
} from 'lucide-react';
import { FloatingFoodHero, type FloatingImage } from '@/components/ui/hero-section-7';
import { DishOrbitCarousel, type Dish as OrbitDish } from '@/components/ui/dish-orbit-carousel';
import { BananaLeafFeast, type FeastDish } from '@/components/BananaLeafFeast';
import { getCategoryImage, getRestaurantCoverImage } from '@/lib/cuisineImages';
import { api } from '@/services/api';
import type { Restaurant, UserProfile } from '@/types';

const SHOWCASE_ORBIT_DISHES: OrbitDish[] = [
  {
    title: 'Charred',
    subtitle: 'Paneer Tikka',
    image: 'https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?auto=format&fit=crop&w=700&h=700&q=85',
    alt: 'Grilled Paneer Tikka with peppers and spices',
    eyebrow: 'Signature Pick · Veg · Dairy',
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
    eyebrow: 'Signature Pick · Veg · Tree Nut',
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
    eyebrow: 'Signature Pick · Veg · Allergen-Free',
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
    src: 'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=420&h=420&q=82',
    alt: 'Crispy golden Masala Dosa',
    className:
      'w-24 h-24 sm:w-36 sm:h-36 md:w-44 md:h-44 lg:w-52 lg:h-52 top-4 -left-4 sm:top-12 sm:left-4 md:top-16 md:left-8 lg:left-16 rounded-full object-cover ring-4 ring-white/95 shadow-2xl animate-float',
    animationDelay: '0s',
  },
  {
    src: 'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=420&h=420&q=82',
    alt: 'Aromatic Hyderabadi Biryani',
    className:
      'w-22 h-22 sm:w-32 sm:h-32 md:w-40 md:h-40 lg:w-48 lg:h-48 top-4 -right-3 sm:top-10 sm:right-5 md:top-16 md:right-10 lg:right-16 rounded-full object-cover ring-4 ring-white/95 shadow-2xl animate-float',
    animationDelay: '1.1s',
  },
  {
    src: 'https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?auto=format&fit=crop&w=420&h=420&q=82',
    alt: 'Charred Paneer Tikka skewers',
    className:
      'w-22 h-22 sm:w-32 sm:h-32 md:w-38 md:h-38 lg:w-44 lg:h-44 bottom-4 -right-4 sm:bottom-8 sm:right-8 md:bottom-12 md:right-16 lg:right-24 rounded-full object-cover ring-4 ring-white/95 shadow-2xl animate-float',
    animationDelay: '0.6s',
  },
  {
    src: 'https://images.unsplash.com/photo-1625220194771-7ebdea0b70b9?auto=format&fit=crop&w=360&h=360&q=82',
    alt: 'Steamed Indian Veg Momos',
    className:
      'w-16 h-16 sm:w-20 sm:h-20 md:w-24 md:h-24 top-12 left-[22%] md:left-[23%] rounded-full object-cover ring-3 ring-white/90 shadow-xl animate-float hidden md:block',
    animationDelay: '1.8s',
  },
  {
    src: 'https://images.unsplash.com/photo-1603894584373-5ac82b2ae398?auto=format&fit=crop&w=360&h=360&q=82',
    alt: 'Rich Paneer Butter Masala bowl',
    className:
      'w-14 h-14 sm:w-18 sm:h-18 top-[54%] right-[12%] md:right-[18%] rounded-full object-cover ring-3 ring-white/90 shadow-xl hidden sm:block animate-float',
    animationDelay: '2.3s',
  },
  {
    src: 'https://images.unsplash.com/photo-1666190092159-3171cf0fbb12?auto=format&fit=crop&w=360&h=360&q=82',
    alt: 'Warm syrupy Gulab Jamun dessert',
    className:
      'w-18 h-18 sm:w-24 sm:h-24 md:w-28 md:h-28 bottom-4 left-3 sm:bottom-10 sm:left-12 lg:left-24 rounded-full object-cover ring-4 ring-white/95 shadow-xl animate-float',
    animationDelay: '2.9s',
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

const CITY_SHOWCASE = [
  {
    name: 'Bengaluru',
    tagline: 'Filter coffee, dosas & midnight bowls',
    accent: 'from-[#1D1F27] to-[#2C2420]',
    pill: 'South Indian · Biryani',
    image: 'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=480&h=320&q=80',
  },
  {
    name: 'Mumbai',
    tagline: 'Coastal spices, chaat & late-night street eats',
    accent: 'from-[#1D1F27] to-[#32221D]',
    pill: 'Street Food · Healthy',
    image: 'https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?auto=format&fit=crop&w=480&h=320&q=80',
  },
  {
    name: 'Delhi',
    tagline: 'Smoky tandoor, rich dals & hearty parathas',
    accent: 'from-[#1D1F27] to-[#2E2020]',
    pill: 'North Indian · Chinese',
    image: 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=480&h=320&q=80',
  },
  {
    name: 'Hyderabad',
    tagline: 'Saffron dum biryani & spicy Deccan plates',
    accent: 'from-[#1D1F27] to-[#2F251C]',
    pill: 'Biryani · Seafood',
    image: 'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=480&h=320&q=80',
  },
  {
    name: 'Chennai',
    tagline: 'Crisp ghee dosas, sambar & comforting tiffins',
    accent: 'from-[#1D1F27] to-[#26251E]',
    pill: 'South Indian · Veg',
    image: 'https://images.unsplash.com/photo-1589301760014-d929f3979dbc?auto=format&fit=crop&w=480&h=320&q=80',
  },
  {
    name: 'Pune',
    tagline: 'Sweet mithai, street bites & wholesome bowls',
    accent: 'from-[#1D1F27] to-[#2A2029]',
    pill: 'Desserts · Chaat',
    image: 'https://images.unsplash.com/photo-1625220194771-7ebdea0b70b9?auto=format&fit=crop&w=480&h=320&q=80',
  },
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
    body: 'Describe mood, spice level, budget, or delivery time naturally — like “spicy veg under ₹300 arriving in 30 minutes.”',
  },
  {
    step: '02',
    icon: ShieldCheck,
    title: 'Matched to your taste & diet',
    body: 'Every dish is automatically checked against your veg, Jain, egg, allergy, and budget preferences before it reaches your cart.',
  },
  {
    step: '03',
    icon: Lock,
    title: 'Preview first, confirm in one tap',
    body: 'Review the exact items, fees, and ETA before you say yes. Nothing is ever ordered without your explicit confirmation.',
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
    title: 'Smart AI Ordering',
    desc: 'Search menus, customize your cart, preview totals, and track deliveries in one natural conversation.',
  },
];

interface Props {
  user: UserProfile | null;
  onStartOrdering: () => void;
  onExploreRestaurants: (cuisine?: string, city?: string) => void;
  onOrderCraving?: (prompt: string) => void;
  onOpenSignIn: () => void;
  onOpenTab?: (tab: 'genie' | 'explore' | 'orders') => void;
}

export const LandingPage: React.FC<Props> = ({
  user,
  onStartOrdering,
  onExploreRestaurants,
  onOrderCraving,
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
      .searchRestaurants({ city: 'all', open_only: true, respect_user_profile: false, limit: 24 })
      .then((res) => {
        if (active && res.restaurants.length > 0) {
          // Prefer lower-ETA open kitchens with varied cuisines for a crisp homepage showcase
          const sorted = [...res.restaurants].sort((a, b) => {
            const etaDiff = (a.estimated_eta_minutes ?? 99) - (b.estimated_eta_minutes ?? 99);
            if (etaDiff !== 0) return etaDiff;
            return (b.rating ?? 0) - (a.rating ?? 0);
          });
          const picked: Restaurant[] = [];
          const seenCuisines = new Set<string>();
          for (const r of sorted) {
            if (picked.length >= 6) break;
            if (!seenCuisines.has(r.cuisine)) {
              picked.push(r);
              seenCuisines.add(r.cuisine);
            }
          }
          for (const r of sorted) {
            if (picked.length >= 6) break;
            if (!picked.some((p) => p.id === r.id)) picked.push(r);
          }
          setLiveRestaurants(picked);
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
            <div className="flex flex-wrap items-center justify-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-[#14151A] text-white px-3.5 py-1 text-[11px] font-bold uppercase tracking-wider shadow-sm">
                <Sparkles className="h-3.5 w-3.5 text-[#FF8A5C]" />
                Bold Flavor · Safe AI
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/90 border border-[#FFD5C2] px-3 py-1 text-[11px] font-semibold text-[#E04610] shadow-xs">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                100% Allergen Safe
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/90 border border-[#E6DDD0] px-3 py-1 text-[11px] font-semibold text-[#14151A] shadow-xs">
                <Clock className="h-3.5 w-3.5 text-[#FF5A1F]" />
                Under 30 mins
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/90 border border-[#E6DDD0] px-3 py-1 text-[11px] font-semibold text-[#14151A] shadow-xs">
                <Mic className="h-3.5 w-3.5 text-[#FF5A1F]" />
                Voice &amp; Hinglish
              </span>
            </div>
          }
          actions={
            <>
              <button
                type="button"
                onClick={onStartOrdering}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-7 py-3.5 text-sm font-bold tracking-tight shadow-lg shadow-[#FF5A1F]/30 transition cursor-pointer"
              >
                Start Ordering
                <ArrowRight className="h-4 w-4" />
              </button>
              <button
                type="button"
                onClick={() => onExploreRestaurants()}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-full bg-[#14151A] hover:bg-[#262933] text-white px-7 py-3.5 text-sm font-bold tracking-tight shadow-md transition cursor-pointer"
              >
                <Store className="h-4 w-4 text-[#FF8A5C]" />
                Explore Restaurants
              </button>
            </>
          }
          footer={
            <div className="flex flex-wrap items-center justify-center gap-2 text-xs font-semibold text-[#5A544E]">
              {['120 restaurants', '3,000 dishes', '6 Indian cities', 'Live order tracking'].map((item) => (
                <span
                  key={item}
                  className="rounded-full bg-white/85 border border-[#E4DBD0] px-3.5 py-1 shadow-2xs"
                >
                  {item}
                </span>
              ))}
            </div>
          }
        />

        {/* Editorial Contrast Ticker Band (CRAV aesthetic) */}
        <section className="bg-[#14151A] text-white border-y border-[#2A2D38] py-4 overflow-hidden">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 flex flex-wrap items-center justify-center gap-x-8 gap-y-2 text-[11px] sm:text-xs font-bold uppercase tracking-[0.16em]">
            <span className="inline-flex items-center gap-2 text-[#FF8A5C]">
              <ShieldCheck className="h-4 w-4" /> 100% Allergen Safe
            </span>
            <span className="text-white/25 hidden sm:inline">•</span>
            <span className="inline-flex items-center gap-2 text-white">
              <Clock className="h-4 w-4 text-[#FF5A1F]" /> Under 30 Mins
            </span>
            <span className="text-white/25 hidden sm:inline">•</span>
            <span className="inline-flex items-center gap-2 text-white">
              <Mic className="h-4 w-4 text-[#FF8A5C]" /> Voice &amp; Hinglish
            </span>
            <span className="text-white/25 hidden sm:inline">•</span>
            <span className="inline-flex items-center gap-2 text-emerald-400">
              <Lock className="h-4 w-4" /> Explicit Order Confirmation
            </span>
          </div>
        </section>

        {/* 6-City Showcase Strip */}
        <section id="cities" className="bg-[#FAF6F0] pt-14 sm:pt-16 pb-10 border-b border-[#ECE4D8]">
          <div className="max-w-6xl mx-auto px-4 sm:px-6">
            <div className="flex flex-wrap items-end justify-between gap-4 mb-7">
              <div>
                <span className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-[0.18em] text-[#FF5A1F]">
                  <MapPin className="h-3.5 w-3.5" /> Delivering Across India
                </span>
                <h2 className="font-display text-2xl sm:text-4xl font-extrabold tracking-tight text-[#14151A] mt-1.5">
                  Six cities. Bold kitchens.
                </h2>
              </div>
              <button
                type="button"
                onClick={() => onExploreRestaurants()}
                className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#E2D9CC] hover:border-[#FF5A1F] px-4 py-2 text-xs font-bold text-[#14151A] transition cursor-pointer"
              >
                Explore all cities
                <ArrowRight className="h-3.5 w-3.5 text-[#FF5A1F]" />
              </button>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3.5">
              {CITY_SHOWCASE.map((city) => (
                <button
                  key={city.name}
                  type="button"
                  onClick={() => onExploreRestaurants(undefined, city.name)}
                  className="group relative overflow-hidden rounded-2xl border border-[#E5DDD0] bg-[#14151A] text-left aspect-[4/5] shadow-sm hover:-translate-y-1 hover:shadow-xl hover:border-[#FF5A1F]/70 transition-all duration-300 cursor-pointer"
                >
                  <img
                    src={city.image}
                    alt={`${city.name} featured food`}
                    loading="lazy"
                    className="h-full w-full object-cover opacity-80 group-hover:scale-110 group-hover:opacity-90 transition-transform duration-500"
                  />
                  <div className={`absolute inset-0 bg-gradient-to-t ${city.accent} via-black/35 to-transparent`} />
                  <div className="absolute inset-x-0 bottom-0 p-3.5">
                    <span className="inline-block whitespace-nowrap rounded-full bg-white/15 backdrop-blur-sm border border-white/20 px-2 py-0.5 text-[9px] font-bold uppercase tracking-wider text-white/95 mb-1.5">
                      {city.pill}
                    </span>
                    <div className="font-display font-extrabold text-base text-white tracking-tight leading-tight flex items-center justify-between gap-1">
                      <span>{city.name}</span>
                      <ArrowRight className="h-3.5 w-3.5 text-[#FF8A5C] opacity-0 -translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 transition-all shrink-0" />
                    </div>
                    <p className="text-[10px] text-white/75 mt-1 leading-snug line-clamp-2">
                      {city.tagline}
                    </p>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* Banana-Leaf Feast ("Saapadu / Thali") Interactive Showcase */}
        <BananaLeafFeast
          onSelectDish={(dish: FeastDish) => {
            const prompt = `Order ${dish.name} under ₹300`;
            if (onOrderCraving) {
              onOrderCraving(prompt);
            } else {
              onStartOrdering();
            }
          }}
        />

        {/* 3. Featured Dishes — 21st.dev Dish Orbit Carousel (GSAP ScrollTrigger) */}
        <section id="featured-dishes" className="bg-[#FAF6F0]">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 pt-14 sm:pt-16 pb-6 text-center">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#FFD5C2] px-3 py-1 text-[11px] font-bold uppercase tracking-widest text-[#E04610]">
              Featured Dishes · Showcase Preview
            </span>
            <h2 className="font-display text-2xl sm:text-4xl lg:text-[42px] font-extrabold tracking-tight text-[#14151A] mt-3">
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
        <section id="how-it-works" className="bg-[#14151A] text-white border-y border-[#2A2D38] py-16 sm:py-20 relative overflow-hidden">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2 h-64 w-[36rem] rounded-full bg-[#FF5A1F]/12 blur-3xl"
          />
          <div className="max-w-6xl mx-auto px-4 sm:px-6 relative z-10">
            <div className="text-center max-w-2xl mx-auto">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 border border-white/15 px-3 py-1 text-[11px] font-bold uppercase tracking-[0.18em] text-[#FF8A5C]">
                How It Works
              </span>
              <h2 className="font-display text-2xl sm:text-4xl font-extrabold tracking-tight text-white mt-3">
                From craving to doorstep in three effortless steps
              </h2>
            </div>

            <div className="mt-12 grid grid-cols-1 md:grid-cols-3 gap-5">
              {HOW_IT_WORKS.map(({ step, icon: Icon, title, body }) => (
                <div
                  key={step}
                  className="rounded-3xl bg-[#1E2028] border border-white/10 hover:border-[#FF5A1F]/50 p-7 flex flex-col gap-5 transition-colors shadow-lg shadow-black/20"
                >
                  <div className="flex items-center justify-between">
                    <div className="h-12 w-12 rounded-2xl bg-[#FF5A1F] text-white flex items-center justify-center shadow-md shadow-[#FF5A1F]/30">
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="font-display text-4xl font-extrabold tracking-tight text-white/15">
                      {step}
                    </span>
                  </div>
                  <div>
                    <h3 className="font-display font-bold text-lg text-white leading-snug">{title}</h3>
                    <p className="text-sm text-white/70 mt-2 leading-relaxed">{body}</p>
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
                <span className="text-[11px] font-bold uppercase tracking-[0.18em] text-[#FF5A1F]">
                  Popular Categories
                </span>
                <h2 className="font-display text-2xl sm:text-4xl font-extrabold tracking-tight text-[#14151A] mt-1.5">
                  Explore cuisines across six Indian cities
                </h2>
              </div>
              <button
                type="button"
                onClick={() => onExploreRestaurants()}
                className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#E2D9CC] hover:border-[#FF5A1F] px-4 py-2 text-xs font-bold text-[#14151A] transition cursor-pointer"
              >
                Browse all restaurants
                <ArrowRight className="h-3.5 w-3.5 text-[#FF5A1F]" />
              </button>
            </div>

            <div className="mt-8 grid grid-cols-2 sm:grid-cols-4 gap-4">
              {CATEGORIES.map((cat) => (
                <button
                  key={cat.name}
                  type="button"
                  onClick={() => onExploreRestaurants(cat.name)}
                  className="group relative overflow-hidden rounded-2xl border border-[#E5DDD0] bg-[#14151A] text-left aspect-[4/3] shadow-sm hover:-translate-y-1 hover:shadow-xl hover:border-[#FF5A1F]/70 transition-all duration-300 cursor-pointer"
                >
                  <img
                    src={getCategoryImage(cat.name)}
                    alt={`${cat.name} dishes`}
                    loading="lazy"
                    className="h-full w-full object-cover opacity-85 group-hover:scale-110 group-hover:opacity-95 transition-transform duration-500"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-[#14151A]/95 via-[#14151A]/40 to-transparent" />
                  <div className="absolute inset-x-0 bottom-0 p-4">
                    <div className="font-display font-extrabold text-base sm:text-lg text-white tracking-tight flex items-center justify-between gap-2 leading-tight">
                      <span>{cat.name}</span>
                      <ArrowRight className="h-4 w-4 text-[#FF8A5C] opacity-0 -translate-x-1 group-hover:opacity-100 group-hover:translate-x-0 transition-all shrink-0" />
                    </div>
                    <div className="text-[11px] text-white/80 mt-0.5 line-clamp-1">{cat.desc}</div>
                  </div>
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
                <span className="text-[11px] font-bold uppercase tracking-[0.18em] text-[#FF5A1F]">
                  Featured Restaurants
                </span>
                <h2 className="font-display text-2xl sm:text-4xl font-extrabold tracking-tight text-[#14151A] mt-1.5">
                  Top-rated kitchens ready to cook
                </h2>
              </div>
              <button
                type="button"
                onClick={() => onExploreRestaurants()}
                className="inline-flex items-center gap-1.5 text-xs font-bold text-[#E04610] hover:underline cursor-pointer"
              >
                See all kitchens
                <ArrowRight className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-5">
              {featured.map((r, idx) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => onExploreRestaurants(r.cuisine, r.city)}
                  className="group text-left rounded-3xl overflow-hidden border border-[#ECE4D8] bg-white hover:border-[#FF5A1F]/60 hover:-translate-y-0.5 hover:shadow-xl transition-all duration-300 flex flex-col cursor-pointer"
                >
                  <div className="relative h-40 w-full overflow-hidden bg-[#14151A]">
                    <img
                      src={getRestaurantCoverImage(r.cuisine, `${r.id}-${idx}`)}
                      alt={`${r.name} — ${r.cuisine}`}
                      loading="lazy"
                      className="h-full w-full object-cover group-hover:scale-105 transition-transform duration-500"
                    />
                    <div className="absolute inset-0 bg-gradient-to-t from-black/70 via-black/15 to-black/20" />
                    <div className="absolute top-3 left-3">
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/95 text-white px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider shadow-xs">
                        <span className="h-1.5 w-1.5 rounded-full bg-white" />
                        Open
                      </span>
                    </div>
                    <div className="absolute bottom-3 left-3 right-3 flex items-center justify-between gap-2">
                      <span className="inline-flex items-center gap-1 rounded-lg bg-[#0F8A43] text-white px-2 py-0.5 text-[11px] font-bold shadow-sm">
                        <Star className="h-3 w-3 fill-white text-white" />
                        {r.rating}
                      </span>
                      <span className="inline-flex items-center gap-1 rounded-lg bg-white/95 backdrop-blur-sm text-[#14151A] px-2 py-0.5 text-[11px] font-bold shadow-sm">
                        <Clock className="h-3 w-3 text-[#FF5A1F]" />
                        {r.estimated_eta_minutes ? `~${r.estimated_eta_minutes} min` : r.open_hours}
                      </span>
                    </div>
                  </div>

                  <div className="p-4 flex-1 flex flex-col justify-between gap-3">
                    <div>
                      <h3 className="font-display font-extrabold text-base text-[#14151A] truncate">
                        {r.name}
                      </h3>
                      <p className="text-xs text-[#646978] mt-0.5 font-medium">
                        {r.cuisine} · {r.city} · {'₹'.repeat(r.price_band)}
                      </p>
                    </div>
                    <div className="flex items-center justify-between pt-2.5 border-t border-[#F0EAE0] text-xs">
                      <span className="text-[#646978] font-medium">Safety-checked menu</span>
                      <span className="font-bold text-[#FF5A1F] group-hover:translate-x-0.5 transition-transform">
                        Explore →
                      </span>
                    </div>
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
