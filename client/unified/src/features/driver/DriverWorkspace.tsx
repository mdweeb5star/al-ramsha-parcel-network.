import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import {
  ApiError,
  readDeliveryRun,
  readDeliveryRuns,
  readDriverHome,
  submitDeliveryAttempt,
  type DeliveryRun,
  type DeliveryRunDetail,
  type DeliveryRunParcel,
  type DriverHome,
} from "../../api";

type Language = "en" | "ar";
type AttemptValues = {
  outcome: "delivered" | "failed";
  proof_qr?: string;
  home_delivery_payment_method?: string;
  failure_reason?: "recipient_unavailable" | "other";
  notes?: string;
};

const text = {
  en: {
    title: "Driver workspace", assignedStation: "Assigned mobile station", noStation: "No mobile station is assigned to this driver.",
    schedules: "Station schedule", noSchedules: "No active station schedules are configured.", license: "License", status: "Driver status",
    refresh: "Refresh", loading: "Loading driver workspace…", profileError: "Could not load the driver profile. Check that this account has an active driver profile.",
    active: "Active", weekdays: ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
    runs: "Assigned delivery runs", noRuns: "No delivery runs are assigned to this driver.", run: "Run", runStatus: "Run status",
    parcels: "Parcels", noParcels: "This run has no parcels.", attempts: "Attempts", remaining: "remaining", recipient: "Recipient",
    address: "Delivery address", phone: "Phone", specialHandling: "Handling notes", noValue: "Not provided", delivered: "Delivered",
    failed: "Delivery failed", outcome: "Delivery outcome", qrProof: "Recipient QR proof", paymentMethod: "Door payment method",
    paymentRequired: "This recipient pays the configured home-delivery fee at the door. Enter the payment method used.",
    failureReason: "Failure reason", unavailable: "Not available to receive", other: "Other", notes: "Driver notes", submit: "Record attempt",
    saving: "Recording…", qrRequired: "Enter the QR value scanned from the recipient.", notesRequired: "Add a note explaining the failed delivery.",
    paymentMethodRequired: "Enter the method used to collect the recipient’s door fee.", attemptSaved: "Attempt recorded", feeRecorded: "Door payment recorded",
    noAttempt: "No attempts remain for this parcel.", onlineOnly: "Delivery attempts require a live connection. The server confirms each attempt and applies the two-attempt limit.",
    loadRunsError: "Could not load assigned delivery runs.", actionError: "Could not record the delivery attempt.", stale: "The parcel changed since this run was loaded. Refresh the run before recording another attempt.",
    deliveredFee: "Fee recorded", merchantFeeBilled: "Added to the merchant subscription invoice", statusLabel: "Status", refreshRun: "Refresh run", selectRun: "View run",
  },
  ar: {
    title: "مساحة عمل السائق", assignedStation: "المحطة المتنقلة المسندة", noStation: "لم تُسند محطة متنقلة إلى هذا السائق.",
    schedules: "جدول المحطة", noSchedules: "لا توجد جداول محطات نشطة.", license: "الرخصة", status: "حالة السائق",
    refresh: "تحديث", loading: "جارٍ تحميل مساحة عمل السائق…", profileError: "تعذر تحميل ملف السائق. تحقق من أن الحساب لديه ملف سائق نشط.",
    active: "نشطة", weekdays: ["الأحد", "الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت"],
    runs: "جولات التوصيل المسندة", noRuns: "لا توجد جولات توصيل مسندة إلى هذا السائق.", run: "الجولة", runStatus: "حالة الجولة",
    parcels: "الطرود", noParcels: "لا تحتوي هذه الجولة على طرود.", attempts: "المحاولات", remaining: "متبقية", recipient: "المستلم",
    address: "عنوان التوصيل", phone: "الهاتف", specialHandling: "ملاحظات التعامل", noValue: "غير متوفر", delivered: "تم التوصيل",
    failed: "تعذر التوصيل", outcome: "نتيجة التوصيل", qrProof: "رمز QR للمستلم", paymentMethod: "طريقة الدفع عند الباب",
    paymentRequired: "يدفع المستلم رسم التوصيل المنزلي المعتمد عند الباب. أدخل طريقة الدفع المستخدمة.",
    failureReason: "سبب التعذر", unavailable: "غير متاح للاستلام", other: "أخرى", notes: "ملاحظات السائق", submit: "تسجيل المحاولة",
    saving: "جارٍ التسجيل…", qrRequired: "أدخل قيمة QR التي مسحتها من المستلم.", notesRequired: "أضف ملاحظة تشرح تعذر التوصيل.",
    paymentMethodRequired: "أدخل طريقة تحصيل رسم التوصيل من المستلم.", attemptSaved: "تم تسجيل المحاولة", feeRecorded: "تم تسجيل الدفع عند الباب",
    noAttempt: "لا توجد محاولات متبقية لهذا الطرد.", onlineOnly: "تتطلب محاولات التوصيل اتصالاً مباشراً. يؤكد الخادم كل محاولة ويطبق حد المحاولتين.",
    loadRunsError: "تعذر تحميل جولات التوصيل المسندة.", actionError: "تعذر تسجيل محاولة التوصيل.", stale: "تغيرت حالة الطرد منذ تحميل الجولة. حدّث الجولة قبل تسجيل محاولة أخرى.",
    deliveredFee: "تم تسجيل الرسم", merchantFeeBilled: "أُضيف إلى فاتورة اشتراك التاجر", statusLabel: "الحالة", refreshRun: "تحديث الجولة", selectRun: "عرض الجولة",
  },
} satisfies Record<Language, Record<string, string | string[]>>;

