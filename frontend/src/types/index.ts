export type DietType = 'veg' | 'nonveg' | 'jain' | 'eggetarian';

export interface UserProfile {
  id: string;
  email: string;
  name: string;
  address: string;
  city: string;
  lat?: number | null;
  lng?: number | null;
  diet: DietType;
  allergens: string[];
  budget?: number | null;
  role?: 'customer' | 'developer' | 'admin' | 'courier' | 'driver' | string;
  created_at: string;
}

export interface Restaurant {
  id: string;
  name: string;
  city: string;
  cuisine: string;
  description: string;
  lat: number;
  lng: number;
  rating: number;
  open_hours: string;
  is_open: boolean;
  price_band: number;
  distance_km?: number | null;
  estimated_eta_minutes?: number | null;
  matching_dish_count?: number | null;
  min_dish_price?: number | null;
  has_prompt_injection_flag?: boolean;
}

export interface Dish {
  id: string;
  restaurant_id: string;
  restaurant_name?: string | null;
  name: string;
  veg_type?: string | null;
  jain_friendly?: boolean | null;
  spice_level: number;
  allergens?: string[] | null;
  price: number;
  prep_minutes: number;
  rating: number;
  estimated_eta_minutes?: number | null;
  eligible_for_user?: boolean;
  ineligible_reason?: string | null;
}

export interface MenuResponse {
  restaurant: Restaurant;
  dish_count: number;
  eligible_count: number;
  dishes: Dish[];
}

export interface CartItem {
  dish_id: string;
  dish_name: string;
  restaurant_id: string;
  restaurant_name: string;
  veg_type?: string | null;
  jain_friendly?: boolean | null;
  spice_level: number;
  allergens?: string[] | null;
  unit_price: number;
  quantity: number;
  line_total: number;
  prep_minutes: number;
}

export interface Cart {
  user_id: string;
  restaurant_id?: string | null;
  restaurant_name?: string | null;
  restaurant_is_open?: boolean | null;
  items: CartItem[];
  item_count: number;
  subtotal: number;
  tax: number;
  delivery_fee: number;
  total: number;
  estimated_eta_minutes?: number | null;
  distance_km?: number | null;
  prep_minutes?: number | null;
  travel_minutes?: number | null;
  budget_limit?: number | null;
  exceeds_budget: boolean;
  requires_high_value_confirmation: boolean;
  safety_warnings: string[];
}

export interface OrderPreview {
  confirmation_id: string;
  expires_at: string;
  expires_in_seconds: number;
  restaurant_id: string;
  restaurant_name: string;
  delivery_address: string;
  city: string;
  items: CartItem[];
  subtotal: number;
  tax: number;
  delivery_fee: number;
  total: number;
  distance_km: number;
  prep_minutes: number;
  travel_minutes: number;
  eta_minutes: number;
  constraints_checked: Record<string, unknown>;
  requires_high_value_confirmation: boolean;
  high_value_threshold: number;
  message: string;
}

export interface OrderItem {
  dish_id: string;
  dish_name: string;
  veg_type: string;
  jain_friendly: boolean;
  allergens: string[];
  unit_price: number;
  quantity: number;
  line_total: number;
}

export interface StatusEvent {
  status: string;
  message: string;
  created_at: string;
}

export interface Order {
  id: string;
  user_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  subtotal: number;
  tax: number;
  delivery_fee: number;
  total: number;
  eta_minutes: number;
  travel_minutes: number;
  prep_minutes: number;
  distance_km: number;
  delivery_address: string;
  city: string;
  notes?: string | null;
  high_value_confirmed: boolean;
  cancelled_reason?: string | null;
  items: OrderItem[];
  events: StatusEvent[];
  created_at: string;
  updated_at: string;
}

export interface OrderTrack {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  status: string;
  status_index: number;
  lifecycle: string[];
  eta_minutes: number;
  remaining_minutes: number;
  delivery_address: string;
  total: number;
  items: OrderItem[];
  events: StatusEvent[];
  can_cancel: boolean;
}

export interface ToolTraceItem {
  tool: string;
  arguments: Record<string, unknown>;
  result_summary: string;
  ok: boolean;
  latency_ms: number;
}

export interface ChatMessageUI {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  provider?: string;
  tool_trace?: ToolTraceItem[];
  recommended_restaurants?: Restaurant[];
  recommended_dishes?: Dish[];
  order_preview?: OrderPreview | null;
  active_order?: Partial<Order & OrderTrack> | null;
  needs_clarification?: boolean;
  requires_confirmation?: boolean;
  requires_high_value_confirmation?: boolean;
  streaming?: boolean;
  active_status?: string;
  latency_ms?: number;
  error?: boolean;
  retry_prompt?: string;
  retry_request_id?: string;
  mutation_seen?: boolean;
}

export interface LatLngPoint {
  lat: number;
  lng: number;
}

export interface DeliveryStageInfo {
  key: string;
  label: string;
  subtitle: string;
}

export type TrackingSourceMode = 'LIVE_GPS' | 'DEMO_SIMULATION' | 'AWAITING_LOCATION';

export interface CourierLocation {
  id: number;
  partner_id: string;
  lat: number;
  lng: number;
  source: 'LIVE_GPS' | 'DEMO_SIMULATION';
  recorded_at: string;
}

export interface TrackingLocationEvent {
  id: number;
  order_id: string;
  partner_id: string;
  partner_name: string;
  lat: number;
  lng: number;
  source: 'LIVE_GPS' | 'DEMO_SIMULATION';
  recorded_at: string;
  order_status: string;
  tracking_stage: string;
  tracking_stage_index: number;
  tracking_stage_label: string;
  progress: number;
  remaining_distance_km: number;
  eta_minutes: number;
  demo_running: boolean;
}

export interface OrderTrackingSnapshot {
  order_id: string;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_cuisine: string;
  restaurant_location: LatLngPoint;
  customer_location: LatLngPoint;
  destination_is_estimated?: boolean;
  delivery_address: string;
  city: string;
  courier_location: CourierLocation | null;
  partner_id?: string | null;
  partner_name?: string | null;
  source_mode: TrackingSourceMode;
  is_simulated: boolean;
  demo_running: boolean;
  demo_step_count?: number;
  route: LatLngPoint[];
  progress: number;
  total_distance_km: number;
  remaining_distance_km: number;
  eta_minutes: number;
  order_status: string;
  tracking_stage: string;
  tracking_stage_index: number;
  tracking_stage_label: string;
  stages: DeliveryStageInfo[];
  can_cancel: boolean;
  subtotal: number;
  tax: number;
  delivery_fee: number;
  total: number;
  items: Array<{
    dish_id: string;
    dish_name: string;
    quantity: number;
    unit_price: number;
    line_total: number;
  }>;
  events: StatusEvent[];
  latest_event_id: number;
  created_at: string;
  updated_at: string;
}
