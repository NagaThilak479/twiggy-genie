import React, { useEffect, useRef, useState } from 'react';
import { ArrowRight, Clock, Mic, RotateCcw, ShieldCheck, Sparkles, Store } from 'lucide-react';
import { DietBadge } from './Badges';

export interface FeastDish {
  id: string;
  name: string;
  shortLabel: string;
  price: number;
  vegType: 'veg' | 'nonveg' | 'egg';
  note: string;
  /** Real photo URL for main plated dishes */
  image?: string;
  /** Stylized bowl art key for authentic accompaniments (chutneys, pickle, rasam) */
  art?: 'mango-pickle' | 'coconut-chutney' | 'mint-chutney' | 'rasam';
  left: string;
  top: string;
  sizeClass: string;
  delayMs: number;
}

const FALLBACK_FOOD_IMG =
  'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=500&h=500&q=80';

const FEAST_DISHES: FeastDish[] = [
  {
    id: 'pickle',
    name: 'Mango Pickle',
    shortLabel: 'Pickle',
    price: 40,
    vegType: 'veg',
    note: 'Fiery gingelly oil avakaya',
    art: 'mango-pickle',
    left: '14%',
    top: '31%',
    sizeClass: 'w-18 h-18 lg:w-20 lg:h-20',
    delayMs: 360,
  },
  {
    id: 'mint-chutney',
    name: 'Mint Chutney',
    shortLabel: 'Mint',
    price: 50,
    vegType: 'veg',
    note: 'Fresh pudina & green chilli',
    art: 'mint-chutney',
    left: '27%',
    top: '23%',
    sizeClass: 'w-19 h-19 lg:w-22 lg:h-22',
    delayMs: 470,
  },
  {
    id: 'coconut-chutney',
    name: 'Coconut Chutney',
    shortLabel: 'Coconut',
    price: 50,
    vegType: 'veg',
    note: 'Tempered mustard & curry leaf',
    art: 'coconut-chutney',
    left: '41%',
    top: '20%',
    sizeClass: 'w-19 h-19 lg:w-22 lg:h-22',
    delayMs: 580,
  },
  {
    id: 'sambar',
    name: 'Sambar',
    shortLabel: 'Sambar',
    price: 95,
    vegType: 'veg',
    note: 'Drumstick & lentil stew',
    image: 'https://images.unsplash.com/photo-1610192244261-3f33de3f55e4?auto=format&fit=crop&w=500&h=500&q=82',
    left: '57%',
    top: '21%',
    sizeClass: 'w-22 h-22 lg:w-26 lg:h-26',
    delayMs: 690,
  },
  {
    id: 'rasam',
    name: 'Pepper Rasam',
    shortLabel: 'Rasam',
    price: 80,
    vegType: 'veg',
    note: 'Tangy tamarind & black pepper',
    art: 'rasam',
    left: '72%',
    top: '27%',
    sizeClass: 'w-20 h-20 lg:w-24 lg:h-24',
    delayMs: 800,
  },
  {
    id: 'dosa',
    name: 'Crispy Masala Dosa',
    shortLabel: 'Dosa',
    price: 140,
    vegType: 'veg',
    note: 'Golden crepe & potato masala',
    image: 'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=500&h=500&q=82',
    left: '26%',
    top: '60%',
    sizeClass: 'w-28 h-28 lg:w-34 lg:h-34',
    delayMs: 920,
  },
  {
    id: 'biryani',
    name: 'Hyderabadi Biryani',
    shortLabel: 'Biryani',
    price: 240,
    vegType: 'veg',
    note: 'Fragrant saffron dum rice',
    image: 'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=500&h=500&q=82',
    left: '52%',
    top: '58%',
    sizeClass: 'w-36 h-36 lg:w-44 lg:h-44',
    delayMs: 1050,
  },
  {
    id: 'papadam',
    name: 'Crispy Papadam',
    shortLabel: 'Papadam',
    price: 45,
    vegType: 'veg',
    note: 'Roasted spiced crunch',
    image: 'https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=500&h=500&q=82',
    left: '75%',
    top: '55%',
    sizeClass: 'w-24 h-24 lg:w-28 lg:h-28',
    delayMs: 1170,
  },
  {
    id: 'sweet',
    name: 'Gulab Jamun',
    shortLabel: 'Jamun',
    price: 110,
    vegType: 'veg',
    note: 'Warm cardamom syrup sweet',
    image: 'https://images.unsplash.com/photo-1666190092159-3171cf0fbb12?auto=format&fit=crop&w=500&h=500&q=82',
    left: '84%',
    top: '74%',
    sizeClass: 'w-22 h-22 lg:w-24 lg:h-24',
    delayMs: 1290,
  },
];

