import React, { useState } from 'react';
import {
    View,
    Text,
    StyleSheet,
    SafeAreaView,
    TextInput,
    TouchableOpacity,
} from 'react-native';
import { useRouter, useLocalSearchParams } from 'expo-router';
import { CheckCircle2, ArrowLeft } from 'lucide-react-native';
import { colors, layout, typography } from '../../theme';
import { BigButton } from '../../components/BigButton';
import { SpeakOnMount } from '../../components/SpeakOnMount';
import { ErrorSpeaker } from '../../components/ErrorSpeaker';
import { useAuthStore } from '../../stores/authStore';
import { useTranslation } from '../../hooks/useTranslation';

export default function OtpScreen() {
    const router = useRouter();
    const params = useLocalSearchParams<{ phone?: string; returnTo?: string }>();
    const phone = params.phone || '';
    const returnToPreview = params.returnTo === '/listing/preview';
    const returnToCatalog = params.returnTo === '/catalog';

    const { verifyOtp, isLoading } = useAuthStore();
    const { t } = useTranslation();
    const [otp, setOtp] = useState<string>('');
    const [errorMessage, setErrorMessage] = useState<string>('');

    const handleVerify = async () => {
        setErrorMessage('');
        if (otp.length !== 6) {
            setErrorMessage(t('invalidOtp'));
            return;
        }

        const success = await verifyOtp(phone, otp);

        if (success) {
            router.replace(
                returnToPreview ? '/listing/preview' : returnToCatalog ? '/catalog' : '/(tabs)'
            );
        } else {
            setErrorMessage(t('otpFailure'));
        }
    };

    return (
        <SafeAreaView style={styles.safeArea}>
            <SpeakOnMount text={`${t('otpTitle')}. ${t('otpSubtitle', { phone })}`} />

            <View style={styles.container}>
                <TouchableOpacity
                    onPress={() => router.back()}
                    style={styles.backButton}
                >
                    <ArrowLeft size={28} color={colors.textPrimary} />
                </TouchableOpacity>

                <View style={styles.header}>
                    <Text style={styles.title}>{t('otpTitle')}</Text>
                    <Text style={styles.subtitle}>
                        {t('otpSubtitle', { phone })}
                    </Text>
                </View>

                {errorMessage ? <ErrorSpeaker message={errorMessage} /> : null}

                <View style={styles.otpContainer}>
                    <TextInput
                        style={styles.otpInput}
                        placeholder="123456"
                        placeholderTextColor={colors.textSecondary}
                        keyboardType="number-pad"
                        maxLength={6}
                        value={otp}
                        onChangeText={setOtp}
                        autoFocus
                    />
                </View>

                <BigButton
                    title={t('verify')}
                    icon={CheckCircle2}
                    size="large"
                    loading={isLoading}
                    onPress={handleVerify}
                />
            </View>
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
        justifyContent: 'center',
    },
    backButton: {
        position: 'absolute',
        top: layout.spacing.lg,
        left: layout.spacing.lg,
        padding: layout.spacing.xs,
    },
    header: {
        marginBottom: layout.spacing.xl,
    },
    title: {
        fontSize: typography.sizes.heroTitle,
        fontWeight: '800',
        color: colors.textPrimary,
    },
    subtitle: {
        fontSize: typography.sizes.bodyLarge,
        color: colors.textSecondary,
        marginTop: layout.spacing.xs,
    },
    otpContainer: {
        backgroundColor: colors.surface,
        borderWidth: 2,
        borderColor: colors.border,
        borderRadius: layout.borderRadius.md,
        height: layout.touchTarget.primary,
        justifyContent: 'center',
        paddingHorizontal: layout.spacing.md,
        marginBottom: layout.spacing.xl,
    },
    otpInput: {
        fontSize: typography.sizes.heroTitle,
        fontWeight: '800',
        letterSpacing: 12,
        textAlign: 'center',
        color: colors.primary,
    },
});