import { useCallback, useEffect, useState } from "react";
import { readDriverHome, type DriverHome } from "../../api";

type Language = "en" | "ar";

const text = {
  en: {
    title: "Driver workspace",
    assignedStation: "Assigned mobile station",
    noStation: "No mobile station is assigned to this driver.",
    schedules: "Station schedule",
    noSchedules: "No active station schedules are configured.",
    license: "License",
    status: "Driver status",
    refresh: "Refresh profile",
    loading: "Loading driver profile…",
    error: "Could not load the driver profile. Check that this account has an active driver profile.",
    active: "Active",
    weekdays: ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
  },
  ar: {
    title: "مساحة عمل السائق",
    assignedStation: "المحطة المتنقلة المسندة",
    noStation: "لم تُسند محطة متنقلة إلى هذا السائق.",
    schedules: "جدول المحطة",
    noSchedules: "لا توجد جداول محطات نشطة.",
    license: "الرخصة",
    status: "حالة السائق",
    refresh: "تحديث الملف",
    loading: "جارٍ تحميل ملف السائق…",
    error: "تعذر تحميل ملف السائق. تحقق من أن الحساب لديه ملف سائق نشط.",
    active: "نشطة",
    weekdays: ["الأحد", "الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"],
  },
} satisfies Record<Language, Record<string, string | string[]>>;

export function DriverWorkspace({ token, language }: { token: string; language: Language }) {
  const [home, setHome] = useState<DriverHome | null>(null);
  const [loading, setLoading] = useState(true);
  const [failed, setFailed] = useState(false);
  const t = text[language];

  const load = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    setFailed(false);
    try {
      const result = await readDriverHome(token);
      if (!signal?.aborted) setHome(result);
    } catch {
      if (!signal?.aborted) setFailed(true);
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  if (loading) return <div className="notice-card">{t.loading}</div>;
  if (failed || !home) return <div className="notice-card error-card">{t.error}<button className="secondary-button" onClick={() => void load()}>{t.refresh}</button></div>;

  const weekdays = t.weekdays as string[];
  return (
    <div className="workspace-page">
      <div className="page-heading">
        <p className="eyebrow">{home.email}</p>
        <h1>{t.title}</h1>
      </div>
      <div className="driver-overview">
        <section className="info-card driver-identity">
          <span className="card-label">{t.status}</span>
          <strong>{home.full_name}</strong>
          <span className="status-pill"><span className="status-dot" />{home.driver_status}</span>
        </section>
        <section className="info-card">
          <span className="card-label">{t.assignedStation}</span>
          {home.station ? (
            <>
              <strong>{home.station.name}</strong>
              <span>{home.station.code}</span>
              {home.station.address_text && <span>{home.station.address_text}</span>}
            </>
          ) : <p>{t.noStation}</p>}
        </section>
        <section className="info-card">
          <span className="card-label">{t.license}</span>
          <strong>{home.license_number || "—"}</strong>
        </section>
      </div>
      <section className="schedule-section">
        <div className="section-heading"><h2>{t.schedules}</h2><button className="secondary-button" onClick={() => void load()}>{t.refresh}</button></div>
        {home.schedules.length === 0 ? <div className="empty-card">{t.noSchedules}</div> : (
          <div className="schedule-list">
            {home.schedules.map((schedule) => (
              <article className="schedule-row" key={schedule.id}>
                <strong>{weekdays[schedule.weekday]}</strong>
                <span>{schedule.service_type}</span>
                <span>{schedule.starts_at.slice(0, 5)}–{schedule.ends_at.slice(0, 5)}</span>
                <span className="status-pill"><span className="status-dot" />{t.active}</span>
              </article>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
