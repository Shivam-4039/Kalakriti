import React from 'react';
import { Tabs } from 'expo-router';
import { Home, Package, User } from 'lucide-react-native';
import { colors, layout, typography } from '../../theme';
import { useTranslation } from '../../hooks/useTranslation';

export default function TabsLayout() {
    const { t } = useTranslation();

    return (
        <Tabs
            screenOptions={{
                headerShown: false,
                tabBarActiveTintColor: colors.primary,
                tabBarInactiveTintColor: colors.textSecondary,
                tabBarStyle: {
                    backgroundColor: colors.surface,
                    borderTopColor: colors.border,
                    borderTopWidth: 1,
                    height: 70,
                    paddingBottom: layout.spacing.xs + 2,
                    paddingTop: layout.spacing.xs,
                },
                tabBarLabelStyle: {
                    fontSize: typography.sizes.caption,
                    fontWeight: '700',
                },
            }}
        >
            <Tabs.Screen
                name="index"
                options={{
                    title: t('homeTab'),
                    tabBarIcon: ({ color, size }) => <Home size={size || 26} color={color} />,
                }}
            />
            <Tabs.Screen
                name="catalog"
                options={{
                    title: t('catalogTab'),
                    tabBarIcon: ({ color, size }) => <Package size={size || 26} color={color} />,
                }}
            />
            <Tabs.Screen
                name="profile"
                options={{
                    title: t('profileTab'),
                    tabBarIcon: ({ color, size }) => <User size={size || 26} color={color} />,
                }}
            />
        </Tabs>
    );
}