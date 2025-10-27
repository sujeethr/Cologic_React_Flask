import React from 'react';
import { Box } from '@mui/material';
import SecondaryOrders from '../orders/SecondaryOrders';

/**
 * SecondaryOrdersPage - A dedicated page component for Secondary Orders
 * This component serves as a page wrapper for the SecondaryOrders component,
 * making it a complete standalone page that can be routed to independently.
 */
const SecondaryOrdersPage: React.FC = () => {
  return (
    <Box sx={{ 
      minHeight: '100vh',
      backgroundColor: 'background.default',
      pt: 2 
    }}>
      <SecondaryOrders />
    </Box>
  );
};

export default SecondaryOrdersPage;