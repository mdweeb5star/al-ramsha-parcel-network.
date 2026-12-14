import { useCallback, useEffect, useRef, useState, type FormEvent, type MouseEvent } from "react";
import QRCode from "qrcode";
import { scanWithPhoneCamera, supportsPhoneCameraScanner } from "../../native/phoneCameraScanner";
import {
  ApiError,
  closeStationSession,
  createStationSession,
  endDriverShift,
  lookupDriverParcel,
  listDriverIntakeStations,
  registerDriverParcel,
  readActiveDriverShift,
  readDeliveryRun,
  readDeliveryRuns,
  readDriverHome,
  readStationSession,
  readStationSessionEligibleParcels,
  scanRecipientPickup,
  scanStationSessionParcel,
  submitStationSessionScan,
  startDriverShift,
  submitDeliveryAttempt,
  type DeliveryRun,
  type DeliveryRunDetail,
  type DeliveryRunParcel,
  type DriverHome,
  type DriverParcelIntake,
  type DriverParcelIntakeResult,
  type DriverShift,
  type Station,
  type StationSession,
} from "../../api";
import {
  listDriverAttemptActions,
  listDriverSessionEligibleParcels,
  listDriverSessionScanActions,
  removeDriverAttemptAction,
  removeDriverSessionScanAction,
  saveDriverAttemptAction,
  replaceDriverSessionEligibleParcels,
  saveDriverSessionScanAction,
  synchronizeDriverAttemptActions,
  synchronizeDriverSessionScans,
  type DriverAttemptAction,
  type DriverSessionScanAction,
} from "../../offline/outbox";

type Language = "en" | "ar";
type DriverLabelPreview = DriverParcelIntakeResult & { label: DriverParcelIntakeResult["label"] & { qr_data_url: string } };
type AttemptValues = {
  outcome: "delivered" | "failed";
  proof_qr?: string;
  home_delivery_payment_method?: string;
  failure_reason?: "recipient_unavailable" | "other";
  notes?: string;
};

function localDateValue(): string {
  const today = new Date();
  const month = String(today.getMonth() + 1).padStart(2, "0");
  const day = String(today.getDate()).padStart(2, "0");
  return `${today.getFullYear()}-${month}-${day}`;
}

