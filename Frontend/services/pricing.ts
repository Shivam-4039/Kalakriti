import { api } from './api';
import { Platform } from 'react-native';
import { compressImage } from './camera';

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
  latest_observation_at: string | null;
  live_data: boolean;
}

export interface ComparablePriceLink {
  title: string;
  url: string;
  source: string;
  price_inr: number | null;
}

export interface MarketPriceReference {
  median_price_inr: number | null;
  range_min_inr: number | null;
  range_max_inr: number | null;
  comparable_links: ComparablePriceLink[];
  message: string | null;
}

export interface ImagePriceAnalysis {
  status: 'live' | 'partial' | 'fallback';
  message: string;
  missing_env: string[];
  detected_product: { name: string; craft: string; material: string } | null;
  gi_match: { gi_tag_name: string | null; state_origin: string | null; confidence: number } | null;
  wholesale_reference: MarketPriceReference;
  retail_reference: MarketPriceReference;
  labour_hours: number | null;
  material_cost_inr: number | null;
  labour_floor_inr: number;
  minimum_cost_floor_inr: number;
  fallback_estimate_inr: number;
  recommended_fair_price_inr: number;
  market_data_cached: boolean;
  last_updated: string;
}

const extensionForImageMime = (mimeType: string): string => {
  if (mimeType === 'image/png') return 'png';
  if (mimeType === 'image/webp') return 'webp';
  return 'jpg';
};

export const analyzeAndPriceProduct = async (input: {
  imageUri: string;
  description: string;
  labourHours?: number;
  materialCost?: number;
}): Promise<ImagePriceAnalysis> => {
  const compressedUri = await compressImage(input.imageUri);
  const formData = new FormData();
  if (Platform.OS === 'web') {
    const imageResponse = await fetch(compressedUri);
    if (!imageResponse.ok) throw new Error('Could not read the selected product image.');
    const imageBlob = await imageResponse.blob();
    if (imageBlob.size === 0) throw new Error('The selected product image is empty.');
    const blobMime = imageBlob.type.toLowerCase().split(';')[0].trim();
    const safeMime =
      blobMime === 'image/png' || blobMime === 'image/webp' || blobMime === 'image/jpeg'
        ? blobMime
        : 'image/jpeg';
    formData.append('image', imageBlob, `product-image.${extensionForImageMime(safeMime)}`);
  } else {
    const rawName = compressedUri.split('/').pop()?.split('?')[0] || '';
    const isSafeName = /\.(jpe?g|png|webp)$/i.test(rawName);
    const filename = isSafeName ? rawName : 'product-image.jpg';
    const lower = filename.toLowerCase();
    const mimeType = lower.endsWith('.png')
      ? 'image/png'
      : lower.endsWith('.webp')
        ? 'image/webp'
        : 'image/jpeg';
    formData.append('image', {
      uri: compressedUri,
      name: filename,
      type: mimeType,
    } as unknown as Blob);
  }
  formData.append('description', input.description);
  if (input.labourHours !== undefined) {
    formData.append('labour_hours', String(input.labourHours));
  }
  if (input.materialCost !== undefined) {
    formData.append('material_cost', String(input.materialCost));
  }
  const response = await api.post<ImagePriceAnalysis>(
    '/analyze-and-price',
    formData,
    { timeout: 90000 }
  );
  return response.data;
};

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
