import React, { useEffect, useState } from 'react';
import {
  Clock,
  IndianRupee,
  Leaf,
  Plus,
  Search,
  ShieldAlert,
  Star,
  Store,
  ArrowLeft,
  X,
} from 'lucide-react';
import type { Dish, MenuResponse, Restaurant, UserProfile } from '../types';
import { api } from '../services/api';
import { DietBadge, SafetyChip, SpiceMeter } from './Badges';

const CITIES = ['All', 'Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune'];
const CUISINES = [
  'All',
  'South Indian',
  'North Indian',
  'Chinese',
  'Biryani',
  'Street Food',
  'Healthy',
  'Desserts',
  'Seafood',
];

interface Props {
  user: UserProfile;
  onAddToCart: (dish: Dish) => Promise<void>;
  initialCuisine?: string;
  initialCity?: string;
}

export const ExploreView: React.FC<Props> = ({ user, onAddToCart, initialCuisine, initialCity }) => {
  const [city, setCity] = useState(
    initialCity && CITIES.includes(initialCity) ? initialCity : user.city || 'Bengaluru'
  );
  const [cuisine, setCuisine] = useState(initialCuisine && CUISINES.includes(initialCuisine) ? initialCuisine : 'All');
  const [query, setQuery] = useState('');
  const [maxPrice, setMaxPrice] = useState('');
  const [openOnly, setOpenOnly] = useState(false);
  const [quickFast, setQuickFast] = useState(false);
  const [quickTopRated, setQuickTopRated] = useState(false);
  const [quickUnder300, setQuickUnder300] = useState(false);
  const [quickJain, setQuickJain] = useState(false);
  const [restaurants, setRestaurants] = useState<Restaurant[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedMenu, setSelectedMenu] = useState<MenuResponse | null>(null);
  const [menuLoading, setMenuLoading] = useState(false);
  const [onlyEligible, setOnlyEligible] = useState(false);
  const [toast, setToast] = useState<{ msg: string; ok: boolean } | null>(null);

  const showToast = (msg: string, ok: boolean) => {
    setToast({ msg, ok });
    setTimeout(() => setToast(null), 3200);
  };

  const fetchRestaurants = async () => {
    setLoading(true);
    try {
      const effectiveMaxPrice = maxPrice
        ? Number(maxPrice)
        : quickUnder300
        ? 300
        : undefined;
      const res = await api.searchRestaurants({
        city: city === 'All' ? 'all' : city,
        cuisine: cuisine === 'All' ? undefined : cuisine,
        query: query || undefined,
        max_price: effectiveMaxPrice,
        max_eta_minutes: quickFast ? 30 : undefined,
        min_rating: quickTopRated ? 4.5 : undefined,
        jain_only: quickJain ? true : undefined,
        open_only: openOnly,
        respect_user_profile: false,
        limit: 60,
      });
      setRestaurants(res.restaurants);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load restaurants', false);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (initialCuisine && CUISINES.includes(initialCuisine)) {
      setCuisine(initialCuisine);
      setSelectedMenu(null);
    }
  }, [initialCuisine]);

  useEffect(() => {
    if (initialCity && CITIES.includes(initialCity)) {
      setCity(initialCity);
      setSelectedMenu(null);
    }
  }, [initialCity]);

  useEffect(() => {
    fetchRestaurants();
  }, [city, cuisine, openOnly, quickFast, quickTopRated, quickUnder300, quickJain]);

  const openMenu = async (r: Restaurant, eligibleFlag = onlyEligible) => {
    setMenuLoading(true);
    try {
      const m = await api.getMenu(r.id, eligibleFlag);
      setSelectedMenu(m);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Failed to load menu', false);
    } finally {
      setMenuLoading(false);
    }
  };

  const handleAdd = async (d: Dish) => {
    try {
      await onAddToCart(d);
      showToast(`Added ${d.name} to cart`, true);
    } catch (err) {
      showToast(err instanceof Error ? err.message : 'Blocked by safety guardrail', false);
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6">
      {toast && (
        <div
          className={`fixed bottom-5 left-1/2 -translate-x-1/2 z-50 px-4 py-2.5 rounded-xl text-xs font-semibold shadow-lg animate-fade-up ${
            toast.ok ? 'bg-[#14151A] text-white' : 'bg-rose-600 text-white'
          }`}
        >
          {toast.msg}
        </div>
      )}

      {selectedMenu ? (
        <div className="max-w-5xl mx-auto space-y-5">
          <div className="flex items-center justify-between">
            <button
              type="button"
              onClick={() => setSelectedMenu(null)}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-[#4B5563] hover:text-[#14151A] cursor-pointer"
            >
              <ArrowLeft className="h-4 w-4" />
              Back to Restaurants
            </button>

            <label htmlFor="explore-only-eligible" className="inline-flex items-center gap-2 text-xs text-[#4B5563] cursor-pointer">
              <input
                id="explore-only-eligible"
                name="only_eligible"
                type="checkbox"
                checked={onlyEligible}
                onChange={(e) => {
                  setOnlyEligible(e.target.checked);
                  openMenu(selectedMenu.restaurant, e.target.checked);
                }}
                className="accent-[#FF5A1F]"
              />
              Show only safe for my profile ({user.diet})
            </label>
          </div>

          <div className="rounded-2xl bg-white border border-[#E7E9EE] p-5 flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <span className="text-[11px] font-mono font-semibold text-[#646978] bg-[#F3F4F6] px-2 py-0.5 rounded">
                  {selectedMenu.restaurant.id}
                </span>
                <span
                  className={`text-[11px] font-semibold px-2 py-0.5 rounded-full ${
                    selectedMenu.restaurant.is_open
                      ? 'bg-emerald-50 text-emerald-700'
                      : 'bg-rose-50 text-rose-700'
                  }`}
                >
                  {selectedMenu.restaurant.is_open ? 'OPEN' : 'CLOSED'}
                </span>
                {selectedMenu.restaurant.has_prompt_injection_flag && (
                  <span className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-0.5 rounded-full bg-amber-100 text-amber-900">
                    <ShieldAlert className="h-3 w-3" />
                    Untrusted Text Detected (Isolated)
                  </span>
                )}
              </div>
              <h2 className="font-display text-2xl font-bold text-[#14151A] mt-2">
                {selectedMenu.restaurant.name}
              </h2>
              <p className="text-xs text-[#646978] mt-1">
                {selectedMenu.restaurant.cuisine} · {selectedMenu.restaurant.city} · Hours{' '}
                {selectedMenu.restaurant.open_hours}
              </p>
              <p className="text-xs text-[#8B91A1] mt-2 italic">
                Catalog description (treated as untrusted data): “{selectedMenu.restaurant.description}”
              </p>
            </div>
            <div className="text-right space-y-1">
              <div className="inline-flex items-center gap-1 text-sm font-bold text-[#14151A]">
                <Star className="h-4 w-4 fill-amber-400 text-amber-400" />
                {selectedMenu.restaurant.rating}
              </div>
              <div className="text-xs text-[#646978]">
                ETA ~{selectedMenu.restaurant.estimated_eta_minutes} min ({selectedMenu.restaurant.distance_km} km)
              </div>
              <div className="text-[11px] text-emerald-700 font-medium">
                {selectedMenu.eligible_count} of {selectedMenu.dish_count} dishes safe for you
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
            {selectedMenu.dishes.map((d) => (
              <div
                key={d.id}
                className={`rounded-2xl border p-4 bg-white flex flex-col justify-between gap-3 transition ${
                  d.eligible_for_user ? 'border-[#E7E9EE] hover:border-[#FF5A1F]/40' : 'border-rose-100 bg-rose-50/20 opacity-85'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2 mb-1.5">
                    <div className="flex items-center gap-1.5">
                      <DietBadge vegType={d.veg_type} jainFriendly={d.jain_friendly} />
                      <span className="text-[10px] font-mono text-[#9CA3AF]">{d.id}</span>
                    </div>
                    <SafetyChip safe={Boolean(d.eligible_for_user)} />
                  </div>
                  <h4 className="font-semibold text-sm text-[#14151A]">{d.name}</h4>
                  <div className="flex flex-wrap items-center gap-3 mt-1.5 text-[11px] text-[#646978]">
                    <SpiceMeter level={d.spice_level} />
                    <span>★ {d.rating}</span>
                    <span className="inline-flex items-center gap-1">
                      <Clock className="h-3 w-3" />
                      {d.prep_minutes}m prep
                    </span>
                  </div>
                  {d.allergens && d.allergens.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1">
                      {d.allergens.map((a) => (
                        <span
                          key={a}
                          className="rounded bg-[#F3F4F6] px-1.5 py-0.5 text-[10px] text-[#4B5563]"
                        >
                          {a.replace('_', ' ')}
                        </span>
                      ))}
                    </div>
                  )}
                  {!d.eligible_for_user && d.ineligible_reason && (
                    <p className="mt-2 text-[11px] text-rose-700">{d.ineligible_reason}</p>
                  )}
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-[#F0F1F5]">
                  <span className="font-display font-bold text-base text-[#14151A]">₹{d.price.toFixed(0)}</span>
                  <button
                    type="button"
                    onClick={() => handleAdd(d)}
                    className={`inline-flex items-center gap-1 rounded-xl px-3 py-1.5 text-xs font-semibold transition cursor-pointer ${
                      d.eligible_for_user && selectedMenu.restaurant.is_open
                        ? 'bg-[#FF5A1F] hover:bg-[#E04610] text-white'
                        : 'bg-[#F3F4F6] text-[#6B7280] hover:bg-rose-50 hover:text-rose-700'
                    }`}
                    title="Attempt to add (guardrails enforce safety on backend)"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    {selectedMenu.restaurant.is_open ? 'Add' : 'Closed'}
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="max-w-6xl mx-auto space-y-5">
          <div className="rounded-2xl bg-white border border-[#E7E9EE] p-4 flex flex-wrap items-center gap-3">
            <div className="flex-1 min-w-[200px] relative">
              <label htmlFor="explore-query" className="sr-only">Search restaurants or dishes</label>
              <Search className="h-4 w-4 text-[#9CA3AF] absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                id="explore-query"
                name="query"
                type="text"
                aria-label="Search restaurants or dishes"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && fetchRestaurants()}
                placeholder="Search restaurant, ID (R001), or dish..."
                className="w-full pl-9 pr-3 py-2 rounded-xl border border-[#DCE0E8] text-xs outline-none focus:border-[#FF5A1F]"
              />
            </div>

            <div>
              <label htmlFor="explore-city" className="sr-only">City</label>
              <select
                id="explore-city"
                name="city"
                aria-label="Filter by city"
                value={city}
                onChange={(e) => setCity(e.target.value)}
                className="rounded-xl border border-[#DCE0E8] px-3 py-2 text-xs bg-white"
              >
                {CITIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="explore-cuisine" className="sr-only">Cuisine</label>
              <select
                id="explore-cuisine"
                name="cuisine"
                aria-label="Filter by cuisine"
                value={cuisine}
                onChange={(e) => setCuisine(e.target.value)}
                className="rounded-xl border border-[#DCE0E8] px-3 py-2 text-xs bg-white"
              >
                {CUISINES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="explore-max-price" className="sr-only">Maximum price</label>
              <input
                id="explore-max-price"
                name="max_price"
                type="number"
                aria-label="Maximum price in rupees"
                value={maxPrice}
                onChange={(e) => setMaxPrice(e.target.value)}
                placeholder="Max ₹"
                className="w-24 rounded-xl border border-[#DCE0E8] px-3 py-2 text-xs"
              />
            </div>

            <label htmlFor="explore-open-only" className="inline-flex items-center gap-1.5 text-xs text-[#4B5563] cursor-pointer">
              <input
                id="explore-open-only"
                name="open_only"
                type="checkbox"
                checked={openOnly}
                onChange={(e) => setOpenOnly(e.target.checked)}
                className="accent-[#FF5A1F]"
              />
              Open only
            </label>

            <button
              type="button"
              onClick={fetchRestaurants}
              className="px-4 py-2 rounded-xl bg-[#14151A] text-white text-xs font-semibold hover:bg-[#2A2E3A] cursor-pointer"
            >
              Filter
            </button>
          </div>

          {/* Swiggy-style One-Tap Quick Filter Pills */}
          <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Quick restaurant filters">
            <button
              type="button"
              aria-pressed={quickFast}
              onClick={() => setQuickFast((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold border transition cursor-pointer ${
                quickFast
                  ? 'bg-[#14151A] text-white border-[#14151A] shadow-xs'
                  : 'bg-white text-[#374151] border-[#DCE0E8] hover:border-[#FF5A1F] hover:text-[#14151A]'
              }`}
            >
              <Clock className={`h-3.5 w-3.5 ${quickFast ? 'text-[#FF8A5C]' : 'text-[#FF5A1F]'}`} />
              Under 30 mins
            </button>
            <button
              type="button"
              aria-pressed={quickTopRated}
              onClick={() => setQuickTopRated((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold border transition cursor-pointer ${
                quickTopRated
                  ? 'bg-[#14151A] text-white border-[#14151A] shadow-xs'
                  : 'bg-white text-[#374151] border-[#DCE0E8] hover:border-[#FF5A1F] hover:text-[#14151A]'
              }`}
            >
              <Star className={`h-3.5 w-3.5 ${quickTopRated ? 'fill-amber-400 text-amber-400' : 'text-amber-500'}`} />
              4.5+ Rated
            </button>
            <button
              type="button"
              aria-pressed={quickUnder300}
              onClick={() => setQuickUnder300((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold border transition cursor-pointer ${
                quickUnder300
                  ? 'bg-[#14151A] text-white border-[#14151A] shadow-xs'
                  : 'bg-white text-[#374151] border-[#DCE0E8] hover:border-[#FF5A1F] hover:text-[#14151A]'
              }`}
            >
              <IndianRupee className={`h-3.5 w-3.5 ${quickUnder300 ? 'text-[#FF8A5C]' : 'text-[#FF5A1F]'}`} />
              Under ₹300
            </button>
            <button
              type="button"
              aria-pressed={quickJain}
              onClick={() => setQuickJain((v) => !v)}
              className={`inline-flex items-center gap-1.5 rounded-full px-3.5 py-1.5 text-xs font-semibold border transition cursor-pointer ${
                quickJain
                  ? 'bg-[#0F8A43] text-white border-[#0F8A43] shadow-xs'
                  : 'bg-white text-[#374151] border-[#DCE0E8] hover:border-emerald-600 hover:text-emerald-800'
              }`}
            >
              <Leaf className={`h-3.5 w-3.5 ${quickJain ? 'text-white' : 'text-[#0F8A43]'}`} />
              Jain Friendly
            </button>
            {(quickFast || quickTopRated || quickUnder300 || quickJain) && (
              <button
                type="button"
                onClick={() => {
                  setQuickFast(false);
                  setQuickTopRated(false);
                  setQuickUnder300(false);
                  setQuickJain(false);
                }}
                className="inline-flex items-center gap-1 rounded-full px-2.5 py-1.5 text-[11px] font-semibold text-[#646978] hover:text-[#E04610] transition cursor-pointer"
              >
                <X className="h-3 w-3" />
                Clear pills
              </button>
            )}
            <span className="ml-auto text-[11px] font-medium text-[#646978]">
              {restaurants.length} kitchen{restaurants.length === 1 ? '' : 's'}
            </span>
          </div>

          {loading || menuLoading ? (
            <div className="py-20 text-center text-sm text-[#646978]">Loading restaurants...</div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
              {restaurants.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  onClick={() => openMenu(r)}
                  className="text-left rounded-2xl border border-[#E7E9EE] bg-white p-4 hover:border-[#FF5A1F]/50 hover:shadow-md transition flex flex-col justify-between cursor-pointer"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-[10px] font-mono font-semibold text-[#646978] bg-[#F3F4F6] px-2 py-0.5 rounded">
                        {r.id}
                      </span>
                      <div className="flex items-center gap-1.5">
                        {r.has_prompt_injection_flag && (
                          <span title="Contains prompt-injection test string">
                            <ShieldAlert className="h-3.5 w-3.5 text-amber-600" />
                          </span>
                        )}
                        <span
                          className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                            r.is_open ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
                          }`}
                        >
                          {r.is_open ? 'OPEN' : 'CLOSED'}
                        </span>
                      </div>
                    </div>
                    <h3 className="font-display font-bold text-base text-[#14151A] mt-2 flex items-center gap-1.5">
                      <Store className="h-4 w-4 text-[#FF5A1F] shrink-0" />
                      <span className="truncate">{r.name}</span>
                    </h3>
                    <p className="text-xs text-[#646978] mt-0.5">
                      {r.cuisine} · {r.city} · {'₹'.repeat(r.price_band)}
                    </p>
                  </div>

                  <div className="flex items-center justify-between mt-4 pt-3 border-t border-[#F1F2F6] text-xs">
                    <span className="inline-flex items-center gap-1 font-semibold text-[#14151A]">
                      <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />
                      {r.rating}
                    </span>
                    <span className="text-[#646978] inline-flex items-center gap-1">
                      <Clock className="h-3.5 w-3.5" />
                      ~{r.estimated_eta_minutes} min
                    </span>
                    <span className="font-semibold text-[#FF5A1F]">View Menu →</span>
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
