import React, { useState } from 'react';
import { ShieldCheck, Sparkles, UserPlus, LogIn, Zap } from 'lucide-react';
import type { DietType, UserProfile } from '../types';
import { api, setStoredToken } from '../services/api';

const CITIES = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const ALLERGEN_OPTIONS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish'];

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
    <div className="min-h-screen bg-[#FAF6F0] flex flex-col items-center justify-center p-4">
      {onBack && (
        <div className="w-full max-w-4xl mb-3">
          <button
            type="button"
            onClick={onBack}
            className="text-xs font-semibold text-[#525665] hover:text-[#FF5A1F] transition cursor-pointer"
          >
            ← Back to Home
          </button>
        </div>
      )}
      {notice && (
        <div className="w-full max-w-4xl mb-3 rounded-xl bg-[#FFF2EC] border border-[#FFD5C2] px-4 py-2.5 text-xs font-medium text-[#E04610]">
          {notice}
        </div>
      )}
      <div className="w-full max-w-4xl grid grid-cols-1 md:grid-cols-12 rounded-3xl overflow-hidden bg-white shadow-[0_24px_80px_-24px_rgba(20,21,26,0.16)] border border-[#E7E9EE]">
        {/* Left brand panel */}
        <div className="md:col-span-5 bg-[#14151A] text-white p-8 flex flex-col justify-between relative overflow-hidden">
          <div className="absolute -top-24 -right-24 h-64 w-64 rounded-full bg-[#FF5A1F]/25 blur-3xl pointer-events-none" />
          <div className="relative z-10">
            <div className="inline-flex items-center gap-2.5">
              <div className="h-10 w-10 rounded-xl bg-[#FF5A1F] flex items-center justify-center shadow-lg shadow-[#FF5A1F]/30">
                <Sparkles className="h-5 w-5 text-white" />
              </div>
              <div>
                <h1 className="font-display text-xl font-bold tracking-tight">Twiggy Genie</h1>
                <p className="text-[11px] text-white/60 uppercase tracking-wider">AI-Native Food Commerce</p>
              </div>
            </div>

            <h2 className="font-display text-2xl font-bold leading-snug mt-10">
              Order with natural language. Protected by real backend guardrails.
            </h2>
            <p className="text-sm text-white/70 mt-3 leading-relaxed">
              Every request runs through our authenticated MCP Server (<code className="text-[#FF8A5C]">/mcp</code>)
              with strict diet, allergen, budget, and single-use confirmation enforcement.
            </p>
          </div>

          <div className="relative z-10 space-y-3 mt-10">
            {[
              '120 restaurants & 3,000 dishes across 6 Indian cities',
              '8 authenticated Streamable HTTP MCP tools',
              'Hard-enforced veg, Jain, eggetarian & allergen safety',
              'Cryptographic confirmation IDs & ₹2,000 high-value gate',
            ].map((item) => (
              <div key={item} className="flex items-start gap-2.5 text-xs text-white/80">
                <ShieldCheck className="h-4 w-4 text-[#FF7A45] shrink-0 mt-0.5" />
                <span>{item}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Right form panel */}
        <div className="md:col-span-7 p-8">
          <div className="flex items-center gap-1 p-1 rounded-xl bg-[#F3F4F6] mb-6">
            {[
              { id: 'demo' as const, label: 'Instant Profile', icon: Zap },
              { id: 'login' as const, label: 'Sign In', icon: LogIn },
              { id: 'register' as const, label: 'Create Account', icon: UserPlus },
            ].map(({ id, label, icon: Icon }) => (
              <button
                key={id}
                type="button"
                onClick={() => {
                  setMode(id);
                  setError(null);
                }}
                className={`flex-1 flex items-center justify-center gap-1.5 py-2 px-3 rounded-lg text-xs font-semibold transition cursor-pointer ${
                  mode === id ? 'bg-white text-[#14151A] shadow-sm' : 'text-[#646978] hover:text-[#14151A]'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {label}
              </button>
            ))}
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'demo' && (
              <p className="text-xs text-[#646978] bg-[#FFF2EC] border border-[#FFD9CA] rounded-xl p-3">
                Uses <code className="font-semibold text-[#E04610]">POST /api/eval/token</code> to provision a fresh
                isolated user profile with your chosen safety rules — great for live testing and demos.
              </p>
            )}

            {mode === 'register' && (
              <div>
                <label className="block text-xs font-medium text-[#374151] mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  className="w-full rounded-xl border border-[#DCE0E8] px-3.5 py-2.5 text-sm outline-none focus:border-[#FF5A1F] focus:ring-2 focus:ring-[#FF5A1F]/15"
                />
              </div>
            )}

            {mode !== 'demo' && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-[#374151] mb-1">Email</label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@example.com"
                    className="w-full rounded-xl border border-[#DCE0E8] px-3.5 py-2.5 text-sm outline-none focus:border-[#FF5A1F] focus:ring-2 focus:ring-[#FF5A1F]/15"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-[#374151] mb-1">Password</label>
                  <input
                    type="password"
                    required
                    minLength={6}
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="Min 6 chars"
                    className="w-full rounded-xl border border-[#DCE0E8] px-3.5 py-2.5 text-sm outline-none focus:border-[#FF5A1F] focus:ring-2 focus:ring-[#FF5A1F]/15"
                  />
                </div>
              </div>
            )}

            {mode !== 'login' && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-medium text-[#374151] mb-1">City</label>
                    <select
                      value={city}
                      onChange={(e) => setCity(e.target.value)}
                      className="w-full rounded-xl border border-[#DCE0E8] px-3 py-2.5 text-sm bg-white outline-none focus:border-[#FF5A1F]"
                    >
                      {CITIES.map((c) => (
                        <option key={c} value={c}>
                          {c}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#374151] mb-1">Default Budget (₹)</label>
                    <input
                      type="number"
                      min={50}
                      max={20000}
                      value={budget}
                      onChange={(e) => setBudget(e.target.value)}
                      placeholder="500"
                      className="w-full rounded-xl border border-[#DCE0E8] px-3.5 py-2.5 text-sm outline-none focus:border-[#FF5A1F]"
                    />
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#374151] mb-1.5">Diet Preference</label>
                  <div className="grid grid-cols-4 gap-2">
                    {(['veg', 'jain', 'eggetarian', 'nonveg'] as DietType[]).map((d) => (
                      <button
                        key={d}
                        type="button"
                        onClick={() => setDiet(d)}
                        className={`py-2 px-2 rounded-xl text-xs font-semibold border transition capitalize cursor-pointer ${
                          diet === d
                            ? 'bg-[#14151A] text-white border-[#14151A]'
                            : 'bg-white text-[#4B5563] border-[#DCE0E8] hover:border-[#14151A]/40'
                        }`}
                      >
                        {d}
                      </button>
                    ))}
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-medium text-[#374151] mb-1.5">
                    Blocked Allergens (strictly enforced)
                  </label>
                  <div className="flex flex-wrap gap-1.5">
                    {ALLERGEN_OPTIONS.map((a) => {
                      const active = allergens.includes(a);
                      return (
                        <button
                          key={a}
                          type="button"
                          onClick={() => toggleAllergen(a)}
                          className={`px-2.5 py-1 rounded-full text-xs font-medium border transition cursor-pointer ${
                            active
                              ? 'bg-rose-50 text-rose-700 border-rose-300'
                              : 'bg-white text-[#646978] border-[#DCE0E8] hover:border-[#9CA3AF]'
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
              <div className="rounded-xl bg-rose-50 border border-rose-200 px-3.5 py-2.5 text-xs text-rose-700">
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={loading}
              className="w-full py-3 rounded-xl bg-[#FF5A1F] hover:bg-[#E04610] text-white font-semibold text-sm transition shadow-md shadow-[#FF5A1F]/25 disabled:opacity-60 cursor-pointer"
            >
              {loading
                ? 'Setting up session...'
                : mode === 'demo'
                ? 'Launch Twiggy Genie'
                : mode === 'login'
                ? 'Sign In'
                : 'Create Account & Start'}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
};
