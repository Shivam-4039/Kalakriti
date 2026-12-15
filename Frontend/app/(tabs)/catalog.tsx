import React, { useCallback, useState } from 'react';
import {
    View,
    Text,
    StyleSheet,
    SafeAreaView,
    FlatList,
    RefreshControl,
    Modal,
    TouchableOpacity,
    Alert,
} from 'react-native';
import { useFocusEffect } from 'expo-router';
import QRCode from 'react-native-qrcode-svg';
import { Package, X, Plus } from 'lucide-react-native';
import { colors, layout, typography } from '../../theme';
import { ProductCard, Product } from '../../components/ProductCard';
import { SpeakOnMount } from '../../components/SpeakOnMount';
import { FloatingMicHelp } from '../../components/FloatingMicHelp';
import { BigButton } from '../../components/BigButton';
import { NetworkBanner } from '../../components/NetworkBanner';
import { api } from '../../services/api';
import { useRouter } from 'expo-router';
import { useTranslation } from '../../hooks/useTranslation';
import { useAuthStore } from '../../stores/authStore';

export default function CatalogScreen() {
    const router = useRouter();
    const { t } = useTranslation();
    const [products, setProducts] = useState<Product[]>([]);
    const [isLoading, setIsLoading] = useState<boolean>(true);
    const [catalogError, setCatalogError] = useState<'auth' | 'load' | null>(null);
    const [activeQrPayload, setActiveQrPayload] = useState<{ id: string; title: string; url: string } | null>(null);
    const [unlistProductId, setUnlistProductId] = useState<string | null>(null);
    const [unlistDialog, setUnlistDialog] = useState<'confirm' | 'success' | 'error' | 'auth' | null>(null);
    const [isUnlisting, setIsUnlisting] = useState<boolean>(false);

    const fetchProducts = useCallback(async () => {
        try {
            setIsLoading(true);
            setCatalogError(null);
            const [activeResponse, unlistedResponse] = await Promise.all([
                api.get<{ items: Product[] }>('/products?limit=100'),
                api.get<{ items: Product[] }>('/products?limit=100&is_active=false'),
            ]);
            setProducts([
                ...(activeResponse.data.items || []),
                ...(unlistedResponse.data.items || []),
            ]);
        } catch (error) {
            console.error('[CatalogScreen] Failed to fetch products:', error);
            const errorMessage = error instanceof Error ? error.message : String(error);
            const requiresAuth = /auth|credential|token/i.test(errorMessage);
            setCatalogError(requiresAuth ? 'auth' : 'load');
            if (requiresAuth) {
                await useAuthStore.getState().logout();
            }
        } finally {
            setIsLoading(false);
        }
    }, []);

    useFocusEffect(
        useCallback(() => {
            fetchProducts();
        }, [fetchProducts])
    );

    const handlePublishOndc = async (productId: string) => {
        try {
            await api.post(`/ondc/publish/${productId}`);
            Alert.alert(t('publishSuccess'), t('successSubtitle'));
            fetchProducts();
        } catch {
            Alert.alert(t('errorTitle'), t('publishFailure'));
        }
    };

    const handleUnlistOndc = (productId: string) => {
        setUnlistProductId(productId);
        setUnlistDialog('confirm');
    };

    const confirmUnlistOndc = async () => {
        if (!unlistProductId || isUnlisting) return;

        try {
            setIsUnlisting(true);
            await api.post(`/ondc/unpublish/${unlistProductId}`);
            setProducts((current) =>
                current.map((product) =>
                    product.id === unlistProductId
                        ? { ...product, ondc_status: 'unlisted' }
                        : product
                )
            );
            await fetchProducts();
            setUnlistDialog('success');
        } catch (error) {
            console.error('[CatalogScreen] Failed to unlist product:', error);
            const errorMessage = error instanceof Error ? error.message : String(error);
            const requiresAuth = /not authenticated|unauthorized|token/i.test(errorMessage);
            if (requiresAuth) {
                await useAuthStore.getState().logout();
            }
            setUnlistDialog(requiresAuth ? 'auth' : 'error');
        } finally {
            setIsUnlisting(false);
        }
    };

    const closeUnlistDialog = () => {
        if (isUnlisting) return;
        setUnlistDialog(null);
        setUnlistProductId(null);
    };

    const handleShowQR = async (product: Product) => {
        try {
            const response = await api.get<{ qr_payload?: string; link_url?: string }>(`/qr/product/${product.id}/link`);
            const linkUrl = response.data.link_url || `https://kalakriti.app/qr/${product.id}`;
            setActiveQrPayload({ id: product.id, title: product.title, url: linkUrl });
        } catch {
            // Fallback QR link formatting
            setActiveQrPayload({
                id: product.id,
                title: product.title,
                url: `https://kalakriti.app/qr/${product.id}`,
            });
        }
    };

    const handleDeleteProduct = (productId: string) => {
        Alert.alert(
            t('deleteTitle'),
            t('deleteConfirmation'),
            [
                { text: t('cancel'), style: 'cancel' },
                {
                    text: t('confirmDelete'),
                    style: 'destructive',
                    onPress: async () => {
                        try {
                            await api.delete(`/products/${productId}`);
                            fetchProducts();
                        } catch {
                            Alert.alert(t('errorTitle'), t('deleteFailure'));
                        }
                    },
                },
            ]
        );
    };

    return (
        <SafeAreaView style={styles.safeArea}>
            <NetworkBanner />
            <SpeakOnMount text={t('catalogTitle')} />

            <View style={styles.header}>
                <Text style={styles.title}>{t('catalogTitle')}</Text>
            </View>

            <FlatList
                data={products}
                keyExtractor={(item) => item.id}
                contentContainerStyle={styles.listContainer}
                refreshControl={
                    <RefreshControl refreshing={isLoading} onRefresh={fetchProducts} />
                }
                renderItem={({ item }) => (
                    <ProductCard
                        product={item}
                        onPress={() => { }}
                        onPublish={() => handlePublishOndc(item.id)}
                        onUnlist={() => handleUnlistOndc(item.id)}
                        onShowQR={() => handleShowQR(item)}
                        onDelete={() => handleDeleteProduct(item.id)}
                    />
                )}
                ListEmptyComponent={
                    !isLoading ? (
                        <View style={styles.emptyContainer}>
                            {catalogError ? (
                                <>
                                    <Text style={styles.emptyTitle}>
                                        {catalogError === 'auth'
                                            ? t('catalogAuthRequired')
                                            : t('catalogLoadFailure')}
                                    </Text>
                                    <BigButton
                                        title={catalogError === 'auth' ? t('loginTitle') : t('retry')}
                                        onPress={() =>
                                            catalogError === 'auth'
                                                ? router.push({
                                                    pathname: '/(auth)/login',
                                                    params: { returnTo: '/catalog' },
                                                })
                                                : fetchProducts()
                                        }
                                    />
                                </>
                            ) : (
                                <>
                                    <Package size={64} color={colors.textSecondary} />
                                    <Text style={styles.emptyTitle}>{t('emptyCatalog')}</Text>
                                    <Text style={styles.emptySubtitle}>
                                        {t('emptyCatalogDescription')}
                                    </Text>
                                    <BigButton
                                        title={t('addProduct')}
                                        icon={Plus}
                                        onPress={() => router.push('/listing/voice')}
                                    />
                                </>
                            )}
                        </View>
                    ) : null
                }
            />

            {/* QR Phygital Bridge Modal */}
            <Modal
                visible={Boolean(activeQrPayload)}
                transparent
                animationType="fade"
                onRequestClose={() => setActiveQrPayload(null)}
            >
                <View style={styles.modalOverlay}>
                    <View style={styles.modalContent}>
                        <TouchableOpacity
                            style={styles.closeBtn}
                            onPress={() => setActiveQrPayload(null)}
                        >
                            <X size={28} color={colors.textPrimary} />
                        </TouchableOpacity>

                        <Text style={styles.qrTitle}>{activeQrPayload?.title}</Text>
                        <Text style={styles.qrSubtitle}>{t('qrBuyer')}</Text>

                        <View style={styles.qrWrapper}>
                            {activeQrPayload?.url && (
                                <QRCode value={activeQrPayload.url} size={200} />
                            )}
                        </View>

                        <BigButton
                            title={t('close')}
                            variant="outline"
                            onPress={() => setActiveQrPayload(null)}
                        />
                    </View>
                </View>
            </Modal>

            <Modal
                visible={unlistDialog !== null}
                transparent
                animationType="fade"
                onRequestClose={closeUnlistDialog}
            >
                <View style={styles.modalOverlay}>
                    <View style={styles.modalContent}>
                        <Text style={styles.qrTitle}>
                            {unlistDialog === 'confirm'
                                ? t('unlistTitle')
                                : unlistDialog === 'success'
                                    ? t('publishSuccess')
                                    : unlistDialog === 'auth'
                                        ? t('loginTitle')
                                        : t('errorTitle')}
                        </Text>
                        <Text style={styles.unlistMessage}>
                            {unlistDialog === 'confirm'
                                ? t('unlistConfirmation')
                                : unlistDialog === 'success'
                                    ? t('unlistSuccess')
                                    : unlistDialog === 'auth'
                                        ? t('unlistAuthRequired')
                                        : t('unlistFailure')}
                        </Text>

                        {unlistDialog === 'confirm' ? (
                            <View style={styles.dialogActions}>
                                <BigButton
                                    title={t('unlistFromOndc')}
                                    variant="danger"
                                    loading={isUnlisting}
                                    onPress={confirmUnlistOndc}
                                />
                                <BigButton
                                    title={t('cancel')}
                                    variant="outline"
                                    disabled={isUnlisting}
                                    onPress={closeUnlistDialog}
                                />
                            </View>
                        ) : unlistDialog === 'auth' ? (
                            <View style={styles.dialogActions}>
                                <BigButton
                                    title={t('loginTitle')}
                                    onPress={() => {
                                        closeUnlistDialog();
                                        router.push({
                                            pathname: '/(auth)/login',
                                            params: { returnTo: '/catalog' },
                                        });
                                    }}
                                />
                                <BigButton
                                    title={t('close')}
                                    variant="outline"
                                    onPress={closeUnlistDialog}
                                />
                            </View>
                        ) : (
                            <BigButton
                                title={t('close')}
                                variant="outline"
                                onPress={closeUnlistDialog}
                            />
                        )}
                    </View>
                </View>
            </Modal>

            <FloatingMicHelp helpText={t('emptyCatalogDescription')} />
        </SafeAreaView>
    );
}

