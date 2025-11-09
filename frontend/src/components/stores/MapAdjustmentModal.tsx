import React, { useRef, useEffect, useState } from 'react';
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
} from '@mui/material';
import {
  Close as CloseIcon,
  MyLocation as MyLocationIcon,
  Place as PlaceIcon,
} from '@mui/icons-material';

interface MapAdjustmentModalProps {
  open: boolean;
  initialLocation: { lat: number; lng: number };
  storeName: string;
  onClose: () => void;
  onConfirm: (location: { lat: number; lng: number }) => void;
}

export const MapAdjustmentModal: React.FC<MapAdjustmentModalProps> = ({
  open,
  initialLocation,
  storeName,
  onClose,
  onConfirm
}) => {
  const [tempLocation, setTempLocation] = useState({ lat: 0, lng: 0 });
  const [mapLoaded, setMapLoaded] = useState(false);
  
  const mapRef = useRef<HTMLDivElement>(null);
  const mapInstanceRef = useRef<google.maps.Map | null>(null);
  const markerRef = useRef<google.maps.Marker | null>(null);

  useEffect(() => {
    if (open && initialLocation.lat !== 0 && initialLocation.lng !== 0) {
      setTempLocation({
        lat: initialLocation.lat,
        lng: initialLocation.lng
      });
      setMapLoaded(false);
      setTimeout(() => {
        initializeMap(initialLocation.lat, initialLocation.lng);
      }, 100);
    }
  }, [open, initialLocation]);

  const initializeMap = async (outletLat: number, outletLng: number) => {
    if (!mapRef.current) return;
    
    if (outletLat === 0 || outletLng === 0) {
      console.warn("Coordinates not set yet — not initializing map.");
      return;
    }
    
    try {
      // Check if Google Maps is already loaded
      if (!(window as any).google || !(window as any).google.maps) {
        console.error('Google Maps API not loaded');
        return;
      }

      const { google } = window as any;
      
      const mapOptions: google.maps.MapOptions = {
        zoom: 16,
        center: { lat: outletLat, lng: outletLng },
        mapTypeId: google.maps.MapTypeId.ROADMAP,
        streetViewControl: false,
        mapTypeControl: false,
        fullscreenControl: false,
        gestureHandling: 'cooperative'
      };

      const map = new google.maps.Map(mapRef.current, mapOptions);
      mapInstanceRef.current = map;

      // Wait for map to be fully initialized
      google.maps.event.addListenerOnce(map, 'idle', () => {
        // Add draggable marker for store location
        const storeMarker = new google.maps.Marker({
          position: { lat: outletLat, lng: outletLng },
          map: map,
          draggable: true,
          title: `${storeName} - Drag to adjust location`,
          icon: {
            path: google.maps.SymbolPath.BACKWARD_CLOSED_ARROW,
            scale: 8,
            fillColor: '#1976d2',
            fillOpacity: 0.8,
            strokeColor: '#FFFFFF',
            strokeWeight: 2,
          }
        });
        
        markerRef.current = storeMarker;
        
        // Update temp location when marker is dragged
        storeMarker.addListener('dragend', () => {
          const position = storeMarker.getPosition();
          if (position) {
            const newLocation = {
              lat: position.lat(),
              lng: position.lng()
            };
            setTempLocation(newLocation);
          }
        });

        // Update marker position when map is clicked
        map.addListener('click', (event: any) => {
          const clickedLocation = event.latLng;
          const newLocation = {
            lat: clickedLocation.lat(),
            lng: clickedLocation.lng()
          };
          
          storeMarker.setPosition(clickedLocation);
          setTempLocation(newLocation);
        });

        setMapLoaded(true);
      });
    } catch (error) {
      console.error('Error initializing map:', error);
    }
  };

  const handleConfirm = () => {
    if (tempLocation.lat !== 0 && tempLocation.lng !== 0) {
      onConfirm(tempLocation);
    }
    onClose();
  };

  const handleClose = () => {
    // Reset temp location
    setTempLocation({ lat: 0, lng: 0 });
    onClose();
  };

  return (
    <Dialog 
      open={open} 
      onClose={handleClose}
      maxWidth="md"
      fullWidth
      PaperProps={{
        sx: { height: '80vh', maxHeight: '600px' }
      }}
    >
      <DialogTitle>
        <Box display="flex" alignItems="center" justifyContent="space-between">
          <Box display="flex" alignItems="center" gap={1}>
            <PlaceIcon color="primary" />
            <Typography variant="h6">
              Adjust Store Location
            </Typography>
          </Box>
          <IconButton onClick={handleClose} size="small">
            <CloseIcon />
          </IconButton>
        </Box>
        <Typography variant="subtitle2" color="text.secondary">
          {storeName}
        </Typography>
      </DialogTitle>
      
      <DialogContent sx={{ p: 0, position: 'relative' }}>
        <div ref={mapRef} style={{ width: '100%', height: '100%', minHeight: '400px' }} />
        
        {!mapLoaded && (
          <Box
            sx={{
              position: 'absolute',
              inset: 0,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              bgcolor: 'grey.100'
            }}
          >
            <Box textAlign="center">
              <CircularProgress size={40} sx={{ mb: 2 }} />
              <Typography variant="body2" color="text.secondary">
                Loading map...
              </Typography>
            </Box>
          </Box>
        )}
      </DialogContent>
      
      <DialogActions sx={{ p: 3, flexDirection: 'column', gap: 2 }}>
        <Box textAlign="center" width="100%">
          <Box display="flex" alignItems="center" justifyContent="center" mb={1}>
            <MyLocationIcon color="primary" fontSize="small" />
          </Box>
          <Typography variant="body2" color="text.secondary" gutterBottom>
            🎯 Drag the marker or click on the map to adjust the store location
          </Typography>
          {tempLocation.lat !== 0 && tempLocation.lng !== 0 && (
            <Typography variant="caption" color="text.secondary">
              {tempLocation.lat.toFixed(6)}, {tempLocation.lng.toFixed(6)}
            </Typography>
          )}
        </Box>
        
        <Box display="flex" gap={2} width="100%" justifyContent="flex-end">
          <Button
            onClick={handleClose}
            variant="outlined"
            color="inherit"
          >
            Cancel
          </Button>
          <Button
            onClick={handleConfirm}
            variant="contained"
            color="primary"
            disabled={tempLocation.lat === 0 || tempLocation.lng === 0}
          >
            Update Location
          </Button>
        </Box>
      </DialogActions>
    </Dialog>
  );
};

export default MapAdjustmentModal;