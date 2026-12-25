import React, { useEffect, useRef, useState } from 'react';
import { RotateCcw, Sparkles } from 'lucide-react';
import { DietBadge } from './Badges';

export interface FeastDish {
  id: string;
  name: string;
  price: number;
  vegType: 'veg' | 'nonveg' | 'egg';
  note: string;
  image: string;
  /** Desktop percentage position inside the banana-leaf canvas */
  left: string;
  top: string;
  /** Visual diameter class on desktop */
  sizeClass: string;
  delayMs: number;
}

const FALLBACK_FOOD_IMG =
  'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=500&h=500&q=80';

const FEAST_DISHES: FeastDish[] = [
  {
    id: 'biryani',
    name: 'Hyderabadi Biryani',
    price: 240,
    vegType: 'veg',
    note: 'Aromatic saffron rice',
    image: 'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=500&h=500&q=82',
    left: '50%',
    top: '55%',
    sizeClass: 'w-36 h-36 lg:w-44 lg:h-44',
    delayMs: 520,
  },
  {
    id: 'dosa',
    name: 'Crispy Masala Dosa',
    price: 140,
    vegType: 'veg',
    note: 'Golden crepe & potato masala',
    image: 'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=500&h=500&q=82',
    left: '26%',
    top: '56%',
    sizeClass: 'w-28 h-28 lg:w-32 lg:h-32',
    delayMs: 680,
  },
  {
    id: 'paneer',
    name: 'Paneer Butter Masala',
    price: 260,
    vegType: 'veg',
    note: 'Velvety tomato makhani',
    image: 'https://images.unsplash.com/photo-1603894584373-5ac82b2ae398?auto=format&fit=crop&w=500&h=500&q=82',
    left: '23%',
    top: '27%',
    sizeClass: 'w-24 h-24 lg:w-28 lg:h-28',
    delayMs: 820,
  },
  {
    id: 'dal',
    name: 'Dal Tadka',
    price: 170,
    vegType: 'veg',
    note: 'Smoky ghee tempering',
    image: 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=500&h=500&q=82',
    left: '41%',
    top: '24%',
    sizeClass: 'w-22 h-22 lg:w-24 lg:h-24',
    delayMs: 950,
  },
  {
    id: 'sambar',
    name: 'Sambar & Chutney',
    price: 95,
    vegType: 'veg',
    note: 'Tangy lentil stew & coconut dip',
    image: 'https://images.unsplash.com/photo-1610192244261-3f33de3f55e4?auto=format&fit=crop&w=500&h=500&q=82',
    left: '59%',
    top: '24%',
    sizeClass: 'w-22 h-22 lg:w-24 lg:h-24',
    delayMs: 1080,
  },
  {
    id: 'chole',
    name: 'Chole Bhature',
    price: 180,
    vegType: 'veg',
    note: 'Spiced chickpeas & fluffy bread',
    image: 'https://images.unsplash.com/photo-1606491956689-2ea866880c84?auto=format&fit=crop&w=500&h=500&q=82',
    left: '76%',
    top: '44%',
    sizeClass: 'w-26 h-26 lg:w-28 lg:h-28',
    delayMs: 1210,
  },
  {
    id: 'papadam',
    name: 'Crispy Papadam',
    price: 45,
    vegType: 'veg',
    note: 'Roasted spiced crunch',
    image: 'https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=500&h=500&q=82',
    left: '14%',
    top: '74%',
    sizeClass: 'w-20 h-20 lg:w-22 lg:h-22',
    delayMs: 1340,
  },
  {
    id: 'sweet',
    name: 'Gulab Jamun',
    price: 110,
    vegType: 'veg',
    note: 'Warm cardamom syrup sweet',
    image: 'https://images.unsplash.com/photo-1666190092159-3171cf0fbb12?auto=format&fit=crop&w=500&h=500&q=82',
    left: '82%',
    top: '72%',
    sizeClass: 'w-22 h-22 lg:w-24 lg:h-24',
    delayMs: 1470,
  },
];

