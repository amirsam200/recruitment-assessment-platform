"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { api } from "@/lib/api-client";
import { BrandLogo } from "@/components/brand-logo";

type Theme = "light" | "dark";

export function HrWorkspaceShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const [loggingOut, setLoggingOut] = useState(false);
  const [activeSection, setActiveSection] = useState<"overview" | "exams">("overview");
  const [currentHash, setCurrentHash] = useState("");
  const [expandedGroups, setExpandedGroups] = useState<Record<string, boolean>>({});
  const [theme, setTheme] = useState<Theme>("light");
  const [themeReady, setThemeReady] = useState(false);
  const onDashboard = pathname === "/hr";

  useEffect(() => {
    const syncLocation = () => {
      const hash = window.location.hash;
      setCurrentHash(hash);
      if (window.location.pathname === "/hr" && hash === "#exams") setActiveSection("exams");
      else if (window.location.pathname === "/hr") setActiveSection("overview");
    };
    syncLocation();
    window.addEventListener("hashchange", syncLocation);
    return () => window.removeEventListener("hashchange", syncLocation);
  }, [pathname]);

  useEffect(() => {
    const saved = window.localStorage.getItem("okala-hr-theme");
    const initial: Theme = saved === "dark" ? "dark" : "light";
    setTheme(initial);
    document.documentElement.dataset.theme = initial;
    setThemeReady(true);
  }, []);

  useEffect(() => {
    if (!themeReady) return;
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem("okala-hr-theme", theme);
  }, [theme, themeReady]);

  const overviewActive = onDashboard && activeSection === "overview";
  const reportsActive = pathname === "/hr/reports" || pathname.startsWith("/hr/reports/");
  const questionBankPage = pathname.startsWith("/hr/question-bank");
  const candidateBankPage = pathname.startsWith("/hr/candidate-bank");
  const examListActive = pathname === "/hr/exams" || (onDashboard && activeSection === "exams");
  const examIndexActive = pathname === "/hr/exams";
  const examCreateActive = pathname === "/hr/exams/new";
  const examDetailActive = pathname.startsWith("/hr/exams/") && !examCreateActive;
  const attemptsActive = pathname === "/hr/attempts" || pathname.startsWith("/hr/attempts/");
  const examsGroupActive = examListActive || examCreateActive || examDetailActive || attemptsActive;

  useEffect(() => {
    const activeGroup = questionBankPage ? "questions" : candidateBankPage ? "candidates" : examsGroupActive ? "exams" : null;
    if (activeGroup) {
      setExpandedGroups(current => current[activeGroup] ? current : { ...current, [activeGroup]: true });
    }
  }, [pathname, questionBankPage, candidateBankPage, examsGroupActive]);

  const pageTitle = reportsActive ? "گزارش و تحلیل"
    : questionBankPage ? "بانک سؤالات"
    : candidateBankPage ? "بانک داوطلبان"
    : examIndexActive ? "فهرست آزمون‌ها"
    : overviewActive ? "داشبورد منابع انسانی"
    : attemptsActive ? "تلاش‌های داوطلبان"
    : pathname.includes("/candidates") ? "مدیریت داوطلبان آزمون"
    : pathname.includes("/questions") ? "مدیریت سؤالات آزمون"
    : examCreateActive ? "ایجاد آزمون"
    : examDetailActive ? "مدیریت آزمون"
    : "داشبورد منابع انسانی";

  function toggleGroup(key: string) {
    setExpandedGroups(current => ({ ...current, [key]: !current[key] }));
  }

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

          <button type="button" className={reportsActive ? "hr-nav-link active" : "hr-nav-link"} aria-current={reportsActive ? "page" : undefined} onClick={() => router.push("/hr/reports")}>
            <span className="hr-nav-icon">▥</span><span>گزارش و تحلیل</span>
          </button>

          <div className="hr-nav-group">
            <div className="hr-nav-parent-row">
              <button type="button" className={questionBankPage ? "hr-nav-group-toggle expanded active" : "hr-nav-group-toggle"} onClick={() => { setExpandedGroups(current => ({ ...current, questions: true })); router.push("/hr/question-bank#bank-create"); }}>
                <span className="hr-nav-icon">▦</span><span>بانک سؤالات</span>
              </button>
              <button type="button" className="hr-nav-expand" aria-label="باز یا بسته کردن زیرمنوی بانک سؤالات" aria-expanded={!!expandedGroups.questions} onClick={() => toggleGroup("questions")}>⌄</button>
            </div>
            {expandedGroups.questions && (
              <div className="hr-nav-submenu">
                <Link href="/hr/question-bank#bank-create" onClick={() => setCurrentHash("#bank-create")} className={questionBankPage && currentHash === "#bank-create" ? "hr-nav-sublink active" : "hr-nav-sublink"}>افزودن سؤال</Link>
                <Link href="/hr/question-bank#bank-categories" onClick={() => setCurrentHash("#bank-categories")} className={questionBankPage && currentHash === "#bank-categories" ? "hr-nav-sublink active" : "hr-nav-sublink"}>دسته‌بندی‌ها</Link>
                <Link href="/hr/question-bank#bank-list" onClick={() => setCurrentHash("#bank-list")} className={questionBankPage && (!currentHash || currentHash === "#bank-list") ? "hr-nav-sublink active" : "hr-nav-sublink"}>فهرست بانک</Link>
              </div>
            )}
          </div>

          <div className="hr-nav-group">
            <div className="hr-nav-parent-row">
              <button type="button" className={candidateBankPage ? "hr-nav-group-toggle expanded active" : "hr-nav-group-toggle"} onClick={() => { setExpandedGroups(current => ({ ...current, candidates: true })); router.push("/hr/candidate-bank#candidate-create"); }}>
                <span className="hr-nav-icon">♙</span><span>بانک داوطلبان</span>
              </button>
              <button type="button" className="hr-nav-expand" aria-label="باز یا بسته کردن زیرمنوی بانک داوطلبان" aria-expanded={!!expandedGroups.candidates} onClick={() => toggleGroup("candidates")}>⌄</button>
            </div>
            {expandedGroups.candidates && (
              <div className="hr-nav-submenu">
                <Link href="/hr/candidate-bank#candidate-create" onClick={() => setCurrentHash("#candidate-create")} className={candidateBankPage && currentHash === "#candidate-create" ? "hr-nav-sublink active" : "hr-nav-sublink"}>ثبت داوطلب</Link>
                <Link href="/hr/candidate-bank#candidate-list" onClick={() => setCurrentHash("#candidate-list")} className={candidateBankPage && (!currentHash || currentHash === "#candidate-list") ? "hr-nav-sublink active" : "hr-nav-sublink"}>فهرست داوطلبان</Link>
              </div>
            )}
          </div>

          <div className="hr-nav-group">
            <div className="hr-nav-parent-row">
              <button type="button" className={examsGroupActive ? "hr-nav-group-toggle expanded active" : "hr-nav-group-toggle"} onClick={() => { setExpandedGroups(current => ({ ...current, exams: true })); router.push("/hr/exams"); }}>
                <span className="hr-nav-icon">▤</span><span>مدیریت آزمون‌ها</span>
              </button>
              <button type="button" className="hr-nav-expand" aria-label="باز یا بسته کردن زیرمنوی مدیریت آزمون‌ها" aria-expanded={!!expandedGroups.exams} onClick={() => toggleGroup("exams")}>⌄</button>
            </div>
            {expandedGroups.exams && (
              <div className="hr-nav-submenu">
                <Link href="/hr/exams" className={examIndexActive || (onDashboard && activeSection === "exams") ? "hr-nav-sublink active" : "hr-nav-sublink"}>فهرست آزمون‌ها</Link>
                <Link href="/hr/exams/new" className={examCreateActive ? "hr-nav-sublink active" : "hr-nav-sublink"}>ایجاد آزمون</Link>
                <Link href="/hr/attempts" className={attemptsActive ? "hr-nav-sublink active" : "hr-nav-sublink"}>تلاش‌های داوطلبان</Link>
                {examDetailActive && <Link href={pathname} className="hr-nav-sublink active" aria-current="page">{pathname.includes("/candidates") ? "مدیریت داوطلبان آزمون" : pathname.includes("/questions") ? "سؤالات آزمون" : "جزئیات آزمون"}</Link>}
              </div>
            )}
          </div>
        </nav>
        <div className="hr-sidebar-footer"><span className="hr-sidebar-dot" /><span>سامانه ارزیابی استخدامی</span></div>
      </aside>

      <div className="hr-main">
        <header className="hr-workspace-topbar">
          <div className="hr-mobile-brand"><BrandLogo compact /></div>
          <div className="hr-topbar-title"><span>پنل مدیریت اُکالا</span><strong>{pageTitle}</strong></div>
          <div className="hr-topbar-actions">
            <button type="button" className="btn secondary hr-theme-toggle" onClick={() => setTheme(current => current === "light" ? "dark" : "light")} aria-label={theme === "light" ? "فعال‌سازی حالت تاریک" : "فعال‌سازی حالت روشن"} aria-pressed={theme === "dark"}>
              <span aria-hidden="true">{theme === "light" ? "☾" : "☀"}</span><span>{theme === "light" ? "حالت تاریک" : "حالت روشن"}</span>
            </button>
            <button className="btn secondary hr-logout" onClick={handleLogout} disabled={loggingOut}>{loggingOut ? "در حال خروج..." : "خروج از حساب"}</button>
          </div>
        </header>
        <div className="hr-content">{children}</div>
      </div>
    </div>
  );
}
