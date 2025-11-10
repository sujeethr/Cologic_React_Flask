import React, { createContext, useContext, useState, useEffect, ReactNode } from 'react';
import { onAuthStateChanged, User as FirebaseUser } from 'firebase/auth';
import { auth, signInWithGoogle, logOut, syncUserToPostgreSQL } from '../services/firebase';

// User interface matching our PostgreSQL AppUser model
export interface CologicUser {
  user_id: number;
  email: string;
  name: string;
  role: 'admin' | 'warehouse_manager' | 'driver' | 'salesman';
  city?: string;
  city_id?: number;
  warehouse_id?: number;
  phone?: string;
  photo_url?: string;
  is_active: boolean;
  firebase_uid?: string;
  auth_provider: string;
  created_at?: string;
  updated_at?: string;
}

interface AuthContextType {
  currentUser: CologicUser | null;
  firebaseUser: FirebaseUser | null;
  loading: boolean;
  error: string | null;
  login: () => Promise<void>;
  logout: () => Promise<void>;
  signInWithGoogle: () => Promise<void>;
  isAuthenticated: boolean;
}

const AuthContext = createContext<AuthContextType | undefined>(undefined);

export const useAuth = () => {
  const context = useContext(AuthContext);
  if (context === undefined) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
};

interface AuthProviderProps {
  children: ReactNode;
}

export const AuthProvider: React.FC<AuthProviderProps> = ({ children }) => {
  const [currentUser, setCurrentUser] = useState<CologicUser | null>(null);
  const [firebaseUser, setFirebaseUser] = useState<FirebaseUser | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const signInWithGoogleHandler = async () => {
    try {
      setError(null);
      const user = await signInWithGoogle();
      if (user && user.email) {
        setFirebaseUser(user);
        
        console.log(`🔍 Authenticating Cologic user: ${user.email} (UID: ${user.uid})`);
        
        // Sync with PostgreSQL backend
        const syncResult = await syncUserToPostgreSQL(user);
        
        if (syncResult.success) {
          setCurrentUser(syncResult.user);
          
          if (syncResult.is_new_user) {
            console.log('📝 New Cologic user created with role: driver');
            // Could show a welcome message or onboarding
          } else {
            console.log('✅ Existing Cologic user authenticated');
          }
        } else {
          throw new Error('Failed to sync user with Cologic system');
        }
      }
    } catch (error) {
      const errorMessage = error instanceof Error ? error.message : 'Login failed';
      setError(errorMessage);
      console.error('Login error:', error);
      throw error;
    }
  };

  const login = async () => {
    await signInWithGoogleHandler();
  };

  const logout = async () => {
    try {
      await logOut();
      setCurrentUser(null);
      setFirebaseUser(null);
    } catch (error) {
      console.error('Logout error:', error);
      throw error;
    }
  };

  useEffect(() => {
    const unsubscribe = onAuthStateChanged(auth, async (user: FirebaseUser | null) => {
      if (user && user.email) {
        setFirebaseUser(user);
        
        try {
          // Get user data from PostgreSQL via Firebase UID
          const response = await fetch(`http://localhost:8000/api/v1/auth/user/${user.uid}`);
          
          if (response.ok) {
            const data = await response.json();
            if (data.success) {
              setCurrentUser(data.user);
            } else {
              // User might need to be synced
              const syncResult = await syncUserToPostgreSQL(user);
              if (syncResult.success) {
                setCurrentUser(syncResult.user);
              }
            }
          } else if (response.status === 404) {
            // User not found in PostgreSQL, sync them
            const syncResult = await syncUserToPostgreSQL(user);
            if (syncResult.success) {
              setCurrentUser(syncResult.user);
            }
          }
        } catch (error) {
          console.error('Error getting user data:', error);
          // Could still try to sync as fallback
        }
      } else {
        setFirebaseUser(null);
        setCurrentUser(null);
      }
      
      setLoading(false);
    });

    return unsubscribe;
  }, []);

  const value = {
    currentUser,
    firebaseUser,
    loading,
    error,
    login,
    logout,
    signInWithGoogle: signInWithGoogleHandler,
    isAuthenticated: !!currentUser && !!firebaseUser
  };

  return (
    <AuthContext.Provider value={value}>
      {children}
    </AuthContext.Provider>
  );
};