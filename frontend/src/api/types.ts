export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface StoreSummary {
  id: number;
  store_number: string;
  name: string;
  city?: string | null;
  province?: string | null;
}

export interface Store extends StoreSummary {
  address?: string | null;
  postal_code?: string | null;
  latitude?: number | null;
  longitude?: number | null;
}

export interface ProductPrice {
  id: number;
  store: StoreSummary;
  price: string;
  regular_price?: string | null;
  on_sale: boolean;
  in_stock: boolean;
  last_scraped_at?: string | null;
}

export type ProductType = "regular" | "clearance" | "sale";
export type AsinMarketplace = "com" | "ca";

export interface Product {
  id: number;
  sku: string;
  name: string;
  category?: string | null;
  brand?: string | null;
  description?: string | null;
  image_url?: string | null;
  product_url?: string | null;
  asin_com?: string | null;
  asin_ca?: string | null;
  product_type: ProductType;
  is_hidden: boolean;
  created_at: string;
  updated_at: string;
  min_price?: string | null;
  max_price?: string | null;
  store_count: number;
}

export interface ProductDetail extends Product {
  prices: ProductPrice[];
}

export interface ProductFilters {
  search?: string;
  category?: string;
  brand?: string;
  exclude_brands?: string[];
  min_price?: number;
  max_price?: number;
  store_ids?: number[];
  on_sale?: boolean;
  product_type?: ProductType;
  has_asin_com?: boolean;
  has_asin_ca?: boolean;
  include_hidden?: boolean;
  hidden_only?: boolean;
}

export interface SavedFilter {
  id: number;
  name: string;
  filter_config: ProductFilters;
  is_default: boolean;
  description?: string | null;
  created_at: string;
  updated_at: string;
}

export type ScrapeJobStatus =
  | "pending"
  | "running"
  | "success"
  | "partial"
  | "failed"
  | "cancelled";

export interface ScrapeJob {
  id: number;
  status: ScrapeJobStatus;
  trigger: "manual" | "scheduled" | "api";
  triggered_by?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  total_products: number;
  total_stores: number;
  total_prices: number;
  error_count: number;
  error_log?: string | null;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export interface CronSchedule {
  id: number;
  name: string;
  cron_expression: string;
  is_active: boolean;
  description?: string | null;
  last_run_at?: string | null;
  next_run_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PriceAlert {
  id: number;
  product_id: number;
  email: string;
  min_price: string;
  max_price: string;
  is_active: boolean;
  label?: string | null;
  last_triggered_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AlertInput {
  product_id: number;
  email: string;
  min_price: number;
  max_price: number;
  is_active?: boolean;
  label?: string | null;
}

export interface PriceAlertLog {
  id: number;
  alert_id: number;
  store: StoreSummary;
  triggered_price: string;
  sent_at?: string | null;
  delivery_status: string;
  error_message?: string | null;
  created_at: string;
}
