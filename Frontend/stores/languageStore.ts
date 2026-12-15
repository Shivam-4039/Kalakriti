import { create } from 'zustand';
import * as SecureStore from 'expo-secure-store';
import { Platform } from 'react-native';
import {
  DEFAULT_LANGUAGE_CODE,
  type LanguageCode,
  SUPPORTED_LANGUAGES,
} from '../constants/languages';

const LANGUAGE_KEY = 'kalakriti_language_code';

interface LanguageState {
  languageCode: LanguageCode;
  isLoaded: boolean;
  loadLanguage: (fallbackLanguage?: string) => Promise<void>;
  setLanguage: (languageCode: LanguageCode) => Promise<void>;
}

const isLanguageCode = (value: string | null): value is LanguageCode =>
  Boolean(value && SUPPORTED_LANGUAGES.some((language) => language.code === value));

const getInitialLanguage = (): LanguageCode => {
  if (Platform.OS === 'web' && typeof localStorage !== 'undefined') {
    try {
      const savedLanguage = localStorage.getItem(LANGUAGE_KEY);
      if (isLanguageCode(savedLanguage)) return savedLanguage;
    } catch (error) {
      console.error('[LanguageStore] Failed to read browser language preference:', error);
    }
  }
  return DEFAULT_LANGUAGE_CODE;
};

export const useLanguageStore = create<LanguageState>((set) => ({
  languageCode: getInitialLanguage(),
  isLoaded: Platform.OS === 'web',

  loadLanguage: async (fallbackLanguage) => {
    const fallback = fallbackLanguage ?? null;
    try {
      const savedLanguage =
        Platform.OS === 'web'
          ? localStorage.getItem(LANGUAGE_KEY)
          : await SecureStore.getItemAsync(LANGUAGE_KEY);

      if (isLanguageCode(savedLanguage)) {
        set({ languageCode: savedLanguage });
      } else if (isLanguageCode(fallback)) {
        set({ languageCode: fallback });
      }
    } catch (error) {
      console.error('[LanguageStore] Failed to load language preference:', error);
      if (isLanguageCode(fallback)) {
        set({ languageCode: fallback });
      }
    } finally {
      set({ isLoaded: true });
    }
  },

  setLanguage: async (languageCode) => {
    set({ languageCode });
    try {
      if (Platform.OS === 'web') {
        localStorage.setItem(LANGUAGE_KEY, languageCode);
      } else {
        await SecureStore.setItemAsync(LANGUAGE_KEY, languageCode);
      }
    } catch (error) {
      console.error('[LanguageStore] Failed to save language preference:', error);
    }
  },
}));