const styles = StyleSheet.create({
    safeArea: {
        flex: 1,
        backgroundColor: colors.background,
    },
    header: {
        padding: layout.spacing.lg,
        backgroundColor: colors.surface,
        borderBottomWidth: 1,
        borderBottomColor: colors.border,
    },
    title: {
        fontSize: typography.sizes.screenTitle,
        fontWeight: '800',
        color: colors.textPrimary,
    },
    listContainer: {
        padding: layout.spacing.lg,
        paddingBottom: 100,
    },
    emptyContainer: {
        alignItems: 'center',
        justifyContent: 'center',
        paddingVertical: layout.spacing.xl,
    },
    emptyTitle: {
        fontSize: typography.sizes.sectionTitle,
        fontWeight: '700',
        color: colors.textPrimary,
        marginTop: layout.spacing.md,
    },
    emptySubtitle: {
        fontSize: typography.sizes.body,
        color: colors.textSecondary,
        textAlign: 'center',
        marginVertical: layout.spacing.sm,
        marginBottom: layout.spacing.lg,
    },
    modalOverlay: {
        flex: 1,
        backgroundColor: 'rgba(0,0,0,0.6)',
        justifyContent: 'center',
        alignItems: 'center',
        padding: layout.spacing.lg,
    },
    modalContent: {
        backgroundColor: colors.surface,
        borderRadius: layout.borderRadius.lg,
        padding: layout.spacing.lg,
        width: '100%',
        alignItems: 'center',
    },
    closeBtn: {
        alignSelf: 'flex-end',
        padding: layout.spacing.xs,
    },
    qrTitle: {
        fontSize: typography.sizes.sectionTitle,
        fontWeight: '800',
        color: colors.textPrimary,
        textAlign: 'center',
    },
    qrSubtitle: {
        fontSize: typography.sizes.caption,
        color: colors.textSecondary,
        textAlign: 'center',
        marginBottom: layout.spacing.lg,
    },
    unlistMessage: {
        fontSize: typography.sizes.body,
        color: colors.textSecondary,
        textAlign: 'center',
        marginVertical: layout.spacing.lg,
    },
    dialogActions: {
        width: '100%',
    },
    qrWrapper: {
        padding: layout.spacing.lg,
        backgroundColor: '#FFFFFF',
        borderRadius: layout.borderRadius.md,
        borderWidth: 1,
        borderColor: colors.border,
        marginBottom: layout.spacing.lg,
    },
});