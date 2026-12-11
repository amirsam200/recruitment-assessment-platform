
"use client";

import { ReactNode, useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import { HrWorkspaceShell } from "@/components/hr-workspace-shell";

export default function HRLayout({ children }: { children: ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();

  const [checking, setChecking] = useState(true);
  const [authenticated, setAuthenticated] = useState(false);

  useEffect(() => {
    let active = true;

    async function checkSession() {
      try {
        await api.getCurrentHR();

        if (active) {
          setAuthenticated(true);
          setChecking(false);
        }
      } catch (error) {
        if (!active) return;

        if (error instanceof ApiError && error.status === 401) {
          router.replace("/login");
          return;
        }

        setChecking(false);
      }
    }

    setChecking(true);
    setAuthenticated(false);
    checkSession();

    return () => {
      active = false;
    };
  }, [router, pathname]);

  if (checking) {
    return (
      <div className="page">
        <div className="container">
          <div className="card">
            <p className="subtitle">در حال بررسی نشست کاربری...</p>
          </div>
        </div>
      </div>
    );
  }

  if (!authenticated) {
    return (
      <div className="page">
        <div className="container">
          <div className="card stack">
            <div className="error">
              امکان برقراری ارتباط با سرور وجود ندارد.
            </div>
            <button
              className="btn primary"
              onClick={() => window.location.reload()}
            >
              تلاش مجدد
            </button>
          </div>
        </div>
      </div>
    );
  }

  return <HrWorkspaceShell>{children}</HrWorkspaceShell>;
}