interface Props {
  onSelectDish: (dish: FeastDish) => void;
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
        <stop offset="0%" stopColor="#1B5E30" />
        <stop offset="32%" stopColor="#287A3E" />
        <stop offset="68%" stopColor="#2E8C44" />
        <stop offset="100%" stopColor="#174D27" />
      </linearGradient>
      <linearGradient id="leafHighlight" x1="550" y1="20" x2="550" y2="480" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#8DE28A" stopOpacity="0.28" />
        <stop offset="50%" stopColor="#48B35D" stopOpacity="0.06" />
        <stop offset="100%" stopColor="#0C2E16" stopOpacity="0.32" />
      </linearGradient>
      <linearGradient id="midribGrad" x1="0" y1="250" x2="1080" y2="250" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#6EC768" stopOpacity="0.9" />
        <stop offset="50%" stopColor="#9CE68E" stopOpacity="0.72" />
        <stop offset="100%" stopColor="#5BB057" stopOpacity="0.85" />
      </linearGradient>
      <filter id="leafShadow" x="-5%" y="-5%" width="110%" height="120%">
        <feDropShadow dx="0" dy="22" stdDeviation="20" floodColor="#090503" floodOpacity="0.72" />
      </filter>
      <clipPath id="bananaLeafClip">
        <path d="M36 250 C 48 168, 128 74, 280 56 C 460 35, 760 28, 946 82 C 1020 104, 1068 176, 1074 250 C 1066 324, 1018 396, 942 418 C 760 472, 460 465, 280 444 C 128 426, 48 332, 36 250 Z" />
      </clipPath>
    </defs>

    {/* Organic Banana Leaf Silhouette */}
    <g filter="url(#leafShadow)">
      <path
        d="M36 250 C 48 168, 128 74, 280 56 C 460 35, 760 28, 946 82 C 1020 104, 1068 176, 1074 250 C 1066 324, 1018 396, 942 418 C 760 472, 460 465, 280 444 C 128 426, 48 332, 36 250 Z"
        fill="url(#leafBody)"
      />
      <path
        d="M36 250 C 48 168, 128 74, 280 56 C 460 35, 760 28, 946 82 C 1020 104, 1068 176, 1074 250 C 1066 324, 1018 396, 942 418 C 760 472, 460 465, 280 444 C 128 426, 48 332, 36 250 Z"
        fill="url(#leafHighlight)"
      />

      {/* Clipped internal leaf ribs and central midrib so veins never extend past edges */}
      <g clipPath="url(#bananaLeafClip)">
        {Array.from({ length: 24 }).map((_, i) => {
          const x = 92 + i * 39;
          return (
            <g key={i} opacity="0.16">
              <path
                d={`M ${x} 248 Q ${x + 12} 145 ${x + 36} 40`}
                stroke="#B5F2A7"
                strokeWidth="1.6"
                strokeLinecap="round"
              />
              <path
                d={`M ${x} 252 Q ${x + 12} 355 ${x + 36} 460`}
                stroke="#0F3A1C"
                strokeWidth="1.6"
                strokeLinecap="round"
              />
            </g>
          );
        })}

        {/* Central leaf stem / midrib */}
        <path
          d="M 10 250 Q 320 242, 560 248 T 1076 250"
          stroke="url(#midribGrad)"
          strokeWidth="6"
          strokeLinecap="round"
        />
        <path
          d="M 12 248 Q 320 240, 560 246 T 1074 248"
          stroke="#D4FBC9"
          strokeOpacity="0.45"
          strokeWidth="1.5"
          strokeLinecap="round"
        />
      </g>
    </g>
  </svg>
);

