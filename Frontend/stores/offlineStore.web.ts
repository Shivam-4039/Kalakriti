import { create } from 'zustand';
import { api } from '../services/api';

const STORAGE_KEY = 'kalakriti_pending_requests';

export interface OfflineRequest {
  id: number;
  endpoint: string;
  method: 'POST' | 'PUT' | 'DELETE';
  payload: string;
  created_at: string;
}

interface OfflineState {
  isOffline: boolean;
  pendingCount: number;
  isSyncing: boolean;
  setOfflineStatus: (isOffline: boolean) => void;
  initDb: () => void;
  queueRequest: (
    endpoint: string,
    method: 'POST' | 'PUT' | 'DELETE',
    payload: object
  ) => Promise<void>;
  syncPendingRequests: () => Promise<void>;
}

const isOfflineRequest = (value: unknown): value is OfflineRequest => {
  if (typeof value !== 'object' || value === null) return false;
  const request = value as Record<string, unknown>;
  return (
    typeof request.id === 'number' &&
    typeof request.endpoint === 'string' &&
    (request.method === 'POST' ||
      request.method === 'PUT' ||
      request.method === 'DELETE') &&
    typeof request.payload === 'string' &&
    typeof request.created_at === 'string'
  );
};

const readPendingRequests = (): OfflineRequest[] => {
  const stored = localStorage.getItem(STORAGE_KEY);
  if (!stored) return [];

  const parsed: unknown = JSON.parse(stored);
  if (!Array.isArray(parsed) || !parsed.every(isOfflineRequest)) {
    throw new Error('Stored offline requests have an invalid format.');
  }
  return parsed;
};

const savePendingRequests = (requests: OfflineRequest[]) => {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(requests));
};

export const useOfflineStore = create<OfflineState>((set, get) => ({
  isOffline: false,
  pendingCount: 0,
  isSyncing: false,

  setOfflineStatus: (isOffline) => {
    set({ isOffline });
    if (!isOffline) {
      void get().syncPendingRequests();
    }
  },

  initDb: () => {
    try {
      set({ pendingCount: readPendingRequests().length });
    } catch (error) {
      console.error('[OfflineStore] Failed to initialize browser storage:', error);
    }
  },

  queueRequest: async (endpoint, method, payload) => {
    try {
      const requests = readPendingRequests();
      const id = requests.reduce(
        (nextId, request) => Math.max(nextId, request.id + 1),
        Date.now()
      );
      requests.push({
        id,
        endpoint,
        method,
        payload: JSON.stringify(payload),
        created_at: new Date().toISOString(),
      });
      savePendingRequests(requests);
      set({ pendingCount: requests.length });
    } catch (error) {
      console.error('[OfflineStore] Failed to queue offline request:', error);
    }
  },

  syncPendingRequests: async () => {
    if (get().isSyncing || get().isOffline) return;

    set({ isSyncing: true });
    try {
      const pendingRequests = readPendingRequests();
      for (const request of pendingRequests) {
        try {
          const payload = JSON.parse(request.payload);
          if (request.method === 'POST') await api.post(request.endpoint, payload);
          if (request.method === 'PUT') await api.put(request.endpoint, payload);
          if (request.method === 'DELETE') await api.delete(request.endpoint);

          savePendingRequests(
            readPendingRequests().filter(({ id }) => id !== request.id)
          );
        } catch (error) {
          console.error(
            `[OfflineStore] Sync failed for request #${request.id}:`,
            error
          );
          break;
        }
      }
      set({ pendingCount: readPendingRequests().length });
    } catch (error) {
      console.error('[OfflineStore] Error during offline sync process:', error);
    } finally {
      set({ isSyncing: false });
    }
  },
}));
