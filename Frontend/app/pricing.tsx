import React, { useCallback, useEffect, useState } from 'react';
import {
    ActivityIndicator,
    Pressable,
    ScrollView,
    StyleSheet,
    Text,
    TextInput,
    View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import { colors, layout, typography } from '../theme';
import {
    estimateSareePrice,
    fetchSareePricingOptions,
    type SareePricingEstimate,
    type SareePricingOptions,
} from '../services/pricing';

const formatInr = (value: number) =>
    `₹${new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(value)}`;

const errorText = (error: unknown) =>
    error instanceof Error ? error.message : 'The pricing service could not be reached.';

export default function PricingScreen() {
    const router = useRouter();
    const [options, setOptions] = useState<SareePricingOptions | null>(null);
    const [estimate, setEstimate] = useState<SareePricingEstimate | null>(null);
    const [craftStyle, setCraftStyle] = useState('');
    const [material, setMaterial] = useState('');
    const [labourHours, setLabourHours] = useState('');
    const [isLoadingOptions, setIsLoadingOptions] = useState(true);
    const [isEstimating, setIsEstimating] = useState(false);
    const [optionsError, setOptionsError] = useState('');
    const [estimateError, setEstimateError] = useState('');

    const loadOptions = useCallback(async () => {
        setIsLoadingOptions(true);
        setOptionsError('');
        try {
            const result = await fetchSareePricingOptions();
            setOptions(result);
            setCraftStyle((current) =>
                result.craft_styles.includes(current)
                    ? current
                    : result.default_craft_style
            );
            setMaterial((current) =>
                result.materials.includes(current)
                    ? current
                    : result.default_material
            );
        } catch (error) {
            setOptionsError(errorText(error));
        } finally {
            setIsLoadingOptions(false);
        }
    }, []);

    useEffect(() => {
        void loadOptions();
    }, [loadOptions]);

    useEffect(() => {
        if (!options || !craftStyle || !material) return;

        const parsedLabourHours =
            labourHours.trim() === '' ? null : Number(labourHours);
        if (
            parsedLabourHours !== null &&
            (!Number.isFinite(parsedLabourHours) || parsedLabourHours < 0)
        ) {
            setEstimateError('Enter a valid non-negative number of labour hours.');
            return;
        }

        let isCurrent = true;
        setIsEstimating(true);
        setEstimateError('');
        void estimateSareePrice({
            craft_style: craftStyle,
            material,
            labour_hours: parsedLabourHours,
        })
            .then((result) => {
                if (isCurrent) setEstimate(result);
            })
            .catch((error: unknown) => {
                if (isCurrent) setEstimateError(errorText(error));
            })
            .finally(() => {
                if (isCurrent) setIsEstimating(false);
            });

        return () => {
            isCurrent = false;
        };
    }, [options, craftStyle, material, labourHours]);

    return (
        <SafeAreaView style={styles.safeArea}>
            <ScrollView
                contentContainerStyle={styles.scrollContent}
                keyboardShouldPersistTaps="handled"
            >
                <View style={styles.page}>
                    <Pressable
                        accessibilityRole="button"
                        onPress={() => router.replace('/(tabs)')}
                        style={styles.backLink}
                    >
                        <Text style={styles.backText}>Back to Kalakriti</Text>
                    </Pressable>
                    <View style={styles.hero}>
                        <Text style={styles.brand}>KALAKRITI</Text>
                        <Text style={styles.title}>Saree fair-price reference</Text>
                        <Text style={styles.subtitle}>
                            One screen, connected end to end: Frontend → FastAPI →
                            Kalakriti AI median estimator.
                        </Text>
                        <Text style={styles.source}>
                            Cached IndiaMART wholesale listings · per finished saree
                        </Text>
                    </View>

                    {optionsError ? (
                        <View style={styles.errorCard}>
                            <Text style={styles.errorText}>{optionsError}</Text>
                            <Pressable
                                accessibilityRole="button"
                                onPress={() => void loadOptions()}
                                style={styles.retryButton}
                            >
                                <Text style={styles.retryText}>Retry connection</Text>
                            </Pressable>
                        </View>
                    ) : null}

                    {isLoadingOptions ? (
                        <View style={styles.loading}>
                            <ActivityIndicator size="large" color={colors.primary} />
                            <Text style={styles.bodyText}>Connecting to pricing service…</Text>
                        </View>
                    ) : null}

                    {options ? (
                        <>
                            <View style={styles.card}>
                                <Text style={styles.sectionTitle}>1. Saree details</Text>
                                <Text style={styles.label}>Craft style</Text>
                                <ScrollView
                                    horizontal
                                    showsHorizontalScrollIndicator={false}
                                    contentContainerStyle={styles.choiceRow}
                                >
                                    {options.craft_styles.map((value) => (
                                        <Pressable
                                            accessibilityRole="button"
                                            accessibilityState={{ selected: craftStyle === value }}
                                            key={value}
                                            onPress={() => setCraftStyle(value)}
                                            style={[
                                                styles.choice,
                                                craftStyle === value && styles.choiceSelected,
                                            ]}
                                        >
                                            <Text
                                                style={[
                                                    styles.choiceText,
                                                    craftStyle === value && styles.choiceTextSelected,
                                                ]}
                                            >
                                                {value}
                                            </Text>
                                        </Pressable>
                                    ))}
                                </ScrollView>

                                <Text style={styles.label}>Material</Text>
                                <View style={styles.choiceRowWrap}>
                                    {options.materials.map((value) => (
                                        <Pressable
                                            accessibilityRole="button"
                                            accessibilityState={{ selected: material === value }}
                                            key={value}
                                            onPress={() => setMaterial(value)}
                                            style={[
                                                styles.choice,
                                                material === value && styles.choiceSelected,
                                            ]}
                                        >
                                            <Text
                                                style={[
                                                    styles.choiceText,
                                                    material === value && styles.choiceTextSelected,
                                                ]}
                                            >
                                                {value.replaceAll('_', ' ')}
                                            </Text>
                                        </Pressable>
                                    ))}
                                </View>

                                <Text style={styles.label}>Labour hours for one piece</Text>
                                <TextInput
                                    accessibilityLabel="Labour hours for one piece"
                                    keyboardType="decimal-pad"
                                    onChangeText={setLabourHours}
                                    placeholder="Optional"
                                    placeholderTextColor={colors.textSecondary}
                                    style={styles.input}
                                    value={labourHours}
                                />
                                <Text style={styles.helper}>
                                    Labour is a floor check only, not a model feature.
                                    Rate: {formatInr(options.labour_rate_inr_per_hour)}/hour.
                                </Text>
                            </View>

                            {estimateError ? (
                                <View style={styles.errorCard}>
                                    <Text style={styles.errorText}>{estimateError}</Text>
                                </View>
                            ) : null}

                            {isEstimating && !estimate ? (
                                <View style={styles.loading}>
                                    <ActivityIndicator color={colors.primary} />
                                    <Text style={styles.bodyText}>Calculating reference…</Text>
                                </View>
                            ) : null}

                            {estimate ? (
                                <>
                                    <View style={styles.resultCard}>
                                        <View style={styles.resultHeader}>
                                            <Text style={styles.sectionTitle}>2. Market reference</Text>
                                            {isEstimating ? (
                                                <ActivityIndicator color={colors.primary} />
                                            ) : null}
                                        </View>
                                        <Text style={styles.estimate}>
                                            {formatInr(estimate.estimated_price_inr)}
                                            <Text style={styles.perPiece}> / piece</Text>
                                        </Text>
                                        <Text style={styles.range}>
                                            Typical range: {formatInr(estimate.price_min_inr)} –{' '}
                                            {formatInr(estimate.price_max_inr)}
                                        </Text>
                                        <Text style={styles.bodyText}>
                                            {estimate.similar_listings} similar listing
                                            {estimate.similar_listings === 1 ? '' : 's'} ·{' '}
                                            {estimate.matched_group}
                                        </Text>
                                        <Text style={styles.helper}>{estimate.source_label}</Text>
                                    </View>

                                    <View style={styles.card}>
                                        <Text style={styles.sectionTitle}>3. Checks and model quality</Text>
                                        <Text style={styles.bodyText}>
                                            GI evidence: {estimate.gi_tagged_listings > 0
                                                ? `${estimate.gi_tagged_listings} tagged listing(s)`
                                                : 'no tagged listing found'}
                                            {estimate.gi_states.length > 0
                                                ? ` · associated state(s): ${estimate.gi_states.join(', ')}`
                                                : ''}
                                        </Text>
                                        {estimate.labour_floor_inr !== null ? (
                                            <Text
                                                style={[
                                                    styles.bodyText,
                                                    estimate.below_labour_floor
                                                        ? styles.errorText
                                                        : styles.positiveText,
                                                ]}
                                            >
                                                Labour-only floor: {formatInr(estimate.labour_floor_inr)}
                                                {estimate.below_labour_floor
                                                    ? ' · reference is below the floor'
                                                    : ' · reference meets the floor'}
                                            </Text>
                                        ) : (
                                            <Text style={styles.bodyText}>
                                                Enter labour hours for a labour-only floor check.
                                            </Text>
                                        )}
                                        <View style={styles.metricRow}>
                                            <Metric
                                                label="Group median MAE"
                                                value={formatInr(estimate.group_median_mae_inr)}
                                            />
                                            <Metric
                                                label="Group MAPE"
                                                value={`${estimate.group_median_mape_pct.toFixed(1)}%`}
                                            />
                                            <Metric
                                                label="Global median MAE"
                                                value={formatInr(estimate.global_median_mae_inr)}
                                            />
                                        </View>
                                        {estimate.low_data_warning ? (
                                            <Text style={styles.warning}>
                                                Only {estimate.dataset_rows} cleaned listings are
                                                available; results are a rough guide.
                                            </Text>
                                        ) : null}
                                    </View>
                                </>
                            ) : null}

                            <Text style={styles.disclaimer}>
                                Wholesale market reference only—not retail or MRP, a live quote,
                                or a guaranteed fair price. Festival effects are not included.
                            </Text>
                        </>
                    ) : null}
                </View>
            </ScrollView>
        </SafeAreaView>
    );
}

function Metric({ label, value }: { label: string; value: string }) {
    return (
        <View style={styles.metric}>
            <Text style={styles.metricValue}>{value}</Text>
            <Text style={styles.metricLabel}>{label}</Text>
        </View>
    );
}

const styles = StyleSheet.create({
    safeArea: {
        flex: 1,
        backgroundColor: colors.background,
    },
    scrollContent: {
        padding: layout.spacing.md,
    },
    page: {
        width: '100%',
        maxWidth: 900,
        alignSelf: 'center',
        gap: layout.spacing.md,
        paddingBottom: layout.spacing.xl,
    },
    backLink: {
        alignSelf: 'flex-start',
        paddingVertical: layout.spacing.xs,
    },
    backText: {
        color: colors.primary,
        fontSize: typography.sizes.body,
        fontWeight: '700',
    },
    hero: {
        backgroundColor: colors.primary,
        borderRadius: layout.borderRadius.lg,
        padding: layout.spacing.lg,
        gap: layout.spacing.xs,
    },
    brand: {
        color: colors.accentSoft,
        fontSize: typography.sizes.caption,
        fontWeight: '800',
        letterSpacing: 2,
    },
    title: {
        color: '#FFFFFF',
        fontSize: typography.sizes.screenTitle,
        fontWeight: '800',
    },
    subtitle: {
        color: '#FFFFFF',
        fontSize: typography.sizes.body,
    },
    source: {
        color: colors.accentSoft,
        fontSize: typography.sizes.caption,
        fontWeight: '700',
        marginTop: layout.spacing.xs,
    },
    card: {
        backgroundColor: colors.surface,
        borderColor: colors.border,
        borderRadius: layout.borderRadius.md,
        borderWidth: 1,
        padding: layout.spacing.md,
        gap: layout.spacing.sm,
    },
    resultCard: {
        backgroundColor: colors.accentSoft,
        borderColor: colors.accent,
        borderRadius: layout.borderRadius.md,
        borderWidth: 1,
        padding: layout.spacing.md,
        gap: layout.spacing.xs,
    },
    resultHeader: {
        flexDirection: 'row',
        justifyContent: 'space-between',
        alignItems: 'center',
    },
    sectionTitle: {
        color: colors.textPrimary,
        fontSize: typography.sizes.sectionTitle,
        fontWeight: '800',
    },
    label: {
        color: colors.textPrimary,
        fontSize: typography.sizes.body,
        fontWeight: '700',
        marginTop: layout.spacing.xs,
    },
    choiceRow: {
        gap: layout.spacing.xs,
        paddingVertical: layout.spacing.xs,
    },
    choiceRowWrap: {
        flexDirection: 'row',
        flexWrap: 'wrap',
        gap: layout.spacing.xs,
    },
    choice: {
        backgroundColor: colors.background,
        borderColor: colors.border,
        borderRadius: layout.borderRadius.full,
        borderWidth: 1,
        paddingHorizontal: layout.spacing.md,
        paddingVertical: layout.spacing.xs,
    },
    choiceSelected: {
        backgroundColor: colors.primary,
        borderColor: colors.primary,
    },
    choiceText: {
        color: colors.textPrimary,
        fontSize: typography.sizes.caption,
        fontWeight: '700',
    },
    choiceTextSelected: {
        color: '#FFFFFF',
    },
    input: {
        backgroundColor: colors.background,
        borderColor: colors.border,
        borderRadius: layout.borderRadius.sm,
        borderWidth: 1,
        color: colors.textPrimary,
        fontSize: typography.sizes.body,
        minHeight: 48,
        paddingHorizontal: layout.spacing.md,
    },
    helper: {
        color: colors.textSecondary,
        fontSize: typography.sizes.caption,
    },
    estimate: {
        color: colors.primary,
        fontSize: typography.sizes.heroTitle,
        fontWeight: '900',
    },
    perPiece: {
        fontSize: typography.sizes.body,
        fontWeight: '600',
    },
    range: {
        color: colors.textPrimary,
        fontSize: typography.sizes.sectionTitle,
        fontWeight: '700',
    },
    bodyText: {
        color: colors.textPrimary,
        fontSize: typography.sizes.body,
        lineHeight: 24,
    },
    metricRow: {
        flexDirection: 'row',
        flexWrap: 'wrap',
        gap: layout.spacing.sm,
        marginTop: layout.spacing.xs,
    },
    metric: {
        backgroundColor: colors.background,
        borderRadius: layout.borderRadius.sm,
        flexGrow: 1,
        minWidth: 130,
        padding: layout.spacing.sm,
    },
    metricValue: {
        color: colors.primary,
        fontSize: typography.sizes.sectionTitle,
        fontWeight: '800',
    },
    metricLabel: {
        color: colors.textSecondary,
        fontSize: typography.sizes.caption,
    },
    warning: {
        color: colors.error,
        fontSize: typography.sizes.body,
        fontWeight: '700',
        marginTop: layout.spacing.sm,
    },
    positiveText: {
        color: colors.success,
        fontWeight: '700',
    },
    disclaimer: {
        color: colors.textSecondary,
        fontSize: typography.sizes.caption,
        lineHeight: 20,
        paddingHorizontal: layout.spacing.xs,
    },
    loading: {
        alignItems: 'center',
        gap: layout.spacing.sm,
        padding: layout.spacing.lg,
    },
    errorCard: {
        backgroundColor: colors.surface,
        borderColor: colors.error,
        borderRadius: layout.borderRadius.md,
        borderWidth: 1,
        gap: layout.spacing.sm,
        padding: layout.spacing.md,
    },
    errorText: {
        color: colors.error,
        fontSize: typography.sizes.body,
        fontWeight: '700',
    },
    retryButton: {
        alignSelf: 'flex-start',
        backgroundColor: colors.primary,
        borderRadius: layout.borderRadius.sm,
        paddingHorizontal: layout.spacing.md,
        paddingVertical: layout.spacing.sm,
    },
    retryText: {
        color: '#FFFFFF',
        fontSize: typography.sizes.body,
        fontWeight: '700',
    },
});