const StylizedKatoriArt: React.FC<{ art: NonNullable<FeastDish['art']> }> = ({ art }) => {
  if (art === 'mango-pickle') {
    return (
      <svg viewBox="0 0 100 100" className="w-full h-full" aria-hidden="true">
        <defs>
          <radialGradient id="pickleGrad" cx="42%" cy="38%" r="62%">
            <stop offset="0%" stopColor="#DC2626" />
            <stop offset="55%" stopColor="#991B1B" />
            <stop offset="100%" stopColor="#5C0E0E" />
          </radialGradient>
        </defs>
        <circle cx="50" cy="50" r="50" fill="url(#pickleGrad)" />
        <rect x="28" y="34" width="20" height="15" rx="4" transform="rotate(-18 38 41)" fill="#D97706" />
        <rect x="49" y="42" width="22" height="16" rx="4" transform="rotate(24 60 50)" fill="#EA580C" />
        <rect x="33" y="56" width="18" height="14" rx="4" transform="rotate(12 42 63)" fill="#B45309" />
        <circle cx="28" cy="56" r="2.2" fill="#1C1917" />
        <circle cx="66" cy="30" r="2.5" fill="#FDE047" opacity="0.85" />
        <circle cx="46" cy="28" r="2" fill="#1C1917" />
        <circle cx="60" cy="70" r="2.2" fill="#1C1917" />
        <ellipse cx="38" cy="24" rx="18" ry="6" fill="#FFFFFF" opacity="0.14" transform="rotate(-16 38 24)" />
      </svg>
    );
  }
  if (art === 'mint-chutney') {
    return (
      <svg viewBox="0 0 100 100" className="w-full h-full" aria-hidden="true">
        <defs>
          <radialGradient id="mintGrad" cx="40%" cy="35%" r="65%">
            <stop offset="0%" stopColor="#4ADE80" />
            <stop offset="52%" stopColor="#16A34A" />
            <stop offset="100%" stopColor="#14532D" />
          </radialGradient>
        </defs>
        <circle cx="50" cy="50" r="50" fill="url(#mintGrad)" />
        <path d="M26 52 Q 46 34, 68 48 Q 52 70, 26 52 Z" fill="#22C55E" opacity="0.45" />
        <path d="M40 30 C 52 24, 62 34, 54 44 C 44 46, 36 38, 40 30 Z" fill="#15803D" />
        <path d="M54 44 C 66 38, 76 48, 66 58 C 56 58, 50 52, 54 44 Z" fill="#166534" />
        <circle cx="34" cy="64" r="3" fill="#DCFCE7" opacity="0.7" />
        <ellipse cx="36" cy="26" rx="16" ry="5" fill="#FFFFFF" opacity="0.22" transform="rotate(-18 36 26)" />
      </svg>
    );
  }
  if (art === 'coconut-chutney') {
    return (
      <svg viewBox="0 0 100 100" className="w-full h-full" aria-hidden="true">
        <defs>
          <radialGradient id="cocoGrad" cx="42%" cy="36%" r="64%">
            <stop offset="0%" stopColor="#FFFDF7" />
            <stop offset="65%" stopColor="#F3ECE0" />
            <stop offset="100%" stopColor="#D6CCB8" />
          </radialGradient>
        </defs>
        <circle cx="50" cy="50" r="50" fill="url(#cocoGrad)" />
        <path d="M24 58 Q 48 40, 74 58" stroke="#E5D9C3" strokeWidth="3" fill="none" strokeLinecap="round" />
        <path d="M36 42 Q 52 28, 68 42" stroke="#15803D" strokeWidth="3.2" fill="none" strokeLinecap="round" />
        <circle cx="44" cy="48" r="2.6" fill="#1C1917" />
        <circle cx="58" cy="54" r="2.3" fill="#1C1917" />
        <circle cx="38" cy="56" r="2" fill="#1C1917" />
        <circle cx="54" cy="36" r="2.2" fill="#B91C1C" />
        <circle cx="64" cy="46" r="1.8" fill="#1C1917" />
        <circle cx="48" cy="64" r="2" fill="#D97706" opacity="0.7" />
        <ellipse cx="38" cy="24" rx="16" ry="5" fill="#FFFFFF" opacity="0.45" transform="rotate(-14 38 24)" />
      </svg>
    );
  }
  return (
    <svg viewBox="0 0 100 100" className="w-full h-full" aria-hidden="true">
      <defs>
        <radialGradient id="rasamGrad" cx="44%" cy="38%" r="62%">
          <stop offset="0%" stopColor="#F59E0B" />
          <stop offset="55%" stopColor="#C2410C" />
          <stop offset="100%" stopColor="#7C2D12" />
        </radialGradient>
      </defs>
      <circle cx="50" cy="50" r="50" fill="url(#rasamGrad)" />
      <circle cx="50" cy="50" r="34" fill="none" stroke="#FDE68A" strokeOpacity="0.22" strokeWidth="2" />
      <circle cx="36" cy="42" r="2.4" fill="#1C1917" opacity="0.75" />
      <circle cx="62" cy="54" r="2.2" fill="#1C1917" opacity="0.75" />
      <circle cx="48" cy="62" r="2" fill="#FEF08A" opacity="0.65" />
      <path d="M56 34 C 63 32, 68 38, 62 43 C 56 44, 52 38, 56 34 Z" fill="#16A34A" />
      <path d="M30 56 C 36 53, 41 58, 36 62 C 30 62, 27 59, 30 56 Z" fill="#15803D" />
      <ellipse cx="36" cy="24" rx="18" ry="6" fill="#FFFFFF" opacity="0.22" transform="rotate(-16 36 24)" />
    </svg>
  );
};

