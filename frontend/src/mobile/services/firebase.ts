import { initializeApp } from 'firebase/app';
import { getAuth, GoogleAuthProvider, signInWithPopup, signOut, User } from 'firebase/auth';
import { 
  getFirestore, 
  doc, 
  setDoc, 
  getDoc, 
  collection, 
  addDoc, 
  getDocs, 
  query, 
  where, 
  updateDoc, 
  deleteDoc, 
  serverTimestamp, 
  onSnapshot,
  DocumentSnapshot,
  QuerySnapshot
} from 'firebase/firestore';

// Firebase configuration - reusing WTF SFA Firebase project
const firebaseConfig = {
  apiKey: process.env.REACT_APP_FIREBASE_API_KEY || "AIzaSyCxmLt3Ekh9AE-0XOlrSG_kms-jw2ONGes",
  authDomain: process.env.REACT_APP_FIREBASE_AUTH_DOMAIN || "sfa-system-8a445.firebaseapp.com",
  projectId: process.env.REACT_APP_FIREBASE_PROJECT_ID || "sfa-system-8a445",
  storageBucket: process.env.REACT_APP_FIREBASE_STORAGE_BUCKET || "sfa-system-8a445.firebasestorage.app",
  messagingSenderId: process.env.REACT_APP_FIREBASE_MESSAGING_SENDER_ID || "573433845624",
  appId: process.env.REACT_APP_FIREBASE_APP_ID || "1:573433845624:web:ea56fd216f28623dbb1a8d",
  measurementId: process.env.REACT_APP_FIREBASE_MEASUREMENT_ID || "G-V1KDTYFTMZ"
};

// Log current configuration for debugging (remove in production)
if (process.env.NODE_ENV === 'development') {
  console.log('🔥 Cologic Firebase Config:', {
    environment: process.env.REACT_APP_ENVIRONMENT,
    projectId: firebaseConfig.projectId,
    authDomain: firebaseConfig.authDomain
  });
}

// Initialize Firebase
const app = initializeApp(firebaseConfig);
export const auth = getAuth(app);
export const db = getFirestore(app);

// Auth providers
const googleProvider = new GoogleAuthProvider();

// Auth functions
export const signInWithGoogle = async (): Promise<User | null> => {
  try {
    const result = await signInWithPopup(auth, googleProvider);
    return result.user;
  } catch (error) {
    throw error;
  }
};

export const logOut = async () => {
  try {
    await signOut(auth);
  } catch (error) {
    throw error;
  }
};

// PostgreSQL sync function
export const syncUserToPostgreSQL = async (firebaseUser: User) => {
  try {
    const response = await fetch('http://localhost:8000/api/v1/auth/firebase-sync', {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({
        firebase_uid: firebaseUser.uid,
        email: firebaseUser.email,
        name: firebaseUser.displayName,
        photo_url: firebaseUser.photoURL
      })
    });
    
    if (!response.ok) {
      throw new Error('Failed to sync user to PostgreSQL');
    }
    
    const data = await response.json();
    return data;
  } catch (error) {
    console.error('PostgreSQL sync error:', error);
    throw error;
  }
};

// Beat management real-time functions
export const createBeatDocument = async (beatData: any) => {
  try {
    const beatRef = doc(collection(db, 'beats'));
    await setDoc(beatRef, {
      ...beatData,
      createdAt: serverTimestamp(),
      updatedAt: serverTimestamp()
    });
    return beatRef.id;
  } catch (error) {
    console.error('Error creating beat document:', error);
    throw error;
  }
};

export const updateBeatStatus = async (beatId: string, status: string, location?: { lat: number; lng: number }) => {
  try {
    const beatRef = doc(db, 'beats', beatId);
    const updateData: any = {
      status,
      updatedAt: serverTimestamp()
    };
    
    if (location) {
      updateData.currentLocation = location;
    }
    
    await updateDoc(beatRef, updateData);
  } catch (error) {
    console.error('Error updating beat status:', error);
    throw error;
  }
};

export const subscribeToBeatUpdates = (callback: (beats: any[]) => void) => {
  const beatsQuery = query(collection(db, 'beats'));
  
  return onSnapshot(beatsQuery, (snapshot: QuerySnapshot) => {
    const beats = snapshot.docs.map((doc: DocumentSnapshot) => ({
      id: doc.id,
      ...doc.data()
    }));
    callback(beats);
  });
};