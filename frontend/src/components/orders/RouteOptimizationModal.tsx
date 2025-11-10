import React, { useState, useEffect, useRef } from 'react';
import {
  Dialog,
  DialogTitle,
  DialogContent,
  DialogActions,
  Button,
  Typography,
  Box,
  CircularProgress,
  IconButton,
  Paper,
  List,
  ListItem,
  ListItemText,
  ListItemIcon,
  Chip,
  Alert,
  Divider,
  Stack
} from '@mui/material';
import {
  Close as CloseIcon,
  Route as RouteIcon,
  Place as PlaceIcon,
  LocalShipping as TruckIcon,
  CheckCircle as CheckCircleIcon,
  Schedule as ScheduleIcon,
  Navigation as NavigationIcon,
  MyLocation as MyLocationIcon
} from '@mui/icons-material';
import { ordersApiService } from '../../services/ordersApi';

// Utility function to calculate distance between two points using Haversine formula
const calculateDistance = (lat1: number, lon1: number, lat2: number, lon2: number): number => {
  const R = 6371; // Earth's radius in kilometers
  const dLat = (lat2 - lat1) * Math.PI / 180;
  const dLon = (lon2 - lon1) * Math.PI / 180;
  const a = 
    Math.sin(dLat/2) * Math.sin(dLat/2) +
    Math.cos(lat1 * Math.PI / 180) * Math.cos(lat2 * Math.PI / 180) * 
    Math.sin(dLon/2) * Math.sin(dLon/2);
  const c = 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1-a));
  return R * c;
};

// TSP solver using nearest neighbor heuristic
const solveTSP = (outlets: TripOutlet[], warehouseLat: number, warehouseLon: number): TripOutlet[] => {
  if (outlets.length === 0) return [];
  if (outlets.length === 1) return outlets;

  // Create points array with warehouse as starting point
  const points = [
    { lat: warehouseLat, lon: warehouseLon, outlet: null }, 
    ...outlets.map(outlet => ({ 
      lat: outlet.latitude!, 
      lon: outlet.longitude!, 
      outlet 
    }))
  ];
  
  // Create distance matrix
  const distanceMatrix: number[][] = [];
  for (let i = 0; i < points.length; i++) {
    distanceMatrix[i] = [];
    for (let j = 0; j < points.length; j++) {
      distanceMatrix[i][j] = calculateDistance(points[i].lat, points[i].lon, points[j].lat, points[j].lon);
    }
  }

  // Nearest neighbor algorithm starting from warehouse (index 0)
  const visited = new Set<number>();
  const route: number[] = [];
  let currentIndex = 0; // Start at warehouse
  visited.add(currentIndex);

  while (visited.size < points.length) {
    let nearestIndex = -1;
    let nearestDistance = Infinity;

    for (let i = 1; i < points.length; i++) { // Skip warehouse (index 0) for destinations
      if (!visited.has(i)) {
        const distance = distanceMatrix[currentIndex][i];
        if (distance < nearestDistance) {
          nearestDistance = distance;
          nearestIndex = i;
        }
      }
    }

    if (nearestIndex !== -1) {
      visited.add(nearestIndex);
      route.push(nearestIndex);
      currentIndex = nearestIndex;
    }
  }

  // Return outlets in optimal order (excluding warehouse)
  return route.map(index => points[index].outlet!).filter(Boolean);
};

interface TripOrder {
  order_no: number;
  order_number: string;
  brand_name: string;
  status: string;
  order_qty: number;
  invoice_amount: number;
  delivery_reqd_date?: string;
  booking_date?: string;
  invoice_id: string;
  order_city: string;
  order_locality: string;
}

interface TripOutlet {
  store_id: number;
  store_name: string;
  address: string;
  latitude: number | null;
  longitude: number | null;
  orders: TripOrder[];
  total_orders: number;
  total_qty: number;
  total_amount: number;
  status: 'Pending' | 'In Progress' | 'Completed';
  delivery_sequence?: number; // Pre-computed delivery order from trip_assignments
}

