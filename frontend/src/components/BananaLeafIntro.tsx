import React, { useEffect, useState } from 'react';

const INTRO_STORAGE_KEY = 'twiggy_genie_leaf_intro_seen_v1';

interface Props {
  /** Force-show for replay if desired; defaults to once per session */
  force?: boolean;
  onComplete?: () => void;
}

/**
 * Lightweight (< 2s), skippable South Indian banana-leaf unroll intro.
 * Pure inline SVG + CSS animations — zero external assets, respects prefers-reduced-motion.
 */
export const BananaLeafIntro: React.FC<Props> = ({ force = false, onComplete }) => {
  const [show, setShow] = useState<boolean>(() => {
    if (typeof window === 'undefined') return false;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) return false;
    if (force) return true;
    try {
      return sessionStorage.getItem(INTRO_STORAGE_KEY) !== '1';
    } catch {
      return true;
    }
  });
  const [fading, setFading] = useState(false);

  const dismiss = () => {
    try {
      sessionStorage.setItem(INTRO_STORAGE_KEY, '1');
    } catch {
      // ignore storage restrictions
    }
    setFading(true);
    window.setTimeout(() => {
      setShow(false);
      onComplete?.();
    }, 240);
  };

  useEffect(() => {
    if (!show) return;
    const t = window.setTimeout(dismiss, 1650);
    return () => window.clearTimeout(t);
  }, [show]);

  if (!show) return null;

  return (
    <div
      role="dialog"
      aria-label="Welcome to Twiggy Genie"
      className={`fixed inset-0 z-[100] flex flex-col items-center justify-center px-6 transition-opacity duration-250 ${
        fading ? 'opacity-0 pointer-events-none' : 'opacity-100'
      }`}
      style={{
        background:
          'radial-gradient(circle at 50% 42%, #2B1D14 0%, #1B120C 62%, #120B07 100%)',
      }}
    >
      <button
        type="button"
        onClick={dismiss}
        className="absolute top-5 right-5 rounded-full border border-[#EAB308]/40 bg-white/10 hover:bg-white/20 px-4 py-1.5 text-xs font-bold text-[#FEF08A] transition cursor-pointer"
      >
        Skip
      </button>

      <div className="w-full max-w-md flex flex-col items-center gap-4">
        <div className="w-full aspect-[11/5] intro-leaf-unroll">
          <svg viewBox="0 0 440 200" className="w-full h-full" aria-hidden="true">
            <defs>
              <linearGradient id="introLeafGrad" x1="16" y1="30" x2="424" y2="170" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stopColor="#14532D" />
                <stop offset="50%" stopColor="#15803D" />
                <stop offset="100%" stopColor="#166534" />
              </linearGradient>
              <clipPath id="introLeafClip">
                <path d="M18 100 C24 62, 62 28, 128 22 C210 14, 318 16, 384 38 C412 48, 428 74, 430 100 C428 126, 412 152, 384 162 C318 184, 210 186, 128 178 C62 172, 24 138, 18 100 Z" />
              </clipPath>
            </defs>
            <path
              d="M18 100 C24 62, 62 28, 128 22 C210 14, 318 16, 384 38 C412 48, 428 74, 430 100 C428 126, 412 152, 384 162 C318 184, 210 186, 128 178 C62 172, 24 138, 18 100 Z"
              fill="url(#introLeafGrad)"
            />
            <g clipPath="url(#introLeafClip)">
              {Array.from({ length: 14 }).map((_, i) => {
                const x = 42 + i * 28;
                return (
                  <g key={i} opacity="0.2">
                    <path d={`M ${x} 99 Q ${x + 5} 58 ${x + 15} 18`} stroke="#BBF7D0" strokeWidth="1.3" />
                    <path d={`M ${x} 101 Q ${x + 5} 142 ${x + 15} 182`} stroke="#052E16" strokeWidth="1.3" />
                  </g>
                );
              })}
              <path d="M12 100 Q220 96 432 100" stroke="#86EFAC" strokeWidth="3.2" opacity="0.85" />
            </g>

            {/* 5 stylized dishes popping onto the leaf */}
            <g className="intro-dish" style={{ animationDelay: '0.62s' }}>
              <circle cx="115" cy="92" r="22" fill="#E5E7EB" />
              <circle cx="115" cy="92" r="18" fill="#FEF9C3" />
              <circle cx="109" cy="88" r="2.2" fill="#1B120C" />
              <circle cx="122" cy="96" r="2.2" fill="#15803D" />
            </g>
            <g className="intro-dish" style={{ animationDelay: '0.72s' }}>
              <circle cx="176" cy="70" r="19" fill="#E5E7EB" />
              <circle cx="176" cy="70" r="15.5" fill="#D97706" />
              <circle cx="173" cy="67" r="2" fill="#FEF08A" />
            </g>
            <g className="intro-dish" style={{ animationDelay: '0.82s' }}>
              <circle cx="242" cy="70" r="19" fill="#E5E7EB" />
              <circle cx="242" cy="70" r="15.5" fill="#16A34A" />
            </g>
            <g className="intro-dish" style={{ animationDelay: '0.92s' }}>
              <circle cx="222" cy="126" r="30" fill="#E5E7EB" />
              <circle cx="222" cy="126" r="25" fill="#EAB308" />
              <path d="M206 128 Q222 114 238 128" stroke="#92400E" strokeWidth="2.4" fill="none" strokeLinecap="round" />
            </g>
            <g className="intro-dish" style={{ animationDelay: '1.02s' }}>
              <circle cx="312" cy="108" r="21" fill="#E5E7EB" />
              <circle cx="312" cy="108" r="17" fill="#92400E" />
              <circle cx="307" cy="105" r="5" fill="#B45309" />
              <circle cx="318" cy="112" r="5" fill="#B45309" />
            </g>
          </svg>
        </div>

        <div className="text-center intro-dish" style={{ animationDelay: '0.45s' }}>
          <div className="font-display text-2xl sm:text-3xl font-extrabold tracking-tight text-[#FEF9C3]">
            Twiggy Genie
          </div>
          <div className="text-xs font-semibold uppercase tracking-[0.22em] text-[#86EFAC] mt-1">
            Fresh on the leaf
          </div>
        </div>
      </div>
    </div>
  );
};
