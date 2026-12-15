import React, { useState } from 'react';
import {
    View,
    Text,
    StyleSheet,
    SafeAreaView,
    ScrollView,
    TextInput,
    Alert,
} from 'react-native';
import { useRouter } from 'expo-router';
import { User, LogOut, Check, ShieldCheck } from 'lucide-react-native';
import { colors, layout, typography } from '../../theme';
import { BigButton } from '../../components/BigButton';
import { SpeakOnMount } from '../../components/SpeakOnMount';
import { FloatingMicHelp } from '../../components/FloatingMicHelp';
import {
    SUPPORTED_LANGUAGES,
    Language,
    LanguageCode,
} from '../../constants/languages';
import { LanguageChip } from '../../components/LanguageChip';
import { NetworkBanner } from '../../components/NetworkBanner';
import { useAuthStore } from '../../stores/authStore';
import { useLanguageStore } from '../../stores/languageStore';
import { useTranslation } from '../../hooks/useTranslation';

export default function ProfileScreen() {
    const router = useRouter();
    const { artisan, updateProfile, logout, isLoading } = useAuthStore();
    const languageCode = useLanguageStore((state) => state.languageCode);
    const setLanguage = useLanguageStore((state) => state.setLanguage);
    const { t } = useTranslation();

    const [name, setName] = useState<string>(artisan?.name || '');
    const [craftType, setCraftType] = useState<string>(artisan?.craft_type || '');
    const [selectedLang, setSelectedLang] = useState<LanguageCode>(languageCode);

    const handleSave = async () => {
        const success = await updateProfile({
            name,
            craft_type: craftType,
            language_code: selectedLang,
        });

        if (success) {
            Alert.alert(t('publishSuccess'), t('profileSaved'));
        } else {
            Alert.alert(t('errorTitle'), t('profileSaveFailure'));
        }
    };

    const handleLogout = () => {
        Alert.alert(
            t('logout'),
            t('logoutConfirmation'),
            [
                { text: t('cancel'), style: 'cancel' },
                {
                    text: t('logout'),
                    style: 'destructive',
                    onPress: async () => {
                        await logout();
                        router.replace('/');
                    },
                },
            ]
        );
    };

    return (
        <SafeAreaView style={styles.safeArea}>
            <NetworkBanner />
            <SpeakOnMount text={`${t('profileTab')}. ${t('language')}.`} />

            <ScrollView contentContainerStyle={styles.container}>
                <View style={styles.header}>
                    <View style={styles.avatar}>
                        <User size={48} color={colors.primary} />
                    </View>
                    <Text style={styles.phoneText}>{artisan?.phone_number}</Text>
                </View>

                {/* Free Assurance Banner */}
                <View style={styles.freeBanner}>
                    <ShieldCheck size={24} color={colors.success} />
                    <Text style={styles.freeBannerText}>
                        {t('profileFree')}
                    </Text>
                </View>

                {/* Profile Form */}
                <View style={styles.formGroup}>
                    <Text style={styles.label}>{t('name')}</Text>
                    <TextInput
                        style={styles.input}
                        value={name}
                        onChangeText={setName}
                        placeholder={t('namePlaceholder')}
                    />
                </View>

                <View style={styles.formGroup}>
                    <Text style={styles.label}>{t('craftType')}</Text>
                    <TextInput
                        style={styles.input}
                        value={craftType}
                        onChangeText={setCraftType}
                        placeholder={t('craftPlaceholder')}
                    />
                </View>

                {/* Language Selection */}
                <Text style={styles.sectionTitle}>{t('language')}</Text>
                <View style={styles.langGrid}>
                    {SUPPORTED_LANGUAGES.map((lang: Language) => (
                        <LanguageChip
                            key={lang.code}
                            language={lang}
                            isSelected={selectedLang === lang.code}
                            onSelect={(selected) => {
                                setSelectedLang(selected.code);
                                void setLanguage(selected.code);
                            }}
                        />
                    ))}
                </View>

                <BigButton
                    title={t('saveProfile')}
                    icon={Check}
                    size="large"
                    loading={isLoading}
                    onPress={handleSave}
                />

                <View style={styles.logoutWrapper}>
                    <BigButton
                        title={t('logout')}
                        icon={LogOut}
                        variant="danger"
                        onPress={handleLogout}
                    />
                </View>
            </ScrollView>

            <FloatingMicHelp helpText={`${t('language')} ${t('saveProfile')}`} />
        </SafeAreaView>
    );
}

const styles = StyleSheet.create({
    safeArea: {
        flex: 1,
        backgroundColor: colors.background,
    },
    container: {
        padding: layout.spacing.lg,
        paddingBottom: 120,
    },
    header: {
        alignItems: 'center',
        marginVertical: layout.spacing.md,
    },
    avatar: {
        width: 80,
        height: 80,
        borderRadius: layout.borderRadius.full,
        backgroundColor: colors.primarySoft,
        alignItems: 'center',
        justifyContent: 'center',
        marginBottom: layout.spacing.sm,
    },
    phoneText: {
        fontSize: typography.sizes.sectionTitle,
        fontWeight: '800',
        color: colors.textPrimary,
    },
    freeBanner: {
        flexDirection: 'row',
        alignItems: 'center',
        backgroundColor: colors.successSoft,
        padding: layout.spacing.md,
        borderRadius: layout.borderRadius.md,
        marginBottom: layout.spacing.lg,
    },
    freeBannerText: {
        fontSize: typography.sizes.body,
        fontWeight: '700',
        color: colors.success,
        marginLeft: layout.spacing.sm,
        flex: 1,
    },
    formGroup: {
        marginBottom: layout.spacing.md,
    },
    label: {
        fontSize: typography.sizes.body,
        fontWeight: '700',
        color: colors.textPrimary,
        marginBottom: layout.spacing.xs,
    },
    input: {
        backgroundColor: colors.surface,
        borderWidth: 1,
        borderColor: colors.border,
        borderRadius: layout.borderRadius.md,
        paddingHorizontal: layout.spacing.md,
        height: layout.touchTarget.standard,
        fontSize: typography.sizes.body,
        color: colors.textPrimary,
    },
    sectionTitle: {
        fontSize: typography.sizes.sectionTitle,
        fontWeight: '800',
        color: colors.textPrimary,
        marginTop: layout.spacing.md,
        marginBottom: layout.spacing.sm,
    },
    langGrid: {
        flexDirection: 'row',
        flexWrap: 'wrap',
        justifyContent: 'space-between',
        marginBottom: layout.spacing.lg,
    },
    logoutWrapper: {
        marginTop: layout.spacing.xl,
    },
});