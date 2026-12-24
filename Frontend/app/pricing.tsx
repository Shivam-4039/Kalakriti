import React, { useEffect, useRef, useState } from 'react';
import {
    ActivityIndicator,
    Image,
    Linking,
    Pressable,
    ScrollView,
    StyleSheet,
    Text,
    TextInput,
    View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useRouter } from 'expo-router';
import * as ImagePicker from 'expo-image-picker';
import { Camera, ImagePlus, Mic, Square } from 'lucide-react-native';
import { colors, layout, typography } from '../theme';
import { analyzeAndPriceProduct, type ImagePriceAnalysis, type MarketPriceReference } from '../services/pricing';
import { startRecording, stopRecording } from '../services/audio';
import { transcribeAudio } from '../services/speech';
import { useLanguageStore } from '../stores/languageStore';

const formatInr = (value: number) =>
    `₹${new Intl.NumberFormat('en-IN', { maximumFractionDigits: 0 }).format(value)}`;

const errorText = (error: unknown) =>
    error instanceof Error ? error.message : 'The pricing service could not be reached.';

const openSafeLink = async (value: string) => {
    try {
        const url = new URL(value);
        if (url.protocol !== 'https:' || !url.hostname || url.username || url.password) return;
        await Linking.openURL(url.toString());
    } catch (error) {
        console.error('[PricingScreen] Could not open comparison link:', error);
    }
};