export function DriverWorkspace({ token, language }: { token: string; language: Language }) {
  const [home, setHome] = useState<DriverHome | null>(null);
  const [runs, setRuns] = useState<DeliveryRun[]>([]);
  const [runDetail, setRunDetail] = useState<DeliveryRunDetail | null>(null);
  const [selectedRunId, setSelectedRunId] = useState("");
  const [loading, setLoading] = useState(true);
  const [runsFailed, setRunsFailed] = useState(false);
  const [failed, setFailed] = useState(false);
  const [busyParcelId, setBusyParcelId] = useState("");
  const [notice, setNotice] = useState("");
  const [actionError, setActionError] = useState("");
  const pendingEvents = useRef<Record<string, string>>({});
  const t = text[language];

  const load = useCallback(async () => {
    setLoading(true);
    setFailed(false);
    setRunsFailed(false);
    try {
      const result = await readDriverHome(token);
      setHome(result);
    } catch {
      setFailed(true);
      setLoading(false);
      return;
    }
    try {
      const assignedRuns = await readDeliveryRuns(token);
      setRuns(assignedRuns);
      setSelectedRunId((current) => assignedRuns.some((run) => run.id === current) ? current : assignedRuns[0]?.id ?? "");
    } catch {
      setRunsFailed(true);
    } finally {
      setLoading(false);
    }
  }, [token]);

  const loadRun = useCallback(async (runId: string) => {
    if (!runId) { setRunDetail(null); return; }
    try {
      const detail = await readDeliveryRun(token, runId);
      setRunDetail(detail);
    } catch {
      setRunDetail(null);
      setRunsFailed(true);
    }
  }, [token]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { void loadRun(selectedRunId); }, [loadRun, selectedRunId]);

  async function recordAttempt(event: FormEvent<HTMLFormElement>, parcel: DeliveryRunParcel, values: AttemptValues) {
    event.preventDefault();
    setBusyParcelId(parcel.parcel_id);
    setActionError("");
    setNotice("");
    const eventKey = `${runDetail?.id}:${parcel.parcel_id}`;
    const eventId = pendingEvents.current[eventKey] ?? crypto.randomUUID();
    pendingEvents.current[eventKey] = eventId;
    try {
      const result = await submitDeliveryAttempt(token, runDetail!.id, parcel, values, eventId);
      delete pendingEvents.current[eventKey];
      setNotice(result.home_delivery_fee_amount_dinars && result.home_delivery_fee_currency
        ? `${t.attemptSaved}. ${t.deliveredFee}: ${result.home_delivery_fee_amount_dinars} ${result.home_delivery_fee_currency}. ${parcel.home_delivery_payer === "recipient" ? t.feeRecorded : t.merchantFeeBilled}.`
        : t.attemptSaved);
      await loadRun(runDetail!.id);
      const updatedRuns = await readDeliveryRuns(token);
      setRuns(updatedRuns);
    } catch (error) {
      setActionError(error instanceof ApiError && error.status === 409 ? t.stale : error instanceof Error ? `${t.actionError} ${error.message}` : t.actionError);
    } finally {
      setBusyParcelId("");
    }
  }

  if (loading) return <div className="notice-card">{t.loading}</div>;
  if (failed || !home) return <div className="notice-card error-card">{t.profileError}<button className="secondary-button" onClick={() => void load()}>{t.refresh}</button></div>;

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
        <section className="info-card"><span className="card-label">{t.license}</span><strong>{home.license_number || "—"}</strong></section>
      </div>
      <section className="schedule-section">
        <div className="section-heading"><h2>{t.schedules}</h2><button className="secondary-button" onClick={() => void load()}>{t.refresh}</button></div>
        {home.schedules.length === 0 ? <div className="empty-card">{t.noSchedules}</div> : (
          <div className="schedule-list">{home.schedules.map((schedule) => <article className="schedule-row" key={schedule.id}>
            <strong>{weekdays[schedule.weekday]}</strong><span>{schedule.service_type}</span><span>{schedule.starts_at.slice(0, 5)}–{schedule.ends_at.slice(0, 5)}</span><span className="status-pill"><span className="status-dot" />{t.active}</span>
          </article>)}</div>
        )}
      </section>
      <section className="schedule-section">
        <div className="section-heading"><h2>{t.runs}</h2><button className="secondary-button" onClick={() => void load()}>{t.refresh}</button></div>
        <p className="helper-copy">{t.onlineOnly}</p>
        {runsFailed && <div className="notice-card error-card">{t.loadRunsError}</div>}
        {runs.length === 0 && !runsFailed ? <div className="empty-card">{t.noRuns}</div> : (
          <div className="resource-list">{runs.map((run) => <article className="resource-row" key={run.id}>
            <strong>{run.code}</strong><span>{t.runStatus}: {run.status}</span>
            <button className="secondary-button" aria-pressed={selectedRunId === run.id} onClick={() => setSelectedRunId(run.id)}>{t.selectRun}</button>
          </article>)}</div>
        )}
        {runDetail && <div className="workflow-card driver-run-detail">
          <div className="section-heading"><h3>{t.run} {runDetail.code}</h3><button className="secondary-button" onClick={() => void loadRun(runDetail.id)}>{t.refreshRun}</button></div>
          <p>{t.runStatus}: {runDetail.status}</p>
          <h4>{t.parcels}</h4>
          {runDetail.parcels.length === 0 ? <div className="empty-card">{t.noParcels}</div> : runDetail.parcels.map((parcel) => (
            <article className="info-card driver-parcel-card" key={parcel.parcel_id}>
              <div className="section-heading"><strong>{parcel.tracking_number}</strong><span className="status-pill">{parcel.status}</span></div>
              <p>{t.recipient}: {parcel.recipient_name}</p>
              <p>{t.phone}: {parcel.recipient_phone || t.noValue}</p>
              <p>{t.address}: {parcel.recipient_address || t.noValue}</p>
              {parcel.special_handling_notes && <p>{t.specialHandling}: {parcel.special_handling_notes}</p>}
              <p>{t.attempts}: {parcel.attempts_used}/2, {parcel.attempts_remaining} {t.remaining}</p>
              {runDetail.status === "dispatched" && parcel.status === "out_for_delivery" && parcel.attempts_remaining > 0
                ? <DeliveryAttemptForm parcel={parcel} language={language} busy={busyParcelId === parcel.parcel_id} onSubmit={recordAttempt} />
                : parcel.attempts_remaining === 0 ? <p>{t.noAttempt}</p> : null}
            </article>
          ))}
        </div>}
        {notice && <div className="notice-card action-result" role="status">{notice}</div>}
        {actionError && <div className="notice-card error-card" role="alert">{actionError}</div>}
      </section>
    </div>
  );
}

