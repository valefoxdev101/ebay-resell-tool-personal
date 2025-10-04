import axios, { AxiosError, AxiosInstance } from 'axios';
import { enqueueSnackbar } from 'notistack';

const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:5000';

class ApiClient {
  private client: AxiosInstance;

  constructor() {
    this.client = axios.create({
      baseURL: API_URL,
      withCredentials: true,
      headers: {
        'Content-Type': 'application/json',
      },
    });

    // Request interceptor
    this.client.interceptors.request.use(
      (config) => {
        // Add any auth headers if needed
        return config;
      },
      (error) => {
        return Promise.reject(error);
      }
    );

    // Response interceptor
    this.client.interceptors.response.use(
      (response) => response,
      (error: AxiosError) => {
        if (error.response?.status === 401) {
          // Redirect to login
          window.location.href = '/login';
        } else if (error.response?.status === 500) {
          enqueueSnackbar('Server error occurred. Please try again.', { variant: 'error' });
        } else if (error.response?.data) {
          const data = error.response.data as any;
          enqueueSnackbar(data.error || 'An error occurred', { variant: 'error' });
        } else if (error.request) {
          enqueueSnackbar('Network error. Please check your connection.', { variant: 'error' });
        }
        return Promise.reject(error);
      }
    );
  }

  // Auth endpoints
  async login(username: string, password: string) {
    const response = await this.client.post('/api/auth/login', { username, password });
    return response.data;
  }

  async logout() {
    const response = await this.client.post('/api/auth/logout');
    return response.data;
  }

  async checkAuth() {
    const response = await this.client.get('/api/auth/check');
    return response.data;
  }

  // Dashboard
  async getDashboardStats() {
    const response = await this.client.get('/api/dashboard/stats');
    return response.data;
  }

  // Products
  async getProducts(params?: {
    page?: number;
    per_page?: number;
    search?: string;
    active?: boolean;
    sort_by?: string;
    sort_order?: 'asc' | 'desc';
  }) {
    const response = await this.client.get('/api/products', { params });
    return response.data;
  }

  async getProduct(id: number) {
    const response = await this.client.get(`/api/products/${id}`);
    return response.data;
  }

  async listProduct(url: string) {
    const response = await this.client.post('/api/products/list', { url });
    return response.data;
  }

  async updateProductPrice(id: number, price: number) {
    const response = await this.client.post(`/api/products/${id}/update-price`, { price });
    return response.data;
  }

  async endListing(id: number, reason: string = 'NotAvailable') {
    const response = await this.client.post(`/api/products/${id}/end`, { reason });
    return response.data;
  }

  // Orders
  async getOrders(params?: {
    page?: number;
    per_page?: number;
    status?: string;
    search?: string;
  }) {
    const response = await this.client.get('/api/orders', { params });
    return response.data;
  }

  async getOrder(id: number) {
    const response = await this.client.get(`/api/orders/${id}`);
    return response.data;
  }

  async updateOrderStatus(id: number, data: {
    status?: string;
    trackingNumber?: string;
    aliexpressOrderId?: string;
  }) {
    const response = await this.client.put(`/api/orders/${id}/status`, data);
    return response.data;
  }

  // Tools
  async checkOrders() {
    const response = await this.client.post('/api/tools/check-orders');
    return response.data;
  }

  async updatePrices() {
    const response = await this.client.post('/api/tools/update-prices');
    return response.data;
  }

  async searchProducts(keyword: string, maxResults: number = 10) {
    const response = await this.client.post('/api/tools/search-products', { keyword, maxResults });
    return response.data;
  }

  // Settings
  async getSettings() {
    const response = await this.client.get('/api/settings');
    return response.data;
  }

  async updateSettings(settings: Record<string, any>) {
    const response = await this.client.put('/api/settings', settings);
    return response.data;
  }

  // Analytics
  async getSalesAnalytics(days: number = 30) {
    const response = await this.client.get('/api/analytics/sales', { params: { days } });
    return response.data;
  }
}

export const apiClient = new ApiClient();