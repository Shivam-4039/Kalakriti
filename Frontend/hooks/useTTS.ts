import { useState, useCallback } from 'react';
import { speakText, stopSpeech } from '../services/speech';
import { useLanguageStore } from '../stores/languageStore';

export const useTTS = () => {
  const [isSpeaking, setIsSpeaking] = useState<boolean>(false);
  const userLanguage = useLanguageStore((state) => state.languageCode);

  const speak = useCallback(
    async (text: string, customLanguageCode?: string) => {
      try {
        setIsSpeaking(true);
        const targetLang = customLanguageCode || userLanguage;
        const success = await speakText(text, targetLang, () => {
          setIsSpeaking(false);
        });

        if (!success) {
          setIsSpeaking(false);
        }
        return success;
      } catch (error) {
        console.error('[useTTS] Error invoking speech synthesis:', error);
        setIsSpeaking(false);
        return false;
      }
    },
    [userLanguage]
  );

  const stop = useCallback(async () => {
    await stopSpeech();
    setIsSpeaking(false);
  }, []);

  return { speak, stop, isSpeaking };
};