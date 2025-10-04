import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  Box,
  Button,
  Paper,
  Typography,
  TextField,
  InputAdornment,
  IconButton,
  Chip,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Alert,
} from '@mui/material';
import { DataGrid, GridColDef, GridRenderCellParams } from '@mui/x-data-grid';
import {
  Search as SearchIcon,
  Add as AddIcon,
  Edit as EditIcon,
  Delete as DeleteIcon,
  Refresh as RefreshIcon,
} from '@mui/icons-material';
import { enqueueSnackbar } from 'notistack';
import { apiClient } from '@/api/client';
import { Product } from '@/types';

const Products = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(20);
  const [search, setSearch] = useState('');
  const [sortModel, setSortModel] = useState<any>([]);
  const [listDialogOpen, setListDialogOpen] = useState(false);
  const [newProductUrl, setNewProductUrl] = useState('');
  const [endDialogOpen, setEndDialogOpen] = useState(false);
  const [selectedProduct, setSelectedProduct] = useState<Product | null>(null);
  const [endReason, setEndReason] = useState('NotAvailable');

  const { data, isLoading, refetch } = useQuery({
    queryKey: ['products', page, pageSize, search, sortModel],
    queryFn: async () => {
      const params = {
        page: page + 1,
        per_page: pageSize,
        search,
        active: true,
        sort_by: sortModel[0]?.field || 'created_at',
        sort_order: sortModel[0]?.sort || 'desc',
      };
      const response = await apiClient.getProducts(params);
      return response;
    },
  });

  const listProductMutation = useMutation({
    mutationFn: (url: string) => apiClient.listProduct(url),
    onSuccess: () => {
      enqueueSnackbar('Product listing started!', { variant: 'success' });
      setListDialogOpen(false);
      setNewProductUrl('');
      refetch();
    },
  });

  const endListingMutation = useMutation({
    mutationFn: ({ id, reason }: { id: number; reason: string }) => 
      apiClient.endListing(id, reason),
    onSuccess: () => {
      enqueueSnackbar('Listing ended successfully', { variant: 'success' });
      setEndDialogOpen(false);
      setSelectedProduct(null);
      queryClient.invalidateQueries({ queryKey: ['products'] });
    },
  });

  const updatePricesMutation = useMutation({
    mutationFn: () => apiClient.updatePrices(),
    onSuccess: () => {
      enqueueSnackbar('Price update started!', { variant: 'info' });
    },
  });

  const columns: GridColDef[] = [
    {
      field: 'title',
      headerName: 'Title',
      flex: 1,
      minWidth: 200,
    },
    {
      field: 'aliexpressPrice',
      headerName: 'AliExpress Price',
      width: 130,
      renderCell: (params) => `$${params.value.toFixed(2)}`,
    },
    {
      field: 'ebayPrice',
      headerName: 'eBay Price',
      width: 130,
      renderCell: (params) => `$${params.value.toFixed(2)}`,
    },
    {
      field: 'profit',
      headerName: 'Profit',
      width: 100,
      renderCell: (params: GridRenderCellParams<Product>) => {
        const profit = params.row.ebayPrice - params.row.aliexpressPrice;
        const margin = (profit / params.row.ebayPrice) * 100;
        return (
          <Box>
            <Typography variant="body2">${profit.toFixed(2)}</Typography>
            <Typography variant="caption" color="textSecondary">
              {margin.toFixed(1)}%
            </Typography>
          </Box>
        );
      },
    },
    {
      field: 'soldQuantity',
      headerName: 'Sold',
      width: 80,
      align: 'center',
    },
    {
      field: 'views',
      headerName: 'Views',
      width: 80,
      align: 'center',
    },
    {
      field: 'active',
      headerName: 'Status',
      width: 100,
      renderCell: (params) => (
        <Chip
          label={params.value ? 'Active' : 'Ended'}
          color={params.value ? 'success' : 'default'}
          size="small"
        />
      ),
    },
    {
      field: 'actions',
      headerName: 'Actions',
      width: 120,
      sortable: false,
      renderCell: (params: GridRenderCellParams<Product>) => (
        <Box>
          <IconButton
            size="small"
            onClick={() => navigate(`/products/${params.row.id}`)}
          >
            <EditIcon fontSize="small" />
          </IconButton>
          <IconButton
            size="small"
            onClick={() => {
              setSelectedProduct(params.row);
              setEndDialogOpen(true);
            }}
            disabled={!params.row.active}
          >
            <DeleteIcon fontSize="small" />
          </IconButton>
        </Box>
      ),
    },
  ];

  return (
    <Box>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Typography variant="h4">Products</Typography>
        <Box display="flex" gap={2}>
          <Button
            variant="outlined"
            startIcon={<RefreshIcon />}
            onClick={() => updatePricesMutation.mutate()}
            disabled={updatePricesMutation.isPending}
          >
            Update Prices
          </Button>
          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={() => setListDialogOpen(true)}
          >
            List Product
          </Button>
        </Box>
      </Box>

      <Paper sx={{ p: 2, mb: 2 }}>
        <TextField
          fullWidth
          variant="outlined"
          placeholder="Search products..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          InputProps={{
            startAdornment: (
              <InputAdornment position="start">
                <SearchIcon />
              </InputAdornment>
            ),
          }}
        />
      </Paper>

      <Paper sx={{ height: 600 }}>
        <DataGrid
          rows={data?.products || []}
          columns={columns}
          rowCount={data?.pagination?.total || 0}
          loading={isLoading}
          pageSizeOptions={[10, 20, 50]}
          paginationModel={{
            page,
            pageSize,
          }}
          onPaginationModelChange={(model) => {
            setPage(model.page);
            setPageSize(model.pageSize);
          }}
          sortingMode="server"
          onSortModelChange={(model) => setSortModel(model)}
          disableRowSelectionOnClick
        />
      </Paper>

      {/* List Product Dialog */}
      <Dialog open={listDialogOpen} onClose={() => setListDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>List New Product</DialogTitle>
        <DialogContent>
          <Alert severity="info" sx={{ mb: 2 }}>
            Enter an AliExpress product URL to list it on eBay
          </Alert>
          <TextField
            fullWidth
            label="AliExpress URL"
            value={newProductUrl}
            onChange={(e) => setNewProductUrl(e.target.value)}
            placeholder="https://www.aliexpress.com/item/..."
            sx={{ mt: 2 }}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setListDialogOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            onClick={() => listProductMutation.mutate(newProductUrl)}
            disabled={!newProductUrl || listProductMutation.isPending}
          >
            List Product
          </Button>
        </DialogActions>
      </Dialog>

      {/* End Listing Dialog */}
      <Dialog open={endDialogOpen} onClose={() => setEndDialogOpen(false)}>
        <DialogTitle>End Listing</DialogTitle>
        <DialogContent>
          <Alert severity="warning" sx={{ mb: 2 }}>
            Are you sure you want to end this listing?
          </Alert>
          {selectedProduct && (
            <Typography variant="body2" sx={{ mb: 2 }}>
              {selectedProduct.title}
            </Typography>
          )}
          <FormControl fullWidth>
            <InputLabel>Reason</InputLabel>
            <Select
              value={endReason}
              onChange={(e) => setEndReason(e.target.value)}
              label="Reason"
            >
              <MenuItem value="NotAvailable">Not Available</MenuItem>
              <MenuItem value="LostOrBroken">Lost or Broken</MenuItem>
              <MenuItem value="Incorrect">Incorrect Listing</MenuItem>
              <MenuItem value="OtherListingError">Other Error</MenuItem>
            </Select>
          </FormControl>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEndDialogOpen(false)}>Cancel</Button>
          <Button
            variant="contained"
            color="error"
            onClick={() => {
              if (selectedProduct) {
                endListingMutation.mutate({ id: selectedProduct.id, reason: endReason });
              }
            }}
            disabled={endListingMutation.isPending}
          >
            End Listing
          </Button>
        </DialogActions>
      </Dialog>
    </Box>
  );
};

export default Products;