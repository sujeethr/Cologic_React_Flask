import React, { useEffect } from 'react';
import { Box, Button, Typography, Paper } from '@mui/material';
import { Google as GoogleIcon } from '@mui/icons-material';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';

const MobileLogin: React.FC = () => {
  const navigate = useNavigate();
  const { signInWithGoogle, loading, error, isAuthenticated } = useAuth();

  // Redirect to dashboard if already authenticated
  useEffect(() => {
    if (isAuthenticated) {
      navigate('/mobile/dashboard', { replace: true });
    }
  }, [isAuthenticated, navigate]);

  const handleGoogleLogin = async () => {
    try {
      await signInWithGoogle();
      // Navigation will happen via useEffect when isAuthenticated changes
    } catch (error) {
      console.error('Login failed:', error);
    }
  };

  return (
    <Box 
      display="flex" 
      justifyContent="center" 
      alignItems="center" 
      minHeight="100vh"
      sx={{ backgroundColor: '#f5f5f5', padding: 2 }}
    >
      <Paper 
        elevation={3}
        sx={{ 
          padding: 4, 
          maxWidth: 400, 
          width: '100%',
          textAlign: 'center'
        }}
      >
        <Typography variant="h4" gutterBottom color="primary">
          Cologic Driver App
        </Typography>
        
        <Typography variant="body1" gutterBottom sx={{ mb: 3 }}>
          Sign in with your Google account to access your delivery beats
        </Typography>
        
        {error && (
          <Typography color="error" sx={{ mb: 2 }}>
            {error}
          </Typography>
        )}
        
        <Button
          variant="contained"
          startIcon={<GoogleIcon />}
          onClick={handleGoogleLogin}
          disabled={loading}
          fullWidth
          size="large"
          sx={{ 
            backgroundColor: '#4285f4',
            '&:hover': { backgroundColor: '#3367d6' },
            py: 1.5
          }}
        >
          {loading ? 'Signing in...' : 'Sign in with Google'}
        </Button>
        
        <Typography variant="caption" sx={{ mt: 2, display: 'block', color: 'text.secondary' }}>
          Only authorized delivery personnel can access this app
        </Typography>
      </Paper>
    </Box>
  );
};

export default MobileLogin;