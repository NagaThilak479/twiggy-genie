import React from 'react';
import { cn } from '@/lib/utils';

export interface FloatingImage {
  src: string;
  alt: string;
  className: string;
  animationDelay?: string;
}

export interface FloatingFoodHeroProps {
  title: string;
  description: string;
  images: FloatingImage[];
  badge?: React.ReactNode;
  actions?: React.ReactNode;
  footer?: React.ReactNode;
  className?: string;
}

/**
 * Adapted from 21st.dev @ravikatiyar162/components/hero-section-7 (FloatingFoodHero)
 * for Twiggy Genie's warm cream, coral-orange, and dark-ink design system.
 */
export const FloatingFoodHero: React.FC<FloatingFoodHeroProps> = ({
  title,
  description,
  images,
  badge,
  actions,
  footer,
  className,
}) => {
  return (
    <section
      className={cn(
        'relative w-full overflow-hidden bg-[#FAF6F0] text-[#14151A]',
        'min-h-[580px] sm:min-h-[620px] lg:min-h-[680px]',
        'flex items-center justify-center px-4 sm:px-6 pt-28 pb-24 sm:py-28',
        className
      )}
    >
      {/* Subtle warm radial glow behind the headline */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0"
        style={{
          background:
            'radial-gradient(circle at 50% 42%, rgba(255, 90, 31, 0.14) 0%, rgba(255, 196, 158, 0.12) 32%, rgba(250, 246, 240, 0) 68%)',
        }}
      />

      {/* Floating food image layer */}
      <div aria-hidden="true" className="pointer-events-none absolute inset-0 overflow-hidden">
        {images.map((img, idx) => (
          <img
            key={`${img.alt}-${idx}`}
            src={img.src}
            alt={img.alt}
            loading="eager"
            decoding="async"
            style={img.animationDelay ? { animationDelay: img.animationDelay } : undefined}
            className={cn(
              'absolute select-none drop-shadow-[0_22px_28px_rgba(20,21,26,0.16)]',
              !img.className.includes('object-cover') && 'object-contain',
              img.className
            )}
          />
        ))}
      </div>

      {/* Central content stack */}
      <div className="relative z-10 max-w-2xl mx-auto text-center">
        {badge && <div className="mb-5 flex justify-center">{badge}</div>}
        <h1 className="font-display text-4xl sm:text-5xl lg:text-[58px] font-extrabold tracking-tight leading-[1.08] text-[#14151A]">
          {title}
        </h1>
        <p className="mt-5 text-base sm:text-lg text-[#525665] leading-relaxed max-w-xl mx-auto">
          {description}
        </p>
        {actions && (
          <div className="mt-8 flex flex-col sm:flex-row items-center justify-center gap-3">
            {actions}
          </div>
        )}
        {footer && <div className="mt-8">{footer}</div>}
      </div>
    </section>
  );
};
