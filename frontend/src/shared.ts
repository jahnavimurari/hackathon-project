import axios from 'axios';

export const api = axios.create({ baseURL: import.meta.env.VITE_API_URL || '/api' });

api.interceptors.request.use((config) => {
  const token = localStorage.getItem('token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = String(error?.config?.url || '');
    const isAuthAttempt = url.includes('/auth/login') || url.includes('/auth/register');
    if (error?.response?.status === 401 && !isAuthAttempt) {
      localStorage.removeItem('token');
      localStorage.removeItem('user');
      window.dispatchEvent(new CustomEvent('foundwise-auth-expired'));
    }
    return Promise.reject(error);
  },
);

export type User = { id: number; name: string; email: string; role: string };
export type Item = {
  id: number;
  kind: 'lost' | 'found';
  name: string;
  category: string;
  description: string;
  location: string;
  occurred_at: string;
  status: string;
  image_url?: string;
  color?: string;
  brand?: string;
  owner?: User;
};
export type Agent = { agent: string; task: string; status: string; summary: string };

export const categories = ['Electronics', 'ID Cards', 'Wallets', 'Bags', 'Books', 'Clothing', 'Accessories', 'Keys', 'Other'];

export const errorMessage = (e: any): string => {
  const candidate = e?.response?.data?.error ?? e?.response?.data?.msg;
  if (typeof candidate === 'string' && candidate.trim()) {
    return candidate;
  }
  if (e?.response?.status === 401) {
    return 'Your session expired. Please sign in again.';
  }
  if (e?.response?.status >= 500) {
    return 'The backend service returned an error. Check server logs or environment variables.';
  }
  return 'We could not reach the service. Check that the backend is running.';
};