interface Props {
  onSelectDish: (dish: FeastDish) => void;
  onStartOrdering?: () => void;
  onExploreRestaurants?: () => void;
  isHero?: boolean;
}

const BananaLeafSVG: React.FC<{ className?: string }> = ({ className }) => (
  <svg
    viewBox="0 0 1100 500"
    fill="none"
    xmlns="http://www.w3.org/2000/svg"
    className={className}
    aria-hidden="true"
  >
    <defs>
      <linearGradient id="leafBody" x1="40" y1="60" x2="1060" y2="440" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#166534" />
        <stop offset="32%" stopColor="#15803D" />
        <stop offset="68%" stopColor="#22A050" />
        <stop offset="100%" stopColor="#14532D" />
      </linearGradient>
      <linearGradient id="leafHighlight" x1="550" y1="20" x2="550" y2="480" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#86EFAC" stopOpacity="0.26" />
        <stop offset="50%" stopColor="#4ADE80" stopOpacity="0.06" />
        <stop offset="100%" stopColor="#052E16" stopOpacity="0.34" />
      </linearGradient>
      <linearGradient id="midribGrad" x1="0" y1="250" x2="1080" y2="250" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#86EFAC" stopOpacity="0.88" />
        <stop offset="50%" stopColor="#BBF7D0" stopOpacity="0.72" />
        <stop offset="100%" stopColor="#4ADE80" stopOpacity="0.85" />
      </linearGradient>
      <filter id="leafShadow" x="-5%" y="-5%" width="110%" height="120%">
        <feDropShadow dx="0" dy="24" stdDeviation="22" floodColor="#050B07" floodOpacity="0.78" />
      </filter>
      <clipPath id="bananaLeafClip">
        <path d="M36 250 C 48 168, 128 74, 280 56 C 460 35, 760 28, 946 82 C 1020 104, 1068 176, 1074 250 C 1066 324, 1018 396, 942 418 C 760 472, 460 465, 280 444 C 128 426, 48 332, 36 250 Z" />
      </clipPath>
    </defs>

    <g filter="url(#leafShadow)">
      <path
        d="M36 250 C 48 168, 128 74, 280 56 C 460 35, 760 28, 946 82 C 1020 104, 1068 176, 1074 250 C 1066 324, 1018 396, 942 418 C 760 472, 460 465, 280 444 C 128 426, 48 332, 36 250 Z"
        fill="url(#leafBody)"
      />
      <path
        d="M36 250 C 48 168, 128 74, 280 56 C 460 35, 760 28, 946 82 C 1020 104, 1068 176, 1074 250 C 1066 324, 1018 396, 942 418 C 760 472, 460 465, 280 444 C 128 426, 48 332, 36 250 Z"
        fill="url(#leafHighlight)"
      />

      {/* Clipped internal veins and central midrib so nothing ever pokes past leaf edges */}
      <g clipPath="url(#bananaLeafClip)">
        {Array.from({ length: 24 }).map((_, i) => {
          const x = 92 + i * 39;
          return (
            <g key={i} opacity="0.16">
              <path
                d={`M ${x} 248 Q ${x + 12} 145 ${x + 36} 40`}
                stroke="#BBF7D0"
                strokeWidth="1.6"
                strokeLinecap="round"
              />
              <path
                d={`M ${x} 252 Q ${x + 12} 355 ${x + 36} 460`}
                stroke="#052E16"
                strokeWidth="1.6"
                strokeLinecap="round"
              />
            </g>
          );
        })}

        <path
          d="M 10 250 Q 320 242, 560 248 T 1076 250"
          stroke="url(#midribGrad)"
          strokeWidth="6"
          strokeLinecap="round"
        />
        <path
          d="M 12 248 Q 320 240, 560 246 T 1074 248"
          stroke="#DCFCE7"
          strokeOpacity="0.45"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </g>
    </g>
  </svg>
);