export const BananaLeafFeast: React.FC<Props> = ({ onSelectDish }) => {
  const sectionRef = useRef<HTMLElement>(null);
  const [visible, setVisible] = useState(false);
  const [playKey, setPlayKey] = useState(0);
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  useEffect(() => {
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
      { threshold: 0.22 }
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const handleReplay = () => {
    setVisible(true);
    setPlayKey((k) => k + 1);
  };

  const handleImgError = (e: React.SyntheticEvent<HTMLImageElement>) => {
    const img = e.currentTarget;
    if (img.dataset.fallbackApplied) return;
    img.dataset.fallbackApplied = '1';
    img.src = FALLBACK_FOOD_IMG;
  };

  return (
    <section
      ref={sectionRef}
      id="banana-leaf-feast"
      className="relative overflow-hidden py-16 sm:py-22 text-white"
      style={{
        backgroundColor: '#1A110B',
        backgroundImage: `
          radial-gradient(ellipse 68% 58% at 50% 48%, rgba(255, 166, 77, 0.14) 0%, rgba(26, 17, 11, 0) 70%),
          repeating-linear-gradient(
            90deg,
            rgba(255, 224, 189, 0.018) 0px,
            rgba(255, 224, 189, 0.018) 2px,
            transparent 2px,
            transparent 38px
          ),
          linear-gradient(180deg, #160E09 0%, #1F140D 50%, #140D08 100%)
        `,
      }}
    >
      <div className="max-w-6xl mx-auto px-4 sm:px-6 relative z-10">
        {/* Heading */}
        <div className="text-center max-w-xl mx-auto mb-8 sm:mb-10">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[#2B3E26]/80 border border-[#65B36A]/35 px-3.5 py-1 text-[11px] font-bold uppercase tracking-[0.18em] text-[#9BE29A]">
            <Sparkles className="h-3.5 w-3.5" />
            Banana-Leaf Feast · Interactive Thali
          </span>
          <h2 className="font-display text-3xl sm:text-5xl font-extrabold tracking-tight text-[#FFF7EC] mt-3">
            Saapadu ready.
          </h2>
          <p className="text-sm sm:text-base text-[#D4C3AE] mt-2">
            Tap any dish on the leaf to ask Genie.
          </p>
        </div>

        {/* Desktop Interactive Banana Leaf Canvas */}
        <div key={`desktop-${playKey}`} className="hidden md:block relative mx-auto max-w-[1040px] aspect-[11/5]">
          <div className={`w-full h-full ${visible ? 'animate-leaf-unfurl' : 'opacity-0'}`}>
            <BananaLeafSVG className="w-full h-full select-none pointer-events-none" />
          </div>

          {visible &&
            FEAST_DISHES.map((dish) => {
              const isHovered = hoveredId === dish.id;
              return (
                <div
                  key={dish.id}
                  className="absolute -translate-x-1/2 -translate-y-1/2 z-10 hover:z-30 focus-within:z-30"
                  style={{ left: dish.left, top: dish.top }}
                >
                  <button
                    type="button"
                    onClick={() => onSelectDish(dish)}
                    onMouseEnter={() => setHoveredId(dish.id)}
                    onMouseLeave={() => setHoveredId((cur) => (cur === dish.id ? null : cur))}
                    onFocus={() => setHoveredId(dish.id)}
                    onBlur={() => setHoveredId((cur) => (cur === dish.id ? null : cur))}
                    style={{ animationDelay: `${dish.delayMs}ms` }}
                    aria-label={`Order ${dish.name} (around ₹${dish.price})`}
                    className={`animate-katori-drop group relative rounded-full ${dish.sizeClass} p-[5px] cursor-pointer focus:outline-none focus-visible:ring-4 focus-visible:ring-[#FF8A5C] transition-transform duration-300 hover:scale-110`}
                  >
                    {/* Stainless-steel katori rim */}
                    <span
                      aria-hidden="true"
                      className="absolute inset-0 rounded-full shadow-[0_18px_32px_rgba(0,0,0,0.62),0_4px_10px_rgba(0,0,0,0.45)]"
                      style={{
                        background:
                          'conic-gradient(from 140deg, #F5F7FA, #8E95A2, #E6E9EE, #6F7682, #F1F3F6, #878E9B, #F5F7FA)',
                      }}
                    />
                    <span className="relative block w-full h-full rounded-full overflow-hidden border-2 border-[#1A110B]/60 bg-[#2A1D14]">
                      <img
                        src={dish.image}
                        alt={dish.name}
                        onError={handleImgError}
                        className="w-full h-full object-cover group-hover:scale-110 transition-transform duration-500"
                      />
                    </span>

                    {/* Hover / Focus Tooltip */}
                    <span
                      role="tooltip"
                      className={`pointer-events-none absolute left-1/2 -translate-x-1/2 -top-3 -translate-y-full w-48 rounded-2xl bg-[#14151A]/95 backdrop-blur-md border border-white/15 px-3 py-2.5 text-left shadow-2xl transition-all duration-200 ${
                        isHovered ? 'opacity-100 scale-100' : 'opacity-0 scale-95'
                      }`}
                    >
                      <span className="flex items-center justify-between gap-2 mb-1">
                        <DietBadge vegType={dish.vegType} />
                        <span className="font-display font-extrabold text-xs text-[#FF8A5C] tabular-nums">
                          ₹{dish.price}
                        </span>
                      </span>
                      <span className="block font-display font-bold text-xs text-white leading-tight">
                        {dish.name}
                      </span>
                      <span className="block text-[10px] text-white/65 mt-0.5">{dish.note}</span>
                      <span className="block text-[10px] font-bold text-[#9BE29A] mt-1.5">
                        Tap to ask Genie →
                      </span>
                    </span>
                  </button>
                </div>
              );
            })}
        </div>

        {/* Mobile / Tablet Banana-Leaf Grid (zero horizontal overflow) */}
        <div
          key={`mobile-${playKey}`}
          className={`md:hidden relative rounded-3xl p-4 sm:p-6 border border-[#5AA85D]/35 shadow-2xl overflow-hidden ${
            visible ? 'animate-leaf-unfurl' : 'opacity-0'
          }`}
          style={{
            background:
              'linear-gradient(145deg, #1A572C 0%, #287A3E 52%, #174B26 100%)',
          }}
        >
          {/* Subtle leaf rib line */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 left-1/2 -translate-x-1/2 w-[3px] bg-gradient-to-b from-[#9CE68E]/60 via-[#6EC768]/35 to-[#9CE68E]/50"
          />

          <div className="relative z-10 grid grid-cols-2 sm:grid-cols-4 gap-4">
            {visible &&
              FEAST_DISHES.map((dish, idx) => (
                <button
                  key={dish.id}
                  type="button"
                  onClick={() => onSelectDish(dish)}
                  style={{ animationDelay: `${260 + idx * 100}ms` }}
                  className="animate-katori-drop flex flex-col items-center text-center gap-2 cursor-pointer group focus:outline-none"
                >
                  <span className="relative w-24 h-24 rounded-full p-[4px] transition-transform duration-300 group-active:scale-95">
                    <span
                      aria-hidden="true"
                      className="absolute inset-0 rounded-full shadow-[0_10px_20px_rgba(0,0,0,0.48)]"
                      style={{
                        background:
                          'conic-gradient(from 140deg, #F5F7FA, #8E95A2, #E6E9EE, #6F7682, #F1F3F6, #878E9B, #F5F7FA)',
                      }}
                    />
                    <span className="relative block w-full h-full rounded-full overflow-hidden border border-[#1A110B]/50">
                      <img
                        src={dish.image}
                        alt={dish.name}
                        onError={handleImgError}
                        className="w-full h-full object-cover"
                      />
                    </span>
                  </span>
                  <span className="space-y-0.5">
                    <span className="block font-display font-bold text-xs text-white leading-tight">
                      {dish.name}
                    </span>
                    <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-[#FFE3C2]">
                      <span>₹{dish.price}</span>
                    </span>
                  </span>
                </button>
              ))}
          </div>
        </div>

        {/* Replay Control */}
        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <button
            type="button"
            onClick={handleReplay}
            className="inline-flex items-center gap-2 rounded-full bg-white/10 hover:bg-white/18 border border-white/20 px-4 py-2 text-xs font-semibold text-[#FFF7EC] transition cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5 text-[#FF8A5C]" />
            Serve again
          </button>
          <span className="text-[11px] text-[#C4B29D]">
            Typical prices shown · Click any katori to order via Genie
          </span>
        </div>
      </div>
    </section>
  );
};
