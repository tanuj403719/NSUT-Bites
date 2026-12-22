// TypeScript mirrors of the backend's OpenAPI schemas (checked against app.openapi()).
// Field names and optionality match the backend exactly; never add fields the API does not return.

export type Uuid = string;
export type IsoDateTime = string;
export type DataSource = "swiggy_live" | "mock";

// ---------- auth & users ----------
export interface RegisterRequest {
  full_name: string;
  email: string;
  password: string;
  campus_slug: string;
}
export interface LoginRequest {
  email: string;
  password: string;
}
export interface TokenResponse {
  access_token: string;
  token_type?: string;
  expires_in: number;
}
/** Answer to sign-up step 1 and to "send a new code". It never contains the code itself. */
export interface RegisterChallengeResponse {
  challenge_id: string;
  email: string;
  expires_in: number;
  resend_available_in: number;
  resends_left: number;
}
export interface RegisterVerifyRequest {
  challenge_id: string;
  otp: string;
}
/** Answer to a verified code: the new (email-verified) account and a normal access token. */
export interface RegisterVerifyResponse extends TokenResponse {
  user: UserResponse;
}
export interface UserResponse {
  id: Uuid;
  campus_id: Uuid;
  full_name: string;
  email: string;
  role: string;
  is_email_verified: boolean;
  is_campus_verified: boolean;
  is_active: boolean;
  created_at: IsoDateTime;
  updated_at: IsoDateTime;
}

// ---------- Swiggy connection ----------
export type SwiggyConnectionStatus = "disconnected" | "pending" | "connected" | "failed" | "expired";
export interface SwiggyConnectResponse {
  status: SwiggyConnectionStatus;
  authorization_url?: string | null;
  expires_in?: number | null;
}
export interface SwiggyStatusResponse {
  status: SwiggyConnectionStatus;
  connected: boolean;
  message: string;
  /** Seconds left in NSUT Bites' pause after Swiggy rate-limited it (null = none). Not a Swiggy reset time. */
  cooldown_seconds?: number | null;
}
export interface SwiggyDisconnectResponse {
  status: SwiggyConnectionStatus;
  message: string;
  provider_session_revoked: boolean;
}

// ---------- restaurant & dish discovery (live Swiggy data) ----------
export interface RestaurantResponse {
  restaurant_id?: string | null;
  name: string;
  cuisines?: string[];
  image_url?: string | null;
  availability_status?: string | null;
  rating?: number | null;
  total_ratings?: number | null;
  area_name?: string | null;
  distance_km?: number | null;
  delivery_time_minutes?: number | null;
}
export interface RestaurantSearchResponse {
  data_source: DataSource;
  query: string;
  restaurants: RestaurantResponse[];
  total_restaurants?: number | null;
  has_more?: boolean | null;
  next_offset?: number | null;
}
/** A Swiggy menu dish. `price` is exactly as Swiggy sends it; its unit (rupees or paise) is NOT documented. */
export interface ProviderMenuItem {
  menu_item_id?: string | null;
  name: string;
  description?: string | null;
  price?: number | null;
  is_veg?: boolean | null;
  in_stock?: boolean | null;
  rating?: number | null;
  image_url?: string | null;
  is_bestseller?: boolean | null;
  has_variants?: boolean | null;
  has_addons?: boolean | null;
  restaurant_id?: string | null;
  restaurant_name?: string | null;
}
export interface MenuCategoryResponse {
  category_id?: string | null;
  title: string;
  items?: ProviderMenuItem[];
  subcategories?: MenuCategoryResponse[];
  /** How many dishes the section really has (Swiggy may send fewer). */
  total_items?: number | null;
  /** True when Swiggy sent only part of this section. */
  has_more_items?: boolean | null;
}
export interface RestaurantMenuResponse {
  data_source: DataSource;
  restaurant: RestaurantResponse;
  categories: MenuCategoryResponse[];
  page?: number | null;
  page_size?: number | null;
  total_categories?: number | null;
  has_more?: boolean | null;
}
export interface MenuSearchResponse {
  data_source: DataSource;
  query: string;
  items: ProviderMenuItem[];
  total_items?: number | null;
  has_more?: boolean | null;
  next_offset?: number | null;
}

