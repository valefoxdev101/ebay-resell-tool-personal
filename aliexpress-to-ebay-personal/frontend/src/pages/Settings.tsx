import { useState, useEffect } from 'react';
import { useQuery, useMutation } from '@tanstack/react-query';
import {
  Box,
  Paper,
  Typography,
  TextField,
  Button,
  Grid,
  Switch,
  FormControlLabel,
  Divider,
  Alert,
  CircularProgress,
  InputAdornment,
} from '@mui/material';
import { Save as SaveIcon } from '@mui/icons-material';
import { enqueueSnackbar } from 'notistack';
import { apiClient } from '@/api/client';

interface SettingsForm {
  // Business Rules
  MINIMUM_PROFIT_MARGIN: string;
  MAXIMUM_ITEM_COST: string;
  SHIPPING_BUFFER_DAYS: string;
  PRICE_MULTIPLIER: string;
  MAX_QUANTITY_PER_LISTING: string;
  
  // Monitoring
  CHECK_INVENTORY_HOURS: string;
  CHECK_ORDERS_MINUTES: string;
  
  // Features
  ENABLE_AUTO_ORDERING: boolean;
  ENABLE_PRICE_TRACKING: boolean;
  ENABLE_INVENTORY_SYNC: boolean;
  AUTO_RELIST: boolean;
  
  // Notifications
  EMAIL_NOTIFICATIONS: boolean;
  NOTIFICATION_EMAIL: string;
}

