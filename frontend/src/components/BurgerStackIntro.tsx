import React, { useEffect, useState } from 'react';
import { Sparkles } from 'lucide-react';

const INTRO_STORAGE_KEY = 'twiggy_genie_burger_intro_seen_v1';

interface Props {
  onComplete?: () => void;
}

function shouldShowIntro(): boolean {
  try {
    if (typeof window === 'undefined') return false;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return false;
    return window.sessionStorage.getItem(INTRO_STORAGE_KEY) !== '1';
  } catch {
    // If storage or matchMedia fails, never block the site.
    return false;
  }
}

function markIntroSeen(): void {
  try {
    window.sessionStorage.setItem(INTRO_STORAGE_KEY, '1');
  } catch {
    // Ignore storage restrictions.
  }
}

class IntroErrorBoundary extends React.Component<
  { children: React.ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch() {
    markIntroSeen();
  }

  render() {
    if (this.state.hasError) return null;
    return this.props.children;
  }
}

const BurgerStackIntroInner: React.FC<Props> = ({ onComplete }) => {
  const [visible, setVisible] = useState<boolean>(shouldShowIntro);
  const [exiting, setExiting] = useState(false);

  const dismiss = () => {
    markIntroSeen();
    setExiting(true);
    window.setTimeout(() => {
      setVisible(false);
      onComplete?.();
    }, 320);
  };

  useEffect(() => {
    if (!visible) return;
    // Start exit at ~1.62s so total duration is ~1.94s (~2s).
    const exitTimer = window.setTimeout(() => {
      markIntroSeen();
      setExiting(true);
    }, 1620);
    // Hard safety unmount at 2.3s so the overlay can never stay stuck.
    const unmountTimer = window.setTimeout(() => {
      markIntroSeen();
      setVisible(false);
      onComplete?.();
    }, 2300);
    return () => {
      window.clearTimeout(exitTimer);
      window.clearTimeout(unmountTimer);
    };
  }, [visible]);

  if (!visible) return null;

  return (
    <div
      role="dialog"
      aria-label="Welcome to Twiggy Genie"
      className={`fixed inset-0 z-[100] flex flex-col items-center justify-center bg-[#FFFBF5] px-6 ${
        exiting ? 'burger-intro-exit pointer-events-none' : 'pointer-events-auto'
      }`}
    >
      {/* Subtle warm radial glow behind the burger */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(circle at 50% 48%, rgba(255, 90, 31, 0.14) 0%, rgba(255, 196, 158, 0.10) 34%, rgba(255, 251, 245, 0) 68%)',
        }}
      />

      <button
        type="button"
        onClick={dismiss}
        className="absolute top-5 right-5 z-20 rounded-full border border-[#ECE4D8] bg-white hover:border-[#FF5A1F] hover:text-[#FF5A1F] px-4 py-1.5 text-xs font-bold text-[#14151A] shadow-xs transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-[#FF5A1F]/40"
      >
        Skip
      </button>

      <div className="relative z-10 flex flex-col items-center gap-4">
        <div
          className={`w-[220px] sm:w-[250px] aspect-[5/4] flex items-center justify-center ${
            exiting ? 'burger-stack-outro' : ''
          }`}
        >
          <svg viewBox="0 0 260 210" className="w-full h-full overflow-visible" aria-hidden="true">
            {/* Soft ground shadow */}
            <ellipse
              cx="130"
              cy="176"
              rx="86"
              ry="11"
              fill="#14151A"
              opacity="0.1"
              className="burger-shadow"
            />

            {/* 1. Bottom Bun */}
            <g className="burger-layer" style={{ animationDelay: '0.06s' }}>
              <path
                d="M46 144 H214 C214 162, 200 173, 180 173 H80 C60 173, 46 162, 46 144 Z"
                fill="#E09132"
              />
              <path
                d="M52 144 H208 C208 153, 198 157, 180 157 H80 C62 157, 52 153, 52 144 Z"
                fill="#F0AB4B"
              />
            </g>

            {/* 2. Patty */}
            <g className="burger-layer" style={{ animationDelay: '0.26s' }}>
              <rect x="42" y="122" width="176" height="24" rx="12" fill="#5A301A" />
              <rect x="48" y="125" width="164" height="8" rx="4" fill="#703E23" />
              <circle cx="80" cy="136" r="2.2" fill="#3E1F10" />
              <circle cx="122" cy="138" r="2.5" fill="#3E1F10" />
              <circle cx="164" cy="135" r="2.2" fill="#3E1F10" />
              <circle cx="192" cy="137" r="2" fill="#3E1F10" />
            </g>

            {/* 3. Cheese */}
            <g className="burger-layer" style={{ animationDelay: '0.46s' }}>
              <path
                d="M44 118 H216 V125 C208 125, 204 128, 198 134 C193 139, 187 135, 182 126 H148 C142 135, 134 142, 128 142 C122 142, 114 134, 108 126 H78 C72 132, 66 135, 60 128 C55 123, 49 125, 44 125 Z"
                fill="#FBBF24"
              />
              <rect x="52" y="118" width="156" height="4" rx="2" fill="#FCD34D" />
            </g>

            {/* 4. Sauce */}
            <g className="burger-layer" style={{ animationDelay: '0.66s' }}>
              <path
                d="M52 108 H208 V115 C200 115, 195 122, 189 122 C183 122, 179 115, 170 115 C160 115, 155 124, 148 124 C141 124, 136 115, 124 115 C112 115, 106 123, 98 123 C91 123, 86 115, 76 115 C66 115, 61 120, 52 115 Z"
                fill="#FF5A1F"
              />
              <path d="M64 110 H196" stroke="#FF8A5C" strokeWidth="2.5" strokeLinecap="round" opacity="0.7" />
            </g>

            {/* 5. Tomato & Lettuce */}
            <g className="burger-layer" style={{ animationDelay: '0.86s' }}>
              {/* Crisp green lettuce wave */}
              <path
                d="M40 105 C48 96, 62 110, 74 102 C86 94, 98 110, 112 102 C126 94, 138 110, 152 102 C166 94, 178 110, 192 102 C204 95, 214 108, 220 103 C218 112, 206 114, 194 111 C178 116, 166 112, 152 113 C136 116, 124 112, 110 113 C94 116, 82 112, 68 112 C56 114, 44 112, 40 105 Z"
                fill="#16A34A"
              />
              {/* Two tomato slices */}
              <rect x="58" y="92" width="70" height="12" rx="6" fill="#EF4444" />
              <rect x="66" y="94" width="54" height="4" rx="2" fill="#FCA5A5" opacity="0.65" />
              <rect x="132" y="92" width="70" height="12" rx="6" fill="#DC2626" />
              <rect x="140" y="94" width="54" height="4" rx="2" fill="#FCA5A5" opacity="0.55" />
            </g>

            {/* 6. Top Bun */}
            <g className="burger-layer" style={{ animationDelay: '1.06s' }}>
              <path
                d="M46 92 C46 52, 82 32, 130 32 C178 32, 214 52, 214 92 Z"
                fill="#F0A23B"
              />
              <path
                d="M64 68 C78 46, 112 39, 136 42"
                stroke="#FDE68A"
                strokeWidth="5"
                strokeLinecap="round"
                fill="none"
                opacity="0.65"
              />
              {/* Sesame seeds */}
              <ellipse cx="88" cy="60" rx="5.5" ry="3" transform="rotate(-18 88 60)" fill="#FFFBF5" />
              <ellipse cx="116" cy="48" rx="5.5" ry="3" transform="rotate(10 116 48)" fill="#FFFBF5" />
              <ellipse cx="146" cy="50" rx="5.5" ry="3" transform="rotate(-12 146 50)" fill="#FFFBF5" />
              <ellipse cx="174" cy="62" rx="5.5" ry="3" transform="rotate(20 174 62)" fill="#FFFBF5" />
              <ellipse cx="132" cy="70" rx="5.5" ry="3" transform="rotate(6 132 70)" fill="#FFFBF5" />
              <ellipse cx="102" cy="74" rx="5" ry="2.8" transform="rotate(-8 102 74)" fill="#FFFBF5" />
              <ellipse cx="160" cy="76" rx="5" ry="2.8" transform="rotate(12 160 76)" fill="#FFFBF5" />
            </g>
          </svg>
        </div>

        <div className="text-center burger-brand-reveal">
          <div className="inline-flex items-center gap-2">
            <span className="h-8 w-8 rounded-xl bg-[#FF5A1F] flex items-center justify-center shadow-md shadow-[#FF5A1F]/25">
              <Sparkles className="h-4 w-4 text-white" />
            </span>
            <span className="font-display text-2xl sm:text-3xl font-extrabold tracking-tight text-[#14151A]">
              Twiggy Genie
            </span>
          </div>
          <p className="text-xs font-semibold uppercase tracking-[0.2em] text-[#FF5A1F] mt-1.5">
            Stacking your cravings
          </p>
        </div>
      </div>
    </div>
  );
};

export const BurgerStackIntro: React.FC<Props> = (props) => (
  <IntroErrorBoundary>
    <BurgerStackIntroInner {...props} />
  </IntroErrorBoundary>
);
