// src/pages/auth/LoginPage.js
import React, { useState, useEffect, useContext, useRef } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  Box,
  Card,
  TextField,
  Button,
  Typography,
  InputAdornment,
  Fade,
  IconButton,
  Snackbar,
  Alert
} from '@mui/material';
import { Lock, Person, Visibility, VisibilityOff } from '@mui/icons-material';
import { AuthContext } from '../../contexts/AuthContext';
import { isProTechExperience } from '../../utils/uiExperience';

const THEME = {
  primary: '#0DA1B8',
  primaryDark: '#0C587D',
  primaryLight: '#3BC5D9',
  primaryUltraLight: '#E8F8FA',
  accent: '#1CB5E0',
  background: '#FFFFFF',
  surface: '#F8FAFC',
  border: '#E2E8F0',
  textPrimary: '#1E293B',
  textSecondary: '#64748B',
  textTertiary: '#94A3B8',
  error: '#EF4444',
  gradientPrimary: 'linear-gradient(135deg, #0083B0 0%, #00B4DB 100%)',
  shadowSm: '0 1px 2px 0 rgba(0, 0, 0, 0.05)',
  shadowMd: '0 4px 6px -1px rgba(0, 0, 0, 0.1), 0 2px 4px -1px rgba(0, 0, 0, 0.06)',
  shadowLg: '0 10px 15px -3px rgba(0, 0, 0, 0.1), 0 4px 6px -2px rgba(0, 0, 0, 0.05)',
};

