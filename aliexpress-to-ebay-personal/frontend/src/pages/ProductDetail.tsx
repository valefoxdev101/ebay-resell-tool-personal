import { useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useQuery, useMutation } from '@tanstack/react-query';
import {
  Box,
  Button,
  Paper,
  Typography,
  Grid,
  TextField,
  Tab,
  Tabs,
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
  ImageList,
  ImageListItem,
} from '@mui/material';
import {
  ArrowBack as ArrowBackIcon,
  Edit as EditIcon,
  Save as SaveIcon,
  OpenInNew as OpenInNewIcon,
} from '@mui/icons-material';
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { format } from 'date-fns';
import { enqueueSnackbar } from 'notistack';
import { apiClient } from '@/api/client';
import { Product } from '@/types';

interface TabPanelProps {
  children?: React.ReactNode;
  index: number;
  value: number;
}

const TabPanel = (props: TabPanelProps) => {
  const { children, value, index, ...other } = props;
  return (
    <div role="tabpanel" hidden={value !== index} {...other}>
      {value === index && <Box sx={{ p: 3 }}>{children}</Box>}
    </div>
  );
};

const ProductDetail = () => {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [tabValue, setTabValue] = useState(0);
  const [editPriceOpen, setEditPriceOpen] = useState(false);
  const [newPrice, setNewPrice] = useState('');

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['product', id],
    queryFn: async () => {
      const response = await apiClient.getProduct(Number(id));
      return response.product as Product;
    },
  });

  const updatePriceMutation = useMutation({
    mutationFn: (price: number) => apiClient.updateProductPrice(Number(id), price),
    onSuccess: () => {
      enqueueSnackbar('Price updated successfully', { variant: 'success' });
      setEditPriceOpen(false);
      refetch();
    },
  });

  if (isLoading) {
    return (
      <Box display="flex" justifyContent="center" alignItems="center" height="400px">
        <CircularProgress />
      </Box>
    );
  }

  if (error || !data) {
    return <Alert severity="error">Failed to load product details</Alert>;
  }

  const profitMargin = ((data.ebayPrice - data.aliexpressPrice) / data.ebayPrice) * 100;

  const priceChartData = data.priceHistory?.map(h => ({
    date: format(new Date(h.recordedAt), 'MMM d'),
    price: h.price,
  })).reverse() || [];

  return (
    <Box>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Box display="flex" alignItems="center" gap={2}>
          <Button
            startIcon={<ArrowBackIcon />}
            onClick={() => navigate('/products')}
          >
            Back to Products
          </Button>
          <Typography variant="h4">{data.title}</Typography>
        </Box>
        <Chip
          label={data.active ? 'Active' : 'Ended'}
          color={data.active ? 'success' : 'default'}
        />
      </Box>

      <Grid container spacing={3}>
        <Grid item xs={12} md={8}>
          <Paper sx={{ mb: 3 }}>
            <Tabs value={tabValue} onChange={(_, v) => setTabValue(v)}>
              <Tab label="Overview" />
              <Tab label="Images" />
              <Tab label="Price History" />
              <Tab label="Specifications" />
            </Tabs>

            <TabPanel value={tabValue} index={0}>
              <Table>
                <TableBody>
                  <TableRow>
                    <TableCell width="30%">AliExpress ID</TableCell>
                    <TableCell>{data.aliexpressId}</TableCell>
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
                    <TableCell>AliExpress URL</TableCell>
                    <TableCell>
                      <Button
                        size="small"
                        endIcon={<OpenInNewIcon />}
                        onClick={() => window.open(data.aliexpressUrl, '_blank')}
                      >
                        View on AliExpress
                      </Button>
                    </TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell>Quantity Available</TableCell>
                    <TableCell>{data.quantityAvailable}</TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell>Last Checked</TableCell>
                    <TableCell>
                      {data.lastChecked
                        ? format(new Date(data.lastChecked), 'MMM d, yyyy h:mm a')
                        : 'Never'}
                    </TableCell>
                  </TableRow>
                  <TableRow>
                    <TableCell>Created</TableCell>
                    <TableCell>
                      {format(new Date(data.createdAt), 'MMM d, yyyy h:mm a')}
                    </TableCell>
                  </TableRow>
                </TableBody>
              </Table>
            </TabPanel>

            <TabPanel value={tabValue} index={1}>
              <ImageList cols={3} gap={8}>
                {data.images.map((image, index) => (
                  <ImageListItem key={index}>
                    <img
                      src={image}
                      alt={`Product ${index + 1}`}
                      loading="lazy"
                      style={{ maxHeight: 200, objectFit: 'contain' }}
                    />
                  </ImageListItem>
                ))}
              </ImageList>
            </TabPanel>

            <TabPanel value={tabValue} index={2}>
              {priceChartData.length > 0 ? (
                <ResponsiveContainer width="100%" height={300}>
                  <LineChart data={priceChartData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="date" />
                    <YAxis />
                    <Tooltip formatter={(value: number) => `$${value.toFixed(2)}`} />
                    <Line
                      type="monotone"
                      dataKey="price"
                      stroke="#8884d8"
                      strokeWidth={2}
                    />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <Alert severity="info">No price history available</Alert>
              )}
            </TabPanel>

            <TabPanel value={tabValue} index={3}>
              {data.specifications && Object.keys(data.specifications).length > 0 ? (
                <Table>
                  <TableBody>
                    {Object.entries(data.specifications).map(([key, value]) => (
                      <TableRow key={key}>
                        <TableCell width="30%">{key}</TableCell>
                        <TableCell>{value}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              ) : (
                <Alert severity="info">No specifications available</Alert>
              )}
            </TabPanel>
          </Paper>
        </Grid>

        <Grid item xs={12} md={4}>
          <Paper sx={{ p: 3, mb: 3 }}>
            <Typography variant="h6" gutterBottom>
              Pricing
            </Typography>
            <Box mb={2}>
              <Typography variant="body2" color="textSecondary">
                AliExpress Price
              </Typography>
              <Typography variant="h5">${data.aliexpressPrice.toFixed(2)}</Typography>
            </Box>
            <Box mb={2}>
              <Typography variant="body2" color="textSecondary">
                eBay Price
              </Typography>
              <Box display="flex" alignItems="center" gap={1}>
                <Typography variant="h5">${data.ebayPrice.toFixed(2)}</Typography>
                <IconButton size="small" onClick={() => {
                  setNewPrice(data.ebayPrice.toString());
                  setEditPriceOpen(true);
                }}>
                  <EditIcon fontSize="small" />
                </IconButton>
              </Box>
            </Box>
            <Box>
              <Typography variant="body2" color="textSecondary">
                Profit Margin
              </Typography>
              <Typography variant="h6" color="success.main">
                ${(data.ebayPrice - data.aliexpressPrice).toFixed(2)} ({profitMargin.toFixed(1)}%)
              </Typography>
            </Box>
          </Paper>

          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Performance
            </Typography>
            <Box display="flex" justifyContent="space-between" mb={2}>
              <Box>
                <Typography variant="body2" color="textSecondary">
                  Views
                </Typography>
                <Typography variant="h6">{data.views}</Typography>
              </Box>
              <Box>
                <Typography variant="body2" color="textSecondary">
                  Watchers
                </Typography>
                <Typography variant="h6">{data.watchers}</Typography>
              </Box>
              <Box>
                <Typography variant="body2" color="textSecondary">
                  Sold
                </Typography>
                <Typography variant="h6">{data.soldQuantity}</Typography>
              </Box>
            </Box>
            <Box>
              <Typography variant="body2" color="textSecondary">
                Total Profit
              </Typography>
              <Typography variant="h5" color="success.main">
                ${data.totalProfit.toFixed(2)}
              </Typography>
            </Box>
          </Paper>
        </Grid>
      </Grid>

      {/* Edit Price Dialog */}
      <Dialog open={editPriceOpen} onClose={() => setEditPriceOpen(false)}>
        <DialogTitle>Update eBay Price</DialogTitle>
        <DialogContent>
          <TextField
            fullWidth
            label="New Price"
            type="number"
            value={newPrice}
            onChange={(e) => setNewPrice(e.target.value)}
            InputProps={{
              startAdornment: '$',
            }}
            sx={{ mt: 2 }}
          />
          <Alert severity="info" sx={{ mt: 2 }}>
            Current profit margin: {((Number(newPrice) - data.aliexpressPrice) / Number(newPrice) * 100).toFixed(1)}%
          </Alert>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEditPriceOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            startIcon={<SaveIcon />}
            onClick={() => updatePriceMutation.mutate(Number(newPrice))}
            disabled={!newPrice || updatePriceMutation.isPending}
          >
            Update Price
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default ProductDetail;