const text = {
  en: {
    title: "Driver workspace", assignedStation: "Assigned mobile station", noStation: "No mobile station is assigned to this driver.",
    schedules: "Station schedule", noSchedules: "No active station schedules are configured.", license: "License", status: "Driver status",
    refresh: "Refresh", loading: "Loading driver workspace…", profileError: "Could not load the driver profile. Check that this account has an active driver profile.",
    active: "Active", weekdays: ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
    runs: "Assigned delivery runs", noRuns: "No delivery runs are assigned to this driver.", run: "Run", runStatus: "Run status",
    parcels: "Parcels", noParcels: "This run has no parcels.", attempts: "Attempts", remaining: "remaining", recipient: "Recipient",
    address: "Delivery address", phone: "Phone", specialHandling: "Handling notes", noValue: "Not provided", delivered: "Delivered",
    failed: "Delivery failed", outcome: "Delivery outcome", qrProof: "Recipient QR proof", paymentMethod: "Door payment method",
    paymentRequired: "This recipient pays the configured home-delivery fee at the door. Enter the payment method used.",
    failureReason: "Failure reason", unavailable: "Not available to receive", other: "Other", notes: "Driver notes", submit: "Record attempt",
    saving: "Recording…", qrRequired: "Enter the QR value scanned from the recipient.", notesRequired: "Add a note explaining the failed delivery.",
    paymentMethodRequired: "Enter the method used to collect the recipient’s door fee.", attemptSaved: "Attempt recorded", feeRecorded: "Door payment recorded",
    noAttempt: "No attempts remain for this parcel.", onlineOnly: "Successful delivery and fee collection need a live connection. Failed attempts can be queued offline and confirmed by the server when synced.", queuedOffline: "Failed attempt saved on this device. It will sync when online; the server will verify the current parcel state and attempt limit.", pendingOffline: "This parcel already has a queued attempt. Sync it before adding another attempt.", offlineActions: "Offline failed attempts", syncOffline: "Sync failed attempts", syncingOffline: "Syncing…", reviewOffline: "A saved attempt needs review. Review it and refresh the run before recording another attempt.", pendingCount: "pending", reviewCount: "needs review", online: "Online", offline: "Offline", offlineStorageUnavailable: "This device could not save the attempt offline. Nothing was queued.", discardReviewed: "Remove reviewed attempt", confirmDiscard: "Remove this attempt from this device? It was not submitted to the server.", discardedOffline: "Reviewed attempt removed from this device.",
    loadRunsError: "Could not load assigned delivery runs.", actionError: "Could not record the delivery attempt.", stale: "The parcel changed since this run was loaded. Refresh the run before recording another attempt.",
    deliveredFee: "Fee recorded", merchantFeeBilled: "Added to the merchant subscription invoice", statusLabel: "Status", refreshRun: "Refresh run", selectRun: "View run",
    shift: "Driver shift", startShift: "Start shift", endShift: "End shift", shiftActive: "Shift active", shiftInactive: "No active shift",
    trackingNumber: "Tracking number",
    noScheduleForDate: "No active station schedule matches this date. Choose another service date.",
    unfinishedRunBlocksShiftEnd: "Complete the active delivery run before ending the shift.",
    stationSession: "Mobile-station session", noSession: "No active session is saved on this device. Select a service and date, then tap Open session to start or resume it.", openSession: "Open session", closeSession: "Close session",
    serviceType: "Station service", serviceDate: "Service date", collection: "Collection", distribution: "Distribution", sessionCode: "Session", sessionOpen: "Open",
    scanParcel: "Scan parcel", scanPickup: "Record recipient QR pickup", pickupQr: "Recipient pickup QR", scanWithCamera: "Scan with phone camera", cameraScanning: "Opening camera scanner…", cameraScanFailed: "Camera scan failed. Enter the code manually and try again.", scanSaved: "Station scan recorded", pickupSaved: "Recipient pickup recorded",
    cacheEligible: "Prepare parcels for offline scans", cacheBusy: "Preparing…", cacheReady: "Cached eligible parcels", cacheLimit: "Only parcels cached before going offline can be queued. Status and session validity are rechecked by the server when synced.", cachedCount: "cached", offlineQueuedScan: "Station scan queued on this device.", offlineParcelNotCached: "This parcel was not prepared for offline use. Connect and prepare eligible parcels first.", duplicateQueuedScan: "This parcel already has a pending or reviewed scan for this session.", offlinePickupBlocked: "Recipient QR pickup requires an online connection.", pendingSessionScans: "Queued station scans", syncSessionScans: "Sync station scans", reviewedSessionScan: "This scan needs review against the current parcel and session state.", discardSessionScan: "Remove reviewed scan",
    trackingRequired: "Enter or scan the parcel tracking number.", sessionNeedsShift: "Start a driver shift before opening a station session.", sessionClosed: "This station session is closed.",
    shiftActionError: "Could not update the driver shift.", sessionActionError: "Could not update the station session.", sessionAlreadyClosed: "This service session is already closed for the selected date. Choose another scheduled service date.", parcelScanError: "Could not record the parcel scan.", shiftEndingBlocked: "Close the active station session before ending the shift.",
    intake: "Register parcel", intakeHelp: "Create a parcel from this station. No merchant, COD, or delivery fee is added here.", destination: "Destination station", senderName: "Sender name", senderPhone: "Sender phone", senderAddress: "Sender address", recipientName: "Recipient name", recipientPhone: "Recipient phone", recipientAddress: "Recipient address", itemDescription: "Item description", itemQuantity: "Quantity", handlingNotes: "Handling notes", optionalTracking: "Tracking number (optional)", createLabel: "Register and create label", parcelCreated: "Parcel registered", labelCode: "Label barcode", printLabel: "Print label", intakeError: "Could not register this parcel.", intakeNeedsShift: "Start your driver shift before registering a parcel.", noIntakeStations: "No active destination stations are available.",
  },
  ar: {
    title: "مساحة عمل السائق", assignedStation: "المحطة المتنقلة المسندة", noStation: "لم تُسند محطة متنقلة إلى هذا السائق.",
    schedules: "جدول المحطة", noSchedules: "لا توجد جداول محطات نشطة.", license: "الرخصة", status: "حالة السائق",
    refresh: "تحديث", loading: "جارٍ تحميل مساحة عمل السائق…", profileError: "تعذر تحميل ملف السائق. تحقق من أن الحساب لديه ملف سائق نشط.",
    active: "نشطة", weekdays: ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"],
    runs: "جولات التوصيل المسندة", noRuns: "لا توجد جولات توصيل مسندة إلى هذا السائق.", run: "الجولة", runStatus: "حالة الجولة",
    parcels: "الطرود", noParcels: "لا تحتوي هذه الجولة على طرود.", attempts: "المحاولات", remaining: "متبقية", recipient: "المستلم",
    address: "عنوان التوصيل", phone: "الهاتف", specialHandling: "ملاحظات التعامل", noValue: "غير متوفر", delivered: "تم التوصيل",
    failed: "تعذر التوصيل", outcome: "نتيجة التوصيل", qrProof: "رمز QR للمستلم", paymentMethod: "طريقة الدفع عند الباب",
    paymentRequired: "يدفع المستلم رسم التوصيل المنزلي المعتمد عند الباب. أدخل طريقة الدفع المستخدمة.",
    failureReason: "سبب التعذر", unavailable: "غير متاح للاستلام", other: "أخرى", notes: "ملاحظات السائق", submit: "تسجيل المحاولة",
    saving: "جارٍ التسجيل…", qrRequired: "أدخل قيمة QR التي مسحتها من المستلم.", notesRequired: "أضف ملاحظة تشرح تعذر التوصيل.",
    paymentMethodRequired: "أدخل طريقة تحصيل رسم التوصيل من المستلم.", attemptSaved: "تم تسجيل المحاولة", feeRecorded: "تم تسجيل الدفع عند الباب",
    noAttempt: "لا توجد محاولات متبقية لهذا الطرد.", onlineOnly: "يتطلب تأكيد التسليم الناجح وتحصيل الرسوم اتصالاً مباشراً. يمكن حفظ محاولات الفشل دون اتصال ثم يتحقق الخادم من حالة الطرد وحد المحاولتين عند المزامنة.", queuedOffline: "حُفظت محاولة الفشل على هذا الجهاز. ستتم مزامنتها عند عودة الاتصال، وسيتحقق الخادم من حالة الطرد وحد المحاولتين.", pendingOffline: "توجد محاولة معلقة لهذا الطرد. قم بمزامنتها قبل تسجيل محاولة أخرى.", offlineActions: "محاولات الفشل غير المتصلة", syncOffline: "مزامنة محاولات الفشل", syncingOffline: "جارٍ المزامنة…", reviewOffline: "تحتاج محاولة محفوظة إلى المراجعة. راجعها وحدّث الجولة قبل تسجيل محاولة أخرى.", pendingCount: "معلقة", reviewCount: "تحتاج مراجعة", online: "متصل", offline: "غير متصل", offlineStorageUnavailable: "تعذر حفظ المحاولة دون اتصال على هذا الجهاز. لم يتم وضعها في قائمة الانتظار.", discardReviewed: "حذف المحاولة بعد مراجعتها", confirmDiscard: "هل تريد حذف هذه المحاولة من هذا الجهاز؟ لم تُرسل إلى الخادم.", discardedOffline: "حُذفت المحاولة التي تمت مراجعتها من هذا الجهاز.",
    loadRunsError: "تعذر تحميل جولات التوصيل المسندة.", actionError: "تعذر تسجيل محاولة التوصيل.", stale: "تغيرت حالة الطرد منذ تحميل الجولة. حدّث الجولة قبل تسجيل محاولة أخرى.",
    deliveredFee: "تم تسجيل الرسم", merchantFeeBilled: "أُضيف إلى فاتورة اشتراك التاجر", statusLabel: "الحالة", refreshRun: "تحديث الجولة", selectRun: "عرض الجولة",
    shift: "وردية السائق", startShift: "بدء الوردية", endShift: "إنهاء الوردية", shiftActive: "الوردية نشطة", shiftInactive: "لا توجد وردية نشطة",
    trackingNumber: "رقم التتبع",
    noScheduleForDate: "لا يوجد جدول محطة نشط يطابق هذا التاريخ. اختر تاريخ خدمة آخر.",
    unfinishedRunBlocksShiftEnd: "أكمل جولة التوصيل النشطة قبل إنهاء الوردية.",
    stationSession: "جلسة المحطة المتنقلة", noSession: "لا توجد جلسة نشطة محفوظة على هذا الجهاز. اختر الخدمة والتاريخ، ثم اضغط فتح جلسة لبدئها أو استئنافها.", openSession: "فتح جلسة", closeSession: "إغلاق الجلسة",
    serviceType: "خدمة المحطة", serviceDate: "تاريخ الخدمة", collection: "استلام", distribution: "توزيع", sessionCode: "الجلسة", sessionOpen: "مفتوحة",
    scanParcel: "مسح الطرد", scanPickup: "تسجيل رمز استلام المستلم", pickupQr: "رمز QR لاستلام المستلم", scanWithCamera: "المسح بكاميرا الهاتف", cameraScanning: "جارٍ فتح ماسح الكاميرا…", cameraScanFailed: "تعذر المسح بالكاميرا. أدخل الرمز يدوياً ثم أعد المحاولة.", scanSaved: "تم تسجيل مسح المحطة", pickupSaved: "تم تسجيل استلام المستلم",
    cacheEligible: "تهيئة الطرود للمسح دون اتصال", cacheBusy: "جارٍ التهيئة…", cacheReady: "تم حفظ الطرود المؤهلة", cacheLimit: "لا يمكن تسجيل طرد دون اتصال إلا بعد تهيئته مسبقاً. سيتحقق الخادم من الحالة والجلسة عند المزامنة.", cachedCount: "محفوظ", offlineQueuedScan: "حُفظ مسح المحطة على هذا الجهاز.", offlineParcelNotCached: "لم تتم تهيئة هذا الطرد للاستخدام دون اتصال. اتصل بالشبكة وهيّئ الطرود المؤهلة أولاً.", duplicateQueuedScan: "يوجد مسح معلق أو يحتاج للمراجعة لهذا الطرد في الجلسة.", offlinePickupBlocked: "يتطلب استلام رمز QR للمستلم اتصالاً مباشراً.", pendingSessionScans: "مسحات المحطة المحفوظة", syncSessionScans: "مزامنة مسحات المحطة", reviewedSessionScan: "تحتاج هذه المسحة إلى مراجعة حالة الطرد والجلسة الحالية.", discardSessionScan: "حذف المسحة التي تمت مراجعتها",
    trackingRequired: "أدخل أو امسح رقم تتبع الطرد.", sessionNeedsShift: "ابدأ وردية السائق قبل فتح جلسة المحطة.", sessionClosed: "جلسة المحطة مغلقة.",
    shiftActionError: "تعذر تحديث وردية السائق.", sessionActionError: "تعذر تحديث جلسة المحطة.", sessionAlreadyClosed: "جلسة هذه الخدمة مغلقة بالفعل في التاريخ المحدد. اختر تاريخ خدمة مجدولاً آخر.", parcelScanError: "تعذر تسجيل مسح الطرد.", shiftEndingBlocked: "أغلق جلسة المحطة النشطة قبل إنهاء الوردية.",
    intake: "تسجيل طرد", intakeHelp: "أنشئ طرداً من هذه المحطة. لن تتم إضافة تاجر أو تحصيل نقد عند الاستلام أو رسم توصيل هنا.", destination: "محطة الوجهة", senderName: "اسم المرسل", senderPhone: "هاتف المرسل", senderAddress: "عنوان المرسل", recipientName: "اسم المستلم", recipientPhone: "هاتف المستلم", recipientAddress: "عنوان المستلم", itemDescription: "وصف المحتوى", itemQuantity: "الكمية", handlingNotes: "ملاحظات التعامل", optionalTracking: "رقم التتبع (اختياري)", createLabel: "تسجيل وإنشاء ملصق", parcelCreated: "تم تسجيل الطرد", labelCode: "رمز الملصق", printLabel: "طباعة الملصق", intakeError: "تعذر تسجيل الطرد.", intakeNeedsShift: "ابدأ وردية السائق قبل تسجيل طرد.", noIntakeStations: "لا توجد محطات وجهة نشطة متاحة.",
  },
} satisfies Record<Language, Record<string, string | string[]>>;