// ---------- Swiggy orders ----------
export interface OrderSummary {
  order_ref: string;
  restaurant_id?: string | null;
  restaurant_name?: string | null;
  order_status?: string | null;
  order_delivery_status?: string | null;
  ordered_time?: string | null;
  ordered_items_text?: string | null;
  order_total?: string | null;
  is_active?: boolean | null;
}
export interface OrderHistoryResponse {
  data_source: DataSource;
  limit: number;
  count: number;
  orders: OrderSummary[];
  price_units_confirmed?: boolean;
  price_note?: string;
}
export interface PurchasedItem {
  item_id?: string | null;
  external_item_id?: string | null;
  name: string;
  quantity?: number | null;
  base_price?: number | null;
  final_price?: number | null;
  packing_charges?: number | null;
  is_veg?: boolean | null;
}
export interface OrderPricingSummary {
  item_total?: number | null;
  order_total?: number | null;
  order_discount?: number | null;
  coupon_discount?: number | null;
  delivery_charge?: number | null;
  tax?: number | null;
  is_coupon_applied?: boolean | null;
  price_units_confirmed?: boolean;
  price_unit?: "unconfirmed";
  price_note?: string;
}
export interface OrderDetailsResponse {
  data_source: DataSource;
  order_ref: string;
  restaurant_id?: string | null;
  restaurant_name?: string | null;
  order_status?: string | null;
  post_status?: string | null;
  ordered_time?: string | null;
  items: PurchasedItem[];
  pricing: OrderPricingSummary;
  status_eligible_for_verified_review: boolean;
  verified_purchase: boolean;
  eligibility_reason: string;
}

// ---------- Campus Finds ----------
export type FindStatus = "pending" | "published";
export type FindSort = "latest" | "price_low_to_high" | "rating_high_to_low" | "most_helpful" | "trending";
export interface CampusFindResponse {
  id: Uuid;
  restaurant_id: string;
  restaurant_name: string | null;
  dish_name: string;
  quantity: number | null;
  is_veg: boolean | null;
  rating: number;
  review: string;
  status: FindStatus;
  verified_purchase: boolean;
  verified_purchase_count: number;
  required_purchase_count: number;
  repeat_purchase_verified: boolean;
  verification_method: string | null;
  data_source: string;
  item_price_paise: number | null;
  order_total_paise: number | null;
  discount_paise: number | null;
  price_note?: string;
  attribution?: string;
  is_mine: boolean;
  helpful_count?: number;
  is_helpful_by_me?: boolean;
  published_at: IsoDateTime | null;
  created_at: IsoDateTime;
  updated_at: IsoDateTime;
}
export interface CampusFindOwnerResponse extends CampusFindResponse {
  verification_reason: string | null;
  verification_message: string | null;
  verified_at: IsoDateTime | null;
  last_verification_at: IsoDateTime | null;
}
export interface CampusFindActionResponse extends CampusFindOwnerResponse {
  message: string;
}
export interface CampusFindFeedResponse {
  items: CampusFindResponse[];
  total: number;
  limit: number;
  offset: number;
  sort: FindSort;
}
export interface CampusFindMineResponse {
  items: CampusFindOwnerResponse[];
  count: number;
}
export interface CampusFindCreate {
  order_ref: string;
  item_id?: string | null;
  dish_name?: string | null;
  rating: number;
  review: string;
  share_confirmed: boolean;
}
export interface CampusFindUpdate {
  rating?: number | null;
  review?: string | null;
}
export interface HelpfulVoteResponse {
  helpful_count: number;
  is_helpful_by_me: boolean;
}
export interface FindFilters {
  query?: string;
  max_price_paise?: number;
  min_rating?: number;
  sort: FindSort;
}

