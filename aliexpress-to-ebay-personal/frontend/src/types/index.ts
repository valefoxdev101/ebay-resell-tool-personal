export interface User {
  username: string;
}

export interface Product {
  id: number;
  aliexpressId: string;
  aliexpressUrl: string;
  ebayItemId: string;
  title: string;
  aliexpressPrice: number;
  ebayPrice: number;
  quantityAvailable: number;
  active: boolean;
  views: number;
  watchers: number;
  soldQuantity: number;
  totalProfit: number;
  images: string[];
  variations?: any;
  specifications?: Record<string, string>;
  lastChecked: string | null;
  createdAt: string;
  priceHistory?: PriceHistory[];
}

export interface PriceHistory {
  price: number;
  recordedAt: string;
}

export interface Order {
  id: number;
  ebayOrderId: string;
  ebayItemId: string;
  aliexpressId: string;
  aliexpressOrderId?: string;
  buyerUsername: string;
  buyerEmail?: string;
  quantity: number;
  salePrice: number;
  shippingCost: number;
  status: 'pending' | 'ordered' | 'shipped' | 'delivered' | 'cancelled';
  trackingNumber?: string;
  shipTo: {
    name: string;
    address: string;
    city: string;
    state: string;
    zip: string;
    country: string;
  };
  orderDate: string;
  paidDate?: string;
  shippedDate?: string;
  estimatedDelivery?: string;
  aliexpressCost?: number;
  ebayFees?: number;
  paypalFees?: number;
  profit?: number;
  product?: {
    title: string;
    aliexpressUrl?: string;
  };
}

export interface Activity {
  id: number;
  type: string;
  description: string;
  success: boolean;
  createdAt: string;
}

export interface DashboardStats {
  totalProducts: number;
  activeProducts: number;
  totalOrders: number;
  pendingOrders: number;
  totalRevenue: number;
  totalProfit: number;
  recentActivities: Activity[];
}

export interface SearchResult {
  title: string;
  url: string;
  image: string;
  aliexpressPrice: number;
  ebayPrice: number;
  profit: number;
  profitMargin: number;
}

export interface DailySales {
  date: string;
  orders: number;
  revenue: number;
  profit: number;
}

export interface TopProduct {
  title: string;
  ebayItemId: string;
  sold: number;
  revenue: number;
}

export interface PaginatedResponse<T> {
  success: boolean;
  data: T[];
  pagination: {
    page: number;
    perPage: number;
    total: number;
    pages: number;
  };
}

export interface ApiResponse<T> {
  success: boolean;
  data?: T;
  error?: string;
  message?: string;
}