export default function LoginPage() {
  const { login, loading, role, user, isAuthenticated } = useContext(AuthContext);
  const navigate = useNavigate();
  const location = useLocation();
  const usernameRef = useRef(null);
  const passwordRef = useRef(null);

  const [form, setForm] = useState({ username: '', password: '' });
  const [showPassword, setShowPassword] = useState(false);

  // Snackbar state - simplified
  const [snackbar, setSnackbar] = useState({
    open: false,
    message: '',
    severity: 'info'
  });

  // Prefill username from URL
  useEffect(() => {
    const params = new URLSearchParams(location.search);
    const usernameFromQuery = params.get('username');
    const dealerFromQuery = params.get('dealer');

    if (usernameFromQuery && dealerFromQuery) {
      setForm(prev => ({ ...prev, username: usernameFromQuery }));
      setTimeout(() => passwordRef.current?.focus(), 100);
    }
  }, [location.search]);

  // Auto-focus username field on mount
  useEffect(() => {
    usernameRef.current?.focus();
  }, []);

  // Redirect on login success - FIXED
  useEffect(() => {
    if (isAuthenticated && role) {
      const isMasterAdmin = role === 'master_admin' || user?.is_master_admin || user?.username === 'tech@focus';
      const roleLabels = {
        master_admin: 'Master Admin (Tech)',
        super_admin: 'Super Admin',
        dealer_admin: 'Service Manager',
        branch_admin: 'Branch Admin',
        dealer_user: 'Service Advisor'
      };

      const isProUi = isProTechExperience(user);
      const expName = isProUi ? 'QualityLens Pro (Tech Edition)' : 'QualityLens Enterprise (Classic)';

      setSnackbar({
        open: true,
        message: `Welcome to ${expName}! Logging in as ${isMasterAdmin ? 'Master Admin (Tech)' : (roleLabels[role] || 'User')}...`,
        severity: 'success'
      });

      // Small delay to show the success message before redirect
      const timer = setTimeout(() => {
        const roleRedirects = {
          master_admin: '/super-admin/dashboard',
          super_admin: '/super-admin/dashboard',
          dealer_admin: '/dealer/dashboard',
          branch_admin: '/dealer/dashboard',
          dealer_user: '/dealer/new'
        };
        navigate(roleRedirects[role] || (isMasterAdmin ? '/super-admin/dashboard' : '/'));
      }, 800);

      return () => clearTimeout(timer);
    }
  }, [isAuthenticated, role, user, navigate]);

  const handleChange = (e) => {
    setForm({ ...form, [e.target.name]: e.target.value });
  };

  const showSnackbar = (message, severity = 'info') => {
    setSnackbar({ open: true, message, severity });
  };

  const onSubmit = async (e) => {
    e.preventDefault();

    // Clear any previous errors
    setSnackbar({ open: false, message: '', severity: 'info' });

    if (!form.username || !form.password) {
      showSnackbar('Both username and password are required.', 'warning');
      return;
    }

    // Since the backend is hosted on Hugging Face free tier, it sleeps after inactivity.
    // If login takes longer than 3.5 seconds, notify the user.
    const hfWakeupTimer = setTimeout(() => {
      showSnackbar('Waking up the backend servers... This usually takes ~1 minute. Please wait!', 'info');
    }, 3500);

    try {
      await login(form.username.trim(), form.password);
      clearTimeout(hfWakeupTimer);
      // Success message is handled in the useEffect above
    } catch (err) {
      clearTimeout(hfWakeupTimer);
      console.error("Login Error:", err);
      const errorMessage = err.response?.data?.detail || err.message || 'Invalid username or password.';
      showSnackbar(errorMessage, 'error');
    }
  };

  const handleCloseSnackbar = (event, reason) => {
    if (reason === 'clickaway') {
      return;
    }
    setSnackbar(prev => ({ ...prev, open: false }));
  };

  return (
    <Box
      sx={{
        minHeight: '100vh',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        backgroundImage: `
          linear-gradient(180deg, rgba(15, 23, 42, 0.32) 0%, rgba(15, 23, 42, 0.10) 40%, rgba(15, 23, 42, 0.48) 100%),
          url(/assets/bmw_luxury_banner.png)
        `,
        backgroundSize: 'cover',
        backgroundPosition: 'center 54%',
        backgroundRepeat: 'no-repeat',
        p: { xs: 2, sm: 3 },
        position: 'relative',
        overflow: 'hidden'
      }}
    >
      {/* Crisp, Ultra-Clean Glassmorphism Card */}
      <Fade in timeout={500}>
        <Card
          elevation={0}
          sx={{
            width: '100%',
            maxWidth: 410,
            borderRadius: '24px',
            background: 'rgba(255, 255, 255, 0.94)',
            backdropFilter: 'blur(20px)',
            WebkitBackdropFilter: 'blur(20px)',
            border: '1px solid rgba(255, 255, 255, 0.9)',
            boxShadow: '0 24px 60px -12px rgba(0, 0, 0, 0.38), 0 0 0 1px rgba(255, 255, 255, 0.7)',
            p: { xs: 3.5, sm: 4.5 },
            position: 'relative',
            zIndex: 1,
            transition: 'all 0.3s ease'
          }}
        >
          {/* Logo & Crisp Headline */}
          <Box sx={{ textAlign: 'center', mb: 3 }}>
            <Box
              component="img"
              src="/qualitylens-logo.png"
              alt="QualityLens Logo"
              sx={{
                width: 'auto',
                height: 52,
                objectFit: 'contain',
                filter: 'drop-shadow(0 2px 4px rgba(0,0,0,0.06))',
                cursor: 'pointer',
                transition: 'transform 0.2s ease',
                '&:hover': { transform: 'scale(1.03)' }
              }}
            />

            <Typography
              variant="body2"
              sx={{
                color: '#1E293B',
                mt: 1.5,
                fontWeight: 700,
                fontSize: '0.92rem',
                letterSpacing: '-0.01em'
              }}
            >
              Sign in to your dealership analytics
            </Typography>
            <Typography
              variant="caption"
              sx={{
                color: '#64748B',
                display: 'block',
                mt: 0.25,
                fontWeight: 500,
                fontSize: '0.78rem'
              }}
            >
              Enter your credentials to access the platform
            </Typography>
          </Box>

          {/* Form */}
          <form onSubmit={onSubmit} noValidate>
            <Box sx={{ display: 'flex', flexDirection: 'column', gap: 2.25 }}>
              <TextField
                label="Username or Email"
                name="username"
                fullWidth
                size="medium"
                value={form.username}
                onChange={handleChange}
                autoComplete="username"
                inputRef={usernameRef}
                InputProps={{
                  startAdornment: (
                    <InputAdornment position="start">
                      <Person sx={{ color: THEME.primaryDark, fontSize: 20 }} />
                    </InputAdornment>
                  ),
                }}
                sx={{
                  '& .MuiOutlinedInput-root': {
                    borderRadius: '12px',
                    backgroundColor: '#FFFFFF',
                    color: '#0F172A',
                    fontSize: '0.92rem',
                    fontWeight: 500,
                    transition: 'all 0.2s ease',
                    '& fieldset': {
                      borderColor: '#CBD5E1',
                      borderWidth: '1.5px'
                    },
                    '&:hover fieldset': {
                      borderColor: THEME.primary
                    },
                    '&.Mui-focused fieldset': {
                      borderColor: THEME.primaryDark,
                      borderWidth: '2px'
                    },
                    '&.Mui-focused': {
                      boxShadow: '0 0 0 4px rgba(12, 88, 125, 0.12)'
                    }
                  },
                  '& .MuiInputLabel-root': {
                    color: '#475569',
                    fontWeight: 600,
                    fontSize: '0.88rem',
                    '&.Mui-focused': {
                      color: THEME.primaryDark
                    }
                  }
                }}
              />

              <TextField
                label="Password"
                name="password"
                type={showPassword ? 'text' : 'password'}
                fullWidth
                size="medium"
                value={form.password}
                onChange={handleChange}
                autoComplete="current-password"
                inputRef={passwordRef}
                InputProps={{
                  startAdornment: (
                    <InputAdornment position="start">
                      <Lock sx={{ color: THEME.primaryDark, fontSize: 20 }} />
                    </InputAdornment>
                  ),
                  endAdornment: (
                    <InputAdornment position="end">
                      <IconButton
                        onClick={() => setShowPassword(!showPassword)}
                        edge="end"
                        aria-label={showPassword ? "Hide password" : "Show password"}
                        tabIndex={-1}
                        size="small"
                        sx={{ color: '#64748B' }}
                      >
                        {showPassword ? <VisibilityOff sx={{ fontSize: 19 }} /> : <Visibility sx={{ fontSize: 19 }} />}
                      </IconButton>
                    </InputAdornment>
                  )
                }}
                sx={{
                  '& .MuiOutlinedInput-root': {
                    borderRadius: '12px',
                    backgroundColor: '#FFFFFF',
                    color: '#0F172A',
                    fontSize: '0.92rem',
                    fontWeight: 500,
                    transition: 'all 0.2s ease',
                    '& fieldset': {
                      borderColor: '#CBD5E1',
                      borderWidth: '1.5px'
                    },
                    '&:hover fieldset': {
                      borderColor: THEME.primary
                    },
                    '&.Mui-focused fieldset': {
                      borderColor: THEME.primaryDark,
                      borderWidth: '2px'
                    },
                    '&.Mui-focused': {
                      boxShadow: '0 0 0 4px rgba(12, 88, 125, 0.12)'
                    }
                  },
                  '& .MuiInputLabel-root': {
                    color: '#475569',
                    fontWeight: 600,
                    fontSize: '0.88rem',
                    '&.Mui-focused': {
                      color: THEME.primaryDark
                    }
                  }
                }}
              />

              <Button
                type="submit"
                fullWidth
                disabled={loading}
                sx={{
                  mt: 0.5,
                  py: 1.4,
                  borderRadius: '12px',
                  fontWeight: 700,
                  fontSize: '0.98rem',
                  letterSpacing: '0.01em',
                  textTransform: 'none',
                  background: `linear-gradient(135deg, ${THEME.primaryDark} 0%, ${THEME.primary} 100%)`,
                  color: '#FFFFFF',
                  boxShadow: '0 4px 16px rgba(12, 88, 125, 0.32)',
                  transition: 'all 0.2s ease',
                  '&:hover': {
                    background: `linear-gradient(135deg, #094765 0%, #0B8FA3 100%)`,
                    boxShadow: '0 6px 20px rgba(12, 88, 125, 0.45)',
                    transform: 'translateY(-1px)'
                  },
                  '&:disabled': {
                    background: '#94A3B8',
                    color: '#F1F5F9',
                    opacity: 0.8
                  },
                }}
              >
                {loading ? 'Authenticating...' : 'Sign In'}
              </Button>
            </Box>
          </form>

          {/* Clean Security Badge Footer */}
          <Box sx={{ mt: 3, display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 0.75 }}>
            <Lock sx={{ fontSize: 14, color: THEME.primaryDark }} />
            <Typography
              variant="caption"
              sx={{
                color: '#64748B',
                fontSize: '0.76rem',
                fontWeight: 600,
                letterSpacing: '0.01em'
              }}
            >
              Enterprise End-to-End Encrypted Session
            </Typography>
          </Box>
        </Card>
      </Fade>

      {/* Snackbar for errors & success */}
      <Snackbar
        open={snackbar.open}
        autoHideDuration={6000}
        onClose={handleCloseSnackbar}
        anchorOrigin={{ vertical: 'bottom', horizontal: 'center' }}
        sx={{
          zIndex: 9999,
        }}
      >
        <Alert
          severity={snackbar.severity}
          onClose={handleCloseSnackbar}
          elevation={6}
          variant="filled"
          sx={{
            width: '100%',
            fontWeight: 600,
            alignItems: 'center',
          }}
        >
          {snackbar.message}
        </Alert>
      </Snackbar>
    </Box>
  );
}