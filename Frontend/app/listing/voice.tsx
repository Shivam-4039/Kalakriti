import React, { useState } from 'react';
import {
    View,
    Text,
    StyleSheet,
    SafeAreaView,
    TouchableOpacity,
    TextInput,
} from 'react-native';
import { useRouter } from 'expo-router';
import { ArrowLeft, ArrowRight, CornerDownLeft } from 'lucide-react-native';
import { colors, layout, typography } from '../../theme';
import { VoiceButton } from '../../components/VoiceButton';
import { StepIndicator } from '../../components/StepIndicator';
import { SpeakOnMount } from '../../components/SpeakOnMount';
import { FloatingMicHelp } from '../../components/FloatingMicHelp';
import { ErrorSpeaker } from '../../components/ErrorSpeaker';
import { BigButton } from '../../components/BigButton';
import { NetworkBanner } from '../../components/NetworkBanner';
import { startRecording, stopRecording } from '../../services/audio';
import { useListingStore } from '../../stores/listingStore';
import { useLanguageStore } from '../../stores/languageStore';
import { useTranslation } from '../../hooks/useTranslation';

export default function VoiceListingScreen() {
    const router = useRouter();
    const langCode = useLanguageStore((state) => state.languageCode);
    const { t } = useTranslation();

    const {
        processVoiceInput,
        processTextInput,
        isProcessingVoice,
    } = useListingStore();
    const [isRecording, setIsRecording] = useState<boolean>(false);
    const [errorMessage, setErrorMessage] = useState<string>('');
    const [typedDescription, setTypedDescription] = useState<string>('');

    const handleMicToggle = async () => {
        setErrorMessage('');
        if (isRecording) {
            const uri = await stopRecording();
            setIsRecording(false);

            if (uri) {
                const success = await processVoiceInput(uri, langCode);
                if (success) {
                    router.push('/listing/photo');
                } else {
                    const voiceError = useListingStore.getState().voiceError || '';
                    const authFailed = /auth|credential|token/i.test(voiceError);
                    setErrorMessage(authFailed ? t('authRequired') : t('voiceError'));
                }
            } else {
                setErrorMessage(t('recordingError'));
            }
        } else {
            try {
                await startRecording();
                setIsRecording(true);
            } catch (error) {
                console.error('[VoiceListingScreen] Failed to start recording:', error);
                setErrorMessage(
                    error instanceof Error &&
                        error.message === 'Microphone permission not granted.'
                        ? t('microphonePermission')
                        : t('recordingError')
                );
            }
        }
    };

    const handleTextContinue = async () => {
        setErrorMessage('');
        if (isProcessingVoice) return;
        if (isRecording) {
            await stopRecording();
            setIsRecording(false);
        }
        if (!processTextInput(typedDescription)) {
            setErrorMessage(t('textRequired'));
            return;
        }
        router.push('/listing/photo');
    };

    return (
        <SafeAreaView style={styles.safeArea}>
            <NetworkBanner />
            <StepIndicator currentStep={1} />
            <SpeakOnMount text={`${t('voiceTitle')}. ${t('voiceExample')}`} />

            <View style={styles.container}>
                <TouchableOpacity
                    onPress={() => router.back()}
                    style={styles.backButton}
                >
                    <ArrowLeft size={28} color={colors.textPrimary} />
                </TouchableOpacity>

                <View style={styles.content}>
                    <Text style={styles.title}>{t('voiceTitle')}</Text>
                    <Text style={styles.subtitle}>
                        {t('voiceExample')}
                    </Text>

                    {errorMessage ? <ErrorSpeaker message={errorMessage} /> : null}

                    <VoiceButton
                        isListening={isRecording}
                        isProcessing={isProcessingVoice}
                        onPress={handleMicToggle}
                    />

                    <Text style={styles.textOptionTitle}>{t('textOptionTitle')}</Text>
                    <View style={styles.textInputContainer}>
                        <TextInput
                            style={styles.textInput}
                            value={typedDescription}
                            onChangeText={setTypedDescription}
                            placeholder={t('textOptionPlaceholder')}
                            placeholderTextColor={colors.textSecondary}
                            editable={!isRecording && !isProcessingVoice}
                            multiline
                            textAlignVertical="top"
                            maxLength={2000}
                            accessibilityLabel={t('textOptionTitle')}
                        />
                        <TouchableOpacity
                            style={styles.submitTextButton}
                            onPress={handleTextContinue}
                            disabled={isProcessingVoice}
                            accessibilityRole="button"
                            accessibilityLabel={t('continueWithText')}
                        >
                            <CornerDownLeft size={22} color={colors.primary} />
                        </TouchableOpacity>
                    </View>
                </View>

                {/* Manual Skip Fallback */}
                <View style={styles.footer}>
                    <BigButton
                        title={t('nextPhoto')}
                        icon={ArrowRight}
                        variant="outline"
                        onPress={() => router.push('/listing/photo')}
                    />
                </View>
            </View>

            <FloatingMicHelp helpText={`${t('voiceTitle')}. ${t('voiceExample')}`} />
        </SafeAreaView>
    );
}

const styles = StyleSheet.create({
    safeArea: {
        flex: 1,
        backgroundColor: colors.background,
    },
    container: {
        flex: 1,
        padding: layout.spacing.lg,
        justifyContent: 'space-between',
    },
    backButton: {
        padding: layout.spacing.xs,
    },
    content: {
        alignItems: 'center',
        justifyContent: 'center',
        flex: 1,
    },
    title: {
        fontSize: typography.sizes.screenTitle,
        fontWeight: '800',
        color: colors.textPrimary,
        textAlign: 'center',
    },
    subtitle: {
        fontSize: typography.sizes.body,
        color: colors.textSecondary,
        textAlign: 'center',
        marginVertical: layout.spacing.md,
    },
    textOptionTitle: {
        alignSelf: 'stretch',
        fontSize: typography.sizes.body,
        fontWeight: '700',
        color: colors.textPrimary,
        marginBottom: layout.spacing.xs,
    },
    textInputContainer: {
        alignSelf: 'stretch',
        flexDirection: 'row',
        alignItems: 'flex-end',
        borderWidth: 1,
        borderColor: colors.border,
        borderRadius: layout.borderRadius.md,
        backgroundColor: colors.surface,
        marginBottom: layout.spacing.xs,
    },
    textInput: {
        flex: 1,
        minWidth: 0,
        minHeight: 88,
        maxHeight: 140,
        padding: layout.spacing.md,
        fontSize: typography.sizes.body,
        color: colors.textPrimary,
    },
    submitTextButton: {
        width: 44,
        height: 44,
        alignItems: 'center',
        justifyContent: 'center',
        borderRadius: layout.borderRadius.full,
        backgroundColor: colors.primarySoft,
        margin: layout.spacing.xs,
    },
    footer: {
        marginBottom: layout.spacing.sm,
    },
});