interface TripInfo {
  trip_id: number;
  trip_date: string;
  trip_city: string;
  trip_type: string;
  trip_vehicle_id: string;
  assigned_driver: number | null;
}

interface VehicleInfo {
  vehicleid: string;
  vehiclename: string;
  vehicletype: string;
  vehiclecapacity: number;
  city: string;
}

interface WarehouseInfo {
  warehouse_id: number | null;
  warehouse_name: string | null;
  warehouse_city: string;
  latitude: number | null;
  longitude: number | null;
}

interface TripRoutesData {
  trip_info: TripInfo;
  vehicle_info: VehicleInfo | null;
  warehouse_info: WarehouseInfo;
  outlets: TripOutlet[];
  is_pre_computed?: boolean; // Flag to indicate pre-computed vs real-time data
}

interface RouteOptimizationModalProps {
  open: boolean;
  tripId: number | null;
  onClose: () => void;
}

export const RouteOptimizationModal: React.FC<RouteOptimizationModalProps> = ({
  open,
  tripId,
  onClose
}) => {
  const [tripData, setTripData] = useState<TripRoutesData | null>(null);
  const [optimizedOutlets, setOptimizedOutlets] = useState<TripOutlet[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mapLoaded, setMapLoaded] = useState(false);
  const [showDirections, setShowDirections] = useState(false);
  const [loadingDirections, setLoadingDirections] = useState(false);
  const [confirmingTrip, setConfirmingTrip] = useState(false);
  
  const mapRef = useRef<HTMLDivElement>(null);
  const mapInstanceRef = useRef<google.maps.Map | null>(null);
  const markersRef = useRef<google.maps.Marker[]>([]);
  const directionsRendererRef = useRef<google.maps.DirectionsRenderer | google.maps.DirectionsRenderer[] | null>(null);

  // Load trip data
  useEffect(() => {
    if (open && tripId) {
      loadTripData();
    }
  }, [open, tripId]);

  // Initialize map when trip data is loaded
  useEffect(() => {
    if (tripData && tripData.outlets.length > 0 && open) {
      setTimeout(() => {
        initializeMap();
      }, 100);
    }
  }, [tripData, open]);

  const loadTripData = async () => {
    if (!tripId) return;
    
    try {
      setLoading(true);
      setError(null);
      
      // Use pre-computed trip assignments instead of real-time optimization
      const response = await ordersApiService.getTripAssignments(tripId);
      
      if (response.isSuccess) {
        setTripData(response.data);
        
        // Check if we have pre-computed assignments
        if (response.data.is_pre_computed && response.data.outlets.length > 0) {
          // Use pre-computed optimized sequence
          console.log(`✅ Loading pre-computed route with ${response.data.outlets.length} outlets`);
          setOptimizedOutlets(response.data.outlets);
        } else if (response.data.outlets.length > 0) {
          // Fallback: No pre-computed assignments found
          console.warn('⚠️ No pre-computed assignments found. Trip may not be confirmed yet.');
          setError('Trip not confirmed yet. Please confirm the trip first to view optimized route.');
          setOptimizedOutlets([]);
        } else {
          console.warn('⚠️ No outlets found for this trip');
          setError('No outlets found for this trip.');
          setOptimizedOutlets([]);
        }
      } else {
        setError(response.message || 'Failed to load trip data');
      }
    } catch (error) {
      console.error('Error loading trip assignments:', error);
      setError('Failed to load trip data');
    } finally {
      setLoading(false);
    }
  };

  const initializeMap = async () => {
    if (!mapRef.current || !tripData || !tripData.outlets.length) return;
    
    try {
      // Check if Google Maps is loaded
      if (!(window as any).google || !(window as any).google.maps) {
        console.error('Google Maps API not loaded');
        return;
      }

      const { google } = window as any;
      
      // Get outlets with valid coordinates
      const validOutlets = tripData.outlets.filter(outlet => outlet.latitude && outlet.longitude);
      if (validOutlets.length === 0) {
        setError('No outlets have valid coordinates');
        return;
      }

      // Calculate map center
      const centerLat = validOutlets.reduce((sum, outlet) => sum + outlet.latitude!, 0) / validOutlets.length;
      const centerLng = validOutlets.reduce((sum, outlet) => sum + outlet.longitude!, 0) / validOutlets.length;

      const mapOptions: google.maps.MapOptions = {
        zoom: 12,
        center: { lat: centerLat, lng: centerLng },
        mapTypeId: google.maps.MapTypeId.ROADMAP,
        streetViewControl: false,
        mapTypeControl: false,
        fullscreenControl: false
      };

      const map = new google.maps.Map(mapRef.current, mapOptions);
      mapInstanceRef.current = map;

      // Clear existing markers
      markersRef.current.forEach(marker => marker.setMap(null));
      markersRef.current = [];

      // Add markers for outlets
      optimizedOutlets.forEach((outlet, index) => {
        if (!outlet.latitude || !outlet.longitude) return;

        const statusColors = {
          'Completed': '#4caf50',
          'In Progress': '#ff9800', 
          'Pending': '#f44336'
        };

        const marker = new google.maps.Marker({
          position: { lat: outlet.latitude, lng: outlet.longitude },
          map: map,
          title: outlet.store_name,
          label: {
            text: (index + 1).toString(),
            color: 'white',
            fontSize: '12px',
            fontWeight: 'bold'
          },
          icon: {
            path: google.maps.SymbolPath.CIRCLE,
            scale: 15,
            fillColor: statusColors[outlet.status] || '#999',
            fillOpacity: 0.8,
            strokeColor: '#fff',
            strokeWeight: 2
          }
        });

        // Create info window for outlet details
        const infoWindow = new google.maps.InfoWindow({
          content: createInfoWindowContent(outlet)
        });

        marker.addListener('click', () => {
          infoWindow.open(map, marker);
        });

        markersRef.current.push(marker);
      });

      // Add warehouse marker if coordinates are available
      if (tripData.warehouse_info?.latitude && tripData.warehouse_info?.longitude) {
        const warehouseMarker = new google.maps.Marker({
          position: { 
            lat: tripData.warehouse_info.latitude, 
            lng: tripData.warehouse_info.longitude 
          },
          map: map,
          title: tripData.warehouse_info.warehouse_name || 'Warehouse',
          icon: {
            url: 'data:image/svg+xml;charset=UTF-8,' + encodeURIComponent(`
              <svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">
                <!-- Warehouse Building -->
                <rect x="4" y="12" width="24" height="16" fill="#FF8C00" stroke="#B8660A" stroke-width="1.5"/>
                
                <!-- Roof -->
                <polygon points="2,12 16,4 30,12" fill="#D2691E" stroke="#B8660A" stroke-width="1"/>
                
                <!-- Large Door -->
                <rect x="12" y="18" width="8" height="10" fill="#8B4513" stroke="#654321" stroke-width="1"/>
                <circle cx="18.5" cy="23" r="0.8" fill="#FFD700"/>
                
                <!-- Windows -->
                <rect x="6" y="15" width="3" height="3" fill="#87CEEB" stroke="#4682B4" stroke-width="0.5"/>
                <rect x="23" y="15" width="3" height="3" fill="#87CEEB" stroke="#4682B4" stroke-width="0.5"/>
                
                <!-- Loading Dock -->
                <rect x="6" y="22" width="4" height="6" fill="#CD853F" stroke="#B8660A" stroke-width="1"/>
                <rect x="22" y="22" width="4" height="6" fill="#CD853F" stroke="#B8660A" stroke-width="1"/>
                
                <!-- Sign -->
                <rect x="8" y="8" width="16" height="3" fill="#FFFFFF" stroke="#B8660A" stroke-width="1"/>
                <text x="16" y="10.2" text-anchor="middle" font-family="Arial" font-size="2.5" fill="#FF8C00" font-weight="bold">WAREHOUSE</text>
              </svg>
            `),
            scaledSize: new google.maps.Size(32, 32),
            anchor: new google.maps.Point(16, 32)
          }
        });

        const warehouseInfoWindow = new google.maps.InfoWindow({
          content: `
            <div style="max-width: 200px;">
              <div style="font-weight: bold; color: #FF8C00; margin-bottom: 4px;">
                🏭 ${tripData.warehouse_info.warehouse_name || 'Warehouse'}
              </div>
              <div style="font-size: 12px; color: #666;">
                📍 Starting Point - ${tripData.warehouse_info.warehouse_city}
              </div>
            </div>
          `
        });

        warehouseMarker.addListener('click', () => {
          warehouseInfoWindow.open(map, warehouseMarker);
        });

        markersRef.current.push(warehouseMarker);
      }

      setMapLoaded(true);
      
      // Automatically show route directions after map is loaded
      setTimeout(() => {
        showRouteDirections();
      }, 500);
      
    } catch (error) {
      console.error('Error initializing map:', error);
      setError('Failed to initialize map');
    }
  };

  const createInfoWindowContent = (outlet: TripOutlet): string => {
    const ordersHtml = outlet.orders.map(order => `
      <div style="margin: 4px 0; padding: 4px; border-left: 3px solid #1976d2;">
        <div style="font-weight: bold; color: #1976d2;">${order.order_number}</div>
        <div style="font-size: 12px; color: #666;">
          ${order.brand_name} | Qty: ${order.order_qty} | ₹${order.invoice_amount}
        </div>
        <div style="font-size: 11px; color: ${getStatusColor(order.status)};">
          Status: ${order.status}
        </div>
      </div>
    `).join('');

    return `
      <div style="max-width: 300px;">
        <div style="font-weight: bold; color: #333; margin-bottom: 8px;">
          ${outlet.store_name}
        </div>
        <div style="font-size: 12px; color: #666; margin-bottom: 8px;">
          ${outlet.address}
        </div>
        <div style="margin-bottom: 8px;">
          <span style="background: ${getStatusColor(outlet.status)}; color: white; padding: 2px 6px; border-radius: 4px; font-size: 11px;">
            ${outlet.status}
          </span>
        </div>
        <div style="border-top: 1px solid #eee; padding-top: 8px;">
          <strong>Orders (${outlet.total_orders}):</strong>
          ${ordersHtml}
        </div>
      </div>
    `;
  };

  const getStatusColor = (status: string): string => {
    switch (status) {
      case 'Completed': return '#4caf50';
      case 'In Progress': return '#ff9800';
      case 'Pending': return '#f44336';
      default: return '#999';
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'Completed': return <CheckCircleIcon sx={{ color: '#4caf50' }} />;
      case 'In Progress': return <ScheduleIcon sx={{ color: '#ff9800' }} />;
      case 'Pending': return <PlaceIcon sx={{ color: '#f44336' }} />;
      default: return <PlaceIcon sx={{ color: '#999' }} />;
    }
  };

  const showRouteDirections = async () => {
    if (!mapInstanceRef.current || !optimizedOutlets.length || !tripData) return;

    try {
      setLoadingDirections(true);
      const { google } = window as any;
      const directionsService = new google.maps.DirectionsService();
      
      // Clear existing directions renderers
      if (directionsRendererRef.current) {
        if (Array.isArray(directionsRendererRef.current)) {
          directionsRendererRef.current.forEach(renderer => renderer.setMap(null));
        } else {
          directionsRendererRef.current.setMap(null);
        }
      }

      // Determine starting point: warehouse or first outlet
      let origin: google.maps.LatLngLiteral;
      if (tripData.warehouse_info?.latitude && tripData.warehouse_info?.longitude) {
        origin = { 
          lat: tripData.warehouse_info.latitude, 
          lng: tripData.warehouse_info.longitude 
        };
      } else {
        origin = { 
          lat: optimizedOutlets[0].latitude!, 
          lng: optimizedOutlets[0].longitude! 
        };
      }

      // Prepare all waypoints
      let allWaypoints: google.maps.DirectionsWaypoint[];
      let finalDestination: google.maps.LatLngLiteral;

      if (tripData.warehouse_info?.latitude && tripData.warehouse_info?.longitude) {
        // Round trip: warehouse -> outlets -> warehouse
        allWaypoints = optimizedOutlets.map(outlet => ({
          location: { lat: outlet.latitude!, lng: outlet.longitude! },
          stopover: true
        }));
        finalDestination = origin; // Return to warehouse
      } else {
        // One-way trip: first outlet -> other outlets -> last outlet
        allWaypoints = optimizedOutlets.slice(1, -1).map(outlet => ({
          location: { lat: outlet.latitude!, lng: outlet.longitude! },
          stopover: true
        }));
        finalDestination = { 
          lat: optimizedOutlets[optimizedOutlets.length - 1].latitude!, 
          lng: optimizedOutlets[optimizedOutlets.length - 1].longitude! 
        };
      }

      // Google Maps limit: maximum 25 waypoints total (23 intermediate + origin + destination)
      const MAX_WAYPOINTS_PER_REQUEST = 23;
      
      if (allWaypoints.length <= MAX_WAYPOINTS_PER_REQUEST) {
        // Single route - can handle all waypoints in one request
        await createSingleRoute(directionsService, origin, finalDestination, allWaypoints);
      } else {
        // Multiple routes needed - split into segments
        await createSegmentedRoutes(directionsService, origin, finalDestination, allWaypoints);
      }

      setShowDirections(true);
      console.log('✅ Route directions loaded successfully');
      
    } catch (error) {
      console.error('Error showing directions:', error);
    } finally {
      setLoadingDirections(false);
    }
  };

  const createSingleRoute = async (
    directionsService: google.maps.DirectionsService,
    origin: google.maps.LatLngLiteral,
    destination: google.maps.LatLngLiteral,
    waypoints: google.maps.DirectionsWaypoint[]
  ) => {
    return new Promise<void>((resolve, reject) => {
      const request: google.maps.DirectionsRequest = {
        origin: origin,
        destination: destination,
        waypoints: waypoints,
        optimizeWaypoints: false, // We already optimized the route
        travelMode: google.maps.TravelMode.DRIVING
      };

      directionsService.route(request, (result: any, status: any) => {
        if (status === 'OK') {
          const directionsRenderer = new google.maps.DirectionsRenderer({
            draggable: false,
            panel: null,
            polylineOptions: {
              strokeColor: '#4285f4',
              strokeWeight: 4,
              strokeOpacity: 0.8
            },
            markerOptions: {
              visible: false // Hide default markers since we have custom ones
            }
          });
          
          directionsRenderer.setMap(mapInstanceRef.current);
          directionsRenderer.setDirections(result);
          directionsRendererRef.current = directionsRenderer;
          resolve();
        } else {
          console.error('❌ Directions request failed:', status);
          handleDirectionsError(status);
          reject(new Error(status));
        }
      });
    });
  };

  const createSegmentedRoutes = async (
    directionsService: google.maps.DirectionsService,
    origin: google.maps.LatLngLiteral,
    finalDestination: google.maps.LatLngLiteral,
    allWaypoints: google.maps.DirectionsWaypoint[]
  ) => {
    const MAX_WAYPOINTS_PER_REQUEST = 23;
    const renderers: google.maps.DirectionsRenderer[] = [];
    
    console.log(`🔄 Creating segmented routes for ${allWaypoints.length} waypoints`);

    // Create segments
    for (let i = 0; i < allWaypoints.length; i += MAX_WAYPOINTS_PER_REQUEST) {
      const segmentWaypoints = allWaypoints.slice(i, i + MAX_WAYPOINTS_PER_REQUEST);
      
      // Determine segment origin and destination
      let segmentOrigin: google.maps.LatLngLiteral;
      let segmentDestination: google.maps.LatLngLiteral;
      
      if (i === 0) {
        // First segment: starts from actual origin
        segmentOrigin = origin;
      } else {
        // Subsequent segments: start from last waypoint of previous segment
        segmentOrigin = allWaypoints[i - 1].location as google.maps.LatLngLiteral;
      }
      
      if (i + MAX_WAYPOINTS_PER_REQUEST >= allWaypoints.length) {
        // Last segment: ends at final destination
        segmentDestination = finalDestination;
      } else {
        // Intermediate segment: ends at last waypoint of current segment
        segmentDestination = segmentWaypoints[segmentWaypoints.length - 1].location as google.maps.LatLngLiteral;
        // Remove the last waypoint since it becomes the destination
        segmentWaypoints.pop();
      }

      try {
        const renderer = await createRouteSegment(
          directionsService, 
          segmentOrigin, 
          segmentDestination, 
          segmentWaypoints,
          i === 0 ? '#4285f4' : '#ff6b6b' // Different colors for segments
        );
        renderers.push(renderer);
        
        // Add delay between requests to avoid rate limiting
        if (i + MAX_WAYPOINTS_PER_REQUEST < allWaypoints.length) {
          await new Promise(resolve => setTimeout(resolve, 200));
        }
      } catch (error) {
        console.error(`❌ Failed to create route segment ${i / MAX_WAYPOINTS_PER_REQUEST + 1}:`, error);
      }
    }

    directionsRendererRef.current = renderers;
    console.log(`✅ Created ${renderers.length} route segments`);
  };

  const createRouteSegment = async (
    directionsService: google.maps.DirectionsService,
    origin: google.maps.LatLngLiteral,
    destination: google.maps.LatLngLiteral,
    waypoints: google.maps.DirectionsWaypoint[],
    color: string = '#4285f4'
  ): Promise<google.maps.DirectionsRenderer> => {
    return new Promise((resolve, reject) => {
      const request: google.maps.DirectionsRequest = {
        origin: origin,
        destination: destination,
        waypoints: waypoints,
        optimizeWaypoints: false,
        travelMode: google.maps.TravelMode.DRIVING
      };

      directionsService.route(request, (result: any, status: any) => {
        if (status === 'OK') {
          const directionsRenderer = new google.maps.DirectionsRenderer({
            draggable: false,
            panel: null,
            polylineOptions: {
              strokeColor: color,
              strokeWeight: 4,
              strokeOpacity: 0.8
            },
            markerOptions: {
              visible: false
            }
          });
          
          directionsRenderer.setMap(mapInstanceRef.current);
          directionsRenderer.setDirections(result);
          resolve(directionsRenderer);
        } else {
          console.error(`❌ Route segment failed:`, status);
          handleDirectionsError(status);
          reject(new Error(status));
        }
      });
    });
  };

  const handleDirectionsError = (status: string) => {
    let errorMessage = 'Failed to load route directions';
    switch (status) {
      case 'ZERO_RESULTS':
        errorMessage = 'No route could be found between the locations';
        break;
      case 'OVER_QUERY_LIMIT':
        errorMessage = 'Too many requests. Please try again later';
        break;
      case 'REQUEST_DENIED':
        errorMessage = 'Directions service denied the request';
        break;
      case 'INVALID_REQUEST':
        errorMessage = 'Invalid directions request';
        break;
      default:
        errorMessage = `Directions error: ${status}`;
    }
    console.warn(`⚠️ ${errorMessage}`);
    // You could show an error snackbar here if needed
  };

  const handleConfirmTrip = async () => {
    if (!tripId) return;
    
    try {
      setConfirmingTrip(true);
      console.log(`🎯 Confirming trip ${tripId}...`);
      
      const response = await ordersApiService.confirmTrip(tripId);
      
      if (response.isSuccess) {
        console.log(`✅ Trip ${tripId} confirmed successfully`);
        // Reload trip data to show pre-computed route
        await loadTripData();
      } else {
        setError(response.message || 'Failed to confirm trip');
      }
    } catch (error) {
      console.error('Error confirming trip:', error);
      setError('Failed to confirm trip');
    } finally {
      setConfirmingTrip(false);
    }
  };

  const clearDirections = () => {
    if (directionsRendererRef.current) {
      if (Array.isArray(directionsRendererRef.current)) {
        directionsRendererRef.current.forEach(renderer => renderer.setMap(null));
      } else {
        directionsRendererRef.current.setMap(null);
      }
      setShowDirections(false);
    }
  };

  const handleClose = () => {
    // Clear map resources
    if (directionsRendererRef.current) {
      if (Array.isArray(directionsRendererRef.current)) {
        directionsRendererRef.current.forEach(renderer => renderer.setMap(null));
      } else {
        directionsRendererRef.current.setMap(null);
      }
    }
    markersRef.current.forEach(marker => marker.setMap(null));
    markersRef.current = [];
    mapInstanceRef.current = null;
    
    // Reset state
    setTripData(null);
    setOptimizedOutlets([]);
    setMapLoaded(false);
    setShowDirections(false);
    setLoadingDirections(false);
    setConfirmingTrip(false);
    setError(null);
    
    onClose();
  };

  if (!tripId) return null;

  return (
    <Dialog
      open={open}
      onClose={handleClose}
      maxWidth="lg"
      fullWidth
      PaperProps={{
        sx: { height: '90vh', maxHeight: '800px' }
      }}
    >
      <DialogTitle sx={{ pb: 1 }}>
        <Box display="flex" alignItems="center" justifyContent="space-between">
          <Box display="flex" alignItems="center" gap={1}>
            <RouteIcon color="primary" />
            <Typography variant="h6">
              {tripData?.is_pre_computed ? 'View Optimized Route' : 'Optimize Route'} - Trip {tripId}
            </Typography>
            {tripData?.is_pre_computed && (
              <Chip 
                label="Confirmed" 
                color="success" 
                size="small" 
                sx={{ ml: 1 }}
              />
            )}
          </Box>
          <IconButton onClick={handleClose} size="small">
            <CloseIcon />
          </IconButton>
        </Box>
        {tripData && (
          <Box sx={{ mt: 1 }}>
            <Typography variant="body2" color="text.secondary">
              {tripData.trip_info.trip_city} • {tripData.trip_info.trip_date ? new Date(tripData.trip_info.trip_date).toLocaleDateString() : 'Date not set'}
              {tripData.vehicle_info && ` • ${tripData.vehicle_info.vehiclename} (${tripData.vehicle_info.vehicleid})`}
            </Typography>
            {tripData.warehouse_info && (
              <Typography variant="caption" color="text.secondary" display="block">
                Starting from: {tripData.warehouse_info.warehouse_name || 'Warehouse'} 
                {tripData.warehouse_info.latitude && tripData.warehouse_info.longitude ? ' 📍' : ' (⚠️ No coordinates)'}
                {showDirections && directionsRendererRef.current && Array.isArray(directionsRendererRef.current) && (
                  <span style={{ marginLeft: 8, color: '#ff6b6b' }}>
                    • {directionsRendererRef.current.length} route segments
                  </span>
                )}
              </Typography>
            )}
          </Box>
        )}
      </DialogTitle>

      <DialogContent sx={{ p: 0, display: 'flex', height: '100%' }}>
        {loading && (
          <Box display="flex" justifyContent="center" alignItems="center" width="100%" height="400px">
            <CircularProgress />
          </Box>
        )}

        {error && (
          <Box p={2} width="100%">
            <Alert severity="error">{error}</Alert>
          </Box>
        )}

        {tripData && !loading && (
          <>
            {/* Map Section */}
            <Box sx={{ flex: 1, position: 'relative' }}>
              <div ref={mapRef} style={{ width: '100%', height: '100%', minHeight: '400px' }} />
              
              {mapLoaded && optimizedOutlets.length > 1 && (
                <Box sx={{ position: 'absolute', top: 10, right: 10, zIndex: 1000 }}>
                  <Button
                    variant="contained"
                    size="small"
                    startIcon={showDirections ? <MyLocationIcon /> : <NavigationIcon />}
                    onClick={showDirections ? clearDirections : showRouteDirections}
                    sx={{ 
                      backgroundColor: showDirections ? '#ff5722' : '#2196f3',
                      color: 'white',
                      fontWeight: 'bold',
                      boxShadow: 3,
                      '&:hover': {
                        backgroundColor: showDirections ? '#e64a19' : '#1976d2',
                      }
                    }}
                  >
                    {showDirections ? 'Hide Route' : 'Show Route'}
                  </Button>
                </Box>
              )}
            </Box>

            {/* Outlets List Section */}
            <Box sx={{ width: 300, borderLeft: '1px solid #e0e0e0', display: 'flex', flexDirection: 'column' }}>
              <Box sx={{ p: 2, borderBottom: '1px solid #e0e0e0' }}>
                <Typography variant="h6" gutterBottom>
                  Route Sequence ({optimizedOutlets.length} stops)
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  Optimized for shortest distance
                </Typography>
              </Box>
              
              <Box sx={{ flex: 1, overflow: 'auto' }}>
                <List dense>
                  {optimizedOutlets.map((outlet, index) => (
                    <React.Fragment key={outlet.store_id}>
                      <ListItem sx={{ py: 1 }}>
                        <ListItemIcon sx={{ minWidth: 36 }}>
                          <Box
                            sx={{
                              width: 24,
                              height: 24,
                              borderRadius: '50%',
                              backgroundColor: getStatusColor(outlet.status),
                              color: 'white',
                              display: 'flex',
                              alignItems: 'center',
                              justifyContent: 'center',
                              fontSize: '12px',
                              fontWeight: 'bold'
                            }}
                          >
                            {index + 1}
                          </Box>
                        </ListItemIcon>
                        <ListItemText
                          primary={
                            <Box>
                              <Typography variant="subtitle2" sx={{ fontWeight: 600 }}>
                                {outlet.store_name}
                              </Typography>
                              <Chip
                                label={outlet.status}
                                size="small"
                                sx={{
                                  mt: 0.5,
                                  backgroundColor: getStatusColor(outlet.status),
                                  color: 'white',
                                  fontSize: '10px',
                                  height: 18
                                }}
                              />
                            </Box>
                          }
                          secondary={
                            <Box sx={{ mt: 1 }}>
                              <Typography variant="caption" display="block" color="text.secondary">
                                {outlet.address}
                              </Typography>
                              <Typography variant="caption" display="block" sx={{ mt: 0.5 }}>
                                {outlet.total_orders} orders • {outlet.total_qty} items • ₹{outlet.total_amount.toLocaleString()}
                              </Typography>
                            </Box>
                          }
                        />
                      </ListItem>
                      {index < optimizedOutlets.length - 1 && <Divider />}
                    </React.Fragment>
                  ))}
                </List>
              </Box>
            </Box>
          </>
        )}
      </DialogContent>

      <DialogActions sx={{ p: 2, borderTop: '1px solid #e0e0e0' }}>
        <Button onClick={handleClose} variant="outlined">
          Close
        </Button>
        
        {/* Show different buttons based on trip state */}
        {tripData && !tripData.is_pre_computed && (
          <Button
            variant="contained"
            color="primary"
            startIcon={confirmingTrip ? <CircularProgress size={20} /> : <TruckIcon />}
            onClick={handleConfirmTrip}
            disabled={confirmingTrip}
          >
            {confirmingTrip ? 'Confirming Trip...' : 'Confirm Trip'}
          </Button>
        )}
        
        {tripData && tripData.is_pre_computed && optimizedOutlets.length > 0 && (
          <>
            {mapLoaded && (
              <Button
                variant={showDirections ? "outlined" : "contained"}
                startIcon={loadingDirections ? <CircularProgress size={20} /> : (showDirections ? <CloseIcon /> : <RouteIcon />)}
                onClick={showDirections ? clearDirections : showRouteDirections}
                color={showDirections ? "secondary" : "primary"}
                disabled={loadingDirections}
              >
                {loadingDirections ? 'Loading Route...' : (showDirections ? 'Hide Route' : 'Show Route')}
              </Button>
            )}
            
            <Button
              variant="contained"
              startIcon={<TruckIcon />}
              onClick={() => {
                // Here you could implement functionality to save the optimized route
                // or navigate to a delivery tracking interface
                console.log('Start delivery with optimized route:', optimizedOutlets);
              }}
            >
              Start Delivery
            </Button>
          </>
        )}
      </DialogActions>
    </Dialog>
  );
};

export default RouteOptimizationModal;