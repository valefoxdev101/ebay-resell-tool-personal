# Dropshipping Manager Frontend

A modern React frontend for the Personal AliExpress to eBay Dropshipping Tool.

## Features

- **Dashboard**: Real-time overview of your dropshipping business
- **Product Management**: List, edit, and monitor products
- **Order Tracking**: Manage orders through fulfillment workflow
- **Analytics**: Sales charts and performance metrics
- **Tools**: Product research and quick actions
- **Settings**: Configure business rules and automation

## Tech Stack

- **React 18** with TypeScript
- **Vite** for fast development
- **Material-UI** for professional UI components
- **React Query** for server state management
- **React Router** for navigation
- **Chart.js** for analytics visualization
- **Socket.io** for real-time updates
- **Zustand** for auth state management

## Getting Started

### Prerequisites

- Node.js 16+ and npm
- Backend API running on port 5000

### Installation

```bash
cd frontend
npm install
cp .env.example .env
```

### Development

```bash
npm run dev
```

The app will be available at http://localhost:3000

### Build for Production

```bash
npm run build
npm run preview
```

## Project Structure

```
src/
├── api/          # API client and service layer
├── components/   # Reusable UI components
├── pages/        # Route components
├── hooks/        # Custom React hooks
├── types/        # TypeScript type definitions
├── styles/       # Global styles
└── App.tsx       # Main application component
```

## Key Features

### Authentication
- Secure login with session management
- Protected routes for all pages
- Automatic redirect on session expire

### Product Management
- List products from AliExpress URLs
- Real-time price updates
- Bulk operations support
- Advanced filtering and search

### Order Management
- Track order status (pending → shipped → delivered)
- Update tracking numbers
- Calculate profit per order
- Export orders to CSV

### Analytics Dashboard
- Daily/monthly sales trends
- Top performing products
- Profit margin analysis
- Revenue distribution charts

### Real-time Updates
- WebSocket connection for live notifications
- Activity feed updates
- Background task status

## Configuration

### Environment Variables

```env
VITE_API_URL=http://localhost:5000
VITE_WS_URL=ws://localhost:5000
```

### API Integration

The frontend expects these API endpoints:

- `/api/auth/*` - Authentication
- `/api/products/*` - Product management
- `/api/orders/*` - Order management
- `/api/analytics/*` - Analytics data
- `/api/tools/*` - Utility functions
- `/api/settings/*` - Configuration

## UI Components

### Data Tables
- Server-side pagination
- Column sorting
- Advanced filtering
- Row actions

### Forms
- Validation with real-time feedback
- Loading states
- Error handling
- Success notifications

### Charts
- Line charts for trends
- Bar charts for comparisons
- Pie charts for distributions
- Responsive design

## Development Tips

### Adding a New Page

1. Create component in `src/pages/`
2. Add route in `App.tsx`
3. Add navigation item in `Layout.tsx`
4. Create API methods in `api/client.ts`

### State Management

- Use React Query for server data
- Use Zustand for global client state
- Use local state for component-specific data

### Error Handling

- API client handles common errors globally
- Use try-catch for specific error cases
- Show user-friendly error messages
- Log errors to console in development

## Deployment

### Build Optimization

The production build includes:
- Code splitting
- Tree shaking
- Minification
- Source maps

### Hosting Options

1. **Static hosting** (Netlify, Vercel):
   - Build and deploy `dist/` folder
   - Configure proxy for API calls

2. **Docker**:
   ```dockerfile
   FROM node:18-alpine
   WORKDIR /app
   COPY package*.json ./
   RUN npm install
   COPY . .
   RUN npm run build
   EXPOSE 3000
   CMD ["npm", "run", "preview"]
   ```

3. **Nginx**:
   - Serve static files from `dist/`
   - Proxy `/api` to backend

## Troubleshooting

### Common Issues

1. **API Connection Failed**
   - Check backend is running
   - Verify API URL in `.env`
   - Check CORS settings

2. **WebSocket Not Connecting**
   - Ensure Socket.io is enabled in backend
   - Check firewall settings
   - Verify WS URL

3. **Build Errors**
   - Clear node_modules and reinstall
   - Check TypeScript errors
   - Update dependencies

### Debug Mode

Enable debug logging:
```javascript
localStorage.setItem('debug', '*');
```

## License

Private - For personal use only