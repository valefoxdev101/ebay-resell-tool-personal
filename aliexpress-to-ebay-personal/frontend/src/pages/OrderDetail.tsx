import { useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Box,
  Button,
  Paper,
  Typography,
  Grid,
  TextField,
  Table,
  TableBody,
  TableCell,
  TableRow,
  Chip,
  CircularProgress,
  Alert,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Divider,
} from '@mui/material';
import {
  ArrowBack as ArrowBackIcon,
  LocalShipping as ShippingIcon,
  ContentCopy as CopyIcon,
  OpenInNew as OpenInNewIcon,
} from '@mui/icons-material';
import { format } from 'date-fns';
import { enqueueSnackbar } from 'notistack';
import { apiClient } from '@/api/client';
import { Order } from '@/types';

const statusColors: Record<string, 'default' | 'warning' | 'info' | 'success' | 'error'> = {
  pending: 'warning',
  ordered: 'info',
  shipped: 'info',
  delivered: 'success',
  cancelled: 'error',
};

const OrderDetail = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [updateDialogOpen, setUpdateDialogOpen] = useState(false);
  const [newStatus, setNewStatus] = useState('');
  const [trackingNumber, setTrackingNumber] = useState('');
  const [aliexpressOrderId, setAliexpressOrderId] = useState('');

  const { data, isLoading, error } = useQuery({
    queryKey: ['order', id],
    queryFn: async () => {
      const response = await apiClient.getOrder(Number(id));
      return response.order as Order;
    },
  });

  const updateStatusMutation = useMutation({
    mutationFn: (data: any) => apiClient.updateOrderStatus(Number(id), data),
    onSuccess: () => {
      enqueueSnackbar('Order status updated successfully', { variant: 'success' });
      setUpdateDialogOpen(false);
      queryClient.invalidateQueries({ queryKey: ['order', id] });
      queryClient.invalidateQueries({ queryKey: ['orders'] });
    },
  });

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    enqueueSnackbar('Copied to clipboard', { variant: 'info' });
  };

  if (isLoading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" height="400px">
        <CircularProgress />
      </Box>
    );
  }

  if (error || !data) {
    return <Alert severity="error">Failed to load order details</Alert>;
  }

  const totalAmount = data.salePrice * data.quantity + data.shippingCost;

  return (
    <Box>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Box display="flex" alignItems="center" gap={2}>
          <Button
            startIcon={<ArrowBackIcon />}
            onClick={() => navigate('/orders')}
          >
            Back to Orders
          </Button>
          <Typography variant="h4">Order {data.ebayOrderId}</Typography>
        </Box>
        <Chip
          label={data.status}
          color={statusColors[data.status] || 'default'}
        />
      </Box>

      <Grid container spacing={3}>
        <Grid item xs={12} md={8}>
          <Paper sx={{ p: 3, mb: 3 }}>
            <Typography variant="h6" gutterBottom>
              Order Information
            </Typography>
            <Table>
              <TableBody>
                <TableRow>
                  <TableCell width="30%">eBay Order ID</TableCell>
                  <TableCell>
                    <Box display="flex" alignItems="center" gap={1}>
                      {data.ebayOrderId}
                      <IconButton size="small" onClick={() => copyToClipboard(data.ebayOrderId)}>
                        <CopyIcon fontSize="small" />
                      </IconButton>
                    </Box>
                  </TableCell>
                </TableRow>
                <TableRow>
                  <TableCell>eBay Item ID</TableCell>
                  <TableCell>
                    {data.ebayItemId}
                    <IconButton
                      size="small"
                      onClick={() => window.open(`https://www.ebay.com/itm/${data.ebayItemId}`, '_blank')}
                    >
                      <OpenInNewIcon fontSize="small" />
                    </IconButton>
                  </TableCell>
                </TableRow>
                <TableRow>
                  <TableCell>AliExpress ID</TableCell>
                  <TableCell>{data.aliexpressId}</TableCell>
                </TableRow>
                {data.aliexpressOrderId && (
                  <TableRow>
                    <TableCell>AliExpress Order ID</TableCell>
                    <TableCell>
                      <Box display="flex" alignItems="center" gap={1}>
                        {data.aliexpressOrderId}
                        <IconButton size="small" onClick={() => copyToClipboard(data.aliexpressOrderId!)}>
                          <CopyIcon fontSize="small" />
                        </IconButton>
                      </Box>
                    </TableCell>
                  </TableRow>
                )}
                <TableRow>
                  <TableCell>Order Date</TableCell>
                  <TableCell>{format(new Date(data.orderDate), 'MMM d, yyyy h:mm a')}</TableCell>
                </TableRow>
                {data.paidDate && (
                  <TableRow>
                    <TableCell>Paid Date</TableCell>
                    <TableCell>{format(new Date(data.paidDate), 'MMM d, yyyy h:mm a')}</TableCell>
                  </TableRow>
                )}
                {data.shippedDate && (
                  <TableRow>
                    <TableCell>Shipped Date</TableCell>
                    <TableCell>{format(new Date(data.shippedDate), 'MMM d, yyyy h:mm a')}</TableCell>
                  </TableRow>
                )}
                {data.trackingNumber && (
                  <TableRow>
                    <TableCell>Tracking Number</TableCell>
                    <TableCell>
                      <Box display="flex" alignItems="center" gap={1}>
                        {data.trackingNumber}
                        <IconButton size="small" onClick={() => copyToClipboard(data.trackingNumber!)}>
                          <CopyIcon fontSize="small" />
                        </IconButton>
                      </Box>
                    </TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </Paper>

          <Paper sx={{ p: 3, mb: 3 }}>
            <Typography variant="h6" gutterBottom>
              Buyer Information
            </Typography>
            <Table>
              <TableBody>
                <TableRow>
                  <TableCell width="30%">Username</TableCell>
                  <TableCell>{data.buyerUsername}</TableCell>
                </TableRow>
                {data.buyerEmail && (
                  <TableRow>
                    <TableCell>Email</TableCell>
                    <TableCell>{data.buyerEmail}</TableCell>
                  </TableRow>
                )}
              </TableBody>
            </Table>
          </Paper>

          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Shipping Address
            </Typography>
            <Box display="flex" justifyContent="space-between" alignItems="start">
              <Box>
                <Typography variant="body1">{data.shipTo.name}</Typography>
                <Typography variant="body2">{data.shipTo.address}</Typography>
                <Typography variant="body2">
                  {data.shipTo.city}, {data.shipTo.state} {data.shipTo.zip}
                </Typography>
                <Typography variant="body2">{data.shipTo.country}</Typography>
              </Box>
              <Button
                size="small"
                startIcon={<CopyIcon />}
                onClick={() => {
                  const address = `${data.shipTo.name}\n${data.shipTo.address}\n${data.shipTo.city}, ${data.shipTo.state} ${data.shipTo.zip}\n${data.shipTo.country}`;
                  copyToClipboard(address);
                }}
              >
                Copy Address
              </Button>
            </Box>
          </Paper>
        </Grid>

        <Grid item xs={12} md={4}>
          <Paper sx={{ p: 3, mb: 3 }}>
            <Typography variant="h6" gutterBottom>
              Order Summary
            </Typography>
            <Box mb={2}>
              <Typography variant="body2" color="textSecondary">
                Product
              </Typography>
              <Typography variant="body1">{data.product?.title || 'Unknown Product'}</Typography>
              {data.product?.aliexpressUrl && (
                <Button
                  size="small"
                  endIcon={<OpenInNewIcon />}
                  onClick={() => window.open(data.product!.aliexpressUrl, '_blank')}
                  sx={{ mt: 1 }}
                >
                  View on AliExpress
                </Button>
              )}
            </Box>
            <Divider sx={{ my: 2 }} />
            <Box display="flex" justifyContent="space-between" mb={1}>
              <Typography variant="body2">Quantity</Typography>
              <Typography variant="body2">{data.quantity}</Typography>
            </Box>
            <Box display="flex" justifyContent="space-between" mb={1}>
              <Typography variant="body2">Unit Price</Typography>
              <Typography variant="body2">${data.salePrice.toFixed(2)}</Typography>
            </Box>
            <Box display="flex" justifyContent="space-between" mb={1}>
              <Typography variant="body2">Shipping</Typography>
              <Typography variant="body2">${data.shippingCost.toFixed(2)}</Typography>
            </Box>
            <Divider sx={{ my: 2 }} />
            <Box display="flex" justifyContent="space-between" mb={1}>
              <Typography variant="h6">Total</Typography>
              <Typography variant="h6">${totalAmount.toFixed(2)}</Typography>
            </Box>
          </Paper>

          {data.profit !== undefined && (
            <Paper sx={{ p: 3, mb: 3 }}>
              <Typography variant="h6" gutterBottom>
                Profit Analysis
              </Typography>
              <Box display="flex" justifyContent="space-between" mb={1}>
                <Typography variant="body2">Revenue</Typography>
                <Typography variant="body2">${(data.salePrice * data.quantity).toFixed(2)}</Typography>
              </Box>
              {data.aliexpressCost && (
                <Box display="flex" justifyContent="space-between" mb={1}>
                  <Typography variant="body2">AliExpress Cost</Typography>
                  <Typography variant="body2">-${data.aliexpressCost.toFixed(2)}</Typography>
                </Box>
              )}
              {data.ebayFees && (
                <Box display="flex" justifyContent="space-between" mb={1}>
                  <Typography variant="body2">eBay Fees</Typography>
                  <Typography variant="body2">-${data.ebayFees.toFixed(2)}</Typography>
                </Box>
              )}
              {data.paypalFees && (
                <Box display="flex" justifyContent="space-between" mb={1}>
                  <Typography variant="body2">PayPal Fees</Typography>
                  <Typography variant="body2">-${data.paypalFees.toFixed(2)}</Typography>
                </Box>
              )}
              <Divider sx={{ my: 1 }} />
              <Box display="flex" justifyContent="space-between">
                <Typography variant="h6">Net Profit</Typography>
                <Typography variant="h6" color={data.profit >= 0 ? 'success.main' : 'error.main'}>
                  ${data.profit.toFixed(2)}
                </Typography>
              </Box>
            </Paper>
          )}

          <Box display="flex" flexDirection="column" gap={2}>
            <Button
              variant="contained"
              fullWidth
              startIcon={<ShippingIcon />}
              onClick={() => {
                setNewStatus(data.status);
                setTrackingNumber(data.trackingNumber || '');
                setAliexpressOrderId(data.aliexpressOrderId || '');
                setUpdateDialogOpen(true);
              }}
            >
              Update Order Status
            </Button>
          </Box>
        </Grid>
      </Grid>

      {/* Update Status Dialog */}
      <Dialog open={updateDialogOpen} onClose={() => setUpdateDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Update Order Status</DialogTitle>
        <DialogContent>
          <Box display="flex" flexDirection="column" gap={2} sx={{ mt: 2 }}>
            <FormControl fullWidth>
              <InputLabel>Status</InputLabel>
              <Select
                value={newStatus}
                onChange={(e) => setNewStatus(e.target.value)}
                label="Status"
              >
                <MenuItem value="pending">Pending</MenuItem>
                <MenuItem value="ordered">Ordered</MenuItem>
                <MenuItem value="shipped">Shipped</MenuItem>
                <MenuItem value="delivered">Delivered</MenuItem>
                <MenuItem value="cancelled">Cancelled</MenuItem>
              </Select>
            </FormControl>
            <TextField
              fullWidth
              label="AliExpress Order ID"
              value={aliexpressOrderId}
              onChange={(e) => setAliexpressOrderId(e.target.value)}
            />
            <TextField
              fullWidth
              label="Tracking Number"
              value={trackingNumber}
              onChange={(e) => setTrackingNumber(e.target.value)}
            />
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setUpdateDialogOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            onClick={() => {
              const updateData: any = {};
              if (newStatus !== data.status) updateData.status = newStatus;
              if (trackingNumber !== data.trackingNumber) updateData.trackingNumber = trackingNumber;
              if (aliexpressOrderId !== data.aliexpressOrderId) updateData.aliexpressOrderId = aliexpressOrderId;
              
              updateStatusMutation.mutate(updateData);
            }}
            disabled={updateStatusMutation.isPending}
          >
            Update
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default OrderDetail;