export const BananaLeafFeast: React.FC<Props> = ({
  onSelectDish,
  onStartOrdering,
  onExploreRestaurants,
  isHero = true,
}) => {
  const sectionRef = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(isHero);
  const [playKey, setPlayKey] = useState(0);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [squishId, setSquishId] = useState<string | null>(null);
  const clickTimerRef = useRef<number | null>(null);

  useEffect(() => {
    if (isHero) {
      setVisible(true);
      return;
    }
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === 'undefined') {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { threshold: 0.2 }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [isHero]);

  useEffect(() => {
    return () => {
      if (clickTimerRef.current !== null) window.clearTimeout(clickTimerRef.current);
    };
  }, []);

  const handleReplay = () => {
    setVisible(true);
    setSquishId(null);
    setPlayKey((k) => k + 1);
  };

  const handleDishPress = (dish: FeastDish) => {
    setSquishId(dish.id);
    if (clickTimerRef.current !== null) window.clearTimeout(clickTimerRef.current);
    clickTimerRef.current = window.setTimeout(() => {
      onSelectDish(dish);
      setSquishId(null);
    }, 280);
  };

  const handleImgError = (e: React.SyntheticEvent<HTMLImageElement>) => {
    const img = e.currentTarget;
    if (img.dataset.fallbackApplied) return;
    img.dataset.fallbackApplied = '1';
    img.src = FALLBACK_FOOD_IMG;
  };

  const HeadingTag = isHero ? 'h1' : 'h2';

  return (
    <section
      ref={sectionRef}
      id={isHero ? 'hero' : 'banana-leaf-feast'}
      className="relative overflow-hidden pt-10 sm:pt-14 pb-14 sm:pb-18 text-white"
      style={{
        backgroundColor: '#0F1F15',
        backgroundImage: `
          radial-gradient(ellipse 72% 60% at 50% 42%, rgba(255, 90, 31, 0.12) 0%, rgba(15, 31, 21, 0) 68%),
          radial-gradient(ellipse 85% 70% at 50% 72%, rgba(21, 128, 61, 0.22) 0%, rgba(26, 17, 11, 0) 72%),
          repeating-linear-gradient(
            90deg,
            rgba(255, 240, 215, 0.015) 0px,
            rgba(255, 240, 215, 0.015) 2px,
            transparent 2px,
            transparent 42px
          ),
          linear-gradient(180deg, #0D1C13 0%, #142218 52%, #1A110B 100%)
        `,
      }}
    >
      <div className="max-w-6xl mx-auto px-4 sm:px-6 relative z-10">
        {/* Hero Header */}
        <div className="text-center max-w-3xl mx-auto mb-6 sm:mb-8">
          <div className="flex flex-wrap items-center justify-center gap-2 mb-4">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-[#166534]/80 border border-[#86EFAC]/35 px-3.5 py-1 text-[11px] font-bold uppercase tracking-[0.16em] text-[#DCFCE7]">
              <Sparkles className="h-3.5 w-3.5 text-[#FF8A5C]" />
              Saapadu Ready · AI Food Ordering
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-white/8 border border-white/15 px-3 py-1 text-[11px] font-semibold text-[#FFFBF5]">
              <ShieldCheck className="h-3.5 w-3.5 text-[#4ADE80]" />
              Allergen-Safe
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-white/8 border border-white/15 px-3 py-1 text-[11px] font-semibold text-[#FFFBF5]">
              <Clock className="h-3.5 w-3.5 text-[#FF8A5C]" />
              Under 30 mins
            </span>
            <span className="inline-flex items-center gap-1 rounded-full bg-white/8 border border-white/15 px-3 py-1 text-[11px] font-semibold text-[#FFFBF5]">
              <Mic className="h-3.5 w-3.5 text-[#FF8A5C]" />
              Voice &amp; Hinglish
            </span>
          </div>

          <HeadingTag className="font-display text-4xl sm:text-5xl lg:text-[58px] font-extrabold tracking-tight leading-[1.06] text-[#FFFBF5]">
            Your feast,{' '}
            <span className="text-[#FF7A45]">served by AI.</span>
          </HeadingTag>

          <p className="mt-3.5 text-sm sm:text-lg text-[#D5E3D8] leading-relaxed max-w-xl mx-auto">
            Tap any chutney, dosa, or biryani on the leaf to ask Genie — matched to your diet,
            allergens, and budget.
          </p>

          {isHero && (onStartOrdering || onExploreRestaurants) && (
            <div className="mt-6 flex flex-col sm:flex-row items-center justify-center gap-3">
              {onStartOrdering && (
                <button
                  type="button"
                  onClick={onStartOrdering}
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white px-7 py-3.5 text-sm font-bold tracking-tight shadow-lg shadow-[#FF5A1F]/35 transition cursor-pointer"
                >
                  Start Ordering
                  <ArrowRight className="h-4 w-4" />
                </button>
              )}
              {onExploreRestaurants && (
                <button
                  type="button"
                  onClick={onExploreRestaurants}
                  className="w-full sm:w-auto inline-flex items-center justify-center gap-2 rounded-full bg-[#166534]/75 hover:bg-[#15803D] text-[#FFFBF5] border border-[#86EFAC]/35 px-7 py-3.5 text-sm font-bold tracking-tight shadow-md transition cursor-pointer"
                >
                  <Store className="h-4 w-4 text-[#BBF7D0]" />
                  Explore Restaurants
                </button>
              )}
            </div>
          )}
        </div>

        {/* Desktop Interactive Banana Leaf Canvas */}
        <div key={`desktop-${playKey}`} className="hidden md:block relative mx-auto max-w-[1040px] aspect-[11/4.85]">
          <div className={`w-full h-full ${visible ? 'animate-leaf-unfurl' : 'opacity-0'}`}>
            <BananaLeafSVG className="w-full h-full select-none pointer-events-none" />
          </div>

          {visible &&
            FEAST_DISHES.map((dish) => {
              const isHovered = hoveredId === dish.id;
              const isSquishing = squishId === dish.id;
              return (
                <div
                  key={dish.id}
                  className="absolute -translate-x-1/2 -translate-y-1/2 z-10 hover:z-30 focus-within:z-30"
                  style={{ left: dish.left, top: dish.top }}
                >
                  <div
                    style={{ animationDelay: `${dish.delayMs}ms` }}
                    className="animate-katori-drop"
                  >
                    <button
                      type="button"
                      onClick={() => handleDishPress(dish)}
                      onMouseEnter={() => setHoveredId(dish.id)}
                      onMouseLeave={() => setHoveredId((cur) => (cur === dish.id ? null : cur))}
                      onFocus={() => setHoveredId(dish.id)}
                      onBlur={() => setHoveredId((cur) => (cur === dish.id ? null : cur))}
                      aria-label={`Order ${dish.name} (around ₹${dish.price})`}
                      className={`group relative rounded-full ${dish.sizeClass} p-[5px] cursor-pointer focus:outline-none focus-visible:ring-4 focus-visible:ring-[#FF8A5C] transition-transform duration-200 hover:scale-110 active:scale-95 ${
                        isSquishing ? 'animate-katori-squish' : ''
                      }`}
                    >
                      {/* Ripple burst on click */}
                      {isSquishing && (
                        <span
                          aria-hidden="true"
                          className="animate-ripple-burst pointer-events-none absolute inset-0 rounded-full border-4 border-[#FF8A5C] bg-[#FF5A1F]/15"
                        />
                      )}

                      {/* Stainless-steel katori rim */}
                      <span
                        aria-hidden="true"
                        className="absolute inset-0 rounded-full shadow-[0_18px_32px_rgba(0,0,0,0.6),0_4px_10px_rgba(0,0,0,0.45)]"
                        style={{
                          background:
                            'conic-gradient(from 140deg, #F8FAFC, #8E95A2, #E6E9EE, #6F7682, #F1F3F6, #878E9B, #F8FAFC)',
                        }}
                      />
                      <span className="relative block w-full h-full rounded-full overflow-hidden border-2 border-[#0F1F15]/60 bg-[#1A110B]">
                        {dish.art ? (
                          <StylizedKatoriArt art={dish.art} />
                        ) : (
                          <img
                            src={dish.image}
                            alt={dish.name}
                            onError={handleImgError}
                            className="w-full h-full object-cover group-hover:scale-110 transition-transform duration-500"
                          />
                        )}
                      </span>

                      {/* Subtle always-readable label chip below each katori */}
                      <span className="pointer-events-none absolute -bottom-2.5 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-full bg-[#0F1F15]/90 border border-[#86EFAC]/30 px-2 py-0.5 text-[10px] font-bold text-[#FFFBF5] shadow-md">
                        {dish.shortLabel} · ₹{dish.price}
                      </span>

                      {/* Hover / Focus Tooltip */}
                      <span
                        role="tooltip"
                        className={`pointer-events-none absolute left-1/2 -translate-x-1/2 -top-3 -translate-y-full w-48 rounded-2xl bg-[#0F1F15]/96 backdrop-blur-md border border-[#86EFAC]/30 px-3 py-2.5 text-left shadow-2xl transition-all duration-200 ${
                          isHovered ? 'opacity-100 scale-100' : 'opacity-0 scale-95'
                        }`}
                      >
                        <span className="flex items-center justify-between gap-2 mb-1">
                          <DietBadge vegType={dish.vegType} />
                          <span className="font-display font-extrabold text-xs text-[#FF8A5C] tabular-nums">
                            ₹{dish.price}
                          </span>
                        </span>
                        <span className="block font-display font-bold text-xs text-[#FFFBF5] leading-tight">
                          {dish.name}
                        </span>
                        <span className="block text-[10px] text-[#D5E3D8]/80 mt-0.5">{dish.note}</span>
                        <span className="block text-[10px] font-bold text-[#4ADE80] mt-1.5">
                          Tap to ask Genie →
                        </span>
                      </span>
                    </button>
                  </div>
                </div>
              );
            })}
        </div>

        {/* Mobile / Tablet Banana-Leaf Grid (zero horizontal overflow) */}
        <div
          key={`mobile-${playKey}`}
          className={`md:hidden relative rounded-3xl p-4 sm:p-6 border border-[#86EFAC]/35 shadow-2xl overflow-hidden ${
            visible ? 'animate-leaf-unfurl' : 'opacity-0'
          }`}
          style={{
            background: 'linear-gradient(145deg, #166534 0%, #15803D 52%, #14532D 100%)',
          }}
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 left-1/2 -translate-x-1/2 w-[3px] bg-gradient-to-b from-[#BBF7D0]/55 via-[#86EFAC]/35 to-[#BBF7D0]/50"
          />

          <div className="relative z-10 grid grid-cols-3 gap-3 sm:gap-4">
            {visible &&
              FEAST_DISHES.map((dish, idx) => {
                const isSquishing = squishId === dish.id;
                return (
                  <button
                    key={dish.id}
                    type="button"
                    onClick={() => handleDishPress(dish)}
                    style={{ animationDelay: `${220 + idx * 80}ms` }}
                    className={`animate-katori-drop flex flex-col items-center text-center gap-1.5 cursor-pointer group focus:outline-none ${
                      isSquishing ? 'animate-katori-squish' : ''
                    }`}
                  >
                    <span className="relative w-20 h-20 sm:w-24 sm:h-24 rounded-full p-[4px]">
                      {isSquishing && (
                        <span
                          aria-hidden="true"
                          className="animate-ripple-burst pointer-events-none absolute inset-0 rounded-full border-3 border-[#FF8A5C]"
                        />
                      )}
                      <span
                        aria-hidden="true"
                        className="absolute inset-0 rounded-full shadow-[0_10px_20px_rgba(0,0,0,0.48)]"
                        style={{
                          background:
                            'conic-gradient(from 140deg, #F8FAFC, #8E95A2, #E6E9EE, #6F7682, #F1F3F6, #878E9B, #F8FAFC)',
                        }}
                      />
                      <span className="relative block w-full h-full rounded-full overflow-hidden border border-[#0F1F15]/55">
                        {dish.art ? (
                          <StylizedKatoriArt art={dish.art} />
                        ) : (
                          <img
                            src={dish.image}
                            alt={dish.name}
                            onError={handleImgError}
                            className="w-full h-full object-cover"
                          />
                        )}
                      </span>
                    </span>
                    <span className="space-y-0.5">
                      <span className="block font-display font-bold text-[11px] text-[#FFFBF5] leading-tight">
                        {dish.shortLabel}
                      </span>
                      <span className="block text-[10px] font-bold text-[#FDE68A] tabular-nums">
                        ₹{dish.price}
                      </span>
                    </span>
                  </button>
                );
              })}
          </div>
        </div>

        {/* Replay Control + Trust Micro-Pills */}
        <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            onClick={handleReplay}
            className="inline-flex items-center gap-2 rounded-full bg-[#166534]/75 hover:bg-[#15803D] border border-[#86EFAC]/35 px-4 py-2 text-xs font-bold text-[#FFFBF5] transition cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5 text-[#FF8A5C]" />
            Serve again
          </button>
          {['120 kitchens', '3,000 dishes', '6 Indian cities', 'Live order tracking'].map((item) => (
            <span
              key={item}
              className="hidden sm:inline-flex rounded-full bg-white/6 border border-white/12 px-3 py-1.5 text-[11px] font-semibold text-[#D5E3D8]"
            >
              {item}
            </span>
          ))}
        </div>
      </div>
    </section>
  );
};
