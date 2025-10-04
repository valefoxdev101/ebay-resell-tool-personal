import { useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import {
  Box,
  Paper,
  Typography,
  Grid,
  TextField,
  Button,
  Card,
  CardContent,
  CardActions,
  Alert,
  CircularProgress,
  Chip,
  List,
  ListItem,
  ListItemText,
  ListItemSecondaryAction,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Slider,
  FormControlLabel,
  Switch,
} from '@mui/material';
import {
  Search as SearchIcon,
  Add as AddIcon,
  OpenInNew as OpenInNewIcon,
  ContentCopy as CopyIcon,
} from '@mui/icons-material';
import { enqueueSnackbar } from 'notistack';
import { apiClient } from '@/api/client';
import { SearchResult } from '@/types';

const Tools = () => {
  const [searchKeyword, setSearchKeyword] = useState('');
  const [maxResults, setMaxResults] = useState(10);
  const [searchResults, setSearchResults] = useState<SearchResult[]>([]);
  const [selectedProduct, setSelectedProduct] = useState<SearchResult | null>(null);
  const [listDialogOpen, setListDialogOpen] = useState(false);

  const searchMutation = useMutation({
    mutationFn: ({ keyword, maxResults }: { keyword: string; maxResults: number }) =>
      apiClient.searchProducts(keyword, maxResults),
    onSuccess: (data) => {
      setSearchResults(data.results);
      if (data.results.length === 0) {
        enqueueSnackbar('No products found', { variant: 'info' });
      } else {
        enqueueSnackbar(`Found ${data.results.length} products`, { variant: 'success' });
      }
    },
  });

  const listProductMutation = useMutation({
    mutationFn: (url: string) => apiClient.listProduct(url),
    onSuccess: () => {
      enqueueSnackbar('Product listing started!', { variant: 'success' });
      setListDialogOpen(false);
      setSelectedProduct(null);
    },
  });

  const checkOrdersMutation = useMutation({
    mutationFn: () => apiClient.checkOrders(),
    onSuccess: () => {
      enqueueSnackbar('Checking for new orders...', { variant: 'info' });
    },
  });

  const updatePricesMutation = useMutation({
    mutationFn: () => apiClient.updatePrices(),
    onSuccess: () => {
      enqueueSnackbar('Price update started!', { variant: 'info' });
    },
  });

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text);
    enqueueSnackbar('Copied to clipboard', { variant: 'info' });
  };

  return (
    <Box>
      <Typography variant="h4" gutterBottom>
        Tools
      </Typography>
      <Typography variant="body1" color="textSecondary" gutterBottom>
        Helpful utilities for managing your dropshipping business
      </Typography>

      <Grid container spacing={3} sx={{ mt: 2 }}>
        {/* Quick Actions */}
        <Grid item xs={12}>
          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Quick Actions
            </Typography>
            <Grid container spacing={2}>
              <Grid item xs={12} sm={6} md={3}>
                <Card>
                  <CardContent>
                    <Typography variant="h6">Check Orders</Typography>
                    <Typography variant="body2" color="textSecondary">
                      Sync new orders from eBay
                    </Typography>
                  </CardContent>
                  <CardActions>
                    <Button
                      fullWidth
                      variant="contained"
                      onClick={() => checkOrdersMutation.mutate()}
                      disabled={checkOrdersMutation.isPending}
                    >
                      {checkOrdersMutation.isPending ? <CircularProgress size={24} /> : 'Check Now'}
                    </Button>
                  </CardActions>
                </Card>
              </Grid>
              <Grid item xs={12} sm={6} md={3}>
                <Card>
                  <CardContent>
                    <Typography variant="h6">Update Prices</Typography>
                    <Typography variant="body2" color="textSecondary">
                      Sync prices from AliExpress
                    </Typography>
                  </CardContent>
                  <CardActions>
                    <Button
                      fullWidth
                      variant="contained"
                      onClick={() => updatePricesMutation.mutate()}
                      disabled={updatePricesMutation.isPending}
                    >
                      {updatePricesMutation.isPending ? <CircularProgress size={24} /> : 'Update Now'}
                    </Button>
                  </CardActions>
                </Card>
              </Grid>
            </Grid>
          </Paper>
        </Grid>

        {/* Product Search */}
        <Grid item xs={12}>
          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Product Research
            </Typography>
            <Box display="flex" gap={2} alignItems="center" mb={3}>
              <TextField
                fullWidth
                label="Search Keywords"
                value={searchKeyword}
                onChange={(e) => setSearchKeyword(e.target.value)}
                placeholder="e.g., wireless earbuds, phone case"
                onKeyPress={(e) => {
                  if (e.key === 'Enter' && searchKeyword) {
                    searchMutation.mutate({ keyword: searchKeyword, maxResults });
                  }
                }}
              />
              <Box sx={{ minWidth: 200 }}>
                <Typography variant="body2" gutterBottom>
                  Max Results: {maxResults}
                </Typography>
                <Slider
                  value={maxResults}
                  onChange={(_, value) => setMaxResults(value as number)}
                  min={5}
                  max={50}
                  step={5}
                />
              </Box>
              <Button
                variant="contained"
                startIcon={<SearchIcon />}
                onClick={() => searchMutation.mutate({ keyword: searchKeyword, maxResults })}
                disabled={!searchKeyword || searchMutation.isPending}
                sx={{ minWidth: 120 }}
              >
                Search
              </Button>
            </Box>

            {searchMutation.isPending && (
              <Box display="flex" justifyContent="center" py={4}>
                <CircularProgress />
              </Box>
            )}

            {searchResults.length > 0 && (
              <List>
                {searchResults.map((product, index) => (
                  <ListItem key={index} divider>
                    <Box display="flex" gap={2} width="100%">
                      {product.image && (
                        <img
                          src={product.image}
                          alt={product.title}
                          style={{ width: 80, height: 80, objectFit: 'cover' }}
                        />
                      )}
                      <Box flex={1}>
                        <Typography variant="body1" gutterBottom>
                          {product.title}
                        </Typography>
                        <Box display="flex" gap={2} alignItems="center">
                          <Chip
                            label={`Ali: $${product.aliexpressPrice.toFixed(2)}`}
                            size="small"
                          />
                          <Chip
                            label={`eBay: $${product.ebayPrice.toFixed(2)}`}
                            size="small"
                            color="primary"
                          />
                          <Chip
                            label={`Profit: $${product.profit.toFixed(2)} (${product.profitMargin.toFixed(1)}%)`}
                            size="small"
                            color="success"
                          />
                        </Box>
                      </Box>
                      <Box display="flex" gap={1}>
                        <IconButton
                          size="small"
                          onClick={() => window.open(product.url, '_blank')}
                        >
                          <OpenInNewIcon />
                        </IconButton>
                        <IconButton
                          size="small"
                          onClick={() => copyToClipboard(product.url)}
                        >
                          <CopyIcon />
                        </IconButton>
                        <Button
                          size="small"
                          variant="contained"
                          startIcon={<AddIcon />}
                          onClick={() => {
                            setSelectedProduct(product);
                            setListDialogOpen(true);
                          }}
                        >
                          List
                        </Button>
                      </Box>
                    </Box>
                  </ListItem>
                ))}
              </List>
            )}
          </Paper>
        </Grid>

        {/* Tips */}
        <Grid item xs={12}>
          <Paper sx={{ p: 3 }}>
            <Typography variant="h6" gutterBottom>
              Pro Tips
            </Typography>
            <Grid container spacing={2}>
              <Grid item xs={12} md={6}>
                <Alert severity="info">
                  <Typography variant="subtitle2" gutterBottom>
                    Product Selection
                  </Typography>
                  <Typography variant="body2">
                    • Look for products with 30%+ profit margin<br />
                    • Check shipping times (prefer &lt;30 days)<br />
                    • Verify seller ratings (&gt;95% positive)<br />
                    • Avoid branded items to prevent issues
                  </Typography>
                </Alert>
              </Grid>
              <Grid item xs={12} md={6}>
                <Alert severity="success">
                  <Typography variant="subtitle2" gutterBottom>
                    Optimization
                  </Typography>
                  <Typography variant="body2">
                    • Update prices weekly for competitiveness<br />
                    • Use high-quality images from AliExpress<br />
                    • Write unique titles avoiding spam words<br />
                    • Monitor your metrics regularly
                  </Typography>
                </Alert>
              </Grid>
            </Grid>
          </Paper>
        </Grid>
      </Grid>

      {/* List Product Dialog */}
      <Dialog open={listDialogOpen} onClose={() => setListDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Confirm Product Listing</DialogTitle>
        <DialogContent>
          {selectedProduct && (
            <Box>
              <Typography variant="body1" gutterBottom>
                {selectedProduct.title}
              </Typography>
              <Box my={2}>
                <Grid container spacing={2}>
                  <Grid item xs={6}>
                    <Typography variant="body2" color="textSecondary">
                      AliExpress Price
                    </Typography>
                    <Typography variant="h6">${selectedProduct.aliexpressPrice.toFixed(2)}</Typography>
                  </Grid>
                  <Grid item xs={6}>
                    <Typography variant="body2" color="textSecondary">
                      eBay Price
                    </Typography>
                    <Typography variant="h6">${selectedProduct.ebayPrice.toFixed(2)}</Typography>
                  </Grid>
                  <Grid item xs={6}>
                    <Typography variant="body2" color="textSecondary">
                      Expected Profit
                    </Typography>
                    <Typography variant="h6" color="success.main">
                      ${selectedProduct.profit.toFixed(2)}
                    </Typography>
                  </Grid>
                  <Grid item xs={6}>
                    <Typography variant="body2" color="textSecondary">
                      Profit Margin
                    </Typography>
                    <Typography variant="h6" color="success.main">
                      {selectedProduct.profitMargin.toFixed(1)}%
                    </Typography>
                  </Grid>
                </Grid>
              </Box>
              <Alert severity="info">
                This will create a new eBay listing with your default settings
              </Alert>
            </Box>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setListDialogOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            onClick={() => {
              if (selectedProduct) {
                listProductMutation.mutate(selectedProduct.url);
              }
            }}
            disabled={listProductMutation.isPending}
          >
            List Product
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default Tools;