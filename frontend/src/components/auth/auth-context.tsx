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
  ApiError,
  apiCreateBusiness,
  apiGetMe,
  apiLogin,
  apiLogout,
  apiRegister,
  apiSwitchBusiness,
  apiUpdateProfile,
  type AuthSessionResponse,
  type BusinessSummary,
  type UserPublic,
} from "@/lib/api";

interface AuthContextValue {
  user: UserPublic | null;
  activeBusiness: BusinessSummary | null;
  businesses: BusinessSummary[];
  isLoading: boolean;
  authError: string | null;
  login: (input: { email: string; password: string }) => Promise<AuthSessionResponse>;
  register: (input: {
    full_name: string;
    business_name: string;
    email: string;
    password: string;
    phone?: string;
  }) => Promise<AuthSessionResponse>;
  logout: () => Promise<void>;
  refreshMe: () => Promise<void>;
  updateProfile: (input: {
    full_name?: string;
    phone?: string | null;
    designation?: string | null;
  }) => Promise<UserPublic>;
  switchBusiness: (businessId: string) => Promise<void>;
  createBusiness: (input: { name: string; gstin?: string; city?: string }) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserPublic | null>(null);
  const [activeBusiness, setActiveBusiness] = useState<BusinessSummary | null>(null);
  const [businesses, setBusinesses] = useState<BusinessSummary[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);

  const applySession = useCallback((session: AuthSessionResponse | null) => {
    setUser(session?.user ?? null);
    setActiveBusiness(session?.active_business ?? null);
    setBusinesses(session?.businesses ?? []);
  }, []);

  const refreshMe = useCallback(async () => {
    try {
      const session = await apiGetMe();
      applySession(session);
      setAuthError(null);
    } catch (error) {
      applySession(null);
      if (error instanceof ApiError && error.status === 401) {
        setAuthError(null);
      } else if (error instanceof ApiError) {
        setAuthError(error.message);
      }
    } finally {
      setIsLoading(false);
    }
  }, [applySession]);

  useEffect(() => {
    const controller = new AbortController();
    apiGetMe(controller.signal)
      .then((session) => {
        applySession(session);
        setAuthError(null);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) {
          return;
        }
        applySession(null);
        if (error instanceof ApiError && error.status !== 401) {
          setAuthError(error.message);
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setIsLoading(false);
        }
      });

    return () => controller.abort();
  }, [applySession]);

  const login = useCallback(
    async (input: { email: string; password: string }) => {
      const session = await apiLogin(input);
      applySession(session);
      setAuthError(null);
      return session;
    },
    [applySession]
  );

  const register = useCallback(
    async (input: {
      full_name: string;
      business_name: string;
      email: string;
      password: string;
      phone?: string;
    }) => {
      const session = await apiRegister(input);
      applySession(session);
      setAuthError(null);
      return session;
    },
    [applySession]
  );

  const logout = useCallback(async () => {
    try {
      await apiLogout();
    } finally {
      applySession(null);
    }
  }, [applySession]);

  const updateProfile = useCallback(
    async (input: {
      full_name?: string;
      phone?: string | null;
      designation?: string | null;
    }) => {
      const updated = await apiUpdateProfile(input);
      setUser(updated);
      return updated;
    },
    []
  );

  const switchBusiness = useCallback(
    async (businessId: string) => {
      const session = await apiSwitchBusiness(businessId);
      applySession(session);
    },
    [applySession]
  );

  const createBusiness = useCallback(
    async (input: { name: string; gstin?: string; city?: string }) => {
      await apiCreateBusiness(input);
      await refreshMe();
    },
    [refreshMe]
  );

  const value = useMemo(
    () => ({
      user,
      activeBusiness,
      businesses,
      isLoading,
      authError,
      login,
      register,
      logout,
      refreshMe,
      updateProfile,
      switchBusiness,
      createBusiness,
    }),
    [
      user,
      activeBusiness,
      businesses,
      isLoading,
      authError,
      login,
      register,
      logout,
      refreshMe,
      updateProfile,
      switchBusiness,
      createBusiness,
    ]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used inside AuthProvider");
  }
  return context;
}