export function DriverWorkspace({ token, language }: { token: string; language: Language }) {
  const [home, setHome] = useState<DriverHome | null>(null);
  const [activeShift, setActiveShift] = useState<DriverShift | null>(null);
  const [activeSession, setActiveSession] = useState<StationSession | null>(null);
  const [intakeStations, setIntakeStations] = useState<Station[]>([]);
  const [intakeResult, setIntakeResult] = useState<DriverLabelPreview | null>(null);
  const [sessionDate, setSessionDate] = useState(localDateValue);
  const [runs, setRuns] = useState<DeliveryRun[]>([]);
  const [runDetail, setRunDetail] = useState<DeliveryRunDetail | null>(null);
  const [selectedRunId, setSelectedRunId] = useState("");
  const [loading, setLoading] = useState(true);
  const [runsFailed, setRunsFailed] = useState(false);
  const [failed, setFailed] = useState(false);
  const [busyParcelId, setBusyParcelId] = useState("");
  const [busyAction, setBusyAction] = useState(false);
  const [cameraScanBusy, setCameraScanBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const [actionError, setActionError] = useState("");
  const [driverQueue, setDriverQueue] = useState<DriverAttemptAction[]>([]);
  const [stationScanQueue, setStationScanQueue] = useState<DriverSessionScanAction[]>([]);
  const [cachedSessionParcelCount, setCachedSessionParcelCount] = useState(0);
  const [cachingSessionParcels, setCachingSessionParcels] = useState(false);
  const [online, setOnline] = useState(navigator.onLine);
  const [syncingOffline, setSyncingOffline] = useState(false);
  const pendingEvents = useRef<Record<string, string>>({});
  const t = text[language];

  const load = useCallback(async () => {
    setLoading(true);
    setFailed(false);
    setRunsFailed(false);
    let result: DriverHome;
    try {
      result = await readDriverHome(token);
      setHome(result);
    } catch {
      setFailed(true);
      setLoading(false);
      return;
    }
    try {
      const [assignedRuns, shift] = await Promise.all([readDeliveryRuns(token), readActiveDriverShift(token)]);
      setRuns(assignedRuns);
      setActiveShift(shift);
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

  const refreshDriverQueue = useCallback(async (userId: string) => {
    try { setDriverQueue(await listDriverAttemptActions(userId)); }
    catch { setActionError(t.offlineStorageUnavailable); }
  }, [t.offlineStorageUnavailable]);

  const refreshStationScanQueue = useCallback(async (userId: string, sessionId: string) => {
    try {
      const [queue, cached] = await Promise.all([
        listDriverSessionScanActions(userId),
        listDriverSessionEligibleParcels(userId, sessionId),
      ]);
      setStationScanQueue(queue.filter((item) => item.session_id === sessionId));
      setCachedSessionParcelCount(cached.length);
    } catch { setActionError(t.offlineStorageUnavailable); }
  }, [t.offlineStorageUnavailable]);

  const syncDriverQueue = useCallback(async () => {
    if (!home || !navigator.onLine || syncingOffline) return;
    setSyncingOffline(true);
    try {
      const result = await synchronizeDriverAttemptActions(home.user_id, (action) =>
        submitDeliveryAttempt(token, action.run_id, { parcel_id: action.parcel_id, parcel_version: action.expected_parcel_version }, action.values, action.id),
      );
      await refreshDriverQueue(home.user_id);
      if (selectedRunId && result.completed) {
        await loadRun(selectedRunId);
        try { setRuns(await readDeliveryRuns(token)); } catch { /* Keep the last loaded run list. */ }
      }
      if (result.markedForReview) setActionError(t.reviewOffline);
    } finally { setSyncingOffline(false); }
  }, [home, loadRun, refreshDriverQueue, selectedRunId, syncingOffline, t.reviewOffline, token]);

  const syncStationScanQueue = useCallback(async () => {
    if (!home || !activeSession || !navigator.onLine || syncingOffline) return;
    setSyncingOffline(true);
    try {
      const result = await synchronizeDriverSessionScans(home.user_id, (action) =>
        submitStationSessionScan(token, action.session_id, action.tracking_number, action.expected_version, action.id),
      );
      await refreshStationScanQueue(home.user_id, activeSession.id);
      if (result.markedForReview) setActionError(t.reviewedSessionScan);
      if (result.completed) setNotice(`${t.scanSaved}: ${result.completed}`);
    } finally { setSyncingOffline(false); }
  }, [activeSession, home, refreshStationScanQueue, syncingOffline, t.reviewedSessionScan, t.scanSaved, token]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => {
    if (!home) return;
    void refreshDriverQueue(home.user_id);
    const onlineAgain = () => { setOnline(true); void syncDriverQueue(); void syncStationScanQueue(); };
    const offlineNow = () => setOnline(false);
    window.addEventListener("online", onlineAgain);
    window.addEventListener("offline", offlineNow);
    return () => { window.removeEventListener("online", onlineAgain); window.removeEventListener("offline", offlineNow); };
  }, [home, refreshDriverQueue, syncDriverQueue, syncStationScanQueue]);
  useEffect(() => {
    if (!home || !activeSession) {
      setStationScanQueue([]);
      setCachedSessionParcelCount(0);
      return;
    }
    void refreshStationScanQueue(home.user_id, activeSession.id);
  }, [activeSession, home, refreshStationScanQueue]);
  useEffect(() => {
    let current = true;
    if (!activeShift) { setIntakeStations([]); return () => { current = false; }; }
    void listDriverIntakeStations(token).then((stations) => {
      if (current) setIntakeStations(stations.filter((station) => station.is_active));
    }).catch(() => { if (current) setIntakeStations([]); });
    return () => { current = false; };
  }, [activeShift, token]);
  useEffect(() => { void loadRun(selectedRunId); }, [loadRun, selectedRunId]);
  useEffect(() => {
    if (!home) return;
    let sessionId: string | null = null;
    try { sessionId = localStorage.getItem(`alramsha:driver-session:${home.user_id}`); }
    catch { /* Session operations remain usable for this page lifetime. */ }
    if (!sessionId) { setActiveSession(null); return; }
    void readStationSession(token, sessionId).then((session) => {
      setActiveSession(session.status === "open" ? session : null);
      if (session.status !== "open") localStorage.removeItem(`alramsha:driver-session:${home.user_id}`);
    }).catch(() => setActiveSession(null));
  }, [home, token]);

  async function updateShift() {
    if (!home?.station) return;
    if (activeSession?.status === "open") { setActionError(t.shiftEndingBlocked); return; }
    if (activeShift && runsFailed) { setActionError(t.loadRunsError); return; }
    if (activeShift && runs.some((run) => run.status === "dispatched")) { setActionError(t.unfinishedRunBlocksShiftEnd); return; }
    setBusyAction(true); setActionError(""); setNotice("");
    try {
      const shift = activeShift
        ? await endDriverShift(token, activeShift, crypto.randomUUID())
        : await startDriverShift(token, crypto.randomUUID());
      setActiveShift(shift.ended_at ? null : shift);
      setNotice(shift.ended_at ? t.shiftInactive : t.shiftActive);
    } catch (error) {
      setActionError(`${t.shiftActionError} ${error instanceof Error ? error.message : ""}`);
    } finally { setBusyAction(false); }
  }

  async function openSession(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!activeShift) { setActionError(t.sessionNeedsShift); return; }
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const scheduleId = String(form.get("schedule_id"));
    const serviceDate = String(form.get("service_date"));
    setBusyAction(true); setActionError(""); setNotice("");
    try {
      const session = await createStationSession(token, scheduleId, serviceDate);
      setActiveSession(session);
      try { localStorage.setItem(`alramsha:driver-session:${home!.user_id}`, session.id); } catch { /* Keep the session in memory. */ }
      setNotice(`${t.sessionOpen}: ${session.code}`);
      formElement.reset();
    } catch (error) {
      const detail = error instanceof Error ? error.message : "";
      setActionError(`${t.sessionActionError} ${detail === "station_session_already_closed" ? t.sessionAlreadyClosed : detail}`);
    } finally { setBusyAction(false); }
  }

  async function cacheSessionEligibleParcels() {
    if (!home || !activeSession || !navigator.onLine || cachingSessionParcels) return;
    setCachingSessionParcels(true);
    setActionError("");
    setNotice("");
    try {
      const firstPage = await readStationSessionEligibleParcels(token, activeSession.id, 0);
      const eligible = [...firstPage.items];
      for (let offset = firstPage.items.length; offset < firstPage.total; offset += 100) {
        const page = await readStationSessionEligibleParcels(token, activeSession.id, offset);
        eligible.push(...page.items);
      }
      await replaceDriverSessionEligibleParcels(home.user_id, activeSession.id, eligible.map((parcel) => ({
        user_id: home.user_id,
        session_id: activeSession.id,
        tracking_number: parcel.tracking_number,
        version: parcel.version,
      })));
      await refreshStationScanQueue(home.user_id, activeSession.id);
      setNotice(`${t.cacheReady}: ${eligible.length}`);
    } catch (error) {
      setActionError(`${t.parcelScanError} ${error instanceof Error ? error.message : ""}`);
    } finally { setCachingSessionParcels(false); }
  }

  async function discardReviewedStationScan(action: DriverSessionScanAction) {
    if (!home || action.state !== "failed" || !window.confirm(t.confirmDiscard)) return;
    try {
      await removeDriverSessionScanAction(action.id, home.user_id);
      await refreshStationScanQueue(home.user_id, action.session_id);
      setActionError("");
      setNotice(t.discardedOffline);
    } catch { setActionError(t.offlineStorageUnavailable); }
  }

  async function scanStation(event: FormEvent<HTMLFormElement>, recipientPickup = false) {
    event.preventDefault();
    if (!activeSession || activeSession.status !== "open") { setActionError(t.sessionClosed); return; }
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const trackingNumber = String(form.get("tracking_number") ?? "").trim();
    const qrPayload = String(form.get("pickup_qr") ?? "").trim();
    if (recipientPickup && !qrPayload) { setActionError(t.trackingRequired); return; }
    if (!trackingNumber) { setActionError(t.trackingRequired); return; }
    setBusyAction(true); setActionError(""); setNotice("");
    try {
      if (!navigator.onLine) {
        if (recipientPickup) { setActionError(t.offlinePickupBlocked); return; }
        const cached = (await listDriverSessionEligibleParcels(home!.user_id, activeSession.id))
          .find((parcel) => parcel.tracking_number.toLowerCase() === trackingNumber.toLowerCase());
        if (!cached) { setActionError(t.offlineParcelNotCached); return; }
        const existing = (await listDriverSessionScanActions(home!.user_id)).find((action) =>
          action.session_id === activeSession.id && action.tracking_number.toLowerCase() === trackingNumber.toLowerCase(),
        );
        if (existing) { setActionError(t.duplicateQueuedScan); return; }
        const eventId = crypto.randomUUID();
        await saveDriverSessionScanAction({
          id: eventId,
          user_id: home!.user_id,
          session_id: activeSession.id,
          tracking_number: cached.tracking_number,
          expected_version: cached.version,
          created_at: new Date().toISOString(),
          attempts: 0,
          state: "pending",
          last_error: null,
        });
        await refreshStationScanQueue(home!.user_id, activeSession.id);
        setNotice(t.offlineQueuedScan);
        formElement.reset();
        return;
      }
      const parcel = await lookupDriverParcel(token, trackingNumber);
      const result = recipientPickup
        ? await scanRecipientPickup(token, activeSession.id, parcel, qrPayload, crypto.randomUUID())
        : await scanStationSessionParcel(token, activeSession.id, parcel, crypto.randomUUID());
      setNotice(`${recipientPickup ? t.pickupSaved : t.scanSaved}: ${result.tracking_number} · ${result.parcel_status}`);
      if (!recipientPickup && home) await refreshStationScanQueue(home.user_id, activeSession.id);
      formElement.reset();
    } catch (error) {
      setActionError(`${t.parcelScanError} ${error instanceof Error ? error.message : ""}`);
    } finally { setBusyAction(false); }
  }

  async function scanIntoCameraField(
    event: MouseEvent<HTMLButtonElement>,
    fieldName: "tracking_number" | "pickup_qr" | "proof_qr",
    qrOnly = false,
  ) {
    const form = event.currentTarget.closest("form");
    if (!form) return;
    setCameraScanBusy(true);
    setActionError("");
    try {
      const result = await scanWithPhoneCamera(qrOnly);
      if (result) {
        const input = form.querySelector<HTMLInputElement>(`input[name="${fieldName}"]`);
        if (input) input.value = result.value;
      }
    } catch {
      setActionError(t.cameraScanFailed);
    } finally {
      setCameraScanBusy(false);
    }
  }

  async function submitIntake(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!activeShift) { setActionError(t.intakeNeedsShift); return; }
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const optional = (key: string) => String(form.get(key) ?? "").trim() || undefined;
    const payload: DriverParcelIntake = {
      client_event_id: crypto.randomUUID(),
      destination_station_id: String(form.get("destination_station_id")),
      sender: { name: String(form.get("sender_name") ?? "").trim(), phone: optional("sender_phone"), address_text: optional("sender_address") },
      recipient: { name: String(form.get("recipient_name") ?? "").trim(), phone: optional("recipient_phone"), address_text: optional("recipient_address") },
      items: [{ description: String(form.get("item_description") ?? "").trim(), quantity: Number(form.get("item_quantity") ?? 1) }],
      ...(optional("tracking_number") ? { tracking_number: optional("tracking_number") } : {}),
      ...(optional("special_handling_notes") ? { special_handling_notes: optional("special_handling_notes") } : {}),
    };
    setBusyAction(true); setActionError(""); setNotice(""); setIntakeResult(null);
    try {
      const result = await registerDriverParcel(token, payload);
      const qr_data_url = await QRCode.toDataURL(result.label.qr_payload, { errorCorrectionLevel: "M", margin: 2, width: 320 });
      setIntakeResult({ ...result, label: { ...result.label, qr_data_url } });
      setNotice(`${t.parcelCreated}: ${result.parcel.tracking_number}`);
      formElement.reset();
    } catch (error) {
      setActionError(`${t.intakeError} ${error instanceof Error ? error.message : ""}`);
    } finally { setBusyAction(false); }
  }

  async function finishSession() {
    if (!activeSession) return;
    setBusyAction(true); setActionError(""); setNotice("");
    try {
      await closeStationSession(token, activeSession.id);
      setActiveSession(null);
      if (home) { try { localStorage.removeItem(`alramsha:driver-session:${home.user_id}`); } catch { /* The server has already closed the session. */ } }
      setNotice(t.sessionClosed);
    } catch (error) {
      setActionError(`${t.sessionActionError} ${error instanceof Error ? error.message : ""}`);
    } finally { setBusyAction(false); }
  }

  async function recordAttempt(event: FormEvent<HTMLFormElement>, parcel: DeliveryRunParcel, values: AttemptValues) {
    event.preventDefault();
    const formElement = event.currentTarget;
    setBusyParcelId(parcel.parcel_id);
    setActionError("");
    setNotice("");
    const eventKey = `${runDetail?.id}:${parcel.parcel_id}`;
    const eventId = pendingEvents.current[eventKey] ?? crypto.randomUUID();
    pendingEvents.current[eventKey] = eventId;
    const alreadyQueued = driverQueue.find((item) => item.parcel_id === parcel.parcel_id);
    if (alreadyQueued) {
      delete pendingEvents.current[eventKey];
      setActionError(alreadyQueued.state === "failed" ? t.reviewOffline : t.pendingOffline);
      setBusyParcelId("");
      return;
    }
    if (!navigator.onLine) {
      if (values.outcome !== "failed") {
        setActionError(t.onlineOnly);
        setBusyParcelId("");
        return;
      }
      try {
        const existing = await listDriverAttemptActions(home!.user_id);
        const existingForParcel = existing.find((item) => item.parcel_id === parcel.parcel_id);
        if (existingForParcel) {
          setActionError(existingForParcel.state === "failed" ? t.reviewOffline : t.pendingOffline);
          delete pendingEvents.current[eventKey];
          setBusyParcelId("");
          return;
        }
        const action: DriverAttemptAction = {
          id: eventId,
          user_id: home!.user_id,
          run_id: runDetail!.id,
          parcel_id: parcel.parcel_id,
          expected_parcel_version: parcel.parcel_version,
          values: { outcome: "failed", failure_reason: values.failure_reason!, notes: values.notes! },
          created_at: new Date().toISOString(), attempts: 0, state: "pending", last_error: null,
        };
        await saveDriverAttemptAction(action);
        delete pendingEvents.current[eventKey];
        await refreshDriverQueue(home!.user_id);
        setNotice(t.queuedOffline);
        formElement.reset();
      } catch (error) {
        setActionError(error instanceof Error && error.message === "offline_storage_unavailable" ? t.offlineStorageUnavailable : t.actionError);
      } finally { setBusyParcelId(""); }
      return;
    }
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

  async function discardReviewedAttempt(action: DriverAttemptAction) {
    if (action.state !== "failed" || !window.confirm(t.confirmDiscard)) return;
    try {
      await removeDriverAttemptAction(action.id, home!.user_id);
      await refreshDriverQueue(home!.user_id);
      setActionError("");
      setNotice(t.discardedOffline);
    } catch { setActionError(t.offlineStorageUnavailable); }
  }

  if (loading) return <div className="notice-card">{t.loading}</div>;
  if (failed || !home) return <div className="notice-card error-card">{t.profileError}<button className="secondary-button" onClick={() => void load()}>{t.refresh}</button></div>;

  const weekdays = t.weekdays as string[];
  const chosenWeekday = sessionDate ? (new Date(`${sessionDate}T12:00:00`).getDay() + 6) % 7 : -1;
  const eligibleSchedules = home.schedules.filter((schedule) => schedule.is_active
    && ["collection", "distribution"].includes(schedule.service_type)
    && schedule.weekday === chosenWeekday
    && (!schedule.effective_from || sessionDate >= schedule.effective_from)
    && (!schedule.effective_to || sessionDate <= schedule.effective_to));
  const hasUnfinishedRun = runs.some((run) => run.status === "dispatched");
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
      <section className="info-card offline-sync-card" aria-live="polite">
        <div className="section-heading"><h2>{t.offlineActions}</h2><span className={`status-pill ${online ? "" : "sync-offline"}`}>{online ? t.online : t.offline}</span></div>
        <p>{driverQueue.filter((item) => item.state === "pending").length} {t.pendingCount} · {driverQueue.filter((item) => item.state === "failed").length} {t.reviewCount}</p>
        <button className="secondary-button" onClick={() => void syncDriverQueue()} disabled={!online || syncingOffline || !driverQueue.some((item) => item.state === "pending")}>{syncingOffline ? t.syncingOffline : t.syncOffline}</button>
        {driverQueue.filter((item) => item.state === "failed").map((item) => <article className="offline-review-item" key={item.id}>
          <strong>{item.values.failure_reason === "recipient_unavailable" ? t.unavailable : t.other}</strong>
          <p>{item.values.notes}</p>
          <button className="secondary-button" onClick={() => void discardReviewedAttempt(item)}>{t.discardReviewed}</button>
        </article>)}
      </section>
      <section className="schedule-section">
        <div className="section-heading"><h2>{t.shift}</h2></div>
        <div className="info-card driver-shift-card">
          <span className="status-pill">{activeShift ? t.shiftActive : t.shiftInactive}</span>
          {activeShift && <span>{new Date(activeShift.started_at).toLocaleString(language === "ar" ? "ar" : "en")}</span>}
          <button className={activeShift ? "secondary-button" : "primary-button"} onClick={() => void updateShift()} disabled={busyAction || !home.station || (!!activeShift && (runsFailed || activeSession?.status === "open" || hasUnfinishedRun))}>
            {busyAction ? t.saving : activeShift ? t.endShift : t.startShift}
          </button>
        {activeShift && activeSession?.status === "open" && <span className="helper-copy">{t.shiftEndingBlocked}</span>}
        {activeShift && activeSession?.status !== "open" && hasUnfinishedRun && <span className="helper-copy">{t.unfinishedRunBlocksShiftEnd}</span>}
        </div>
      </section>
      <section className="schedule-section">
        <div className="section-heading"><h2>{t.intake}</h2></div>
        <div className="workflow-card driver-run-detail">
          <p className="helper-copy">{t.intakeHelp}</p>
          <form className="action-form" onSubmit={(event) => void submitIntake(event)}>
            <label className="workspace-field"><span>{t.destination}</span><select name="destination_station_id" required defaultValue="">
              <option value="" disabled>—</option>{intakeStations.map((station) => <option key={station.id} value={station.id}>{station.code} — {station.name}</option>)}
            </select></label>
            <label className="workspace-field"><span>{t.optionalTracking}</span><input name="tracking_number" maxLength={64} /></label>
            <label className="workspace-field"><span>{t.senderName}</span><input name="sender_name" maxLength={160} required /></label>
            <label className="workspace-field"><span>{t.senderPhone}</span><input name="sender_phone" type="tel" maxLength={40} /></label>
            <label className="workspace-field"><span>{t.senderAddress}</span><input name="sender_address" /></label>
            <label className="workspace-field"><span>{t.recipientName}</span><input name="recipient_name" maxLength={160} required /></label>
            <label className="workspace-field"><span>{t.recipientPhone}</span><input name="recipient_phone" type="tel" maxLength={40} /></label>
            <label className="workspace-field"><span>{t.recipientAddress}</span><input name="recipient_address" /></label>
            <label className="workspace-field"><span>{t.itemDescription}</span><input name="item_description" maxLength={300} required /></label>
            <label className="workspace-field"><span>{t.itemQuantity}</span><input name="item_quantity" type="number" min={1} max={10000} defaultValue={1} required /></label>
            <label className="workspace-field"><span>{t.handlingNotes}</span><textarea name="special_handling_notes" maxLength={1000} /></label>
            <button className="primary-button" disabled={busyAction || !activeShift || intakeStations.length === 0}>{busyAction ? t.saving : t.createLabel}</button>
          </form>
          {!activeShift && <p className="helper-copy">{t.intakeNeedsShift}</p>}
          {activeShift && intakeStations.length === 0 && <p className="helper-copy">{t.noIntakeStations}</p>}
          {intakeResult && <section className="info-card workflow-card label-preview-area"><div className="section-heading no-print"><p role="status">{t.labelCode}: {intakeResult.label.barcode_value}</p><button className="primary-button" type="button" onClick={() => window.print()}>{t.printLabel}</button></div><article className="parcel-print-label" dir="ltr"><strong>AL-RAMSHA</strong><img src={intakeResult.label.qr_data_url} alt={`QR code for ${intakeResult.parcel.tracking_number}`} /><h3>{intakeResult.parcel.tracking_number}</h3><p>{intakeResult.label.barcode_value}</p></article></section>}
        </div>
      </section>
      <section className="schedule-section">
        <div className="section-heading"><h2>{t.stationSession}</h2></div>
        {activeSession?.status === "open" ? (
          <div className="workflow-card driver-run-detail">
            <div className="section-heading"><strong>{t.sessionCode}: {activeSession.code}</strong><span className="status-pill">{activeSession.kind === "collection" ? t.collection : t.distribution} · {activeSession.service_date}</span></div>
            <div className="offline-sync-card">
              <p className="helper-copy">{t.cacheLimit}</p>
              <button className="secondary-button" onClick={() => void cacheSessionEligibleParcels()} disabled={!online || busyAction || cachingSessionParcels}>
                {cachingSessionParcels ? t.cacheBusy : t.cacheEligible}
              </button>
              <span className="helper-copy">{cachedSessionParcelCount} {t.cachedCount}</span>
              {stationScanQueue.length > 0 && <>
                <div className="section-heading"><h3>{t.pendingSessionScans}</h3><button className="secondary-button" onClick={() => void syncStationScanQueue()} disabled={!online || syncingOffline || !stationScanQueue.some((item) => item.state === "pending")}>{syncingOffline ? t.syncingOffline : t.syncSessionScans}</button></div>
                {stationScanQueue.map((action) => <article className="offline-review-item" key={action.id}>
                  <strong>{action.tracking_number}</strong>
                  <p>{action.state === "failed" ? `${t.reviewedSessionScan} ${action.last_error ?? ""}` : t.pendingCount}</p>
                  {action.state === "failed" && <button className="secondary-button" onClick={() => void discardReviewedStationScan(action)}>{t.discardSessionScan}</button>}
                </article>)}
              </>}
            </div>
            <form className="action-form" onSubmit={(event) => void scanStation(event)}>
              <label className="workspace-field"><span>{t.trackingNumber}</span><input name="tracking_number" autoComplete="off" required /></label>
              {supportsPhoneCameraScanner() && <button className="secondary-button" type="button" onClick={(event) => void scanIntoCameraField(event, "tracking_number")} disabled={busyAction || cameraScanBusy || cachingSessionParcels}>{cameraScanBusy ? t.cameraScanning : t.scanWithCamera}</button>}
              <button className="primary-button" disabled={busyAction || cachingSessionParcels}>{busyAction ? t.saving : t.scanParcel}</button>
            </form>
            {activeSession.kind === "distribution" && <form className="action-form driver-attempt-form" onSubmit={(event) => void scanStation(event, true)}>
              <label className="workspace-field"><span>{t.trackingNumber}</span><input name="tracking_number" autoComplete="off" required /></label>
              <label className="workspace-field"><span>{t.pickupQr}</span><input name="pickup_qr" autoComplete="off" required /></label>
              {supportsPhoneCameraScanner() && <button className="secondary-button" type="button" onClick={(event) => void scanIntoCameraField(event, "pickup_qr", true)} disabled={busyAction || cameraScanBusy || cachingSessionParcels}>{cameraScanBusy ? t.cameraScanning : t.scanWithCamera}</button>}
              <button className="primary-button" disabled={busyAction || cachingSessionParcels}>{busyAction ? t.saving : t.scanPickup}</button>
            </form>}
            <button className="secondary-button" onClick={() => void finishSession()} disabled={busyAction}>{t.closeSession}</button>
          </div>
        ) : (
          <div className="workflow-card driver-run-detail">
            <p className="helper-copy">{t.noSession}</p>
            <form className="action-form" onSubmit={(event) => void openSession(event)}>
              <label className="workspace-field"><span>{t.serviceType}</span><select name="schedule_id" required defaultValue="">
                <option value="" disabled>—</option>
                {eligibleSchedules.map((schedule) => <option key={schedule.id} value={schedule.id}>{schedule.service_type === "collection" ? t.collection : t.distribution} · {weekdays[schedule.weekday]} · {schedule.starts_at.slice(0, 5)}–{schedule.ends_at.slice(0, 5)}</option>)}
              </select></label>
              <label className="workspace-field"><span>{t.serviceDate}</span><input type="date" name="service_date" value={sessionDate} onChange={(event) => setSessionDate(event.target.value)} required /></label>
              <button className="primary-button" disabled={busyAction || !activeShift || eligibleSchedules.length === 0}>{busyAction ? t.saving : t.openSession}</button>
            </form>
            {!activeShift && <p className="helper-copy">{t.sessionNeedsShift}</p>}
            {activeShift && eligibleSchedules.length === 0 && <p className="helper-copy">{t.noScheduleForDate}</p>}
          </div>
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
      </section>
      {(notice || actionError) && <div className={`notice-card action-result${actionError ? " error-card" : ""}`} role={actionError ? "alert" : "status"}>{actionError || notice}</div>}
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
  const [cameraBusy, setCameraBusy] = useState(false);
  const [cameraError, setCameraError] = useState("");
  const t = text[language];

  async function scanDeliveryProof(event: MouseEvent<HTMLButtonElement>) {
    const form = event.currentTarget.closest("form");
    if (!form) return;
    setCameraBusy(true);
    setCameraError("");
    try {
      const result = await scanWithPhoneCamera(true);
      if (result) {
        const input = form.querySelector<HTMLInputElement>('input[name="proof_qr"]');
        if (input) input.value = result.value;
      }
    } catch {
      setCameraError(t.cameraScanFailed);
    } finally {
      setCameraBusy(false);
    }
  }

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
      {supportsPhoneCameraScanner() && <button className="secondary-button" type="button" onClick={(event) => void scanDeliveryProof(event)} disabled={busy || cameraBusy}>{cameraBusy ? t.cameraScanning : t.scanWithCamera}</button>}
      {cameraError && <p className="form-error" role="alert">{cameraError}</p>}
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