export default function PricingScreen() {
    const router = useRouter();
    const languageCode = useLanguageStore((state) => state.languageCode);
    const [imageUri, setImageUri] = useState('');
    const [description, setDescription] = useState('');
    const [labourHours, setLabourHours] = useState('');
    const [materialCost, setMaterialCost] = useState('');
    const [isRecording, setIsRecording] = useState(false);
    const [isTranscribing, setIsTranscribing] = useState(false);
    const [isAnalyzing, setIsAnalyzing] = useState(false);
    const [errorMessage, setErrorMessage] = useState('');
    const [analysis, setAnalysis] = useState<ImagePriceAnalysis | null>(null);
    const recordingTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
    const mountedRef = useRef(true);

    useEffect(() => () => {
        mountedRef.current = false;
        if (recordingTimer.current) clearTimeout(recordingTimer.current);
        void stopRecording();
    }, []);

    const chooseImage = async (useCamera: boolean) => {
        setErrorMessage('');
        try {
            const permission = useCamera
                ? await ImagePicker.requestCameraPermissionsAsync()
                : await ImagePicker.requestMediaLibraryPermissionsAsync();
            if (!permission.granted) {
                setErrorMessage(useCamera
                    ? 'Camera permission is required to take a product photo.'
                    : 'Photo library permission is required to choose a product image.');
                return;
            }
            const picker = useCamera
                ? await ImagePicker.launchCameraAsync({ mediaTypes: ['images'], quality: 0.8 })
                : await ImagePicker.launchImageLibraryAsync({ mediaTypes: ['images'], quality: 0.8 });
            if (!picker.canceled && picker.assets[0]) {
                setImageUri(picker.assets[0].uri);
                setAnalysis(null);
            }
        } catch (error) {
            setErrorMessage(errorText(error));
        }
    };

    const finishRecordingAndTranscribe = async () => {
        if (recordingTimer.current) clearTimeout(recordingTimer.current);
        recordingTimer.current = null;
        const uri = await stopRecording();
        if (!mountedRef.current) return;
        setIsRecording(false);
        if (!uri) {
            setErrorMessage('No audio was recorded. Please try again.');
            return;
        }
        setIsTranscribing(true);
        try {
            const transcript = await transcribeAudio(uri, languageCode);
            if (mountedRef.current) {
                setDescription((current) => [current.trim(), transcript].filter(Boolean).join(' '));
            }
        } catch (error) {
            if (mountedRef.current) setErrorMessage(errorText(error));
        } finally {
            if (mountedRef.current) setIsTranscribing(false);
        }
    };

    const toggleRecording = async () => {
        setErrorMessage('');
        if (isRecording) {
            await finishRecordingAndTranscribe();
            return;
        }

        try {
            await startRecording();
            if (!mountedRef.current) {
                await stopRecording();
                return;
            }
            setIsRecording(true);
            recordingTimer.current = setTimeout(() => {
                void finishRecordingAndTranscribe();
            }, 60_000);
        } catch (error) {
            if (mountedRef.current) setErrorMessage(errorText(error));
        }
    };

    const submit = async () => {
        setErrorMessage('');
        setAnalysis(null);
        if (!imageUri) {
            setErrorMessage('Choose or take a product photo first.');
            return;
        }
        const hours = labourHours.trim() ? Number(labourHours) : undefined;
        const materials = materialCost.trim() ? Number(materialCost) : undefined;
        if (hours !== undefined && (!Number.isFinite(hours) || hours < 0 || hours > 2000)) {
            setErrorMessage('Enter labour hours between 0 and 2,000.');
            return;
        }
        if (materials !== undefined && (!Number.isFinite(materials) || materials < 0 || materials > 10_000_000)) {
            setErrorMessage('Enter a valid material cost.');
            return;
        }
        setIsAnalyzing(true);
        try {
            const result = await analyzeAndPriceProduct({
                imageUri,
                description: description.trim(),
                labourHours: hours,
                materialCost: materials,
            });
            if (mountedRef.current) setAnalysis(result);
        } catch (error) {
            if (mountedRef.current) setErrorMessage(errorText(error));
        } finally {
            if (mountedRef.current) setIsAnalyzing(false);
        }
    };

    return (
        <SafeAreaView style={styles.safeArea}>
            <ScrollView contentContainerStyle={styles.scrollContent} keyboardShouldPersistTaps="handled">
                <View style={styles.page}>
                    <Pressable accessibilityRole="button" onPress={() => router.replace('/(tabs)')} style={styles.backLink}>
                        <Text style={styles.backText}>Back to Kalakriti</Text>
                    </Pressable>
                    <View style={styles.hero}>
                        <Text style={styles.brand}>KALAKRITI</Text>
                        <Text style={styles.title}>Craft price search</Text>
                        <Text style={styles.subtitle}>
                            Identify a handmade product from a photo and compare live wholesale and retail listings.
                        </Text>
                    </View>

                    <View style={styles.card}>
                        <Text style={styles.sectionTitle}>Product details</Text>
                        <View style={styles.buttonRow}>
                            <ActionButton label="Choose photo" icon={<ImagePlus color={colors.primary} />} onPress={() => void chooseImage(false)} />
                            <ActionButton label="Take photo" icon={<Camera color={colors.primary} />} onPress={() => void chooseImage(true)} />
                        </View>
                        {imageUri ? <Image source={{ uri: imageUri }} style={styles.productImage} /> : null}

                        <Text style={styles.label}>Description (optional)</Text>
                        <TextInput
                            accessibilityLabel="Product description"
                            value={description}
                            onChangeText={setDescription}
                            placeholder="Describe its craft, material, size, or design"
                            placeholderTextColor={colors.textSecondary}
                            style={[styles.input, styles.multilineInput]}
                            multiline
                            maxLength={2000}
                        />
                        <View style={styles.buttonRow}>
                            <ActionButton
                                label={isRecording ? 'Stop recording' : 'Speak description'}
                                icon={isRecording ? <Square color={colors.error} /> : <Mic color={colors.primary} />}
                                onPress={() => void toggleRecording()}
                                disabled={isTranscribing || isAnalyzing}
                            />
                            {isTranscribing ? <ActivityIndicator color={colors.primary} /> : null}
                            {isRecording ? <Text style={styles.warning}>Listening · stops after 60 seconds</Text> : null}
                        </View>

                        <Text style={styles.label}>Labour hours (optional)</Text>
                        <TextInput
                            accessibilityLabel="Labour hours"
                            keyboardType="decimal-pad"
                            value={labourHours}
                            onChangeText={setLabourHours}
                            placeholder="Hours spent on one item"
                            placeholderTextColor={colors.textSecondary}
                            style={styles.input}
                        />
                        <Text style={styles.label}>Material cost in ₹ (optional)</Text>
                        <TextInput
                            accessibilityLabel="Material cost"
                            keyboardType="decimal-pad"
                            value={materialCost}
                            onChangeText={setMaterialCost}
                            placeholder="Materials used for one item"
                            placeholderTextColor={colors.textSecondary}
                            style={styles.input}
                        />
                        <Pressable
                            accessibilityRole="button"
                            onPress={() => void submit()}
                            disabled={isAnalyzing || isTranscribing || isRecording}
                            style={[styles.submitButton, (isAnalyzing || isTranscribing || isRecording) && styles.disabledButton]}
                        >
                            {isAnalyzing ? <ActivityIndicator color="#FFFFFF" /> : null}
                            <Text style={styles.submitText}>{isAnalyzing ? 'Analyzing image and searching…' : 'Analyze and search prices'}</Text>
                        </Pressable>
                    </View>

                    {errorMessage ? <View style={styles.errorCard}><Text style={styles.errorText}>{errorMessage}</Text></View> : null}
                    {analysis ? (
                        <>
                            <View style={styles.resultCard}>
                                <Text style={styles.sectionTitle}>Detected product</Text>
                                <Text style={styles.bodyText}>
                                    {analysis.detected_product
                                        ? `${analysis.detected_product.name} · ${analysis.detected_product.craft} · ${analysis.detected_product.material}`
                                        : 'Image identification is unavailable.'}
                                </Text>
                                <Text style={styles.recommendationLabel}>Recommended fair price</Text>
                                <Text style={styles.recommendation}>{formatInr(analysis.recommended_fair_price_inr)}</Text>
                                <Text style={styles.helper}>
                                    {analysis.message} · updated {new Date(analysis.last_updated).toLocaleString()}
                                </Text>
                            </View>
                            <MarketReference title="Wholesale Reference (IndiaMART / B2B)" reference={analysis.wholesale_reference} />
                            <MarketReference title="Retail Reference (Amazon / others)" reference={analysis.retail_reference} />
                            <View style={styles.card}>
                                {analysis.gi_match ? (
                                    <>
                                        <Text style={styles.sectionTitle}>Possible GI match</Text>
                                        <Text style={styles.bodyText}>
                                            {analysis.gi_match.gi_tag_name || 'No specific GI tag identified'}
                                            {analysis.gi_match.state_origin ? ` · ${analysis.gi_match.state_origin}` : ''}
                                            {' · keyword confidence '}
                                            {Math.round(analysis.gi_match.confidence * 100)}%
                                        </Text>
                                        <Text style={styles.helper}>This is a keyword match, not verification of product origin or certification.</Text>
                                    </>
                                ) : null}
                                <Text style={styles.sectionTitle}>Cost floor</Text>
                                <Text style={styles.bodyText}>Labour floor: {formatInr(analysis.labour_floor_inr)}</Text>
                                <Text style={styles.bodyText}>Labour + material minimum: {formatInr(analysis.minimum_cost_floor_inr)}</Text>
                                {analysis.missing_env.length ? (
                                    <Text style={styles.warning}>Configure on the backend: {analysis.missing_env.join(', ')}</Text>
                                ) : null}
                                <Text style={styles.helper}>Local fallback estimate: {formatInr(analysis.fallback_estimate_inr)}</Text>
                            </View>
                        </>
                    ) : null}
                    <Text style={styles.disclaimer}>
                        Search prices are market references, not guaranteed current quotes. Confirm listing details, quantity, shipping, and fees with the seller.
                    </Text>
                </View>
            </ScrollView>
        </SafeAreaView>
    );
}

