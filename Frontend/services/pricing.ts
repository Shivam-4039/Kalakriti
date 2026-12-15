import { api } from './api';

export interface SareePricingOptions {
  craft_styles: string[];
  materials: string[];
  default_craft_style: string;
  default_material: string;
  dataset_rows: number;
  min_rows_recommended: number;
  low_data_warning: boolean;
  labour_rate_inr_per_hour: number;
  selected_method: string;
  group_median_mae_inr: number;
  group_median_mape_pct: number;
  global_median_mae_inr: number;
  global_median_mape_pct: number;
  source_label: string;
}

export interface SareePricingEstimateRequest {
  craft_style: string;
  material: string;
  labour_hours?: number | null;
}

export interface SareePricingEstimate {
  estimated_price_inr: number;
  price_min_inr: number;
  price_max_inr: number;
  similar_listings: number;
  matched_group: string;
  selected_method: string;
  dataset_rows: number;
  low_data_warning: boolean;
  gi_tagged_listings: number;
  gi_states: string[];
  labour_hours: number | null;
  labour_floor_inr: number | null;
  below_labour_floor: boolean | null;
  labour_rate_inr_per_hour: number;
  group_median_mae_inr: number;
  group_median_mape_pct: number;
  global_median_mae_inr: number;
  global_median_mape_pct: number;
  source_label: string;
}

export const fetchSareePricingOptions = async (): Promise<SareePricingOptions> => {
  const response = await api.get<SareePricingOptions>('/pricing/saree/options');
  return response.data;
};

export const estimateSareePrice = async (
  request: SareePricingEstimateRequest
): Promise<SareePricingEstimate> => {
  const response = await api.post<SareePricingEstimate>(
    '/pricing/saree/estimate',
    request
  );
  return response.data;
};