// ---------- pickup points & Campus Drops ----------
export interface PickupPointResponse {
  id: Uuid;
  name: string;
  description: string | null;
  latitude: number;
  longitude: number;
  is_active: boolean;
  location_note?: string;
  created_at: IsoDateTime;
}
export interface PickupPointListResponse {
  items: PickupPointResponse[];
  count: number;
}
export type DropStatus = "open" | "locked" | "closed_empty" | "cancelled";
export type RestaurantSource = "demo" | "operator_configured" | "swiggy_live";
export interface DropPickupPoint {
  id: Uuid;
  name: string;
  description: string | null;
  latitude: number;
  longitude: number;
}
export interface CampusDropResponse {
  id: Uuid;
  title: string;
  restaurant_id: string;
  restaurant_name: string;
  restaurant_source: RestaurantSource;
  pickup_point: DropPickupPoint;
  booking_cutoff: IsoDateTime;
  pickup_start: IsoDateTime;
  pickup_end: IsoDateTime;
  timezone: string;
  booking_cutoff_local: IsoDateTime;
  pickup_start_local: IsoDateTime;
  pickup_end_local: IsoDateTime;
  participant_count: number;
  target_participants: number;
  target_reached: boolean;
  capacity: number;
  remaining_capacity: number;
  status: DropStatus;
  status_message: string;
  booking_open: boolean;
  is_joined_by_me: boolean;
  can_join: boolean;
  cancellation_reason: string | null;
  locked_at: IsoDateTime | null;
  estimated_delivery_fee_paise: number;
  finalized_basket_count: number | null;
  is_simulated?: boolean;
  simulation_notice?: string;
  target_note?: string;
  delivery_fee_note?: string;
}
export interface CampusDropActionResponse extends CampusDropResponse {
  message: string;
}
export interface CampusDropListResponse {
  items: CampusDropResponse[];
  total: number;
  limit: number;
  offset: number;
}
export interface CampusDropMineResponse {
  items: CampusDropResponse[];
  count: number;
}
export interface CampusDropCreate {
  title: string;
  pickup_point_id: Uuid;
  restaurant_id: string;
  restaurant_name: string;
  booking_cutoff: string;
  pickup_start: string;
  pickup_end: string;
  target_participants: number;
  capacity: number;
  estimated_delivery_fee_paise?: number | null;
}
export interface CampusDropCancel {
  reason: string;
}
export interface DropFilters {
  status?: DropStatus;
  pickup_point_id?: Uuid;
}

// ---------- simulated menu & basket ----------
export interface DropMenuItem {
  id: Uuid;
  campus_drop_id: Uuid;
  name: string;
  description: string | null;
  price_paise: number;
  is_veg: boolean | null;
  is_available: boolean;
  data_source: "demo" | "operator_simulated";
  provider_item_id: string | null;
  is_verified_swiggy_price?: boolean;
  price_note?: string;
}
export interface MenuListResponse {
  campus_drop_id: Uuid;
  restaurant_name: string;
  items: DropMenuItem[];
  count: number;
  price_note?: string;
}
export interface MenuItemCreate {
  name: string;
  description?: string | null;
  price_paise: number;
  is_veg?: boolean | null;
  is_available?: boolean;
  provider_item_id?: string | null;
}
export interface BasketItemRequest {
  menu_item_id: Uuid;
  quantity: number;
}
export interface BasketReplaceRequest {
  items: BasketItemRequest[];
}
export interface BasketItemResponse {
  menu_item_id: Uuid;
  item_name: string;
  quantity: number;
  unit_price_paise: number;
  line_total_paise: number;
}
export type BasketStatus = "not_created" | "draft" | "confirmed" | "finalized";
export type EstimateStatus = "none" | "provisional" | "finalized";
export interface BasketResponse {
  campus_drop_id: Uuid;
  status: BasketStatus;
  items: BasketItemResponse[];
  item_count: number;
  food_subtotal_paise: number;
  estimated_delivery_share_paise: number | null;
  estimated_total_paise: number | null;
  estimate_status: EstimateStatus;
  confirmed_participant_count: number;
  group_delivery_fee_paise: number;
  is_joined: boolean;
  included_in_delivery_split: boolean;
  can_edit: boolean;
  confirmed_at: IsoDateTime | null;
  finalized_at: IsoDateTime | null;
  message: string;
  is_simulated?: boolean;
  simulation_notice?: string;
  charges_note?: string;
}

/** Backend limits, copied from the request schemas, so forms validate the same way. */
export const LIMITS = {
  passwordMin: 15,
  passwordMax: 128,
  fullNameMax: 100,
  reviewMax: 500,
  cancelReasonMin: 10,
  cancelReasonMax: 300,
  basketQuantityMax: 10,
  basketLinesMax: 20,
  dropTitleMax: 120,
  restaurantIdMax: 100,
  restaurantNameMax: 200,
  menuNameMax: 120,
  menuDescriptionMax: 300,
  menuPricePaiseMax: 1_000_000,
  deliveryFeePaiseMax: 100_000,
  ordersLimitMax: 15,
} as const;