function ActionButton({ label, icon, onPress, disabled = false }: {
    label: string;
    icon: React.ReactNode;
    onPress: () => void;
    disabled?: boolean;
}) {
    return (
        <Pressable accessibilityRole="button" disabled={disabled} onPress={onPress} style={styles.actionButton}>
            {icon}
            <Text style={styles.actionText}>{label}</Text>
        </Pressable>
    );
}

function MarketReference({ title, reference }: { title: string; reference: MarketPriceReference }) {
    return (
        <View style={styles.card}>
            <Text style={styles.sectionTitle}>{title}</Text>
            {reference.median_price_inr !== null ? (
                <Text style={styles.marketPrice}>
                    {formatInr(reference.median_price_inr)} median · {formatInr(reference.range_min_inr ?? 0)}–{formatInr(reference.range_max_inr ?? 0)}
                </Text>
            ) : <Text style={styles.bodyText}>{reference.message || 'No comparable prices found.'}</Text>}
            {reference.comparable_links.map((link) => (
                <Pressable key={link.url} accessibilityRole="link" onPress={() => void openSafeLink(link.url)} style={styles.linkRow}>
                    <Text numberOfLines={2} style={styles.linkText}>
                        {link.title}{link.price_inr !== null ? ` · ${formatInr(link.price_inr)}` : ''}
                    </Text>
                </Pressable>
            ))}
        </View>
    );
}