const Settings = () => {
  const [formData, setFormData] = useState<SettingsForm>({
    MINIMUM_PROFIT_MARGIN: '30',
    MAXIMUM_ITEM_COST: '50',
    SHIPPING_BUFFER_DAYS: '5',
    PRICE_MULTIPLIER: '2.0',
    MAX_QUANTITY_PER_LISTING: '10',
    CHECK_INVENTORY_HOURS: '6',
    CHECK_ORDERS_MINUTES: '30',
    ENABLE_AUTO_ORDERING: false,
    ENABLE_PRICE_TRACKING: true,
    ENABLE_INVENTORY_SYNC: true,
    AUTO_RELIST: true,
    EMAIL_NOTIFICATIONS: false,
    NOTIFICATION_EMAIL: '',
  });

  const { data, isLoading } = useQuery({
    queryKey: ['settings'],
    queryFn: async () => {
      const response = await apiClient.getSettings();
      return response.settings;
    },
  });

  useEffect(() => {
    if (data) {
      setFormData({
        MINIMUM_PROFIT_MARGIN: data.MINIMUM_PROFIT_MARGIN || '30',
        MAXIMUM_ITEM_COST: data.MAXIMUM_ITEM_COST || '50',
        SHIPPING_BUFFER_DAYS: data.SHIPPING_BUFFER_DAYS || '5',
        PRICE_MULTIPLIER: data.PRICE_MULTIPLIER || '2.0',
        MAX_QUANTITY_PER_LISTING: data.MAX_QUANTITY_PER_LISTING || '10',
        CHECK_INVENTORY_HOURS: data.CHECK_INVENTORY_HOURS || '6',
        CHECK_ORDERS_MINUTES: data.CHECK_ORDERS_MINUTES || '30',
        ENABLE_AUTO_ORDERING: data.ENABLE_AUTO_ORDERING === 'true',
        ENABLE_PRICE_TRACKING: data.ENABLE_PRICE_TRACKING !== 'false',
        ENABLE_INVENTORY_SYNC: data.ENABLE_INVENTORY_SYNC !== 'false',
        AUTO_RELIST: data.AUTO_RELIST !== 'false',
        EMAIL_NOTIFICATIONS: data.EMAIL_NOTIFICATIONS === 'true',
        NOTIFICATION_EMAIL: data.NOTIFICATION_EMAIL || '',
      });
    }
  }, [data]);

  const saveMutation = useMutation({
    mutationFn: (settings: Record<string, string>) => apiClient.updateSettings(settings),
    onSuccess: () => {
      enqueueSnackbar('Settings saved successfully', { variant: 'success' });
    },
  });

  const handleSave = () => {
    const settings: Record<string, string> = {
      MINIMUM_PROFIT_MARGIN: formData.MINIMUM_PROFIT_MARGIN,
      MAXIMUM_ITEM_COST: formData.MAXIMUM_ITEM_COST,
      SHIPPING_BUFFER_DAYS: formData.SHIPPING_BUFFER_DAYS,
      PRICE_MULTIPLIER: formData.PRICE_MULTIPLIER,
      MAX_QUANTITY_PER_LISTING: formData.MAX_QUANTITY_PER_LISTING,
      CHECK_INVENTORY_HOURS: formData.CHECK_INVENTORY_HOURS,
      CHECK_ORDERS_MINUTES: formData.CHECK_ORDERS_MINUTES,
      ENABLE_AUTO_ORDERING: formData.ENABLE_AUTO_ORDERING.toString(),
      ENABLE_PRICE_TRACKING: formData.ENABLE_PRICE_TRACKING.toString(),
      ENABLE_INVENTORY_SYNC: formData.ENABLE_INVENTORY_SYNC.toString(),
      AUTO_RELIST: formData.AUTO_RELIST.toString(),
      EMAIL_NOTIFICATIONS: formData.EMAIL_NOTIFICATIONS.toString(),
      NOTIFICATION_EMAIL: formData.NOTIFICATION_EMAIL,
    };
    saveMutation.mutate(settings);
  };

  if (isLoading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" height="400px">
        <CircularProgress />
      </Box>
    );
  }

  return (
    <Box>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Typography variant="h4">Settings</Typography>
        <Button
          variant="contained"
          startIcon={<SaveIcon />}
          onClick={handleSave}
          disabled={saveMutation.isPending}
        >
          Save Settings
        </Button>
      </Box>

      <Grid container spacing={3}>
        {/* Business Rules */}
        <Grid item xs={12} md={6}>
          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Business Rules
            </Typography>
            <Box display="flex" flexDirection="column" gap={2}>
              <TextField
                label="Minimum Profit Margin"
                type="number"
                value={formData.MINIMUM_PROFIT_MARGIN}
                onChange={(e) => setFormData({ ...formData, MINIMUM_PROFIT_MARGIN: e.target.value })}
                InputProps={{
                  endAdornment: <InputAdornment position="end">%</InputAdornment>,
                }}
                helperText="Products below this margin won't be listed"
              />
              <TextField
                label="Maximum Item Cost"
                type="number"
                value={formData.MAXIMUM_ITEM_COST}
                onChange={(e) => setFormData({ ...formData, MAXIMUM_ITEM_COST: e.target.value })}
                InputProps={{
                  startAdornment: <InputAdornment position="start">$</InputAdornment>,
                }}
                helperText="Maximum AliExpress price to consider"
              />
              <TextField
                label="Price Multiplier"
                type="number"
                value={formData.PRICE_MULTIPLIER}
                onChange={(e) => setFormData({ ...formData, PRICE_MULTIPLIER: e.target.value })}
                InputProps={{
                  endAdornment: <InputAdornment position="end">x</InputAdornment>,
                }}
                helperText="Multiply AliExpress price by this factor"
              />
              <TextField
                label="Shipping Buffer Days"
                type="number"
                value={formData.SHIPPING_BUFFER_DAYS}
                onChange={(e) => setFormData({ ...formData, SHIPPING_BUFFER_DAYS: e.target.value })}
                InputProps={{
                  endAdornment: <InputAdornment position="end">days</InputAdornment>,
                }}
                helperText="Extra days to add to estimated shipping"
              />
              <TextField
                label="Max Quantity per Listing"
                type="number"
                value={formData.MAX_QUANTITY_PER_LISTING}
                onChange={(e) => setFormData({ ...formData, MAX_QUANTITY_PER_LISTING: e.target.value })}
                helperText="Maximum quantity to list on eBay"
              />
            </Box>
          </Paper>
        </Grid>

        {/* Automation Settings */}
        <Grid item xs={12} md={6}>
          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Automation
            </Typography>
            <Box display="flex" flexDirection="column" gap={2}>
              <TextField
                label="Check Inventory Every"
                type="number"
                value={formData.CHECK_INVENTORY_HOURS}
                onChange={(e) => setFormData({ ...formData, CHECK_INVENTORY_HOURS: e.target.value })}
                InputProps={{
                  endAdornment: <InputAdornment position="end">hours</InputAdornment>,
                }}
                helperText="How often to check prices"
              />
              <TextField
                label="Check Orders Every"
                type="number"
                value={formData.CHECK_ORDERS_MINUTES}
                onChange={(e) => setFormData({ ...formData, CHECK_ORDERS_MINUTES: e.target.value })}
                InputProps={{
                  endAdornment: <InputAdornment position="end">minutes</InputAdornment>,
                }}
                helperText="How often to check for new orders"
              />
              <Divider sx={{ my: 1 }} />
              <FormControlLabel
                control={
                  <Switch
                    checked={formData.ENABLE_PRICE_TRACKING}
                    onChange={(e) => setFormData({ ...formData, ENABLE_PRICE_TRACKING: e.target.checked })}
                  />
                }
                label="Enable Price Tracking"
              />
              <FormControlLabel
                control={
                  <Switch
                    checked={formData.ENABLE_INVENTORY_SYNC}
                    onChange={(e) => setFormData({ ...formData, ENABLE_INVENTORY_SYNC: e.target.checked })}
                  />
                }
                label="Enable Inventory Sync"
              />
              <FormControlLabel
                control={
                  <Switch
                    checked={formData.AUTO_RELIST}
                    onChange={(e) => setFormData({ ...formData, AUTO_RELIST: e.target.checked })}
                  />
                }
                label="Auto-relist Ended Items"
              />
              <FormControlLabel
                control={
                  <Switch
                    checked={formData.ENABLE_AUTO_ORDERING}
                    onChange={(e) => setFormData({ ...formData, ENABLE_AUTO_ORDERING: e.target.checked })}
                  />
                }
                label="Enable Auto-ordering (Experimental)"
              />
            </Box>
          </Paper>
        </Grid>

        {/* Notifications */}
        <Grid item xs={12}>
          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Notifications
            </Typography>
            <Box display="flex" flexDirection="column" gap={2}>
              <FormControlLabel
                control={
                  <Switch
                    checked={formData.EMAIL_NOTIFICATIONS}
                    onChange={(e) => setFormData({ ...formData, EMAIL_NOTIFICATIONS: e.target.checked })}
                  />
                }
                label="Enable Email Notifications"
              />
              {formData.EMAIL_NOTIFICATIONS && (
                <TextField
                  label="Notification Email"
                  type="email"
                  value={formData.NOTIFICATION_EMAIL}
                  onChange={(e) => setFormData({ ...formData, NOTIFICATION_EMAIL: e.target.value })}
                  helperText="Email address for notifications"
                  fullWidth
                />
              )}
              <Alert severity="info">
                Email notifications require additional email service configuration
              </Alert>
            </Box>
          </Paper>
        </Grid>

        {/* Info */}
        <Grid item xs={12}>
          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Configuration Info
            </Typography>
            <Alert severity="warning" sx={{ mb: 2 }}>
              Some settings require application restart to take effect
            </Alert>
            <Typography variant="body2" color="textSecondary">
              • Business rules affect how products are listed and priced<br />
              • Automation settings control background tasks<br />
              • All settings are stored locally in the database<br />
              • eBay API credentials must be updated in the config file
            </Typography>
          </Paper>
        </Grid>
      </Grid>
    </Box>
  );
};

export default Settings;