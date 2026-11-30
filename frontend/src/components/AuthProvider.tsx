"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

import {
  authTokenStorage,
  getCurrentUser,
  loginUser,
  logoutUser,
  registerUser,
  updateCurrentUser,
  uploadAvatar,
  type AuthResponse,
  type LoginRequest,
  type RegisterRequest,
  type UpdateProfileRequest,
  type UserProfile,
} from "@/lib/api-client";

interface AuthContextValue {
  user: UserProfile | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (payload: LoginRequest) => Promise<UserProfile>;
  register: (payload: RegisterRequest) => Promise<UserProfile>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  updateProfile: (payload: UpdateProfileRequest) => Promise<UserProfile>;
  uploadUserAvatar: (file: File) => Promise<UserProfile>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [isLoading, setIsLoading] = useState(true);

  const applyAuthResponse = useCallback((auth: AuthResponse): UserProfile => {
    authTokenStorage.set(auth.tokens);
    setUser(auth.user);
    return auth.user;
  }, []);

  const refreshUser = useCallback(async () => {
    const tokens = authTokenStorage.get();
    if (!tokens?.access_token && !tokens?.refresh_token) {
      setUser(null);
      setIsLoading(false);
      return;
    }

    try {
      const profile = await getCurrentUser();
      setUser(profile);
    } catch {
      authTokenStorage.clear();
      setUser(null);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const login = useCallback(
    async (payload: LoginRequest) => {
      const auth = await loginUser(payload);
      return applyAuthResponse(auth);
    },
    [applyAuthResponse],
  );

  const register = useCallback(
    async (payload: RegisterRequest) => {
      const auth = await registerUser(payload);
      return applyAuthResponse(auth);
    },
    [applyAuthResponse],
  );

  const logout = useCallback(async () => {
    const tokens = authTokenStorage.get();
    authTokenStorage.clear();
    setUser(null);
    if (tokens?.refresh_token) {
      try {
        await logoutUser(tokens.refresh_token);
      } catch {
        // Ignore remote revocation errors on local sign-out.
      }
    }
  }, []);

  const updateProfile = useCallback(async (payload: UpdateProfileRequest) => {
    const updated = await updateCurrentUser(payload);
    setUser(updated);
    return updated;
  }, []);

  const uploadUserAvatar = useCallback(async (file: File) => {
    const updated = await uploadAvatar(file);
    setUser(updated);
    return updated;
  }, []);

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      isLoading,
      isAuthenticated: Boolean(user),
      login,
      register,
      logout,
      refreshUser,
      updateProfile,
      uploadUserAvatar,
    }),
    [
      user,
      isLoading,
      login,
      register,
      logout,
      refreshUser,
      updateProfile,
      uploadUserAvatar,
    ],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return ctx;
}