const styles = StyleSheet.create({
    safeArea: { flex: 1, backgroundColor: colors.background },
    scrollContent: { padding: layout.spacing.md },
    page: { width: '100%', maxWidth: 900, alignSelf: 'center', gap: layout.spacing.md, paddingBottom: layout.spacing.xl },
    backLink: { alignSelf: 'flex-start', paddingVertical: layout.spacing.xs },
    backText: { color: colors.primary, fontSize: typography.sizes.body, fontWeight: '700' },
    hero: { backgroundColor: colors.primary, borderRadius: layout.borderRadius.lg, padding: layout.spacing.lg, gap: layout.spacing.xs },
    brand: { color: colors.accentSoft, fontSize: typography.sizes.caption, fontWeight: '800', letterSpacing: 2 },
    title: { color: '#FFFFFF', fontSize: typography.sizes.screenTitle, fontWeight: '800' },
    subtitle: { color: '#FFFFFF', fontSize: typography.sizes.body },
    card: { backgroundColor: colors.surface, borderColor: colors.border, borderRadius: layout.borderRadius.md, borderWidth: 1, padding: layout.spacing.md, gap: layout.spacing.sm },
    resultCard: { backgroundColor: colors.accentSoft, borderColor: colors.accent, borderRadius: layout.borderRadius.md, borderWidth: 1, padding: layout.spacing.md, gap: layout.spacing.xs },
    sectionTitle: { color: colors.textPrimary, fontSize: typography.sizes.sectionTitle, fontWeight: '800' },
    label: { color: colors.textPrimary, fontSize: typography.sizes.body, fontWeight: '700', marginTop: layout.spacing.xs },
    input: { backgroundColor: colors.background, borderColor: colors.border, borderRadius: layout.borderRadius.sm, borderWidth: 1, color: colors.textPrimary, fontSize: typography.sizes.body, minHeight: 48, paddingHorizontal: layout.spacing.md },
    multilineInput: { minHeight: 92, paddingVertical: layout.spacing.sm, textAlignVertical: 'top' },
    buttonRow: { alignItems: 'center', flexDirection: 'row', flexWrap: 'wrap', gap: layout.spacing.sm },
    actionButton: { alignItems: 'center', backgroundColor: colors.background, borderColor: colors.border, borderRadius: layout.borderRadius.sm, borderWidth: 1, flexDirection: 'row', gap: layout.spacing.xs, minHeight: 46, paddingHorizontal: layout.spacing.md },
    actionText: { color: colors.textPrimary, fontSize: typography.sizes.caption, fontWeight: '700' },
    productImage: { borderRadius: layout.borderRadius.md, height: 240, resizeMode: 'contain', width: '100%' },
    submitButton: { alignItems: 'center', backgroundColor: colors.primary, borderRadius: layout.borderRadius.sm, flexDirection: 'row', gap: layout.spacing.sm, justifyContent: 'center', marginTop: layout.spacing.md, minHeight: 52, padding: layout.spacing.md },
    disabledButton: { opacity: 0.65 },
    submitText: { color: '#FFFFFF', fontSize: typography.sizes.body, fontWeight: '800' },
    bodyText: { color: colors.textPrimary, fontSize: typography.sizes.body, lineHeight: 24 },
    helper: { color: colors.textSecondary, fontSize: typography.sizes.caption },
    recommendationLabel: { color: colors.textPrimary, fontSize: typography.sizes.body, fontWeight: '700' },
    recommendation: { color: colors.primary, fontSize: typography.sizes.heroTitle + 8, fontWeight: '900' },
    marketPrice: { color: colors.primary, fontSize: typography.sizes.sectionTitle, fontWeight: '800' },
    linkRow: { borderTopColor: colors.border, borderTopWidth: 1, paddingTop: layout.spacing.sm },
    linkText: { color: colors.primary, fontSize: typography.sizes.body, textDecorationLine: 'underline' },
    warning: { color: colors.error, fontSize: typography.sizes.caption, fontWeight: '700' },
    errorCard: { backgroundColor: colors.surface, borderColor: colors.error, borderRadius: layout.borderRadius.md, borderWidth: 1, padding: layout.spacing.md },
    errorText: { color: colors.error, fontSize: typography.sizes.body, fontWeight: '700' },
    disclaimer: { color: colors.textSecondary, fontSize: typography.sizes.caption, lineHeight: 20, paddingHorizontal: layout.spacing.xs },
});
