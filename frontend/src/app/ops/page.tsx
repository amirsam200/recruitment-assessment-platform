"use client";

import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api, ApiError } from "@/lib/api-client";
import type { OperationsAdmin, OperationsHRUser, OperationsSupportUser, Organization } from "@/types/ops";

export default function OperationsPage() {
  const router = useRouter();
  const [admin, setAdmin] = useState<OperationsAdmin | null>(null);
  const [theme, setTheme] = useState<"light" | "dark">("light");
  const [themeReady, setThemeReady] = useState(false);

  useEffect(() => {
    const saved = window.localStorage.getItem("okala-hr-theme");
    const initial = saved === "dark" ? "dark" : "light";
    setTheme(initial);
    document.documentElement.dataset.theme = initial;
    setThemeReady(true);
  }, []);

  useEffect(() => {
    if (!themeReady) return;
    document.documentElement.dataset.theme = theme;
    window.localStorage.setItem("okala-hr-theme", theme);
  }, [theme, themeReady]);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [selectedOrg, setSelectedOrg] = useState("");
  const [hrUsers, setHrUsers] = useState<OperationsHRUser[]>([]);
  const [supportUsers, setSupportUsers] = useState<OperationsSupportUser[]>([]);
  const [supportName, setSupportName] = useState("");
  const [supportUsername, setSupportUsername] = useState("");
  const [supportPassword, setSupportPassword] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [orgName, setOrgName] = useState("");
  const [orgSlug, setOrgSlug] = useState("");
  const [hrName, setHrName] = useState("");
  const [hrUsername, setHrUsername] = useState("");
  const [hrPassword, setHrPassword] = useState("");

  async function loadOrganizations(preferredId?: string) {
    const rows = await api.getOrganizations();
    setOrganizations(rows);
    const nextId = preferredId || selectedOrg || rows[0]?.id || "";
    setSelectedOrg(nextId);
    if (nextId) setHrUsers(await api.getOrganizationHRUsers(nextId));
    else setHrUsers([]);
  }

  useEffect(() => {
    let active = true;
    async function init() {
      try {
        const current = await api.getOperationsAdmin();
        if (current.role === "TECH_SUPPORT") {
          router.replace("/support");
          return;
        }
        const [organizationsResult, supportUsersResult] = await Promise.allSettled([
          api.getOrganizations(),
          api.getSupportUsers(),
        ]);
        if (!active) return;
        setAdmin(current);

        const loadErrors: string[] = [];
        if (organizationsResult.status === "fulfilled") {
          const orgs = organizationsResult.value;
          setOrganizations(orgs);
          const first = orgs[0]?.id || "";
          setSelectedOrg(first);
          if (first) {
            try {
              const users = await api.getOrganizationHRUsers(first);
              if (active) setHrUsers(users);
            } catch (err) {
              if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
                router.replace("/ops/login");
                return;
              }
              loadErrors.push("دریافت حساب‌های HR سازمان ناموفق بود.");
            }
          }
        } else {
          if (organizationsResult.reason instanceof ApiError &&
              (organizationsResult.reason.status === 401 || organizationsResult.reason.status === 403)) {
            router.replace("/ops/login");
            return;
          }
          loadErrors.push("دریافت فهرست سازمان‌ها ناموفق بود.");
        }

        if (supportUsersResult.status === "fulfilled") {
          setSupportUsers(supportUsersResult.value);
        } else {
          if (supportUsersResult.reason instanceof ApiError &&
              (supportUsersResult.reason.status === 401 || supportUsersResult.reason.status === 403)) {
            router.replace("/ops/login");
            return;
          }
          loadErrors.push("دریافت فهرست حساب‌های پشتیبان فنی ناموفق بود.");
        }
        if (active && loadErrors.length) setError(loadErrors.join(" "));
      } catch (err) {
        if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
          router.replace("/ops/login");
          return;
        }
        if (active) setError(err instanceof Error ? err.message : "دریافت اطلاعات پنل عملیات ناموفق بود.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void init();
    return () => { active = false; };
  }, [router]);

  async function createOrganization(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true); setError(""); setNotice("");
    try {
      const created = await api.createOrganization({ name: orgName.trim(), slug: orgSlug.trim().toLowerCase() });
      setOrgName(""); setOrgSlug("");
      await loadOrganizations(created.id);
      setNotice("سازمان جدید ایجاد شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ایجاد سازمان ناموفق بود.");
    } finally { setSaving(false); }
  }

  async function selectOrganization(id: string) {
    setSelectedOrg(id); setError("");
    try { setHrUsers(await api.getOrganizationHRUsers(id)); }
    catch (err) { setError(err instanceof Error ? err.message : "دریافت حساب‌های HR ناموفق بود."); }
  }

  async function createHRUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedOrg) return;
    setSaving(true); setError(""); setNotice("");
    try {
      await api.createOrganizationHRUser(selectedOrg, {
        name: hrName.trim(), username: hrUsername.trim(), password: hrPassword,
      });
      setHrName(""); setHrUsername(""); setHrPassword("");
      setHrUsers(await api.getOrganizationHRUsers(selectedOrg));
      setNotice("حساب HR ایجاد شد و می‌تواند از پنل منابع انسانی وارد شود.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ایجاد حساب HR ناموفق بود.");
    } finally { setSaving(false); }
  }

  async function createSupportUser(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true); setError(""); setNotice("");
    try {
      await api.createSupportUser({
        name: supportName.trim(), username: supportUsername.trim(), password: supportPassword,
      });
      setSupportName(""); setSupportUsername(""); setSupportPassword("");
      setSupportUsers(await api.getSupportUsers());
      setNotice("حساب پشتیبان فنی ایجاد شد. این حساب فقط به گزارش‌های فنی دسترسی دارد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "ایجاد حساب پشتیبان فنی ناموفق بود.");
    } finally { setSaving(false); }
  }

  async function toggleSupportUser(item: OperationsSupportUser) {
    setError(""); setNotice("");
    try {
      const updated = await api.setSupportUserActive(item.id, !item.is_active);
      setSupportUsers(current => current.map(row => row.id === updated.id ? updated : row));
      setNotice(updated.is_active ? "حساب پشتیبان فنی فعال شد." : "حساب پشتیبان فنی غیرفعال شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "تغییر وضعیت حساب پشتیبان ناموفق بود.");
    }
  }

  async function toggleHRUser(item: OperationsHRUser) {
    setError(""); setNotice("");
    try {
      const updated = await api.setHRUserActive(item.id, !item.is_active);
      setHrUsers(current => current.map(row => row.id === updated.id ? updated : row));
      setNotice(updated.is_active ? "حساب HR فعال شد." : "حساب HR غیرفعال شد.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "تغییر وضعیت حساب ناموفق بود.");
    }
  }

  async function logout() {
    await api.operationsLogout();
    router.replace("/ops/login");
  }

  if (loading) return <main className="page"><div className="container"><div className="card">در حال بررسی نشست مدیر سامانه...</div></div></main>;

  return (
    <main className="page">
      <div className="container stack" style={{ maxWidth: 1080 }}>
        <header className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 16 }}>
          <div>
            <p className="muted" style={{ margin: 0 }}>پنل عملیات اُکالا</p>
            <h1 className="title" style={{ margin: "6px 0" }}>مدیریت سازمان‌ها و حساب‌های HR</h1>
            <p className="subtitle" style={{ margin: 0 }}>مدیر سامانه: {admin?.name}</p>
          </div>
          <div className="hr-topbar-actions"><button type="button" className="btn secondary hr-theme-toggle" onClick={() => setTheme(current => current === "light" ? "dark" : "light")} aria-label={theme === "light" ? "فعال‌سازی حالت تاریک" : "فعال‌سازی حالت روشن"} aria-pressed={theme === "dark"}><span aria-hidden="true">{theme === "light" ? "☾" : "☀"}</span><span>{theme === "light" ? "حالت تاریک" : "حالت روشن"}</span></button><button className="btn secondary" onClick={logout}>خروج</button></div>
        </header>

        {error && <div className="error" role="alert">{error}</div>}
        {notice && <div className="card" role="status">{notice}</div>}

        <section className="card stack">
          <h2 className="title">ایجاد سازمان / فضای کاری</h2>
          <form onSubmit={createOrganization} className="grid" style={{ gridTemplateColumns: "1fr 1fr auto", alignItems: "end", gap: 12 }}>
            <div className="field"><label htmlFor="org-name">نام سازمان</label><input id="org-name" value={orgName} onChange={e => setOrgName(e.target.value)} minLength={2} required disabled={saving} /></div>
            <div className="field"><label htmlFor="org-slug">شناسه یکتا (لاتین)</label><input id="org-slug" value={orgSlug} onChange={e => setOrgSlug(e.target.value)} pattern="[a-z0-9][a-z0-9-]*" minLength={2} required disabled={saving} /></div>
            <button className="btn primary" disabled={saving}>ایجاد سازمان</button>
          </form>
        </section>

        <section className="card stack">
          <h2 className="title">حساب‌های منابع انسانی</h2>
          <div className="field">
            <label htmlFor="organization">سازمان</label>
            <select id="organization" value={selectedOrg} onChange={e => void selectOrganization(e.target.value)}>
              {organizations.map(org => <option key={org.id} value={org.id}>{org.name} ({org.slug})</option>)}
            </select>
          </div>
          <form onSubmit={createHRUser} className="grid" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))", alignItems: "end", gap: 12 }}>
            <div className="field"><label htmlFor="hr-name">نام و نام خانوادگی</label><input id="hr-name" value={hrName} onChange={e => setHrName(e.target.value)} minLength={2} required disabled={saving || !selectedOrg} /></div>
            <div className="field"><label htmlFor="hr-username">نام کاربری</label><input id="hr-username" value={hrUsername} onChange={e => setHrUsername(e.target.value)} minLength={3} pattern="[A-Za-z0-9_.-]+" required disabled={saving || !selectedOrg} /></div>
            <div className="field"><label htmlFor="hr-password">رمز عبور اولیه</label><input id="hr-password" type="password" autoComplete="new-password" value={hrPassword} onChange={e => setHrPassword(e.target.value)} minLength={12} required disabled={saving || !selectedOrg} /></div>
            <button className="btn primary" disabled={saving || !selectedOrg}>ایجاد حساب HR</button>
          </form>
          <p className="muted" style={{ fontSize: 12 }}>رمز عبور اولیه حداقل ۱۲ کاراکتر است. آن را از مسیر امن سازمانی به کاربر تحویل دهید.</p>
          <div style={{ overflowX: "auto" }}>
            <table>
              <thead><tr><th>نام</th><th>نام کاربری</th><th>وضعیت</th><th>عملیات</th></tr></thead>
              <tbody>
                {hrUsers.map(item => <tr key={item.id}>
                  <td>{item.name}</td><td>{item.username}</td>
                  <td>{item.is_active ? "فعال" : "غیرفعال"}</td>
                  <td><button className="btn secondary" onClick={() => void toggleHRUser(item)}>{item.is_active ? "غیرفعال‌سازی" : "فعال‌سازی"}</button></td>
                </tr>)}
                {hrUsers.length === 0 && <tr><td colSpan={4} className="muted">برای این سازمان هنوز حساب HR ایجاد نشده است.</td></tr>}
              </tbody>
            </table>
          </div>
        </section>

        <section className="card stack">
          <h2 className="title">حساب‌های پشتیبان فنی</h2>
          <p className="muted" style={{ margin: 0, lineHeight: 1.8 }}>
            این حساب‌ها فقط سلامت سرویس و خطاهای عملیاتیِ بدون محتوای آزمون را می‌بینند و به سؤال، پاسخ، کلید، ضبط و Excel دسترسی ندارند.
          </p>
          <form onSubmit={createSupportUser} className="grid" style={{ gridTemplateColumns: "repeat(4, minmax(0, 1fr))", alignItems: "end", gap: 12 }}>
            <div className="field"><label htmlFor="support-name">نام و نام خانوادگی</label><input id="support-name" value={supportName} onChange={e => setSupportName(e.target.value)} minLength={2} required disabled={saving} /></div>
            <div className="field"><label htmlFor="support-username">نام کاربری</label><input id="support-username" value={supportUsername} onChange={e => setSupportUsername(e.target.value)} minLength={3} pattern="[A-Za-z0-9_.-]+" required disabled={saving} /></div>
            <div className="field"><label htmlFor="support-password">رمز عبور اولیه</label><input id="support-password" type="password" autoComplete="new-password" value={supportPassword} onChange={e => setSupportPassword(e.target.value)} minLength={12} required disabled={saving} /></div>
            <button className="btn primary" disabled={saving}>ایجاد حساب پشتیبان</button>
          </form>
          <p className="muted" style={{ fontSize: 12 }}>رمز عبور اولیه حداقل ۱۲ کاراکتر است و پس از ایجاد نمایش داده نمی‌شود.</p>
          <div style={{ overflowX: "auto" }}>
            <table>
              <thead><tr><th>نام</th><th>نام کاربری</th><th>وضعیت</th><th>عملیات</th></tr></thead>
              <tbody>
                {supportUsers.map(item => <tr key={item.id}>
                  <td>{item.name}</td><td>{item.username}</td>
                  <td>{item.is_active ? "فعال" : "غیرفعال"}</td>
                  <td><button className="btn secondary" onClick={() => void toggleSupportUser(item)}>{item.is_active ? "غیرفعال‌سازی" : "فعال‌سازی"}</button></td>
                </tr>)}
                {supportUsers.length === 0 && <tr><td colSpan={4} className="muted">حساب پشتیبان فنی ثبت نشده است.</td></tr>}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </main>
  );
}
