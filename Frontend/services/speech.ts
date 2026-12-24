import { api } from './api';
import { playBase64Audio, stopAudioPlayback } from './audio';
import { DEFAULT_LANGUAGE_CODE } from '../constants/languages';
import * as Speech from 'expo-speech';
import { Platform } from 'react-native';

interface SynthesizeResponse {
    audio_base64: string;
    content_type: string;
    language_code: string;
}

const localeByLanguage: Record<string, string> = {
    hi: 'hi-IN',
    mr: 'mr-IN',
    gu: 'gu-IN',
    bn: 'bn-IN',
    ta: 'ta-IN',
    te: 'te-IN',
    kn: 'kn-IN',
    en: 'en-IN',
};

let activeSpeechId = 0;

const selectVoice = async (languageCode: string) => {
    const requestedLocale = localeByLanguage[languageCode] || 'hi-IN';
    try {
        const voices = await Speech.getAvailableVoicesAsync();
        if (!voices.length) {
            return { language: requestedLocale };
        }
        const requestedBase = requestedLocale.split('-')[0].toLowerCase();
        const voice =
            voices.find((item) => item.language.toLowerCase() === requestedLocale.toLowerCase()) ||
            voices.find((item) => item.language.split('-')[0].toLowerCase() === requestedBase) ||
            voices.find((item) => item.language.toLowerCase() === 'en-in') ||
            voices.find((item) => item.language.toLowerCase() === 'hi-in') ||
            voices[0];
        return {
            language: voice?.language || requestedLocale,
            voice: voice?.identifier,
        };
    } catch {
        return { language: Platform.OS === 'web' ? 'en-US' : requestedLocale };
    }
};

type LocalSpeechOutcome = 'done' | 'stopped' | 'error';

export const speakText = async (
    text: string,
    languageCode: string = DEFAULT_LANGUAGE_CODE,
    onFinish?: () => void
): Promise<boolean> => {
    const speechId = ++activeSpeechId;
    try {
        if (!text || text.trim().length === 0) {
            return false;
        }

        await stopSpeechInternal();
        if (speechId !== activeSpeechId) return false;

        const voiceOptions = await selectVoice(languageCode);
        if (speechId !== activeSpeechId) return false;

        const outcome = await new Promise<LocalSpeechOutcome>((resolve) => {
            let settled = false;
            let timeout: ReturnType<typeof setTimeout>;
            const finish = (result: LocalSpeechOutcome) => {
                if (settled) return;
                settled = true;
                clearTimeout(timeout);
                if (result === 'done' && speechId === activeSpeechId) {
                    onFinish?.();
                }
                resolve(result);
            };
            timeout = setTimeout(() => finish('error'), 60_000);
            Speech.speak(text, {
                ...voiceOptions,
                onDone: () => finish('done'),
                onStopped: () => finish('stopped'),
                onError: () => finish('error'),
            });
        });
        if (outcome === 'done') return true;
        // Do not trigger backend TTS when speech was intentionally stopped or superseded.
        if (outcome === 'stopped' || speechId !== activeSpeechId) return false;
    } catch (error) {
        console.warn('[SpeechService] On-device speech failed; trying backend TTS:', error);
    }

    if (speechId !== activeSpeechId) return false;

    try {
        const response = await api.post<SynthesizeResponse>('/voice/synthesize', {
            text,
            language_code: languageCode,
        });
        if (speechId !== activeSpeechId || !response.data.audio_base64) return false;
        return await playBase64Audio(
            response.data.audio_base64,
            onFinish,
            response.data.content_type
        );
    } catch (error) {
        console.error('[SpeechService] Failed to synthesize or play text:', error);
        return false;
    }
};

const stopSpeechInternal = async (): Promise<void> => {
    try {
        await Speech.stop();
    } catch (error) {
        console.warn('[SpeechService] Could not stop on-device speech:', error);
    }
    await stopAudioPlayback();
};

/**
 * Stop any active TTS audio playback
 */
export const stopSpeech = async (): Promise<void> => {
    activeSpeechId += 1;
    await stopSpeechInternal();
};

export interface TranscriptionResponse {
    transcript: string;
    language_code: string;
}

export const transcribeAudio = async (
    audioUri: string,
    languageCode: string
): Promise<string> => {
    const formData = new FormData();
    if (Platform.OS === 'web') {
        const response = await fetch(audioUri);
        if (!response.ok) throw new Error('Could not read the recorded audio.');
        const audioBlob = await response.blob();
        if (audioBlob.size < 100) throw new Error('The audio recording is empty or too short.');
        const mimeType = audioBlob.type.toLowerCase().split(';')[0].trim() || 'audio/webm';
        const extension = mimeType.split('/')[1] || 'webm';
        formData.append('audio_file', audioBlob, `recording.${extension}`);
    } else {
        const rawName = audioUri.split('/').pop()?.split('?')[0] || '';
        const filename = rawName || 'recording.m4a';
        const lower = filename.toLowerCase();
        const type = lower.endsWith('.m4a') || lower.endsWith('.mp4')
            ? 'audio/mp4'
            : lower.endsWith('.webm')
                ? 'audio/webm'
                : 'audio/wav';
        formData.append('audio_file', {
            uri: audioUri,
            name: filename,
            type,
        } as unknown as Blob);
    }
    formData.append('language_code', languageCode);
    const response = await api.post<TranscriptionResponse>('/voice/transcribe', formData, {
        timeout: 60000,
    });
    const transcript = response.data.transcript.trim();
    if (!transcript) throw new Error('No speech was detected. Please try again.');
    return transcript;
};