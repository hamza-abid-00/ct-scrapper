import { apiClient } from "./client";
import type {
  AlertInput,
  AsinMarketplace,
  CronSchedule,
  Paginated,
  PriceAlert,
  PriceAlertLog,
  Product,
  ProductDetail,
  ProductFilters,
  SavedFilter,
  ScrapeJob,
  Store,
} from "./types";

const cleanFilters = (filters: ProductFilters & {
  page?: number;
  page_size?: number;
  sort_by?: string;
  sort_dir?: string;
}) => {
  const out: Record<string, unknown> = {};
  Object.entries(filters).forEach(([k, v]) => {
    if (v === undefined || v === null || v === "") return;
    if (Array.isArray(v) && v.length === 0) return;
    out[k] = v;
  });
  return out;
};

// ---------- Products ----------
export const productsApi = {
  list: async (params: ProductFilters & {
    page?: number;
    page_size?: number;
    sort_by?: string;
    sort_dir?: string;
  }): Promise<Paginated<Product>> => {
    const { data } = await apiClient.get("/api/products", { params: cleanFilters(params) });
    return data;
  },
  detail: async (id: number): Promise<ProductDetail> => {
    const { data } = await apiClient.get(`/api/products/${id}`);
    return data;
  },
  categories: async (): Promise<string[]> => {
    const { data } = await apiClient.get("/api/products/categories");
    return data;
  },
  brands: async (): Promise<string[]> => {
    const { data } = await apiClient.get("/api/products/brands");
    return data;
  },
  updateAsin: async (
    id: number,
    marketplace: AsinMarketplace,
    asin: string | null,
  ) => {
    const { data } = await apiClient.patch(`/api/products/${id}/asin`, {
      marketplace,
      asin,
    });
    return data;
  },
  hide: async (id: number, reason?: string) => {
    const { data } = await apiClient.post(`/api/products/${id}/hide`, { reason });
    return data;
  },
  unhide: async (id: number) => {
    const { data } = await apiClient.post(`/api/products/${id}/unhide`, {});
    return data;
  },
  bulkHide: async (productIds: number[], reason?: string) => {
    const { data } = await apiClient.post("/api/products/bulk-hide", {
      product_ids: productIds,
      reason,
    });
    return data;
  },
  listHidden: async (page = 1, page_size = 50): Promise<Paginated<Product>> => {
    const { data } = await apiClient.get("/api/products/hidden", {
      params: { page, page_size },
    });
    return data;
  },
};

// ---------- Stores ----------
export const storesApi = {
  list: async (): Promise<Store[]> => {
    const { data } = await apiClient.get("/api/stores");
    return data;
  },
};

// ---------- Saved Filters ----------
export const filtersApi = {
  list: async (): Promise<SavedFilter[]> => {
    const { data } = await apiClient.get("/api/filters");
    return data;
  },
  create: async (payload: Omit<SavedFilter, "id" | "created_at" | "updated_at">) => {
    const { data } = await apiClient.post("/api/filters", payload);
    return data as SavedFilter;
  },
  update: async (id: number, payload: Partial<SavedFilter>) => {
    const { data } = await apiClient.put(`/api/filters/${id}`, payload);
    return data as SavedFilter;
  },
  remove: async (id: number) => {
    await apiClient.delete(`/api/filters/${id}`);
  },
  setDefault: async (id: number) => {
    const { data } = await apiClient.patch(`/api/filters/${id}/default`);
    return data as SavedFilter;
  },
};

// ---------- Scraper ----------
export const scraperApi = {
  trigger: async (notes?: string) => {
    const { data } = await apiClient.post("/api/scraper/run", { notes });
    return data;
  },
  listJobs: async (page = 1, page_size = 20): Promise<Paginated<ScrapeJob>> => {
    const { data } = await apiClient.get("/api/scraper/jobs", { params: { page, page_size } });
    return data;
  },
  getJob: async (id: number): Promise<ScrapeJob> => {
    const { data } = await apiClient.get(`/api/scraper/jobs/${id}`);
    return data;
  },
  cancelJob: async (id: number): Promise<ScrapeJob> => {
    const { data } = await apiClient.post(`/api/scraper/jobs/${id}/cancel`);
    return data;
  },
};

// ---------- Cron ----------
export const cronApi = {
  list: async (): Promise<CronSchedule[]> => {
    const { data } = await apiClient.get("/api/cron");
    return data;
  },
  create: async (payload: Partial<CronSchedule>) => {
    const { data } = await apiClient.post("/api/cron", payload);
    return data as CronSchedule;
  },
  update: async (id: number, payload: Partial<CronSchedule>) => {
    const { data } = await apiClient.put(`/api/cron/${id}`, payload);
    return data as CronSchedule;
  },
  remove: async (id: number) => {
    await apiClient.delete(`/api/cron/${id}`);
  },
  toggle: async (id: number) => {
    const { data } = await apiClient.patch(`/api/cron/${id}/toggle`);
    return data as CronSchedule;
  },
  runNow: async (id: number) => {
    const { data } = await apiClient.post(`/api/cron/${id}/run`);
    return data as { job_id: number; task_id: string; status: string };
  },
};

// ---------- Alerts ----------
export const alertsApi = {
  list: async (): Promise<PriceAlert[]> => {
    const { data } = await apiClient.get("/api/alerts");
    return data;
  },
  create: async (payload: AlertInput) => {
    const { data } = await apiClient.post("/api/alerts", payload);
    return data as PriceAlert;
  },
  update: async (id: number, payload: Partial<AlertInput>) => {
    const { data } = await apiClient.put(`/api/alerts/${id}`, payload);
    return data as PriceAlert;
  },
  remove: async (id: number) => {
    await apiClient.delete(`/api/alerts/${id}`);
  },
  logs: async (id: number): Promise<PriceAlertLog[]> => {
    const { data } = await apiClient.get(`/api/alerts/${id}/logs`);
    return data;
  },
  evaluate: async () => {
    const { data } = await apiClient.post("/api/alerts/evaluate");
    return data as { message: string };
  },
};
