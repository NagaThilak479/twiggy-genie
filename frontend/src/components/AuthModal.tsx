import React, { useState } from 'react';
import {
  AlertCircle,
  ArrowLeft,
  ArrowRight,
  Loader2,
  LogIn,
  Sparkles,
  UserPlus,
  Zap,
} from 'lucide-react';
import type { DietType, UserProfile } from '../types';
import { api, setStoredToken } from '../services/api';

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const ALLERGEN_OPTIONS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish'];

const BURGER_IMG =
  'https://cdn.21st.dev/assets/mirror/cc/cc7d7fbb538d93322e189b55ae4c6eed95aab7da267a9a095b39216070ef65b0.png';
const PIZZA_IMG =
  'https://cdn.21st.dev/assets/mirror/6e/6e4600ac05444d9dc0396906da4174dcfe42a64c14082d939f0f57cb2ed8113d.png';
const MOMOS_IMG =
  'https://cdn.21st.dev/assets/mirror/95/95bc0d9d69e76d3729ca42f9525bafd449fd27fa41c9393d1deccb85d79b0639.png';

interface Props {
  onAuthenticated: (user: UserProfile, token: string) => void;
  onBack?: () => void;
  notice?: string | null;
}

export const AuthModal: React.FC<Props> = ({ onAuthenticated, onBack, notice }) => {
  const [mode, setMode] = useState<'demo' | 'login' | 'register'>('demo');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [name, setName] = useState('Aarav Sharma');
  const [city, setCity] = useState('Bengaluru');
  const [diet, setDiet] = useState<DietType>('veg');
  const [allergens, setAllergens] = useState<string[]>(['peanut']);
  const [budget, setBudget] = useState<string>('500');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAllergen = (a: string) => {
    setAllergens((prev) => (prev.includes(a) ? prev.filter((x) => x !== a) : [...prev, a]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const budgetNum = budget ? Number(budget) : undefined;
      if (mode === 'demo') {
        const { token } = await api.evalToken({ diet, allergens, city, budget: budgetNum });
        setStoredToken(token);
        const user = await api.getProfile();
        onAuthenticated(user, token);
      } else if (mode === 'login') {
        const res = await api.login(email, password);
        setStoredToken(res.token);
        onAuthenticated(res.user, res.token);
      } else {
        const res = await api.register({
          email,
          password,
          name,
          city,
          diet,
          allergens,
          budget: budgetNum,
        });
        setStoredToken(res.token);
        onAuthenticated(res.user, res.token);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen overflow-x-hidden bg-[#FFFBF5] text-[#14151A] flex flex-col items-center justify-center p-4 sm:p-6">
      {onBack && (
        <div className="w-full max-w-4xl mb-3">
          <button
            type="button"
            onClick={onBack}
            className="inline-flex items-center gap-1.5 rounded-full bg-white border border-[#ECE4D8] hover:border-[#FF5A1F] hover:text-[#FF5A1F] px-3.5 py-1.5 text-xs font-semibold text-[#14151A] shadow-2xs transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-[#FF5A1F]/30"
          >
            <ArrowLeft className="h-3.5 w-3.5" />
            Back to Home
          </button>
        </div>
      )}

      {notice && (
        <div className="w-full max-w-4xl mb-3 rounded-2xl bg-[#FFF2EC] border border-[#FFD5C2] px-4 py-2.5 text-xs font-semibold text-[#E04610]">
          {notice}
        </div>
      )}

      <div className="w-full max-w-4xl grid grid-cols-1 md:grid-cols-12 rounded-3xl overflow-hidden bg-white shadow-[0_24px_70px_-24px_rgba(20,21,26,0.14)] border border-[#ECE4D8]">
        {/* Mobile compact food header */}
        <div className="md:hidden relative overflow-hidden bg-gradient-to-br from-[#FF5A1F] via-[#FF6F38] to-[#FFF2EC] px-5 pt-5 pb-4 flex items-center justify-between gap-3">
          <div className="relative z-10 min-w-0">
            <div className="inline-flex items-center gap-2">
              <div className="h-8 w-8 rounded-xl bg-white text-[#FF5A1F] flex items-center justify-center shadow-sm">
                <Sparkles className="h-4 w-4" />
              </div>
              <span className="font-display text-lg font-extrabold tracking-tight text-white">
                Twiggy Genie
              </span>
            </div>
            <p className="text-xs font-medium text-white/95 mt-1.5">
              Safe, AI-powered food ordering in seconds.
            </p>
          </div>
          <img
            src={BURGER_IMG}
            alt="Floating burger"
            className="h-20 w-20 object-contain shrink-0 drop-shadow-[0_12px_18px_rgba(20,21,26,0.22)] animate-float"
          />
        </div>

        {/* Desktop left orange/cream visual panel */}
        <div className="hidden md:flex md:col-span-5 relative overflow-hidden flex-col justify-between p-8 bg-gradient-to-b from-[#FF5A1F] via-[#FF7B47] to-[#FFF2EC]">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -top-20 -right-20 h-56 w-56 rounded-full bg-white/20 blur-2xl"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-16 -left-16 h-56 w-56 rounded-full bg-[#FF5A1F]/15 blur-2xl"
          />

          <div className="relative z-10 inline-flex items-center gap-2.5">
            <div className="h-10 w-10 rounded-xl bg-white text-[#FF5A1F] flex items-center justify-center shadow-md shadow-[#14151A]/10">
              <Sparkles className="h-5 w-5" />
            </div>
            <div>
              <h1 className="font-display text-xl font-extrabold tracking-tight text-white leading-tight">
                Twiggy Genie
              </h1>
              <p className="text-[11px] font-semibold text-white/85 uppercase tracking-wider">
                AI Food Ordering
              </p>
            </div>
          </div>

          <div className="relative z-10 flex-1 flex items-center justify-center my-6 min-h-[210px]">
            <img
              src={MOMOS_IMG}
              alt="Steamed momos"
              className="w-24 absolute top-1 left-0 object-contain drop-shadow-[0_14px_18px_rgba(20,21,26,0.18)] animate-float"
              style={{ animationDelay: '0.8s' }}
            />
            <img
              src={BURGER_IMG}
              alt="Floating cheeseburger"
              className="w-44 relative z-10 object-contain drop-shadow-[0_24px_28px_rgba(20,21,26,0.22)] animate-float"
            />
            <img
              src={PIZZA_IMG}
              alt="Pizza slice"
              className="w-28 absolute bottom-0 right-0 object-contain drop-shadow-[0_16px_20px_rgba(20,21,26,0.2)] animate-float"
              style={{ animationDelay: '1.4s' }}
            />
          </div>

          <p className="relative z-10 font-display text-lg font-extrabold leading-snug text-[#14151A]">
            Cravings matched safely, ordered in one chat.
          </p>
        </div>

        {/* Right form panel */}
        <div className="md:col-span-7 p-5 sm:p-8">
          <div
            role="tablist"
            aria-label="Sign in options"
            className="grid grid-cols-3 gap-1 p-1 rounded-full bg-[#FFFBF5] border border-[#ECE4D8] mb-5"
          >
            {[
              { id: 'demo' as const, label: 'Instant Profile', short: 'Instant', icon: Zap },
              { id: 'login' as const, label: 'Sign In', short: 'Sign In', icon: LogIn },
              { id: 'register' as const, label: 'Create Account', short: 'Register', icon: UserPlus },
            ].map(({ id, label, short, icon: Icon }) => (
              <button
                key={id}
                role="tab"
                aria-selected={mode === id}
                type="button"
                onClick={() => {
                  setMode(id);
                  setError(null);
                }}
                className={`flex items-center justify-center gap-1.5 py-2 px-2 sm:px-3 rounded-full text-xs font-bold transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-[#FF5A1F]/30 whitespace-nowrap ${
                  mode === id
                    ? 'bg-[#FF5A1F] text-white shadow-sm shadow-[#FF5A1F]/25'
                    : 'text-[#646978] hover:text-[#14151A]'
                }`}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" />
                <span className="hidden sm:inline">{label}</span>
                <span className="sm:hidden">{short}</span>
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'demo' && (
              <div className="rounded-2xl bg-[#FFF2EC] border border-[#FFD5C2] px-3.5 py-3 flex items-start gap-2.5">
                <span className="inline-flex items-center rounded-full bg-[#FF5A1F] text-white px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide shrink-0 mt-0.5">
                  Fastest
                </span>
                <p className="text-xs text-[#14151A]/85 leading-relaxed">
                  <strong>One click, no password.</strong> Starts an isolated profile with your diet,
                  allergies, and budget enforced on the backend.
                </p>
              </div>
            )}

            {mode === 'register' && (
              <div>
                <label htmlFor="auth-name" className="block text-xs font-semibold text-[#14151A] mb-1">
                  Full Name
                </label>
                <input
                  id="auth-name"
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-2xl border border-[#ECE4D8] bg-[#FFFBF5] focus:bg-white px-3.5 py-2.5 text-sm text-[#14151A] outline-none focus:border-[#FF5A1F] focus:ring-2 focus:ring-[#FF5A1F]/20 transition"
                />
              </div>
            )}

            {mode !== 'demo' && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label htmlFor="auth-email" className="block text-xs font-semibold text-[#14151A] mb-1">
                    Email
                  </label>
                  <input
                    id="auth-email"
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full rounded-2xl border border-[#ECE4D8] bg-[#FFFBF5] focus:bg-white px-3.5 py-2.5 text-sm text-[#14151A] placeholder:text-[#9CA3AF] outline-none focus:border-[#FF5A1F] focus:ring-2 focus:ring-[#FF5A1F]/20 transition"
                  />
                </div>
                <div>
                  <label htmlFor="auth-password" className="block text-xs font-semibold text-[#14151A] mb-1">
                    Password
                  </label>
                  <input
                    id="auth-password"
                    type="password"
                    required
                    minLength={6}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Min 6 chars"
                    className="w-full rounded-2xl border border-[#ECE4D8] bg-[#FFFBF5] focus:bg-white px-3.5 py-2.5 text-sm text-[#14151A] placeholder:text-[#9CA3AF] outline-none focus:border-[#FF5A1F] focus:ring-2 focus:ring-[#FF5A1F]/20 transition"
                  />
                </div>
              </div>
            )}

            {mode !== 'login' && (
              <>
                <div className="grid grid-cols-1 min-[380px]:grid-cols-2 gap-3">
                  <div>
                    <label htmlFor="auth-city" className="block text-xs font-semibold text-[#14151A] mb-1">
                      City
                    </label>
                    <select
                      id="auth-city"
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="w-full rounded-2xl border border-[#ECE4D8] bg-[#FFFBF5] focus:bg-white px-3 py-2.5 text-sm text-[#14151A] outline-none focus:border-[#FF5A1F] focus:ring-2 focus:ring-[#FF5A1F]/20 transition"
                    >
                      {CITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label htmlFor="auth-budget" className="block text-xs font-semibold text-[#14151A] mb-1">
                      Default Budget (₹)
                    </label>
                    <input
                      id="auth-budget"
                      type="number"
                      min={50}
                      max={20000}
                      value={budget}
                      onChange={(e) => setBudget(e.target.value)}
                      placeholder="500"
                      className="w-full rounded-2xl border border-[#ECE4D8] bg-[#FFFBF5] focus:bg-white px-3.5 py-2.5 text-sm text-[#14151A] outline-none focus:border-[#FF5A1F] focus:ring-2 focus:ring-[#FF5A1F]/20 transition"
                    />
                  </div>
                </div>

                <div>
                  <span className="block text-xs font-semibold text-[#14151A] mb-1.5">
                    Diet Preference
                  </span>
                  <div className="grid grid-cols-2 min-[400px]:grid-cols-4 gap-2">
                    {(['veg', 'jain', 'eggetarian', 'nonveg'] as DietType[]).map((d) => (
                      <button
                        key={d}
                        type="button"
                        aria-pressed={diet === d}
                        onClick={() => setDiet(d)}
                        className={`py-2 px-2 rounded-full text-xs font-bold border transition capitalize cursor-pointer focus:outline-none focus:ring-2 focus:ring-[#FF5A1F]/30 ${
                          diet === d
                            ? 'bg-[#FF5A1F] text-white border-[#FF5A1F] shadow-xs'
                            : 'bg-[#FFFBF5] text-[#525665] border-[#ECE4D8] hover:border-[#FF5A1F]/60 hover:text-[#14151A]'
                        }`}
                      >
                        {d}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <span className="block text-xs font-semibold text-[#14151A] mb-1.5">
                    Blocked Allergens <span className="font-normal text-[#646978]">(strictly enforced)</span>
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {ALLERGEN_OPTIONS.map((a) => {
                      const active = allergens.includes(a);
                      return (
                        <button
                          key={a}
                          type="button"
                          aria-pressed={active}
                          onClick={() => toggleAllergen(a)}
                          className={`px-3 py-1 rounded-full text-xs font-semibold border transition cursor-pointer focus:outline-none focus:ring-2 focus:ring-[#FF5A1F]/30 ${
                            active
                              ? 'bg-rose-50 text-rose-700 border-rose-300'
                              : 'bg-[#FFFBF5] text-[#646978] border-[#ECE4D8] hover:border-[#FF5A1F]/50 hover:text-[#14151A]'
                          }`}
                        >
                          {active ? '✕ ' : '+ '}
                          {a.replace('_', ' ')}
                        </button>
                      );
                    })}
                  </div>
                </div>
              </>
            )}

            {error && (
              <div
                role="alert"
                className="rounded-2xl bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs font-medium text-rose-700 flex items-start gap-2"
              >
                <AlertCircle className="h-4 w-4 text-rose-600 shrink-0 mt-0.5" />
                <span>{error}</span>
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3.5 rounded-full bg-[#FF5A1F] hover:bg-[#E04610] text-white font-bold text-sm inline-flex items-center justify-center gap-2 transition shadow-lg shadow-[#FF5A1F]/25 disabled:opacity-60 cursor-pointer focus:outline-none focus:ring-2 focus:ring-[#FF5A1F]/40 focus:ring-offset-2"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Setting up session...
                </>
              ) : mode === 'demo' ? (
                <>
                  Launch Instant Profile
                  <ArrowRight className="h-4 w-4" />
                </>
              ) : mode === 'login' ? (
                <>
                  Sign In
                  <ArrowRight className="h-4 w-4" />
                </>
              ) : (
                <>
                  Create Account &amp; Start
                  <ArrowRight className="h-4 w-4" />
                </>
              )}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
