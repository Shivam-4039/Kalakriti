import React, { useEffect, useState } from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { WifiOff, Wifi } from 'lucide-react-native';
import { colors, layout, typography } from '../theme';
import { useOfflineStore } from '../stores/offlineStore';
import { useTranslation } from '../hooks/useTranslation';

export const NetworkBanner: React.FC = () => {
    const { t } = useTranslation();
    const isOffline = useOfflineStore((state) => state.isOffline);
    const pendingCount = useOfflineStore((state) => state.pendingCount);
    const [showReconnected, setShowReconnected] = useState<boolean>(false);
    const [wasOffline, setWasOffline] = useState<boolean>(false);

    useEffect(() => {
        if (isOffline) {
            setWasOffline(true);
        } else if (wasOffline) {
            setShowReconnected(true);
            const timer = setTimeout(() => {
                setShowReconnected(false);
                setWasOffline(false);
            }, 3000);
            return () => clearTimeout(timer);
        }
    }, [isOffline, wasOffline]);

    if (!isOffline && !showReconnected) return null;

    return (
        <View
            style={[
                styles.banner,
                { backgroundColor: isOffline ? colors.error : colors.success },
            ]}
        >
            {isOffline ? (
                <>
                    <WifiOff size={18} color="#FFFFFF" style={styles.icon} />
                    <Text style={styles.text}>
                        {t('networkOffline')}
                        {pendingCount > 0 ? ` • ${t('savedSuffix', { count: pendingCount })}` : ''}
                    </Text>
                </>
            ) : (
                <>
                    <Wifi size={18} color="#FFFFFF" style={styles.icon} />
                    <Text style={styles.text}>{t('networkConnected')}</Text>
                </>
            )}
        </View>
    );
};

const styles = StyleSheet.create({
    banner: {
        flexDirection: 'row',
        alignItems: 'center',
        justifyContent: 'center',
        paddingVertical: layout.spacing.xs + 2,
        paddingHorizontal: layout.spacing.md,
    },
    icon: {
        marginRight: layout.spacing.xs,
    },
    text: {
        color: '#FFFFFF',
        fontSize: typography.sizes.caption,
        fontWeight: '700',
    },
});