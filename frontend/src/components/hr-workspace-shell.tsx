"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { api } from "@/lib/api-client";
import { BrandLogo } from "@/components/brand-logo";

export function HrWorkspaceShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [loggingOut, setLoggingOut] = useState(false);
  const [activeSection, setActiveSection] = useState<"overview" | "exams">("overview");
  const onDashboard = pathname === "/hr";

  useEffect(() => {
    if (!onDashboard) {
      setActiveSection("exams");
      return;
    }

    const syncActiveSection = () => {
      setActiveSection(window.location.hash === "#exams" ? "exams" : "overview");
    };

    syncActiveSection();
    window.addEventListener("hashchange", syncActiveSection);
    return () => window.removeEventListener("hashchange", syncActiveSection);
  }, [onDashboard, pathname]);

  const overviewActive = onDashboard && activeSection === "overview";
  const reportsActive = pathname === "/hr/reports";
  const questionBankActive = pathname.startsWith("/hr/question-bank");
  const candidateBankActive = pathname.startsWith("/hr/candidate-bank");
  const examsActive = (onDashboard && activeSection === "exams")
    || pathname.startsWith("/hr/exams")
    || pathname.startsWith("/hr/attempts");
  const pageTitle = reportsActive
    ? "گزارش و تحلیل"
    : questionBankActive
      ? "بانک سؤالات"
      : candidateBankActive
        ? "بانک داوطلبان"
        : onDashboard
    ? "داشبورد منابع انسانی"
    : pathname.includes("/attempts/")
      ? "بررسی داوطلب"
      : pathname.includes("/candidates")
        ? "مدیریت داوطلبان"
        : pathname.includes("/questions")
          ? "مدیریت سؤالات"
          : pathname.endsWith("/new")
            ? "ایجاد آزمون"
            : "مدیریت آزمون";

  async function handleLogout() {
    setLoggingOut(true);
    try {
      await api.logout();
      router.replace("/login");
      router.refresh();
    } catch {
      setLoggingOut(false);
    }
  }

  return (
    <div className="hr-workspace">
      <aside className="hr-sidebar">
        <div className="hr-sidebar-brand"><BrandLogo /></div>
        <div className="hr-sidebar-label">فضای کاری</div>
        <nav className="hr-nav" aria-label="ناوبری اصلی">
          <Link href="/hr" aria-current={overviewActive ? "page" : undefined} onClick={() => setActiveSection("overview")} className={overviewActive ? "hr-nav-link active" : "hr-nav-link"}>
            <span className="hr-nav-icon">◫</span><span>نمای کلی</span>
          </Link>
          <Link href="/hr/reports" aria-current={reportsActive ? "page" : undefined} className={reportsActive ? "hr-nav-link active" : "hr-nav-link"}>
            <span className="hr-nav-icon">▥</span><span>گزارش و تحلیل</span>
          </Link>
          <Link href="/hr/question-bank" aria-current={questionBankActive ? "page" : undefined} className={questionBankActive ? "hr-nav-link active" : "hr-nav-link"}>
            <span className="hr-nav-icon">▦</span><span>بانک سؤالات</span>
          </Link>
          <Link href="/hr/candidate-bank" aria-current={candidateBankActive ? "page" : undefined} className={candidateBankActive ? "hr-nav-link active" : "hr-nav-link"}>
            <span className="hr-nav-icon">♙</span><span>بانک داوطلبان</span>
          </Link>
          <Link href="/hr#exams" aria-current={examsActive ? "page" : undefined} onClick={() => setActiveSection("exams")} className={examsActive ? "hr-nav-link active" : "hr-nav-link"}>
            <span className="hr-nav-icon">▤</span><span>آزمون‌ها</span>
          </Link>
        </nav>
        <div className="hr-sidebar-footer">
          <span className="hr-sidebar-dot" />
          <span>سامانه ارزیابی استخدامی</span>
        </div>
      </aside>

      <div className="hr-main">
        <header className="hr-workspace-topbar">
          <div className="hr-mobile-brand"><BrandLogo compact /></div>
          <div className="hr-topbar-title">
            <span>پنل مدیریت اُکالا</span>
            <strong>{pageTitle}</strong>
          </div>
          <button className="btn secondary hr-logout" onClick={handleLogout} disabled={loggingOut}>
            {loggingOut ? "در حال خروج..." : "خروج از حساب"}
          </button>
        </header>
        <div className="hr-content">{children}</div>
      </div>
    </div>
  );
}
