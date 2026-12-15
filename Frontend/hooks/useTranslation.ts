import { useCallback } from 'react';
import { translate, type TranslationKey } from '../constants/translations';
import { useLanguageStore } from '../stores/languageStore';

export const useTranslation = () => {
  const languageCode = useLanguageStore((state) => state.languageCode);
  const t = useCallback(
    (key: TranslationKey, variables?: Record<string, string | number>) =>
      translate(languageCode, key, variables),
    [languageCode]
  );

  return { t, languageCode };
};
