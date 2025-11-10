import React, { useState, useEffect, useRef } from 'react';
import {
  Box,
  Card,
  Typography,
  Button,
  TextField,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TablePagination,
  Paper,
  IconButton,
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  FormControl,
  InputLabel,
  Select,
  MenuItem,
  Chip,
  Tabs,
  Tab,
  Autocomplete,
  Alert,
  Snackbar,
  CircularProgress,
  Tooltip,
  useTheme,
} from '@mui/material';
import {
  Add as AddIcon,
  Edit as EditIcon,
  Delete as DeleteIcon,
  Map as MapIcon,
  List as ListIcon,
  LocationOn as LocationIcon,
  Search as SearchIcon,
  Refresh as RefreshIcon,
  MyLocation as MyLocationIcon,
  Save as SaveIcon,
  Cancel as CancelIcon,
  Update as UpdateIcon,
} from '@mui/icons-material';
import { Store, StoreFormData, GeocodingResult, MapPosition, StoreFilters, DropdownItem, GeocodingStatus } from '../../types/stores';
import { ordersApiService } from '../../services/ordersApi';
import MapAdjustmentModal from './MapAdjustmentModal';
import BulkGeocodingModal from './BulkGeocodingModal';

const StoresManagement: React.FC = () => {
  const theme = useTheme();
  const mapRef = useRef<HTMLDivElement>(null);
  const googleMapRef = useRef<google.maps.Map | null>(null);
  const markersRef = useRef<google.maps.Marker[]>([]);
  
  // State management
  const [stores, setStores] = useState<Store[]>([]);
  const [filteredStores, setFilteredStores] = useState<Store[]>([]);
  const [loading, setLoading] = useState(true);
  const [viewMode, setViewMode] = useState<'list' | 'map'>('list');
  const [isAddDialogOpen, setIsAddDialogOpen] = useState(false);
  const [editingStore, setEditingStore] = useState<Store | null>(null);
  const [formData, setFormData] = useState<StoreFormData>({
    store_name: '',
    store_locality: '',
    address: '',
    city_id: 0,
    brand_master: '',
    locality_1: '',
    salesman_name: '',
    status: 'active',
    warehouse_master: '',
  });
  const [filters, setFilters] = useState<StoreFilters>({});
  const [searchQuery, setSearchQuery] = useState('');
  const [snackbar, setSnackbar] = useState({ open: false, message: '', severity: 'success' as 'success' | 'error' | 'info' });
  const [geocoding, setGeocoding] = useState(false);
  const [mapCenter, setMapCenter] = useState<MapPosition>({ lat: 28.6139, lng: 77.2090 }); // Default to Delhi
  const [deleteConfirmOpen, setDeleteConfirmOpen] = useState(false);
  const [storeToDelete, setStoreToDelete] = useState<Store | null>(null);
  
  // Map adjustment modal state
  const [mapAdjustmentOpen, setMapAdjustmentOpen] = useState(false);
  const [adjustingStore, setAdjustingStore] = useState<Store | null>(null);
  
  // Bulk geocoding state
  const [bulkGeocodingInProgress, setBulkGeocodingInProgress] = useState(false);
  const [bulkGeocodingModalOpen, setBulkGeocodingModalOpen] = useState(false);
  const [geocodingStatus, setGeocodingStatus] = useState<GeocodingStatus | null>(null);
  
  // Dropdown data
  const [brands, setBrands] = useState<DropdownItem[]>([]);
  const [cities, setCities] = useState<DropdownItem[]>([]);
  const [loadingDropdowns, setLoadingDropdowns] = useState(false);

  // Pagination state
  const [page, setPage] = useState(0);
  const [rowsPerPage, setRowsPerPage] = useState(10);
  const [paginatedStores, setPaginatedStores] = useState<Store[]>([]);

  // Load stores data
  useEffect(() => {
    loadStores();
  }, []);

  // Load dropdown data
  useEffect(() => {
    loadDropdownData();
    loadGeocodingStatus(); // Load geocoding status on mount
  }, []);

  // Filter stores based on search and filters
  useEffect(() => {
    let filtered = stores;

    // Apply search query
    if (searchQuery) {
      filtered = filtered.filter(store =>
        store.store_name.toLowerCase().includes(searchQuery.toLowerCase())
      );
    }

    // Apply brand filter
    if (filters.brandId) {
      // Brand filtering logic will be implemented when you provide the logic
      // For now, just keep all stores
    }

    // Apply city filter
    if (filters.cityId) {
      filtered = filtered.filter(store => store.city_id === filters.cityId);
    }

    setFilteredStores(filtered);
  }, [stores, searchQuery, filters]);

  // Handle pagination
  useEffect(() => {
    const startIndex = page * rowsPerPage;
    const endIndex = startIndex + rowsPerPage;
    setPaginatedStores(filteredStores.slice(startIndex, endIndex));
  }, [filteredStores, page, rowsPerPage]);

  // Initialize Google Maps
  useEffect(() => {
    if (viewMode === 'map' && mapRef.current && !googleMapRef.current) {
      initializeMap();
    }
  }, [viewMode]);

  // Update map markers when filtered stores change
  useEffect(() => {
    if (googleMapRef.current && viewMode === 'map') {
      updateMapMarkers();
    }
  }, [filteredStores, viewMode]);

  const loadStores = async () => {
    try {
      setLoading(true);
      
      // Use the ordersApiService to call the dropdown stores endpoint with detailed=true
      const response = await ordersApiService.getDropdownStores(
        filters.brandId?.toString(),
        filters.cityId?.toString(),
        true // Request detailed store information
      );
      
      if (response.isSuccess) {
        // Data is now already in the full store format
        setStores(response.data || []);
      } else {
        showSnackbar(response.message || 'Failed to load stores', 'error');
      }
    } catch (error) {
      console.error('Error loading stores:', error);
      showSnackbar('Error loading stores', 'error');
    } finally {
      setLoading(false);
    }
  };

  const loadDropdownData = async () => {
    try {
      setLoadingDropdowns(true);
      
      // Load brands and cities using ordersApiService
      const [brandsResponse, citiesResponse] = await Promise.all([
        ordersApiService.getDropdownBrands(),
        ordersApiService.getDropdownCities()
      ]);

      if (brandsResponse.isSuccess) {
        setBrands(brandsResponse.data || []);
      }

      if (citiesResponse.isSuccess) {
        setCities(citiesResponse.data || []);
      }
    } catch (error) {
      console.error('Error loading dropdown data:', error);
    } finally {
      setLoadingDropdowns(false);
    }
  };

  const initializeMap = () => {
    if (!mapRef.current) return;

    googleMapRef.current = new google.maps.Map(mapRef.current, {
      center: mapCenter,
      zoom: 10,
      mapTypeId: google.maps.MapTypeId.ROADMAP,
    });
  };

  const updateMapMarkers = () => {
    if (!googleMapRef.current) return;

    // Clear existing markers
    markersRef.current.forEach(marker => marker.setMap(null));
    markersRef.current = [];

    // Add markers for stores with coordinates
    filteredStores.forEach(store => {
      if (store.latitude && store.longitude) {
        const marker = new google.maps.Marker({
          position: { lat: store.latitude, lng: store.longitude },
          map: googleMapRef.current,
          title: store.store_name,
          icon: {
            url: store.status === 'active' ? 
              'https://maps.google.com/mapfiles/ms/icons/green-dot.png' : 
              'https://maps.google.com/mapfiles/ms/icons/red-dot.png',
          },
        });

        const infoWindow = new google.maps.InfoWindow({
          content: `
            <div style="padding: 8px;">
              <h4 style="margin: 0 0 8px 0;">${store.store_name}</h4>
              <p style="margin: 4px 0;"><strong>Address:</strong> ${store.address}</p>
              <p style="margin: 4px 0;"><strong>Locality:</strong> ${store.store_locality}</p>
              <p style="margin: 4px 0;"><strong>Brand:</strong> ${store.brand_master}</p>
              <p style="margin: 4px 0;"><strong>Salesman:</strong> ${store.salesman_name}</p>
              <p style="margin: 4px 0;"><strong>Status:</strong> 
                <span style="color: ${store.status === 'active' ? 'green' : 'red'};">${store.status}</span>
              </p>
            </div>
          `,
        });

        marker.addListener('click', () => {
          infoWindow.open(googleMapRef.current, marker);
        });

        markersRef.current.push(marker);
      }
    });

    // Adjust map bounds to fit all markers
    if (markersRef.current.length > 0) {
      const bounds = new google.maps.LatLngBounds();
      markersRef.current.forEach(marker => {
        bounds.extend(marker.getPosition()!);
      });
      googleMapRef.current.fitBounds(bounds);
    }
  };

  const geocodeAddress = async (address: string): Promise<GeocodingResult | null> => {
    try {
      setGeocoding(true);
      const response = await fetch('/api/v1/orders/geocode', {
        method: 'POST',
        headers: { 
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${localStorage.getItem('accessToken')}`,
        },
        body: JSON.stringify({ address }),
      });

      if (response.ok) {
        const result = await response.json();
        if (result.isSuccess) {
          return result.data;
        } else {
          showSnackbar(result.message || 'Failed to geocode address', 'error');
          return null;
        }
      } else {
        throw new Error('Geocoding failed');
      }
    } catch (error) {
      console.error('Geocoding error:', error);
      showSnackbar('Failed to geocode address', 'error');
      return null;
    } finally {
      setGeocoding(false);
    }
  };

  // Function to geocode just city for default coordinates
  const geocodeCityDefault = async (city: string): Promise<GeocodingResult | null> => {
    try {
      const response = await fetch('/api/v1/orders/geocode', {
        method: 'POST',
        headers: { 
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${localStorage.getItem('accessToken')}`,
        },
        body: JSON.stringify({ address: city }),
      });

      if (response.ok) {
        const result = await response.json();
        if (result.isSuccess) {
          return result.data;
        } else {
          return null;
        }
      } else {
        throw new Error('City geocoding failed');
      }
    } catch (error) {
      console.error('City geocoding error:', error);
      return null;
    }
  };

  const handleAddStore = () => {
    setEditingStore(null);
    setFormData({
      store_name: '',
      store_locality: '',
      address: '',
      city_id: 0,
      brand_master: '',
      locality_1: '',
      salesman_name: '',
      status: 'active',
      warehouse_master: '',
      google_place_id: '',
    });
    setIsAddDialogOpen(true);
  };

  const handleEditStore = (store: Store) => {
    setEditingStore(store);
    setFormData({
      store_name: store.store_name,
      store_locality: store.store_locality,
      address: store.address,
      city_id: store.city_id,
      brand_master: store.brand_master,
      locality_1: store.locality_1,
      salesman_name: store.salesman_name,
      status: store.status as 'active' | 'inactive',
      warehouse_master: store.warehouse_master,
      latitude: store.latitude,
      longitude: store.longitude,
      google_place_id: store.google_place_id,
    });
    setIsAddDialogOpen(true);
  };

  // Map adjustment handlers
  const handleOpenMapAdjustment = (store: Store) => {
    // Check if store has coordinates
    if (!store.latitude || !store.longitude) {
      showSnackbar('Store coordinates not available. Please add an address first.', 'error');
      return;
    }
    
    setAdjustingStore(store);
    setMapAdjustmentOpen(true);
  };

  const handleMapLocationConfirm = async (newLocation: { lat: number; lng: number }) => {
    if (!adjustingStore) return;
    
    try {
      // Update the stores data
      const updatedStores = stores.map(store => 
        store.store_id === adjustingStore.store_id
          ? { ...store, latitude: newLocation.lat, longitude: newLocation.lng }
          : store
      );
      setStores(updatedStores);
      
      // If we're currently editing this store, update the form data too
      if (editingStore && editingStore.store_id === adjustingStore.store_id) {
        setFormData(prev => ({
          ...prev,
          latitude: newLocation.lat,
          longitude: newLocation.lng
        }));
      }
      
      showSnackbar('Store location updated successfully!', 'success');
      setMapAdjustmentOpen(false);
      setAdjustingStore(null);
      
      // Update map markers if in map view
      if (viewMode === 'map') {
        updateMapMarkers();
      }
    } catch (error) {
      console.error('Error updating store location:', error);
      showSnackbar('Failed to update store location', 'error');
    }
  };

  const handleSaveStore = async () => {
    try {
      // Geocode address if coordinates are missing
      if (!formData.latitude || !formData.longitude) {
        const fullAddress = `${formData.address}, ${formData.store_locality}`;
        const geocodeResult = await geocodeAddress(fullAddress);
        
        if (geocodeResult) {
          formData.latitude = geocodeResult.lat;
          formData.longitude = geocodeResult.lng;
          formData.google_place_id = geocodeResult.place_id;
        } else if (formData.store_locality) {
          // Fallback to city-level coordinates if full address geocoding fails
          const cityResult = await geocodeCityDefault(formData.store_locality);
          if (cityResult) {
            formData.latitude = cityResult.lat;
            formData.longitude = cityResult.lng;
            formData.google_place_id = cityResult.place_id;
            showSnackbar('Using city-level coordinates as default location', 'info');
          }
        }
      }

      const url = editingStore ? `/api/v1/orders/stores/${editingStore.store_id}` : '/api/v1/orders/stores';
      const method = editingStore ? 'PUT' : 'POST';

      const response = await fetch(url, {
        method,
        headers: { 
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${localStorage.getItem('accessToken')}`,
        },
        body: JSON.stringify(formData),
      });

      if (response.ok) {
        const result = await response.json();
        if (result.isSuccess) {
          showSnackbar(
            result.message || (editingStore ? 'Store updated successfully' : 'Store created successfully'),
            'success'
          );
          setIsAddDialogOpen(false);
          loadStores();
        } else {
          showSnackbar(result.message || 'Failed to save store', 'error');
        }
      } else {
        throw new Error('Failed to save store');
      }
    } catch (error) {
      console.error('Error saving store:', error);
      showSnackbar('Failed to save store', 'error');
    }
  };

  const handleDeleteStore = async (storeId: number) => {
    try {
      const response = await fetch(`/api/v1/orders/stores/${storeId}`, {
        method: 'DELETE',
        headers: {
          'Authorization': `Bearer ${localStorage.getItem('accessToken')}`,
          'Content-Type': 'application/json',
        },
      });

      if (response.ok) {
        const result = await response.json();
        if (result.isSuccess) {
          showSnackbar(result.message || 'Store deleted successfully', 'success');
          loadStores();
          setDeleteConfirmOpen(false);
          setStoreToDelete(null);
        } else {
          showSnackbar(result.message || 'Failed to delete store', 'error');
        }
      } else {
        throw new Error('Failed to delete store');
      }
    } catch (error) {
      console.error('Error deleting store:', error);
      showSnackbar('Failed to delete store', 'error');
    }
  };

  const openDeleteConfirm = (store: Store) => {
    setStoreToDelete(store);
    setDeleteConfirmOpen(true);
  };

  const showSnackbar = (message: string, severity: 'success' | 'error' | 'info') => {
    setSnackbar({ open: true, message, severity });
  };

  // Pagination handlers
  const handleChangePage = (event: unknown, newPage: number) => {
    setPage(newPage);
  };

  const handleChangeRowsPerPage = (event: React.ChangeEvent<HTMLInputElement>) => {
    setRowsPerPage(parseInt(event.target.value, 10));
    setPage(0);
  };

  const handleCloseSnackbar = () => {
    setSnackbar({ ...snackbar, open: false });
  };

  // Bulk geocoding functions
  const loadGeocodingStatus = async () => {
    try {
      const token = localStorage.getItem('access_token'); // Use correct token key
      const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';
      
      const response = await fetch(`${API_BASE_URL}/orders/stores/geocoding-status`, {
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
      });

      if (response.ok) {
        const result = await response.json();
        if (result.isSuccess) {
          setGeocodingStatus(result.data);
        }
      }
    } catch (error) {
      console.error('Error loading geocoding status:', error);
    }
  };

  const handleBulkGeocode = async () => {
    try {
      console.log('🚀 handleBulkGeocode: Starting bulk geocoding...');
      setBulkGeocodingInProgress(true);
      
      const token = localStorage.getItem('access_token'); // Use correct token key
      console.log('🔑 Token available:', !!token);
      
      const API_BASE_URL = process.env.REACT_APP_API_URL || 'http://localhost:8000/api/v1';
      console.log('📞 Making request to', `${API_BASE_URL}/orders/stores/bulk-geocode`);
      const response = await fetch(`${API_BASE_URL}/orders/stores/bulk-geocode`, {
        method: 'POST',
        headers: {
          'Authorization': `Bearer ${token}`,
          'Content-Type': 'application/json',
        },
      });

      console.log('📡 Bulk geocode response status:', response.status);
      
      if (response.ok) {
        const responseText = await response.text();
        console.log('📄 Raw bulk geocode response:', responseText);
        
        try {
          const result = JSON.parse(responseText);
          console.log('✅ Parsed bulk geocode result:', result);
          
          if (result.isSuccess) {
            showSnackbar(result.message || 'Bulk geocoding started successfully', 'success');
            
            // Instead of polling, we'll update the geocoding status locally
            // The bulk geocoding modal will handle progress tracking
            setBulkGeocodingInProgress(true);
            
            // Set a timeout to refresh data once at the end (estimated completion time)
            setTimeout(async () => {
              console.log('⏰ Refreshing data after bulk geocoding completion...');
              await loadGeocodingStatus();
              await loadStores();
              setBulkGeocodingInProgress(false);
              showSnackbar('Bulk geocoding process completed. Check logs for details.', 'success');
            }, 1800000); // 30 minutes estimated completion time for ~728 stores
          } else {
            console.error('❌ Bulk geocoding API error:', result.message);
            showSnackbar(result.message || 'Failed to start bulk geocoding', 'error');
            setBulkGeocodingInProgress(false);
          }
        } catch (parseError) {
          console.error('❌ JSON parse error in bulk geocode:', parseError);
          console.error('Raw response that failed to parse:', responseText);
          throw new Error('Invalid JSON response from bulk geocode endpoint');
        }
      } else {
        const errorText = await response.text();
        console.error('❌ HTTP Error in bulk geocode:', response.status, errorText);
        throw new Error('Failed to start bulk geocoding');
      }
    } catch (error) {
      console.error('❌ Error starting bulk geocoding:', error);
      showSnackbar('Failed to start bulk geocoding', 'error');
      setBulkGeocodingInProgress(false);
    }
  };

  return (
    <Box sx={{ p: 3 }}>
      <Box sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', mb: 3 }}>
        <Typography variant="h4" component="h1" sx={{ fontWeight: 600 }}>
          Stores Management
        </Typography>
        <Box sx={{ display: 'flex', gap: 2 }}>
          <Button
            variant="outlined"
            startIcon={<RefreshIcon />}
            onClick={loadStores}
            disabled={loading}
          >
            Refresh
          </Button>
          <Button
            variant="outlined"
            startIcon={<UpdateIcon />}
            onClick={() => setBulkGeocodingModalOpen(true)}
            disabled={bulkGeocodingInProgress}
            color="primary"
          >
            {bulkGeocodingInProgress ? 'Updating...' : 'Update All Coordinates'}
          </Button>
          {/* Temporarily disabled until we have full CRUD endpoints */}
          <Button
            variant="contained"
            startIcon={<AddIcon />}
            onClick={handleAddStore}
            disabled={true}
          >
            Add Store (Coming Soon)
          </Button>
        </Box>
      </Box>

      {/* Geocoding Status Card */}
      {geocodingStatus && (
        <Card sx={{ p: 2, mb: 3, border: bulkGeocodingInProgress ? '2px solid' : '1px solid', borderColor: bulkGeocodingInProgress ? 'primary.main' : 'divider' }}>
          <Typography variant="h6" gutterBottom>
            Geocoding Status
            {bulkGeocodingInProgress && <CircularProgress size={20} sx={{ ml: 2 }} />}
          </Typography>
          <Box sx={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
            <Chip 
              label={`Eligible for Geocoding: ${geocodingStatus.total_stores}`} 
              color="default" 
              variant="outlined" 
            />
            <Chip 
              label={`Geocoded: ${geocodingStatus.geocoded}`} 
              color="success" 
              variant="outlined" 
            />
            <Chip 
              label={`Need Geocoding: ${geocodingStatus.need_geocoding}`} 
              color={geocodingStatus.need_geocoding > 0 ? "warning" : "success"} 
              variant="outlined" 
            />
            <Chip 
              label={`Completion: ${geocodingStatus.completion_percentage}%`} 
              color={geocodingStatus.completion_percentage === 100 ? "success" : "primary"} 
              variant="filled" 
            />
            {geocodingStatus.total_stores_in_database && geocodingStatus.stores_without_address && (
              <Tooltip title={`${geocodingStatus.stores_without_address} stores have no address data and are excluded from geocoding`}>
                <Chip 
                  label={`Total in DB: ${geocodingStatus.total_stores_in_database}`} 
                  color="info" 
                  variant="outlined" 
                  size="small"
                />
              </Tooltip>
            )}
          </Box>
        </Card>
      )}

      {/* View Mode Tabs */}
      <Box sx={{ mb: 3 }}>
        <Tabs value={viewMode} onChange={(_, newValue) => setViewMode(newValue)}>
          <Tab icon={<ListIcon />} label="List View" value="list" />
          <Tab icon={<MapIcon />} label="Map View" value="map" />
        </Tabs>
      </Box>

      {/* Search and Filters */}
      <Card sx={{ p: 2, mb: 3 }}>
        <Box sx={{ display: 'flex', flexDirection: { xs: 'column', md: 'row' }, gap: 2, alignItems: 'center' }}>
          <TextField
            size="small"
            placeholder="Search stores..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            InputProps={{
              startAdornment: <SearchIcon sx={{ mr: 1, color: 'text.secondary' }} />,
            }}
            sx={{ minWidth: 200 }}
          />
          
          <FormControl size="small" sx={{ minWidth: 150 }}>
            <InputLabel>City</InputLabel>
            <Select
              value={filters.cityId?.toString() || ''}
              onChange={(e) => setFilters({ ...filters, cityId: e.target.value ? parseInt(e.target.value) : undefined })}
              label="City"
              disabled={loadingDropdowns}
            >
              <MenuItem value="">All Cities</MenuItem>
              {cities.map((city) => (
                <MenuItem key={city.Key} value={city.Key}>
                  {city.Value}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          
          <FormControl size="small" sx={{ minWidth: 150 }}>
            <InputLabel>Brand</InputLabel>
            <Select
              value={filters.brandId?.toString() || ''}
              onChange={(e) => setFilters({ ...filters, brandId: e.target.value ? parseInt(e.target.value) : undefined })}
              label="Brand"
              disabled={loadingDropdowns}
            >
              <MenuItem value="">All Brands</MenuItem>
              {brands.map((brand) => (
                <MenuItem key={brand.Key} value={brand.Key}>
                  {brand.Value}
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          
          <Button
            variant="outlined"
            size="small"
            onClick={() => {
              setFilters({});
              setSearchQuery('');
            }}
          >
            Clear
          </Button>
        </Box>
      </Card>

      {/* Content */}
      {loading ? (
        <Box sx={{ display: 'flex', justifyContent: 'center', p: 4 }}>
          <CircularProgress />
        </Box>
      ) : viewMode === 'list' ? (
        <Card>
          <Box sx={{ p: 2, borderBottom: 1, borderColor: 'divider', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
            <Typography variant="body2" color="text.secondary">
              Showing {page * rowsPerPage + 1}-{Math.min((page + 1) * rowsPerPage, filteredStores.length)} of {filteredStores.length} stores
              {filteredStores.length !== stores.length && ` (filtered from ${stores.length} total)`}
            </Typography>
            <Typography variant="body2" color="text.secondary">
              {geocodingStatus && `${geocodingStatus.geocoded}/${geocodingStatus.total_stores} geocoded (${geocodingStatus.completion_percentage}%)`}
            </Typography>
          </Box>
          <TableContainer>
            <Table>
              <TableHead>
                <TableRow>
                  <TableCell>Store ID</TableCell>
                  <TableCell>Store Name</TableCell>
                  <TableCell>Address</TableCell>
                  <TableCell>Locality</TableCell>
                  <TableCell>Status</TableCell>
                  <TableCell>Coordinates</TableCell>
                  <TableCell>Place ID</TableCell>
                  <TableCell>Actions</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {paginatedStores.map((store) => (
                  <TableRow key={store.store_id}>
                    <TableCell>{store.store_id}</TableCell>
                    <TableCell>{store.store_name}</TableCell>
                    <TableCell>{store.address}</TableCell>
                    <TableCell>{store.store_locality}</TableCell>
                    <TableCell>
                      <Chip
                        label={store.status}
                        color={store.status === 'active' ? 'success' : 'error'}
                        size="small"
                      />
                    </TableCell>
                    <TableCell>
                      {store.latitude && store.longitude ? (
                        <Tooltip title={`${store.latitude}, ${store.longitude}`}>
                          <LocationIcon color="success" />
                        </Tooltip>
                      ) : (
                        <Tooltip title="No coordinates">
                          <LocationIcon color="disabled" />
                        </Tooltip>
                      )}
                    </TableCell>
                    <TableCell>
                      {store.google_place_id ? (
                        <Tooltip title={store.google_place_id}>
                          <Chip
                            label="Google"
                            size="small"
                            color="primary"
                            variant="outlined"
                            icon={<LocationIcon fontSize="small" />}
                          />
                        </Tooltip>
                      ) : (
                        <Tooltip title="No Place ID">
                          <Chip
                            label="No ID"
                            size="small"
                            color="default"
                            variant="outlined"
                          />
                        </Tooltip>
                      )}
                    </TableCell>
                    <TableCell>
                      <IconButton
                        size="small"
                        onClick={() => handleEditStore(store)}
                        disabled={false}
                      >
                        <EditIcon />
                      </IconButton>
                      <IconButton
                        size="small"
                        onClick={() => openDeleteConfirm(store)}
                        color="error"
                        disabled={true}
                      >
                        <DeleteIcon />
                      </IconButton>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </TableContainer>
          <TablePagination
            rowsPerPageOptions={[5, 10, 25, 50]}
            component="div"
            count={filteredStores.length}
            rowsPerPage={rowsPerPage}
            page={page}
            onPageChange={handleChangePage}
            onRowsPerPageChange={handleChangeRowsPerPage}
          />
        </Card>
      ) : (
        <Card sx={{ height: '600px', position: 'relative' }}>
          <div ref={mapRef} style={{ width: '100%', height: '100%' }} />
          {filteredStores.filter(store => !store.latitude || !store.longitude).length > 0 && (
            <Alert
              severity="warning"
              sx={{ position: 'absolute', top: 10, left: 10, right: 10, zIndex: 1000 }}
            >
              {filteredStores.filter(store => !store.latitude || !store.longitude).length} stores 
              are missing coordinates and won't be shown on the map.
            </Alert>
          )}
        </Card>
      )}

      {/* Add/Edit Store Dialog */}
      <Dialog
        open={isAddDialogOpen}
        onClose={() => setIsAddDialogOpen(false)}
        maxWidth="md"
        fullWidth
      >
        <DialogTitle>
          {editingStore ? 'Edit Store' : 'Add New Store'}
        </DialogTitle>
        <DialogContent>
          <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2, mt: 1 }}>
            <Box sx={{ display: 'flex', gap: 2 }}>
              <TextField
                fullWidth
                label="Store Name"
                value={formData.store_name}
                onChange={(e) => setFormData({ ...formData, store_name: e.target.value })}
                required
              />
              <TextField
                fullWidth
                label="Store Locality"
                value={formData.store_locality}
                onChange={(e) => setFormData({ ...formData, store_locality: e.target.value })}
                required
              />
            </Box>
            <TextField
              fullWidth
              label="Address"
              value={formData.address}
              onChange={(e) => setFormData({ ...formData, address: e.target.value })}
              multiline
              rows={2}
              required
            />
            <Box sx={{ display: 'flex', gap: 2 }}>
              <TextField
                fullWidth
                label="Brand Master"
                value={formData.brand_master}
                onChange={(e) => setFormData({ ...formData, brand_master: e.target.value })}
              />
              <TextField
                fullWidth
                label="Warehouse Master"
                value={formData.warehouse_master}
                onChange={(e) => setFormData({ ...formData, warehouse_master: e.target.value })}
              />
            </Box>
            <Box sx={{ display: 'flex', gap: 2 }}>
              <TextField
                fullWidth
                label="Salesman Name"
                value={formData.salesman_name}
                onChange={(e) => setFormData({ ...formData, salesman_name: e.target.value })}
              />
              <FormControl fullWidth>
                <InputLabel>Status</InputLabel>
                <Select
                  value={formData.status}
                  onChange={(e) => setFormData({ ...formData, status: e.target.value as 'active' | 'inactive' })}
                  label="Status"
                >
                  <MenuItem value="active">Active</MenuItem>
                  <MenuItem value="inactive">Inactive</MenuItem>
                </Select>
              </FormControl>
            </Box>
            <Box sx={{ display: 'flex', gap: 2 }}>
              <TextField
                fullWidth
                label="Latitude"
                type="number"
                value={formData.latitude || ''}
                onChange={(e) => setFormData({ ...formData, latitude: e.target.value ? parseFloat(e.target.value) : undefined })}
                InputProps={{
                  endAdornment: geocoding && <CircularProgress size={20} />,
                }}
              />
              <TextField
                fullWidth
                label="Longitude"
                type="number"
                value={formData.longitude || ''}
                onChange={(e) => setFormData({ ...formData, longitude: e.target.value ? parseFloat(e.target.value) : undefined })}
              />
            </Box>
            <TextField
              fullWidth
              label="Google Place ID"
              value={formData.google_place_id || ''}
              onChange={(e) => setFormData({ ...formData, google_place_id: e.target.value })}
              placeholder="e.g., ChIJ..."
              helperText="Google Place ID for stable location reference"
              inputProps={{
                style: { fontSize: '0.875rem' }
              }}
            />
            
            {/* Location Map Display */}
            {formData.latitude && formData.longitude && (
              <Box sx={{ mt: 2 }}>
                <Typography variant="subtitle2" sx={{ mb: 1, fontWeight: 600 }}>
                  📍 Current Store Location
                </Typography>
                <Box sx={{ 
                  width: '100%', 
                  height: 200, 
                  borderRadius: 2, 
                  border: '1px solid', 
                  borderColor: 'divider', 
                  overflow: 'hidden',
                  mb: 1
                }}>
                  <iframe
                    src={`https://www.google.com/maps/embed/v1/place?key=AIzaSyC9oIvU998wyubc3LaKURnQ5RtW7RNT5gw&q=${formData.latitude},${formData.longitude}&zoom=16&maptype=roadmap`}
                    width="100%"
                    height="100%"
                    style={{ border: 0 }}
                    allowFullScreen
                    loading="lazy"
                    referrerPolicy="no-referrer-when-downgrade"
                    title="Store Location Map"
                  />
                </Box>
                <Typography variant="caption" color="text.secondary" sx={{ display: 'block', textAlign: 'center' }}>
                  📍 Store location: {formData.latitude.toFixed(6)}, {formData.longitude.toFixed(6)}
                </Typography>
              </Box>
            )}
            
            <Box sx={{ display: 'flex', gap: 2, flexWrap: 'wrap' }}>
              <Button
                variant="outlined"
                startIcon={<MyLocationIcon />}
                onClick={async () => {
                  if (formData.address && formData.store_locality) {
                    const fullAddress = `${formData.address}, ${formData.store_locality}`;
                    const result = await geocodeAddress(fullAddress);
                    if (result) {
                      setFormData({
                        ...formData,
                        latitude: result.lat,
                        longitude: result.lng,
                        google_place_id: result.place_id,
                      });
                    }
                  } else {
                    showSnackbar('Please enter address and locality first', 'error');
                  }
                }}
                disabled={geocoding || !formData.address || !formData.store_locality}
              >
                {geocoding ? 'Geocoding...' : 'Get Coordinates'}
              </Button>
              
              {/* Enhanced Adjust on Map button */}
              <Button
                variant="outlined"
                color="primary"
                startIcon={<LocationIcon />}
                onClick={async () => {
                  if (formData.latitude && formData.longitude) {
                    // Direct adjustment for existing coordinates
                    setAdjustingStore({
                      ...editingStore,
                      latitude: formData.latitude,
                      longitude: formData.longitude,
                      store_name: formData.store_name
                    } as Store);
                    setMapAdjustmentOpen(true);
                  } else if (formData.store_locality) {
                    // Get city-level coordinates first, then open map for adjustment
                    const cityResult = await geocodeCityDefault(formData.store_locality);
                    if (cityResult) {
                      setFormData(prev => ({
                        ...prev,
                        latitude: cityResult.lat,
                        longitude: cityResult.lng,
                        google_place_id: cityResult.place_id
                      }));
                      setAdjustingStore({
                        ...editingStore,
                        latitude: cityResult.lat,
                        longitude: cityResult.lng,
                        store_name: formData.store_name
                      } as Store);
                      setMapAdjustmentOpen(true);
                      showSnackbar('Using city-level coordinates. Please adjust to exact location.', 'info');
                    } else {
                      showSnackbar('Please enter a valid locality first', 'error');
                    }
                  } else {
                    showSnackbar('Please enter locality to set location on map', 'error');
                  }
                }}
                disabled={!formData.store_locality}
              >
                {formData.latitude && formData.longitude ? 'Adjust on Map' : 'Set Location on Map'}
              </Button>
            </Box>
          </Box>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setIsAddDialogOpen(false)} startIcon={<CancelIcon />}>
            Cancel
          </Button>
          <Button
            onClick={handleSaveStore}
            variant="contained"
            startIcon={<SaveIcon />}
            disabled={!formData.store_name || !formData.address}
          >
            {editingStore ? 'Update' : 'Create'}
          </Button>
        </DialogActions>
      </Dialog>

      {/* Delete Confirmation Dialog */}
      <Dialog
        open={deleteConfirmOpen}
        onClose={() => setDeleteConfirmOpen(false)}
      >
        <DialogTitle>Confirm Delete</DialogTitle>
        <DialogContent>
          <Typography>
            Are you sure you want to delete the store "{storeToDelete?.store_name}"? This action cannot be undone.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDeleteConfirmOpen(false)}>
            Cancel
          </Button>
          <Button
            onClick={() => storeToDelete && handleDeleteStore(storeToDelete.store_id)}
            color="error"
            variant="contained"
          >
            Delete
          </Button>
        </DialogActions>
      </Dialog>

      {/* Map Adjustment Modal */}
      {adjustingStore && (
        <MapAdjustmentModal
          open={mapAdjustmentOpen}
          initialLocation={{
            lat: adjustingStore.latitude || 0,
            lng: adjustingStore.longitude || 0
          }}
          storeName={adjustingStore.store_name}
          onClose={() => {
            setMapAdjustmentOpen(false);
            setAdjustingStore(null);
          }}
          onConfirm={handleMapLocationConfirm}
        />
      )}

      {/* Bulk Geocoding Modal */}
      <BulkGeocodingModal
        open={bulkGeocodingModalOpen}
        onClose={() => setBulkGeocodingModalOpen(false)}
        onStart={handleBulkGeocode}
      />

      {/* Snackbar */}
      <Snackbar
        open={snackbar.open}
        autoHideDuration={6000}
        onClose={handleCloseSnackbar}
      >
        <Alert onClose={handleCloseSnackbar} severity={snackbar.severity}>
          {snackbar.message}
        </Alert>
      </Snackbar>
    </Box>
  );
};

export default StoresManagement;