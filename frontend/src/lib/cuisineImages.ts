/**
 * Curated, high-resolution Unsplash food photography mapped deterministically
 * by cuisine and restaurant key so Explore and Landing cards look varied,
 * appetizing, and consistent without hitting external APIs or inventing ratings.
 */

export const CUISINE_IMAGE_POOLS: Record<string, string[]> = {
  'South Indian': [
    'https://images.unsplash.com/photo-1668236543090-82eba5ee5976?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1589301760014-d929f3979dbc?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1610192244261-3f33de3f55e4?auto=format&fit=crop&w=700&h=460&q=82',
  ],
  'North Indian': [
    'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1603894584373-5ac82b2ae398?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1565557623262-b51c2513a641?auto=format&fit=crop&w=700&h=460&q=82',
  ],
  Biryani: [
    'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1599043513900-ed6fe01d3833?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1633945274405-b6c8069047b0?auto=format&fit=crop&w=700&h=460&q=82',
  ],
  Chinese: [
    'https://images.unsplash.com/photo-1625220194771-7ebdea0b70b9?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1585032226651-759b368d7246?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1569718212165-3a8278d5f624?auto=format&fit=crop&w=700&h=460&q=82',
  ],
  'Street Food': [
    'https://images.unsplash.com/photo-1601050690597-df0568f70950?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1606491956689-2ea866880c84?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?auto=format&fit=crop&w=700&h=460&q=82',
  ],
  Healthy: [
    'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1546069901-ba9599a7e63c?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?auto=format&fit=crop&w=700&h=460&q=82',
  ],
  Desserts: [
    'https://images.unsplash.com/photo-1666190092159-3171cf0fbb12?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1694402594431-23c594be1745?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1695568181440-aca4dac18650?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1578985545062-69928b1d9587?auto=format&fit=crop&w=700&h=460&q=82',
  ],
  Seafood: [
    'https://images.unsplash.com/photo-1559847844-5315695dadae?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1534422298391-e4f8c172dddb?auto=format&fit=crop&w=700&h=460&q=82',
    'https://images.unsplash.com/photo-1519708227418-c8fd9a32b7a2?auto=format&fit=crop&w=700&h=460&q=82',
  ],
};

const DEFAULT_FOOD_POOL = [
  'https://images.unsplash.com/photo-1585937421612-70a008356fbe?auto=format&fit=crop&w=700&h=460&q=82',
  'https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?auto=format&fit=crop&w=700&h=460&q=82',
  'https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?auto=format&fit=crop&w=700&h=460&q=82',
];

function hashKey(input: string): number {
  let hash = 0;
  for (let i = 0; i < input.length; i++) {
    hash = (hash * 31 + input.charCodeAt(i)) >>> 0;
  }
  return hash;
}

/** Primary category cover photo for a cuisine (one distinct image per category). */
export function getCategoryImage(cuisine: string): string {
  const pool = CUISINE_IMAGE_POOLS[cuisine] || DEFAULT_FOOD_POOL;
  return pool[0];
}

/** Deterministically pick a cuisine-matched food photo for a restaurant card. */
export function getRestaurantCoverImage(cuisine: string, key: string | number): string {
  const pool = CUISINE_IMAGE_POOLS[cuisine] || DEFAULT_FOOD_POOL;
  const idx =
    typeof key === 'number'
      ? Math.abs(key) % pool.length
      : hashKey(key) % pool.length;
  return pool[idx];
}
