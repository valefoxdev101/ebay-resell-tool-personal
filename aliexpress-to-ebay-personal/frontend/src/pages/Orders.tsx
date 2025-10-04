import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useMutation } from '@tanstack/react-query';
import {
  Box,
  Button,
  Paper,
  Typography,
  TextField,
  InputAdornment,
  Chip,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
} from '@mui/material';
import { DataGrid, GridColDef, GridRenderCellParams } from '@mui/x-data-grid';
import {
  Search as SearchIcon,
  Refresh as RefreshIcon,
  Download as DownloadIcon,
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

const Orders = () => {
  const navigate = useNavigate();
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(20);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  const { data, isLoading, refetch } = useQuery({
    queryKey: ['orders', page, pageSize, search, statusFilter],
    queryFn: async () => {
      const params = {
        page: page + 1,
        per_page: pageSize,
        search,
        status: statusFilter,
      };
      const response = await apiClient.getOrders(params);
      return response;
    },
  });

  const checkOrdersMutation = useMutation({
    mutationFn: () => apiClient.checkOrders(),
    onSuccess: () => {
      enqueueSnackbar('Checking for new orders...', { variant: 'info' });
      setTimeout(() => refetch(), 2000);
    },
  });

  const exportOrders = () => {
    // Create CSV data
    const csvData = data?.orders.map((order: Order) => ({
      'Order ID': order.ebayOrderId,
      'Buyer': order.buyerUsername,
      'Quantity': order.quantity,
      'Sale Price': order.salePrice,
      'Status': order.status,
      'Order Date': format(new Date(order.orderDate), 'yyyy-MM-dd'),
      'Tracking': order.trackingNumber || '',
    }));

    // Convert to CSV string
    const headers = Object.keys(csvData[0] || {});
    const csvString = [
      headers.join(','),
      ...csvData.map(row => headers.map(header => row[header]).join(',')),
    ].join('\n');

    // Download
    const blob = new Blob([csvString], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `orders_${format(new Date(), 'yyyyMMdd_HHmmss')}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const columns: GridColDef[] = [
    {
      field: 'ebayOrderId',
      headerName: 'Order ID',
      width: 150,
    },
    {
      field: 'buyerUsername',
      headerName: 'Buyer',
      width: 150,
    },
    {
      field: 'orderDate',
      headerName: 'Order Date',
      width: 150,
      renderCell: (params) => format(new Date(params.value), 'MMM d, yyyy'),
    },
    {
      field: 'quantity',
      headerName: 'Qty',
      width: 80,
      align: 'center',
    },
    {
      field: 'salePrice',
      headerName: 'Sale Price',
      width: 120,
      renderCell: (params) => `$${params.value.toFixed(2)}`,
    },
    {
      field: 'profit',
      headerName: 'Profit',
      width: 100,
      renderCell: (params) => {
        const value = params.value || 0;
        return (
          <Typography color={value >= 0 ? 'success.main' : 'error.main'}>
            ${value.toFixed(2)}
          </Typography>
        );
      },
    },
    {
      field: 'status',
      headerName: 'Status',
      width: 120,
      renderCell: (params) => (
        <Chip
          label={params.value}
          color={statusColors[params.value] || 'default'}
          size="small"
        />
      ),
    },
    {
      field: 'trackingNumber',
      headerName: 'Tracking',
      width: 150,
      renderCell: (params) => params.value || '-',
    },
    {
      field: 'shipTo',
      headerName: 'Ship To',
      width: 200,
      renderCell: (params: GridRenderCellParams<Order>) => 
        `${params.row.shipTo.city}, ${params.row.shipTo.state} ${params.row.shipTo.country}`,
    },
  ];

  return (
    <Box>
      <Box display="flex" justifyContent="space-between" alignItems="center" mb={3}>
        <Typography variant="h4">Orders</Typography>
        <Box display="flex" gap={2}>
          <Button
            variant="outlined"
            startIcon={<DownloadIcon />}
            onClick={exportOrders}
            disabled={!data?.orders?.length}
          >
            Export CSV
          </Button>
          <Button
            variant="contained"
            startIcon={<RefreshIcon />}
            onClick={() => checkOrdersMutation.mutate()}
            disabled={checkOrdersMutation.isPending}
          >
            Check Orders
          </Button>
        </Box>
      </Box>

      <Paper sx={{ p: 2, mb: 2 }}>
        <Box display="flex" gap={2}>
          <TextField
            fullWidth
            variant="outlined"
            placeholder="Search orders..."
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
          <FormControl sx={{ minWidth: 200 }}>
            <InputLabel>Status</InputLabel>
            <Select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              label="Status"
            >
              <MenuItem value="">All</MenuItem>
              <MenuItem value="pending">Pending</MenuItem>
              <MenuItem value="ordered">Ordered</MenuItem>
              <MenuItem value="shipped">Shipped</MenuItem>
              <MenuItem value="delivered">Delivered</MenuItem>
              <MenuItem value="cancelled">Cancelled</MenuItem>
            </Select>
          </FormControl>
        </Box>
      </Paper>

      <Paper sx={{ height: 600 }}>
        <DataGrid
          rows={data?.orders || []}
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
          onRowClick={(params) => navigate(`/orders/${params.row.id}`)}
          disableRowSelectionOnClick
          sx={{
            '& .MuiDataGrid-row': {
              cursor: 'pointer',
            },
          }}
        />
      </Paper>
    </Box>
  );
};

export default Orders;