function DeliveryAttemptForm({ parcel, language, busy, onSubmit }: {
  parcel: DeliveryRunParcel;
  language: Language;
  busy: boolean;
  onSubmit: (event: FormEvent<HTMLFormElement>, parcel: DeliveryRunParcel, values: AttemptValues) => Promise<void>;
}) {
  const [outcome, setOutcome] = useState<"delivered" | "failed">("delivered");
  const t = text[language];

  function submit(event: FormEvent<HTMLFormElement>) {
    const form = new FormData(event.currentTarget);
    const values: AttemptValues = { outcome };
    if (outcome === "delivered") {
      values.proof_qr = String(form.get("proof_qr") ?? "").trim();
      if (parcel.home_delivery_payer === "recipient") values.home_delivery_payment_method = String(form.get("home_delivery_payment_method") ?? "").trim();
    } else {
      values.failure_reason = String(form.get("failure_reason")) as AttemptValues["failure_reason"];
      values.notes = String(form.get("notes") ?? "").trim();
    }
    void onSubmit(event, parcel, values);
  }

  return <form className="action-form driver-attempt-form" onSubmit={submit}>
    <label className="workspace-field"><span>{t.outcome}</span><select value={outcome} onChange={(event) => setOutcome(event.target.value as "delivered" | "failed")}>
      <option value="delivered">{t.delivered}</option><option value="failed">{t.failed}</option>
    </select></label>
    {outcome === "delivered" ? <>
      <label className="workspace-field"><span>{t.qrProof}</span><input name="proof_qr" autoComplete="off" required /></label>
      {parcel.home_delivery_payer === "recipient" && <>
        <p className="helper-copy">{t.paymentRequired}</p>
        <label className="workspace-field"><span>{t.paymentMethod}</span><input name="home_delivery_payment_method" autoComplete="off" required /></label>
      </>}
    </> : <>
      <label className="workspace-field"><span>{t.failureReason}</span><select name="failure_reason" required>
        <option value="recipient_unavailable">{t.unavailable}</option><option value="other">{t.other}</option>
      </select></label>
      <label className="workspace-field"><span>{t.notes}</span><textarea name="notes" rows={3} maxLength={1000} required /></label>
    </>}
    <button className="primary-button" type="submit" disabled={busy}>{busy ? t.saving : t.submit}</button>
  </form>;
}
