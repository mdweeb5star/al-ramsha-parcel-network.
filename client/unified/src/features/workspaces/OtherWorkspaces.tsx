import { useCallback, useEffect, useRef, useState, type ChangeEvent, type FormEvent, type ReactNode } from "react";
import QRCode from "qrcode";
import { ApiError, apiRequest, downloadCsv, publicApiRequest, type Identity } from "../../api";
import { listWarehouseActions, removeWarehouseAction, saveWarehouseAction, synchronizeWarehouseActions, type OutboxAction, type WarehouseScanPath, type WarehouseScanPayload } from "../../offline/outbox";
import { parseMerchantParcelCsv, type MerchantBulkParcel } from "../merchant/bulkCsv";

type Language = "en" | "ar";
type Resource = Record<string, unknown>;
type MerchantCustomer = { id: string; name: string; phone: string | null; email: string | null; address_text: string | null };
type MerchantStation = { id: string; code: string; name: string };
type MerchantLabel = { tracking_number: string; barcode_value: string; qr_payload: string; created_at: string; qr_data_url: string };
type PublicRateZone = { id: string; city_code: string; city_name_en: string; city_name_ar: string | null; zone_code: string; zone_name_en: string; zone_name_ar: string | null };
type CustomerShippingQuote = { amount_minor: number; currency: "LYD"; rate_configuration_version: number; origin_city_code: string; origin_zone_code: string; origin_zone_name_en: string; origin_zone_name_ar: string | null; destination_city_code: string; destination_zone_code: string; destination_zone_name_en: string; destination_zone_name_ar: string | null };

const copy = {
  en: {
    operations: "Operations workspace", warehouse: "Warehouse workspace", merchant: "Merchant workspace",
    customer: "Customer workspace", finance: "Finance workspace", support: "Support workspace", administration: "Administration workspace",
    loading: "Loading live data…", refresh: "Refresh", denied: "This account cannot access this data. Ask an administrator to review its role permissions.",
    error: "Could not load this service. Confirm the API is running, then refresh.", stations: "Mobile stations", cities: "Service cities", merchants: "Merchants", drivers: "Drivers", vehicles: "Vehicles",
    receive: "Receive at station", sort: "Sort parcel", tracking: "Tracking number", version: "Current parcel version", lane: "Sort lane (optional)", submit: "Submit scan", busy: "Saving…", result: "Last result", done: "Scan saved", manifest: "Open dispatch manifest", destination: "Destination station ID", open: "Open manifest", source: "Your assigned station", noStation: "This user has no assigned station. Manifest creation needs a source station.",
    manifestLookup: "Manifest receipt and variance review", manifestId: "Manifest ID", loadManifest: "Load manifest", manifestStatus: "Manifest status", expectedParcels: "Expected parcels", receivedParcels: "Received parcels", missingParcels: "Missing parcels", extraParcels: "Extra parcels", damagedParcels: "Damaged parcels", noVariance: "None recorded", receiptScan: "Receive a parcel", parcelVersion: "Current parcel version", condition: "Parcel condition", normalCondition: "Normal", damagedCondition: "Damaged", recordReceipt: "Record receipt", closeReceipt: "Close receipt and record missing parcels", receiptClosed: "Manifest receipt closed", manifestLoadError: "Could not load this manifest.", offlineManifestReceipt: "Manifest receipt saved on this device. It will upload in order when the connection returns.",
    inventory: "Current station inventory", inventoryHint: "Shows parcels currently held at stations. Parcels in transit or with drivers are excluded.", inventoryStatus: "Filter by status", inventoryTracking: "Filter by tracking number", loadInventory: "Load inventory", inventoryEmpty: "No station-held parcels match these filters.", previousPage: "Previous", nextPage: "Next", inventoryPage: "Showing", inventoryOf: "of", inventoryZone: "Destination zone", inventoryUpdated: "Last updated", inventoryStatusAll: "All station statuses", inventoryAtOrigin: "At origin station", inventorySorted: "Sorted", inventoryAtDestination: "At destination station", inventoryReady: "Ready for collection",
    offlineSync: "Offline scan sync", online: "Online", offline: "Offline", pendingScans: "Pending scans", failedScans: "Needs review", manifestReceiptLabel: "Manifest receipt", syncNow: "Sync scans", syncing: "Syncing…", lastSync: "Last successful sync", neverSynced: "Not synced yet", queuedNotice: "Scan saved on this device. It will upload when the connection returns.", scanNeedsReview: "This scan needs review. Check the parcel’s current status before recording another scan.", removeScan: "Discard", offlineStorageUnavailable: "This device could not save the scan offline. Nothing was queued.",
    shipment: "Register a shipment", sender: "Sender", recipient: "Recipient", origin: "Origin station ID", destinationStation: "Destination station ID", merchantId: "Merchant account", create: "Register parcel", created: "Parcel registered", parcelId: "Parcel ID", trackingId: "Tracking number", bulkShipment: "Bulk shipment CSV upload", bulkFile: "CSV file", bulkRows: "Ready to register", bulkUpload: "Register all parcels", bulkSuccess: "Parcels registered", bulkFormat: "CSV columns: sender_id, recipient_id, origin_station_id, destination_station_id. Optional: tracking_number, destination_zone_id, home_delivery_payer, special_handling_notes. Uploads are atomic and limited to 100 parcels.", merchantAccount: "Subscription and invoices", loadMerchantAccount: "Load account summary", currentUsage: "Parcels used this month", noSubscription: "No subscription is configured for this merchant.", merchantShipments: "Your shipments", exportMerchantShipments: "Download shipment CSV", noMerchantMembership: "No merchant account is linked to this login. Ask an administrator to assign your account.", merchantParcelsEmpty: "No shipments have been registered yet.", merchantCustomers: "Customer contacts", customerName: "Customer name", customerPhone: "Phone", customerEmail: "Email for customer account verification", customerAddress: "Address", addCustomer: "Add contact", customerSaved: "Contact saved", contactsShown: "Contacts shown",
    printLabel: "Print label", closeLabel: "Close label", loadLabelError: "Could not load this shipment label.", labelFor: "Parcel tracking label",
    lookup: "Parcel lookup", parcelUuid: "Parcel ID", search: "Find parcel", status: "Status",
    customerApi: "Create an account only when your email already matches a customer contact registered with Al-Ramsha. Email verification is required. The account lists only parcels where you are the sender or recipient.", myParcels: "My parcels", shippingQuote: "Estimate a parcel route", originZone: "Origin zone", destinationZone: "Destination zone", chooseZone: "Choose a zone", getQuote: "Get LYD quote", quoteUnavailable: "No active approved rate is configured for this route yet.", quoteError: "Could not calculate a quote. Check the selected route and try again.", quoteTotal: "Estimated shipping price", bookingPaymentPending: "This quote does not book or charge a parcel. Booking will be enabled after the approved rate table and payment method are configured.",
    trackParcel: "Track a parcel", trackingNumber: "Tracking number", currentStatus: "Current status", history: "Status history", trackingNotFound: "No parcel was found for that tracking number.",
    workspaceApi: "This account does not have permission for parcel lookup.",
    supportOwner: "Accountable manager", supportHours: "Coverage hours", escalation: "Escalation", urgentEscalation: "For security, data, service outage, or financial incidents, contact the platform administrator immediately. Unresolved standard issues escalate after one coverage hour.", supportUnavailable: "Support contact is not configured on this server.",
    supportTickets: "Support requests", newTicket: "New request", ticketSubject: "Subject", ticketMessage: "Describe the issue", ticketPriority: "Priority", standard: "Standard", urgent: "Urgent", submitTicket: "Send request", ticketCreated: "Request sent", ticketStatus: "Status", ticketOpen: "Open", ticketInProgress: "In progress", ticketResolved: "Resolved", ticketClosed: "Closed", ticketReply: "Reply", ticketSendReply: "Send reply", ticketQueue: "Request queue", ticketUpdate: "Update status", ticketEmpty: "No support requests yet.", ticketError: "Could not load or save support requests.", ticketEscalated: "Escalated to platform administrator", ticketDue: "Escalates after", ticketClosedError: "This request is closed.",
    financeSetup: "Finance workspace", configurations: "Versioned configuration", accountSetup: "Chart of accounts", plans: "Subscription plans", subscriptions: "Merchant subscriptions", addSubscription: "Create subscription", startsOn: "Starts on", endsOn: "Ends on", issueInvoice: "Issue invoice", invoices: "Invoices", invoicePeriodStart: "Invoice period start", invoicePeriodEnd: "Invoice period end", recordInvoicePayment: "Record invoice payment", paymentMethod: "Payment method", confirmInvoicePayment: "Confirm that this invoice has been paid before recording it.", amount: "Amount", period: "Period", addAccount: "Create account", addConfig: "Save configuration draft", addPlan: "Save plan draft", approve: "Activate (second approver)", currency: "Currency (3 letter code)", accountCode: "Account code", accountName: "Account name", accountType: "Account type", merchantUuid: "Merchant ID (for merchant-specific liability/receivable)", configKey: "Configuration key", configJson: "JSON value", configHint: "Use the mapping form below to map accounts by currency. Cash mappings require an asset account; revenue mappings require a revenue account.", mappingSetup: "Account mappings", mappingKey: "Mapping", mappingAccount: "Financial account", saveMappingDraft: "Save mapping draft", feeMinor: "Monthly fee (ledger units; 1 LYD = 1,000)", allowance: "Monthly parcel allowance", effectiveFrom: "Effective from", month: "month", parcels: "parcels/month", negotiated: "Negotiated plan (not activated)", draft: "Draft", active: "Active", loadFinanceError: "Could not load finance setup. Check the account permissions and API.", saved: "Saved", noItems: "No records yet.", noLedger: "Enter only owner-approved monthly prices and financial rules. Recipient home delivery is 10 LYD at the door; merchant-paid home delivery is added to the monthly invoice. Expense and driver payments use a manually entered amount and require a second approver.", vouchers: "Expenses and driver payments", voucherKind: "Voucher type", operatingExpense: "Operating expense", driverPayment: "Driver payment", amountMinor: "Amount (ledger units; 1 LYD = 1,000)", description: "Description", debitAccount: "Expense account", creditAccount: "Cash/asset account", driverUuid: "Driver user ID (driver payments only)", paymentReference: "Payment reference", createVoucher: "Create voucher draft", approveVoucher: "Approve", payVoucher: "Record payment", trialBalance: "Trial balance", netDebit: "Net debit", noLedgerRows: "No posted journal lines yet.", generalLedger: "General ledger", ledgerAccount: "Account", ledgerStart: "Period start", ledgerEnd: "Period end", loadLedger: "Load ledger", ledgerOpening: "Opening net debit", ledgerDebits: "Period debits", ledgerCredits: "Period credits", ledgerClosing: "Closing net debit", ledgerRunning: "Running net debit", ledgerEmpty: "No journal entries for this account and period.", reversals: "Journal reversals", reversalSource: "Source posted journal", reversalReason: "Reason for reversal", requestReversal: "Request exact full reversal", reversalReference: "Refund or correction reference", reversalOnlyFull: "Creates an exact full reversal of the selected posted journal. A different user must approve it; partial refunds are not supported.",
    tableEmpty: "No records returned.", id: "ID", code: "Code", name: "Name", state: "Status", actions: "Actions",
    scheduleManager: "Mobile station schedules", scheduleStation: "Station", scheduleService: "Services", scheduleCollection: "Collection", scheduleDistribution: "Distribution", scheduleWeekdays: "Operating days", scheduleStart: "Starts at", scheduleEnd: "Ends at", scheduleCreate: "Add selected schedules", scheduleCreated: "Schedules saved", scheduleExisting: "Already configured", scheduleEmpty: "No schedule configured for this station.", scheduleMon: "Monday", scheduleTue: "Tuesday", scheduleWed: "Wednesday", scheduleThu: "Thursday", scheduleFri: "Friday", scheduleSat: "Saturday", scheduleSun: "Sunday", schedulePartial: "Some schedules could not be saved. Refresh and review the listed schedules.", inactive: "Inactive",
    provisionDriver: "Create driver account", driverName: "Driver full name", driverEmail: "Driver email", driverPhone: "Phone number", driverStation: "Mobile station", initialPassword: "Initial password (12 characters minimum)", createDriver: "Create driver", driverCreated: "Driver account created", passwordShareNote: "Share the initial password with the driver through a private channel. It is never displayed again.", chooseStation: "Select an active mobile station", driverCreateError: "Could not create the driver account. Check station, email, and permissions.",
    userManagement: "User accounts", roleManagement: "Role permissions", userFullName: "Full name", userEmail: "Email", userPassword: "Initial password (12 characters minimum)", userRole: "Role", userStationCode: "Station code (optional)", createUser: "Create account", userCreated: "Account created", userActive: "Active", deactivate: "Deactivate", reactivate: "Reactivate", permissionLabel: "Permission", savePermissions: "Save role permissions", auditHistory: "Recent admin audit", adminFailure: "Could not load or save administration data. Check your permissions.", noAudit: "No administrative changes recorded.", exportUsers: "Download users CSV", exportAudit: "Download audit CSV",
  },
  ar: {
    operations: "مساحة العمليات", warehouse: "مساحة المستودع", merchant: "مساحة التاجر", customer: "مساحة العميل", finance: "المساحة المالية", support: "مساحة الدعم", administration: "مساحة الإدارة",
    loading: "جارٍ تحميل البيانات…", refresh: "تحديث", denied: "لا يملك هذا الحساب صلاحية الوصول إلى هذه البيانات. اطلب من المسؤول مراجعة صلاحيات الدور.", error: "تعذر تحميل الخدمة. تحقق من تشغيل API ثم حدّث الصفحة.", stations: "المحطات المتنقلة", cities: "مدن الخدمة", merchants: "التجار", drivers: "السائقون", vehicles: "المركبات",
    receive: "استلام في المحطة", sort: "فرز الطرد", tracking: "رقم التتبع", version: "إصدار الطرد الحالي", lane: "مسار الفرز (اختياري)", submit: "إرسال المسح", busy: "جارٍ الحفظ…", result: "آخر نتيجة", done: "تم حفظ المسح", manifest: "إنشاء بيان إرسال", destination: "معرّف محطة الوجهة", open: "إنشاء البيان", source: "محطتك المسندة", noStation: "لا توجد محطة مسندة لهذا المستخدم. يتطلب إنشاء البيان محطة مصدر.",
    manifestLookup: "استلام البيان ومراجعة الفروقات", manifestId: "معرّف البيان", loadManifest: "تحميل البيان", manifestStatus: "حالة البيان", expectedParcels: "الطرود المتوقعة", receivedParcels: "الطرود المستلمة", missingParcels: "الطرود المفقودة", extraParcels: "الطرود الإضافية", damagedParcels: "الطرود التالفة", noVariance: "لا توجد سجلات", receiptScan: "استلام طرد", parcelVersion: "إصدار الطرد الحالي", condition: "حالة الطرد", normalCondition: "سليم", damagedCondition: "تالف", recordReceipt: "تسجيل الاستلام", closeReceipt: "إغلاق الاستلام وتسجيل الطرود المفقودة", receiptClosed: "تم إغلاق استلام البيان", manifestLoadError: "تعذر تحميل البيان.", offlineManifestReceipt: "حُفظ استلام البيان على هذا الجهاز. سيرتفع بالترتيب عند عودة الاتصال.",
    inventory: "مخزون المحطات الحالي", inventoryHint: "يعرض الطرود الموجودة فعلياً في المحطات. لا يشمل الطرود أثناء النقل أو مع السائقين.", inventoryStatus: "تصفية حسب الحالة", inventoryTracking: "تصفية حسب رقم التتبع", loadInventory: "تحميل المخزون", inventoryEmpty: "لا توجد طرود في المحطة تطابق عوامل التصفية.", previousPage: "السابق", nextPage: "التالي", inventoryPage: "عرض", inventoryOf: "من", inventoryZone: "منطقة الوجهة", inventoryUpdated: "آخر تحديث", inventoryStatusAll: "كل حالات المحطة", inventoryAtOrigin: "في محطة الإرسال", inventorySorted: "تم الفرز", inventoryAtDestination: "في محطة الوجهة", inventoryReady: "جاهز للاستلام",
    offlineSync: "مزامنة المسوحات دون اتصال", online: "متصل", offline: "غير متصل", pendingScans: "مسوحات معلقة", failedScans: "تحتاج إلى مراجعة", manifestReceiptLabel: "استلام البيان", syncNow: "مزامنة المسوحات", syncing: "جارٍ التزامن…", lastSync: "آخر مزامنة ناجحة", neverSynced: "لم تتم المزامنة بعد", queuedNotice: "حُفظ المسح على هذا الجهاز. سيرتفع عند عودة الاتصال.", scanNeedsReview: "يحتاج هذا المسح إلى مراجعة. تحقق من حالة الطرد الحالية قبل تسجيل مسح آخر.", removeScan: "حذف", offlineStorageUnavailable: "تعذر حفظ المسح دون اتصال على هذا الجهاز. لم تتم إضافته إلى قائمة الانتظار.",
    shipment: "تسجيل شحنة", sender: "المرسل", recipient: "المستلم", origin: "معرّف محطة الإرسال", destinationStation: "معرّف محطة الوصول", merchantId: "حساب التاجر", create: "تسجيل الطرد", created: "تم تسجيل الطرد", parcelId: "معرّف الطرد", trackingId: "رقم التتبع", bulkShipment: "رفع ملف CSV للشحنات", bulkFile: "ملف CSV", bulkRows: "جاهز للتسجيل", bulkUpload: "تسجيل جميع الطرود", bulkSuccess: "تم تسجيل الطرود", bulkFormat: "الأعمدة المطلوبة: sender_id, recipient_id, origin_station_id, destination_station_id. اختيارية: tracking_number, destination_zone_id, home_delivery_payer, special_handling_notes. يتم التسجيل بالكامل أو التراجع عن الكل، بحد أقصى 100 طرد.", merchantAccount: "الاشتراك والفواتير", loadMerchantAccount: "تحميل ملخص الحساب", currentUsage: "الطرود المستخدمة هذا الشهر", noSubscription: "لا يوجد اشتراك لهذا التاجر.", merchantShipments: "شحناتك", exportMerchantShipments: "تنزيل ملف الشحنات CSV", noMerchantMembership: "لا يوجد حساب تاجر مرتبط بهذا الدخول. اطلب من المسؤول ربط حسابك.", merchantParcelsEmpty: "لم يتم تسجيل شحنات بعد.", merchantCustomers: "جهات اتصال العملاء", customerName: "اسم العميل", customerPhone: "الهاتف", customerEmail: "البريد الإلكتروني لتأكيد حساب العميل", customerAddress: "العنوان", addCustomer: "إضافة جهة اتصال", customerSaved: "تم حفظ جهة الاتصال", contactsShown: "جهات الاتصال المعروضة",
    printLabel: "طباعة الملصق", closeLabel: "إغلاق الملصق", loadLabelError: "تعذر تحميل ملصق الشحنة.", labelFor: "ملصق تتبع الطرد",
    lookup: "البحث عن طرد", parcelUuid: "معرّف الطرد", search: "بحث", status: "الحالة",
    supportOwner: "مدير الدعم المسؤول", supportHours: "ساعات التغطية", escalation: "التصعيد", urgentEscalation: "في الحوادث الأمنية أو تسرب البيانات أو توقف الخدمة أو الفروقات المالية، تواصل فوراً مع مسؤول المنصة. تُصعّد الحالات العادية غير المحلولة بعد ساعة تغطية واحدة.", supportUnavailable: "لم يتم إعداد جهة اتصال الدعم على هذا الخادم.",
    supportTickets: "طلبات الدعم", newTicket: "طلب جديد", ticketSubject: "الموضوع", ticketMessage: "اشرح المشكلة", ticketPriority: "الأولوية", standard: "عادية", urgent: "عاجلة", submitTicket: "إرسال الطلب", ticketCreated: "تم إرسال الطلب", ticketStatus: "الحالة", ticketOpen: "مفتوح", ticketInProgress: "قيد المعالجة", ticketResolved: "تم الحل", ticketClosed: "مغلق", ticketReply: "رد", ticketSendReply: "إرسال الرد", ticketQueue: "قائمة الطلبات", ticketUpdate: "تحديث الحالة", ticketEmpty: "لا توجد طلبات دعم بعد.", ticketError: "تعذر تحميل طلبات الدعم أو حفظها.", ticketEscalated: "تم التصعيد إلى مسؤول المنصة", ticketDue: "موعد التصعيد", ticketClosedError: "هذا الطلب مغلق.",
    customerApi: "أنشئ حساباً إذا كان بريدك الإلكتروني مسجلاً مسبقاً ضمن جهة اتصال لدى الرمش. يجب تأكيد البريد. يعرض الحساب الطرود التي تكون فيها مرسلاً أو مستلماً فقط.", myParcels: "طرودي", shippingQuote: "تقدير مسار الطرد", originZone: "منطقة الإرسال", destinationZone: "منطقة الوجهة", chooseZone: "اختر المنطقة", getQuote: "عرض السعر بالدينار", quoteUnavailable: "لا يوجد سعر نشط ومعتمد لهذا المسار بعد.", quoteError: "تعذر حساب السعر. تحقق من المسار المحدد ثم أعد المحاولة.", quoteTotal: "سعر الشحن التقديري", bookingPaymentPending: "هذا التقدير لا ينشئ حجزاً أو يسجل رسماً. سيتم تفعيل الحجز بعد إعداد جدول الأسعار المعتمد وطريقة الدفع.", trackParcel: "تتبع طرد", trackingNumber: "رقم التتبع", currentStatus: "الحالة الحالية", history: "سجل الحالات", trackingNotFound: "لم يُعثر على طرد بهذا الرقم.", workspaceApi: "لا يملك هذا الحساب صلاحية البحث عن الطرود.", tableEmpty: "لا توجد سجلات.", id: "المعرّف", code: "الرمز", name: "الاسم", state: "الحالة", actions: "الإجراءات",
    financeSetup: "المساحة المالية", configurations: "الإعدادات ذات الإصدارات", accountSetup: "دليل الحسابات", plans: "خطط الاشتراك", subscriptions: "اشتراكات التجار", addSubscription: "إنشاء اشتراك", startsOn: "تاريخ البدء", endsOn: "تاريخ الانتهاء", issueInvoice: "إصدار فاتورة", invoices: "الفواتير", invoicePeriodStart: "بداية فترة الفاتورة", invoicePeriodEnd: "نهاية فترة الفاتورة", recordInvoicePayment: "تسجيل سداد الفاتورة", paymentMethod: "طريقة الدفع", confirmInvoicePayment: "تأكد من سداد الفاتورة قبل تسجيل الدفع.", amount: "المبلغ", period: "الفترة", addAccount: "إنشاء حساب", addConfig: "حفظ مسودة إعداد", addPlan: "حفظ مسودة خطة", approve: "تفعيل (بموافقة مستخدم ثانٍ)", currency: "العملة (3 أحرف)", accountCode: "رمز الحساب", accountName: "اسم الحساب", accountType: "نوع الحساب", merchantUuid: "معرّف التاجر (لحساب التزام/ذمم خاص بالتاجر)", configKey: "مفتاح الإعداد", configJson: "قيمة JSON", configHint: "استخدم النموذج أدناه لربط الحسابات بالعملة. يتطلب النقد حساب أصول والإيراد حساب إيراد.", mappingSetup: "ربط الحسابات", mappingKey: "نوع الربط", mappingAccount: "الحساب المالي", saveMappingDraft: "حفظ مسودة الربط", feeMinor: "الرسوم الشهرية (وحدات الدفتر؛ 1 د.ل = 1000 وحدة)", allowance: "حد الطرود الشهري", effectiveFrom: "تاريخ السريان", month: "شهرياً", parcels: "طرداً/شهر", negotiated: "خطة بتسعير متفاوض عليه (غير مفعلة)", draft: "مسودة", active: "نشط", loadFinanceError: "تعذر تحميل إعداد المالية. تحقق من الصلاحيات وواجهة API.", saved: "تم الحفظ", noItems: "لا توجد سجلات بعد.", noLedger: "أدخل فقط الرسوم الشهرية والقواعد التي اعتمدها المالك. رسوم التوصيل المنزلي على المستلم هي 10 د.ل عند الباب؛ ورسوم التاجر تُضاف إلى الفاتورة الشهرية. تتطلب المصروفات ومدفوعات السائقين مبلغاً يدوياً وموافقة مستخدم ثانٍ.", vouchers: "المصروفات ومدفوعات السائقين", voucherKind: "نوع السند", operatingExpense: "مصروف تشغيلي", driverPayment: "دفعة سائق", amountMinor: "المبلغ (وحدات الدفتر؛ 1 د.ل = 1000 وحدة)", description: "الوصف", debitAccount: "حساب المصروف", creditAccount: "الحساب النقدي/الأصول", driverUuid: "معرّف مستخدم السائق (للدفعات فقط)", paymentReference: "مرجع الدفع", createVoucher: "إنشاء مسودة سند", approveVoucher: "موافقة", payVoucher: "تسجيل الدفع", trialBalance: "ميزان المراجعة", netDebit: "صافي المدين", noLedgerRows: "لا توجد قيود مرحلة بعد.", generalLedger: "دفتر الأستاذ العام", ledgerAccount: "الحساب", ledgerStart: "بداية الفترة", ledgerEnd: "نهاية الفترة", loadLedger: "تحميل دفتر الأستاذ", ledgerOpening: "صافي المدين الافتتاحي", ledgerDebits: "المدين خلال الفترة", ledgerCredits: "الدائن خلال الفترة", ledgerClosing: "صافي المدين الختامي", ledgerRunning: "صافي المدين المتراكم", ledgerEmpty: "لا توجد قيود لهذا الحساب والفترة.", reversals: "عكس القيود المالية", reversalSource: "القيد الأصلي المُرحّل", reversalReason: "سبب العكس", requestReversal: "طلب عكس كامل للقيد", reversalReference: "مرجع الاسترداد أو التصحيح", reversalOnlyFull: "ينشئ عكساً كاملاً مطابقاً للقيد المختار. يجب أن يعتمده مستخدم ثانٍ؛ الاسترداد الجزئي غير مدعوم.",
    provisionDriver: "إنشاء حساب سائق", driverName: "الاسم الكامل للسائق", driverEmail: "بريد السائق الإلكتروني", driverPhone: "رقم الهاتف", driverStation: "المحطة المتنقلة", initialPassword: "كلمة المرور الأولية (12 حرفاً على الأقل)", createDriver: "إنشاء السائق", driverCreated: "تم إنشاء حساب السائق", passwordShareNote: "شارك كلمة المرور الأولية مع السائق عبر قناة خاصة. لن تُعرض مرة أخرى.", chooseStation: "اختر محطة متنقلة نشطة", driverCreateError: "تعذر إنشاء حساب السائق. تحقق من المحطة والبريد والصلاحيات.",
    userManagement: "حسابات المستخدمين", roleManagement: "صلاحيات الأدوار", userFullName: "الاسم الكامل", userEmail: "البريد الإلكتروني", userPassword: "كلمة المرور الأولية (12 حرفاً على الأقل)", userRole: "الدور", userStationCode: "رمز المحطة (اختياري)", createUser: "إنشاء الحساب", userCreated: "تم إنشاء الحساب", userActive: "نشط", deactivate: "تعطيل", reactivate: "إعادة تفعيل", permissionLabel: "الصلاحية", savePermissions: "حفظ صلاحيات الدور", auditHistory: "سجل الإدارة الأخير", adminFailure: "تعذر تحميل بيانات الإدارة أو حفظها. تحقق من صلاحياتك.", noAudit: "لا توجد تغييرات إدارية مسجلة.", exportUsers: "تنزيل ملف المستخدمين CSV", exportAudit: "تنزيل سجل التدقيق CSV",
    scheduleManager: "جداول المحطات المتنقلة", scheduleStation: "المحطة", scheduleService: "الخدمات", scheduleCollection: "الاستلام", scheduleDistribution: "التوزيع", scheduleWeekdays: "أيام العمل", scheduleStart: "من الساعة", scheduleEnd: "حتى الساعة", scheduleCreate: "إضافة الجداول المحددة", scheduleCreated: "تم حفظ الجداول", scheduleExisting: "مُعد مسبقاً", scheduleEmpty: "لا يوجد جدول لهذه المحطة.", scheduleMon: "الاثنين", scheduleTue: "الثلاثاء", scheduleWed: "الأربعاء", scheduleThu: "الخميس", scheduleFri: "الجمعة", scheduleSat: "السبت", scheduleSun: "الأحد", schedulePartial: "تعذر حفظ بعض الجداول. حدّث القائمة وراجع الجداول الظاهرة.", inactive: "غير نشط",
  },
} satisfies Record<Language, Record<string, string>>;

export function OtherWorkspace({ workspace, token, identity, language }: { workspace: string; token: string; identity: Identity; language: Language }) {
  if (workspace === "administration") return <Administration token={token} identity={identity} language={language} />;
  if (workspace === "operations") return <Operations token={token} language={language} />;
  if (workspace === "warehouse") return <Warehouse token={token} identity={identity} language={language} />;
  if (workspace === "merchant") return <Merchant token={token} identity={identity} language={language} />;
  if (workspace === "support") return <Support token={token} language={language} />;
  if (workspace === "customer") return <Customer token={token} language={language} />;
  return <FinanceWorkspace token={token} language={language} />;
}

function Page({ title, children }: { title: string; children: ReactNode }) {
  return <div className="workspace-page"><div className="page-heading"><p className="eyebrow">Al-Ramsha</p><h1>{title}</h1></div>{children}</div>;
}

function Customer({ token, language }: { token: string; language: Language }) {
  const t = copy[language];
  const [tracking, setTracking] = useState<{ tracking_number: string; current_status: string; events: { status: string; recorded_at: string }[] } | null>(null);
  const [error, setError] = useState("");
  const [myParcels, setMyParcels] = useState<{ tracking_number: string; current_status: string; created_at: string }[]>([]);
  const [myParcelsError, setMyParcelsError] = useState("");
  const [serviceZones, setServiceZones] = useState<PublicRateZone[]>([]);
  const [quote, setQuote] = useState<CustomerShippingQuote | null>(null);
  const [quoteError, setQuoteError] = useState("");
  const [quoteBusy, setQuoteBusy] = useState(false);
  async function loadMyParcels() {
    setMyParcelsError("");
    try {
      const page = await apiRequest<{ items: typeof myParcels }>("/customers/me/parcels?limit=50", token);
      setMyParcels(page.items);
    } catch (cause) { setMyParcelsError(cause instanceof Error ? cause.message : t.error); }
  }
  useEffect(() => { void loadMyParcels(); }, [token]);
  useEffect(() => { void publicApiRequest<PublicRateZone[]>("/public/service-zones").then(setServiceZones).catch(() => setServiceZones([])); }, []);
  async function requestQuote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setQuote(null); setQuoteError(""); setQuoteBusy(true);
    try {
      setQuote(await apiRequest<CustomerShippingQuote>("/customers/me/shipping-quotes", token, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ origin_zone_id: form.get("origin_zone_id"), destination_zone_id: form.get("destination_zone_id") }),
      }));
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "";
      setQuoteError(message.includes("customer_shipping_rate") ? t.quoteUnavailable : t.quoteError);
    } finally { setQuoteBusy(false); }
  }
  async function lookup(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = String(new FormData(event.currentTarget).get("tracking_number") ?? "").trim();
    setTracking(null); setError("");
    try { setTracking(await publicApiRequest<{ tracking_number: string; current_status: string; events: { status: string; recorded_at: string }[] }>(`/public/tracking/${encodeURIComponent(value)}`)); }
    catch (cause) { setError(cause instanceof Error && cause.message === "tracking_number_not_found" ? t.trackingNotFound : t.error); }
  }
  return <Page title={t.customer}><section className="info-card workflow-card"><h2>{t.shippingQuote}</h2><form className="action-form two-column" onSubmit={(event) => void requestQuote(event)}>
    {[{ name: "origin_zone_id", label: t.originZone }, { name: "destination_zone_id", label: t.destinationZone }].map(({ name, label }) => <label className="workspace-field" key={name}><span>{label}</span><select name={name} required defaultValue="" disabled={!serviceZones.length}><option value="" disabled>{t.chooseZone}</option>{serviceZones.map((zone) => <option key={`${name}-${zone.id}`} value={zone.id}>{zone.city_code} · {zone.zone_code} — {language === "ar" ? (zone.zone_name_ar ?? zone.zone_name_en) : zone.zone_name_en}</option>)}</select></label>)}
    <button className="primary-button" disabled={quoteBusy || !serviceZones.length}>{quoteBusy ? t.busy : t.getQuote}</button>
  </form>{quoteError && <p className="form-error" role="alert">{quoteError}</p>}{quote && <p className="notice-card action-result" role="status">{t.quoteTotal}: {(quote.amount_minor / 1000).toFixed(3)} {quote.currency}</p>}<p className="helper-copy">{t.bookingPaymentPending}</p></section><section className="info-card workflow-card"><div className="section-heading"><h2>{t.myParcels}</h2><button className="secondary-button" type="button" onClick={() => void loadMyParcels()}>{t.refresh}</button></div>{myParcelsError && <p className="form-error" role="alert">{myParcelsError}</p>}<div className="resource-list">{myParcels.map((parcel) => <article className="resource-row" key={parcel.tracking_number}><strong>{parcel.tracking_number} · {parcel.current_status.replaceAll("_", " ")}</strong><span>{new Date(parcel.created_at).toLocaleString(language === "ar" ? "ar" : "en")}</span></article>)}{!myParcels.length && <p>{t.noItems}</p>}</div></section><section className="info-card workflow-card"><h2>{t.trackParcel}</h2><form className="action-form" onSubmit={(e) => void lookup(e)}><Field label={t.trackingNumber} name="tracking_number" required /><button className="primary-button">{t.search}</button></form>{error && <p className="form-error" role="alert">{error}</p>}</section>
    {tracking && <section className="schedule-section"><div className="section-heading"><h2>{t.history}</h2><span className="status-pill">{t.currentStatus}: {tracking.current_status.replaceAll("_", " ")}</span></div><div className="schedule-list">{tracking.events.map((event, index) => <article className="schedule-row" key={`${event.recorded_at}-${index}`}><strong>{event.status.replaceAll("_", " ")}</strong><span>{new Date(event.recorded_at).toLocaleString(language === "ar" ? "ar" : "en")}</span></article>)}</div></section>}
    <SupportTicketPanel token={token} language={language} manager={false} />
    <p className="helper-copy">{t.customerApi}</p>
  </Page>;
}

const operationResources = [
  ["stations", "/mobile-stations"], ["cities", "/service-cities"], ["merchants", "/merchants"], ["drivers", "/drivers"], ["vehicles", "/vehicles"],
] as const;

function Operations({ token, language }: { token: string; language: Language }) {
  const t = copy[language];
  const [data, setData] = useState<Record<string, Resource[]>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  async function load() {
    setLoading(true);
    const results = await Promise.all(operationResources.map(async ([key, path]) => {
      try { return [key, await apiRequest<Resource[]>(path, token), ""] as const; }
      catch (error) { return [key, [], error instanceof Error ? error.message : "error"] as const; }
    }));
    setData(Object.fromEntries(results.map(([key, rows]) => [key, rows])) as Record<string, Resource[]>);
    setErrors(Object.fromEntries(results.filter(([, , error]) => error).map(([key, , error]) => [key, error])));
    setLoading(false);
  }
  useEffect(() => { void load(); }, [token]);
  return <Page title={t.operations}>
    <div className="section-heading"><span>{loading ? t.loading : ""}</span><button className="secondary-button" onClick={() => void load()}>{t.refresh}</button></div>
    <DriverProvisionForm token={token} language={language} stations={data.stations ?? []} onCreated={() => void load()} />
    <ScheduleManager token={token} language={language} stations={data.stations ?? []} />
    <div className="ops-grid">{operationResources.map(([key]) => <section className="info-card ops-card" key={key}>
      <div className="section-heading"><h2>{t[key]}</h2><span className="status-pill">{data[key]?.length ?? 0}</span></div>
      {errors[key] ? <p className="form-error">{errors[key] === "permission_denied" ? t.denied : t.error}</p> : data[key]?.length ? <div className="resource-list">{data[key].map((row, index) => <article className="resource-row" key={String(row.id ?? row.code ?? index)}><strong>{String(row.name ?? row.trading_name ?? row.plate_number ?? row.user_id ?? row.code ?? row.id)}</strong><span>{String(row.code ?? row.legal_name ?? row.status ?? (row.is_active === undefined ? "" : row.is_active ? "Active" : "Inactive"))}</span></article>)}</div> : <p>{loading ? t.loading : t.tableEmpty}</p>}
    </section>)}</div>
  </Page>;
}

function ScheduleManager({ token, language, stations }: { token: string; language: Language; stations: Resource[] }) {
  const t = copy[language];
  const activeStations = stations.filter((station) => station.is_active === true);
  const [stationId, setStationId] = useState("");
  const [schedules, setSchedules] = useState<Resource[]>([]);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const [weekdays, setWeekdays] = useState<number[]>([0, 1, 2, 3, 4, 5, 6]);
  const [services, setServices] = useState<string[]>(["collection", "distribution"]);
  const dayLabels = [t.scheduleMon, t.scheduleTue, t.scheduleWed, t.scheduleThu, t.scheduleFri, t.scheduleSat, t.scheduleSun];

  useEffect(() => {
    if (!stationId && activeStations.length) setStationId(String(activeStations[0].id));
  }, [activeStations, stationId]);

  async function loadSchedules() {
    if (!stationId) { setSchedules([]); return; }
    try {
      setSchedules(await apiRequest<Resource[]>(`/mobile-stations/${encodeURIComponent(stationId)}/schedules`, token));
      setError("");
    } catch (cause) {
      setSchedules([]);
      setError(cause instanceof Error && cause.message === "permission_denied" ? t.denied : t.error);
    }
  }
  useEffect(() => { void loadSchedules(); }, [stationId, token]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!stationId || !weekdays.length || !services.length) return;
    const form = new FormData(event.currentTarget);
    const startsAt = String(form.get("starts_at"));
    const endsAt = String(form.get("ends_at"));
    if (endsAt <= startsAt) { setError(t.schedulePartial); return; }
    setBusy(true); setError(""); setResult("");
    let created = 0;
    let failed = 0;
    try {
      for (const serviceType of services) {
        for (const weekday of weekdays) {
          const alreadyExists = schedules.some((row) => row.service_type === serviceType && Number(row.weekday) === weekday && String(row.starts_at).slice(0, 5) === startsAt);
          if (alreadyExists) continue;
          try {
            await apiRequest<Resource>(`/mobile-stations/${encodeURIComponent(stationId)}/schedules`, token, {
              method: "POST", headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ service_type: serviceType, weekday, starts_at: startsAt, ends_at: endsAt }),
            });
            created += 1;
          } catch { failed += 1; }
        }
      }
      await loadSchedules();
      if (created) setResult(`${t.scheduleCreated}: ${created}${failed ? ` · ${t.schedulePartial}` : ""}`);
      else if (!failed) setResult(t.scheduleExisting);
      if (failed) setError(t.schedulePartial);
    } finally { setBusy(false); }
  }

  function toggleService(value: string) {
    setServices((current) => current.includes(value) ? current.filter((item) => item !== value) : [...current, value]);
  }

  function toggleWeekday(value: number) {
    setWeekdays((current) => current.includes(value) ? current.filter((item) => item !== value) : [...current, value]);
  }

  return <section className="info-card workflow-card">
    <h2>{t.scheduleManager}</h2>
    {!activeStations.length ? <p>{t.chooseStation}</p> : <>
      <label><span>{t.scheduleStation}</span><select value={stationId} onChange={(event) => setStationId(event.target.value)}>{activeStations.map((station) => <option key={String(station.id)} value={String(station.id)}>{String(station.code)} — {String(station.name)}</option>)}</select></label>
      <form className="action-form two-column" onSubmit={(event) => void submit(event)}>
        <fieldset className="workspace-field"><legend>{t.scheduleService}</legend>{[["collection", t.scheduleCollection], ["distribution", t.scheduleDistribution]].map(([value, label]) => <label key={value}><input type="checkbox" checked={services.includes(value)} onChange={() => toggleService(value)} /> {label}</label>)}</fieldset>
        <fieldset className="workspace-field"><legend>{t.scheduleWeekdays}</legend><div className="weekday-options">{dayLabels.map((label, weekday) => <label key={weekday}><input type="checkbox" checked={weekdays.includes(weekday)} onChange={() => toggleWeekday(weekday)} /> {label}</label>)}</div></fieldset>
        <Field label={t.scheduleStart} name="starts_at" type="time" defaultValue="09:00" required />
        <Field label={t.scheduleEnd} name="ends_at" type="time" defaultValue="19:00" required />
        <button className="primary-button" disabled={busy || !weekdays.length || !services.length}>{busy ? t.busy : t.scheduleCreate}</button>
      </form>
      {error && <p className="form-error" role="alert">{error}</p>}
      {result && <p className="notice-card action-result" role="status">{result}</p>}
      {schedules.length ? <div className="resource-list">{schedules.map((row) => <article className="resource-row" key={String(row.id)}><strong>{row.service_type === "collection" ? t.scheduleCollection : t.scheduleDistribution} · {dayLabels[Number(row.weekday)]}</strong><span>{String(row.starts_at).slice(0, 5)}–{String(row.ends_at).slice(0, 5)} · {row.is_active ? t.active : t.inactive}</span></article>)}</div> : !error && <p>{t.scheduleEmpty}</p>}
    </>}
  </section>;
}

function DriverProvisionForm({ token, language, stations, onCreated }: { token: string; language: Language; stations: Resource[]; onCreated: () => void }) {
  const t = copy[language];
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState("");
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const values = new FormData(form);
    setBusy(true); setResult("");
    try {
      const created = await apiRequest<Resource>("/drivers/provision", token, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          full_name: String(values.get("full_name")).trim(),
          email: String(values.get("email")).trim(),
          phone_number: String(values.get("phone_number")).trim(),
          password: String(values.get("password")),
          station_code: String(values.get("station_code")),
        }),
      });
      setResult(`${t.driverCreated}: ${String(created.full_name)} (${String(created.email)}) · ${String(created.station_code)}`);
      form.reset();
      onCreated();
    } catch (cause) {
      setResult(cause instanceof Error && cause.message === "permission_denied" ? t.denied : cause instanceof Error && cause.message === "active_mobile_station_not_found" ? t.chooseStation : cause instanceof Error && cause.message === "user_email_already_exists" ? "This email already has an account." : t.driverCreateError);
    } finally { setBusy(false); }
  }
  return <section className="info-card workflow-card">
    <h2>{t.provisionDriver}</h2>
    <form className="action-form two-column" onSubmit={(event) => void submit(event)}>
      <Field label={t.driverName} name="full_name" required />
      <Field label={t.driverEmail} name="email" type="email" required />
      <Field label={t.driverPhone} name="phone_number" type="tel" required />
      <label><span>{t.driverStation}</span><select name="station_code" required defaultValue=""><option value="" disabled>{t.chooseStation}</option>{stations.filter((station) => station.is_active === true).map((station) => <option key={String(station.id)} value={String(station.code)}>{String(station.code)} — {String(station.name)}</option>)}</select></label>
      <Field label={t.initialPassword} name="password" type="password" minLength={12} autoComplete="new-password" required />
      <button className="primary-button" disabled={busy || stations.filter((station) => station.is_active === true).length === 0}>{busy ? t.busy : t.createDriver}</button>
    </form>
    <p className="helper-copy">{t.passwordShareNote}</p>
    {result && <p className={result.startsWith(t.driverCreated) ? "notice-card action-result" : "form-error"} role="status">{result}</p>}
  </section>;
}

function Warehouse({ token, identity, language }: { token: string; identity: Identity; language: Language }) {
  const t = copy[language];
  const [result, setResult] = useState("");
  const [busy, setBusy] = useState(false);
  const [manifestSummary, setManifestSummary] = useState<Resource | null>(null);
  const [manifestId, setManifestId] = useState("");
  const [inventory, setInventory] = useState<Resource | null>(null);
  const [inventoryStatusFilter, setInventoryStatusFilter] = useState("");
  const [inventoryTrackingFilter, setInventoryTrackingFilter] = useState("");
  const [inventoryOffset, setInventoryOffset] = useState(0);
  const [inventoryBusy, setInventoryBusy] = useState(false);
  const [online, setOnline] = useState(() => navigator.onLine);
  const [syncing, setSyncing] = useState(false);
  const [queue, setQueue] = useState<OutboxAction[]>([]);
  const [storageError, setStorageError] = useState(false);
  const [lastSuccessfulSync, setLastSuccessfulSync] = useState<string | null>(() => {
    try { return localStorage.getItem(`alramsha:last-warehouse-sync:${identity.id}`); }
    catch { return null; }
  });
  const syncingRef = useRef(false);
  const inventoryItems = Array.isArray(inventory?.items) ? inventory.items as Resource[] : [];
  const inventoryTotal = Number(inventory?.total ?? 0);
  const inventoryLimit = Number(inventory?.limit ?? 50);

  const refreshQueue = useCallback(async () => {
    try {
      setQueue(await listWarehouseActions(identity.id));
      setStorageError(false);
    } catch {
      setStorageError(true);
    }
  }, [identity.id]);

  const syncQueue = useCallback(async () => {
    if (!navigator.onLine || syncingRef.current) return;
    syncingRef.current = true;
    setSyncing(true);
    try {
      const result = await synchronizeWarehouseActions(identity.id, async (action) => {
        await apiRequest<Resource>(action.path, token, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(action.payload),
          });
      });
      if (result.completed > 0) {
        const completedAt = new Date().toISOString();
        setLastSuccessfulSync(completedAt);
        try { localStorage.setItem(`alramsha:last-warehouse-sync:${identity.id}`, completedAt); }
        catch { /* The outbox remains durable in IndexedDB when localStorage is unavailable. */ }
      }
      await refreshQueue();
    } catch {
      setStorageError(true);
    } finally {
      syncingRef.current = false;
      setSyncing(false);
    }
  }, [identity.id, refreshQueue, token]);

  useEffect(() => {
    const becameOnline = () => { setOnline(true); void syncQueue(); };
    const becameOffline = () => setOnline(false);
    window.addEventListener("online", becameOnline);
    window.addEventListener("offline", becameOffline);
    void refreshQueue();
    if (navigator.onLine) void syncQueue();
    return () => {
      window.removeEventListener("online", becameOnline);
      window.removeEventListener("offline", becameOffline);
    };
  }, [refreshQueue, syncQueue]);

  useEffect(() => {
    try { setLastSuccessfulSync(localStorage.getItem(`alramsha:last-warehouse-sync:${identity.id}`)); }
    catch { setLastSuccessfulSync(null); }
  }, [identity.id]);

  async function queueScan(path: WarehouseScanPath, payload: WarehouseScanPayload) {
    await saveWarehouseAction({
      id: payload.client_event_id,
      user_id: identity.id,
      station_id: identity.station_id,
      path,
      payload,
      created_at: new Date().toISOString(),
      attempts: 0,
      state: "pending",
      last_error: null,
    });
    await refreshQueue();
  }

  async function scan(event: FormEvent<HTMLFormElement>, path: WarehouseScanPath) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy(true); setResult("");
    try {
      const payload: WarehouseScanPayload = { tracking_number: String(form.get("tracking_number")), expected_version: Number(form.get("expected_version")), client_event_id: crypto.randomUUID() };
      if (form.has("lane")) payload.lane = String(form.get("lane") || "") || null;
      if (!navigator.onLine) {
        await queueScan(path, payload);
        setResult(t.queuedNotice);
      } else {
        try {
          const data = await apiRequest<Resource>(path, token, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
          setResult(`${t.done}: ${String(data.tracking_number ?? data.status ?? data.id ?? "OK")}`);
        } catch (cause) {
          const retryable = cause instanceof TypeError || cause instanceof ApiError && (cause.status === 401 || cause.status === 429 || cause.status >= 500);
          if (!retryable) throw cause;
          await queueScan(path, payload);
          setResult(t.queuedNotice);
        }
      }
      formElement.reset();
    } catch (error) { setResult(error instanceof Error && error.message === "offline_storage_unavailable" ? t.offlineStorageUnavailable : error instanceof Error && error.message === "permission_denied" ? t.denied : error instanceof Error ? error.message : t.error); }
    finally { setBusy(false); }
  }

  async function discardFailedScan(action: OutboxAction) {
    await removeWarehouseAction(action.id, identity.id);
    await refreshQueue();
  }
  async function loadInventory(offset = 0) {
    setInventoryBusy(true);
    try {
      const params = new URLSearchParams({ offset: String(offset), limit: "50" });
      if (inventoryStatusFilter) params.set("status", inventoryStatusFilter);
      if (inventoryTrackingFilter.trim()) params.set("tracking_number", inventoryTrackingFilter.trim());
      const data = await apiRequest<Resource>(`/warehouse/inventory?${params.toString()}`, token);
      setInventory(data); setInventoryOffset(offset);
    } catch (error) {
      setResult(error instanceof Error && error.message === "permission_denied" ? t.denied : error instanceof Error ? error.message : t.error);
    } finally { setInventoryBusy(false); }
  }
  async function createManifest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const form = new FormData(formElement); setBusy(true); setResult("");
    try {
      const data = await apiRequest<Resource>("/warehouse/manifests", token, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ source_station_id: identity.station_id, destination_station_id: String(form.get("destination_station_id")) }) });
      const id = String(data.id);
      setManifestId(id);
      setManifestSummary({ ...data, expected_tracking_numbers: [], received_tracking_numbers: [], missing_tracking_numbers: [], extra_tracking_numbers: [], damaged_tracking_numbers: [] });
      setResult(`${t.done}: ${String(data.code ?? id)} · ${id}`); formElement.reset();
    } catch (error) { setResult(error instanceof Error && error.message === "permission_denied" ? t.denied : error instanceof Error ? error.message : t.error); }
    finally { setBusy(false); }
  }
  async function loadManifest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = new FormData(event.currentTarget); const id = String(form.get("manifest_id") ?? "").trim();
    setBusy(true); setResult("");
    try {
      const summary = await apiRequest<Resource>(`/warehouse/manifests/${encodeURIComponent(id)}`, token);
      setManifestId(id); setManifestSummary(summary);
    } catch (error) { setManifestSummary(null); setResult(error instanceof Error && error.message === "permission_denied" ? t.denied : `${t.manifestLoadError} ${error instanceof Error ? error.message : ""}`); }
    finally { setBusy(false); }
  }
  async function receiveManifestParcel(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!manifestSummary) return;
    const formElement = event.currentTarget; const form = new FormData(formElement); setBusy(true); setResult("");
    const trackingNumber = String(form.get("tracking_number") ?? "").trim();
    const expectedTracking = Array.isArray(manifestSummary.expected_tracking_numbers) ? manifestSummary.expected_tracking_numbers.map(String) : [];
    const receivedTracking = Array.isArray(manifestSummary.received_tracking_numbers) ? manifestSummary.received_tracking_numbers.map(String) : [];
    const extraTracking = Array.isArray(manifestSummary.extra_tracking_numbers) ? manifestSummary.extra_tracking_numbers.map(String) : [];
    if (receivedTracking.includes(trackingNumber) || extraTracking.includes(trackingNumber)) {
      setResult("parcel_already_scanned"); setBusy(false); return;
    }
    const path = `/warehouse/manifests/${encodeURIComponent(manifestId)}/receipts` as WarehouseScanPath;
    const payload: WarehouseScanPayload = {
      tracking_number: trackingNumber,
      client_event_id: crypto.randomUUID(),
      expected_manifest_version: Number(manifestSummary.version),
      expected_parcel_version: Number(form.get("expected_parcel_version")),
      condition: String(form.get("condition")) === "damaged" ? "damaged" : "normal",
    };
    const queueReceipt = async () => {
      await queueScan(path, payload);
      setManifestSummary((current) => current ? {
        ...current,
        version: Number(current.version) + 1,
        received_tracking_numbers: expectedTracking.includes(trackingNumber) ? [...receivedTracking, trackingNumber] : receivedTracking,
        extra_tracking_numbers: expectedTracking.includes(trackingNumber) ? extraTracking : [...extraTracking, trackingNumber],
        damaged_tracking_numbers: payload.condition === "damaged" ? [...(Array.isArray(current.damaged_tracking_numbers) ? current.damaged_tracking_numbers.map(String) : []), trackingNumber] : current.damaged_tracking_numbers,
      } : current);
      setResult(t.offlineManifestReceipt);
      formElement.reset();
    };
    try {
      if (!navigator.onLine) {
        await queueReceipt();
        return;
      }
      try {
        await apiRequest<Resource>(path, token, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
      } catch (cause) {
        const retryable = cause instanceof TypeError || cause instanceof ApiError && (cause.status === 401 || cause.status === 429 || cause.status >= 500);
        if (!retryable) throw cause;
        await queueReceipt();
        return;
      }
      const summary = await apiRequest<Resource>(`/warehouse/manifests/${encodeURIComponent(manifestId)}`, token);
      setManifestSummary(summary); setResult(t.done); formElement.reset();
    } catch (error) { setResult(error instanceof Error && error.message === "permission_denied" ? t.denied : error instanceof Error ? error.message : t.error); }
    finally { setBusy(false); }
  }
  async function closeManifestReceipt() {
    if (!manifestSummary) return;
    setBusy(true); setResult("");
    try {
      await apiRequest<Resource>(`/warehouse/manifests/${encodeURIComponent(manifestId)}/close-receipt`, token, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ expected_version: Number(manifestSummary.version) }),
      });
      const summary = await apiRequest<Resource>(`/warehouse/manifests/${encodeURIComponent(manifestId)}`, token);
      setManifestSummary(summary); setResult(t.receiptClosed);
    } catch (error) { setResult(error instanceof Error && error.message === "permission_denied" ? t.denied : error instanceof Error ? error.message : t.error); }
    finally { setBusy(false); }
  }
  return <Page title={t.warehouse}>
    {!identity.station_id && <div className="notice-card">{t.noStation}</div>}
    <section className="info-card workflow-card offline-sync-card" aria-live="polite">
      <div className="section-heading"><h2>{t.offlineSync}</h2><span className={`status-pill ${online ? "" : "sync-offline"}`}>{online ? t.online : t.offline}</span></div>
      <div className="sync-summary"><span>{t.pendingScans}: {queue.filter((item) => item.state === "pending").length}</span><span>{t.failedScans}: {queue.filter((item) => item.state === "failed").length}</span><span>{t.lastSync}: {lastSuccessfulSync ? new Date(lastSuccessfulSync).toLocaleString(language === "ar" ? "ar" : "en") : t.neverSynced}</span></div>
      <button className="secondary-button" onClick={() => void syncQueue()} disabled={!online || syncing || !queue.some((item) => item.state === "pending")}>{syncing ? t.syncing : t.syncNow}</button>
      {storageError && <p className="form-error">{t.offlineStorageUnavailable}</p>}
      {queue.length > 0 && <div className="resource-list">{queue.map((action) => <article className="resource-row" key={action.id}><strong>{action.path.startsWith("/warehouse/manifests/") ? `${t.manifestReceiptLabel}: ` : ""}{action.payload.tracking_number}</strong><span>{action.state === "failed" ? `${t.scanNeedsReview} · ${action.last_error ?? ""}` : t.pendingScans}</span>{action.state === "failed" && <button className="secondary-button" onClick={() => void discardFailedScan(action)}>{t.removeScan}</button>}</article>)}</div>}
    </section>
    <section className="info-card workflow-card">
      <div className="section-heading"><h2>{t.inventory}</h2><button className="secondary-button" onClick={() => void loadInventory()} disabled={inventoryBusy}>{inventoryBusy ? t.loading : t.loadInventory}</button></div>
      <p className="helper-copy">{t.inventoryHint}</p>
      <form className="action-form two-column" onSubmit={(event) => { event.preventDefault(); void loadInventory(); }}>
        <label className="workspace-field"><span>{t.inventoryStatus}</span><select value={inventoryStatusFilter} onChange={(event) => setInventoryStatusFilter(event.target.value)}><option value="">{t.inventoryStatusAll}</option><option value="at_origin_station">{t.inventoryAtOrigin}</option><option value="sorted">{t.inventorySorted}</option><option value="at_destination_station">{t.inventoryAtDestination}</option><option value="ready_for_collection">{t.inventoryReady}</option></select></label>
        <Field label={t.inventoryTracking} name="inventory_tracking" value={inventoryTrackingFilter} onChange={setInventoryTrackingFilter} />
        <button className="secondary-button" disabled={inventoryBusy}>{t.loadInventory}</button>
      </form>
      {inventory && <>
        <p>{t.inventoryPage} {inventoryTotal === 0 ? 0 : inventoryOffset + 1}–{Math.min(inventoryOffset + inventoryItems.length, inventoryTotal)} {t.inventoryOf} {inventoryTotal}</p>
        {inventoryItems.length ? <div className="resource-list">{inventoryItems.map((item) => <article className="resource-row" key={String(item.id)}>
          <strong>{String(item.tracking_number)}</strong>
          <span>{String(item.station_code)} · {String(item.station_name)} · {inventoryStatusLabel(t, String(item.status))}</span>
          <span>{t.inventoryZone}: {String(language === "ar" ? item.destination_zone_name_ar ?? item.destination_zone_name_en ?? "—" : item.destination_zone_name_en ?? "—")} ({String(item.destination_zone_code ?? "—")})</span>
          <span>{t.inventoryUpdated}: {Number.isNaN(Date.parse(String(item.updated_at))) ? "—" : new Date(String(item.updated_at)).toLocaleString(language === "ar" ? "ar" : "en")}</span>
        </article>)}</div> : <p>{t.inventoryEmpty}</p>}
        <div className="section-heading"><button className="secondary-button" onClick={() => void loadInventory(Math.max(0, inventoryOffset - inventoryLimit))} disabled={inventoryBusy || inventoryOffset === 0}>{t.previousPage}</button><button className="secondary-button" onClick={() => void loadInventory(inventoryOffset + inventoryLimit)} disabled={inventoryBusy || inventoryOffset + inventoryItems.length >= inventoryTotal}>{t.nextPage}</button></div>
      </>}
    </section>
    <div className="ops-grid">
      <section className="info-card workflow-card"><h2>{t.receive}</h2><form className="action-form" onSubmit={(e) => void scan(e, "/warehouse/local-receipts")}><Field label={t.tracking} name="tracking_number" required /><Field label={t.version} name="expected_version" type="number" min="1" defaultValue="1" required /><button className="primary-button" disabled={busy}>{busy ? t.busy : t.submit}</button></form></section>
      <section className="info-card workflow-card"><h2>{t.sort}</h2><form className="action-form" onSubmit={(e) => void scan(e, "/warehouse/sort-scans")}><Field label={t.tracking} name="tracking_number" required /><Field label={t.version} name="expected_version" type="number" min="1" defaultValue="1" required /><Field label={t.lane} name="lane" /><button className="primary-button" disabled={busy}>{busy ? t.busy : t.submit}</button></form></section>
      <section className="info-card workflow-card"><h2>{t.manifest}</h2><form className="action-form" onSubmit={(e) => void createManifest(e)}><Field label={t.source} name="source_station_id" value={identity.station_id ?? ""} readOnly /><Field label={t.destination} name="destination_station_id" required /><button className="primary-button" disabled={busy || !identity.station_id}>{busy ? t.busy : t.open}</button></form></section>
    </div>
    <section className="info-card workflow-card">
      <h2>{t.manifestLookup}</h2>
      <form className="action-form" onSubmit={(event) => void loadManifest(event)}>
        <Field label={t.manifestId} name="manifest_id" value={manifestId} onChange={(value) => setManifestId(value)} required />
        <button className="secondary-button" disabled={busy || !manifestId.trim()}>{busy ? t.busy : t.loadManifest}</button>
      </form>
      {manifestSummary && <div className="manifest-summary">
        <p><strong>{String(manifestSummary.code ?? manifestId)}</strong> · {t.manifestStatus}: {String(manifestSummary.status)} · {t.version}: {String(manifestSummary.version)}</p>
        <p>{t.expectedParcels}: {displayTrackingNumbers(manifestSummary.expected_tracking_numbers, t.noVariance)}</p>
        <p>{t.receivedParcels}: {displayTrackingNumbers(manifestSummary.received_tracking_numbers, t.noVariance)}</p>
        <p>{t.missingParcels}: {displayTrackingNumbers(manifestSummary.missing_tracking_numbers, t.noVariance)}</p>
        <p>{t.extraParcels}: {displayTrackingNumbers(manifestSummary.extra_tracking_numbers, t.noVariance)}</p>
        <p>{t.damagedParcels}: {displayTrackingNumbers(manifestSummary.damaged_tracking_numbers, t.noVariance)}</p>
        {manifestSummary.status === "dispatched" && <>
          <form className="action-form" onSubmit={(event) => void receiveManifestParcel(event)}>
            <h3>{t.receiptScan}</h3>
            <Field label={t.tracking} name="tracking_number" required />
            <Field label={t.parcelVersion} name="expected_parcel_version" type="number" min="1" defaultValue="1" required />
            <label className="workspace-field"><span>{t.condition}</span><select name="condition" defaultValue="normal"><option value="normal">{t.normalCondition}</option><option value="damaged">{t.damagedCondition}</option></select></label>
            <button className="primary-button" disabled={busy}>{busy ? t.busy : t.recordReceipt}</button>
          </form>
          <button className="secondary-button" onClick={() => void closeManifestReceipt()} disabled={busy || !online || queue.some((action) => action.path === `/warehouse/manifests/${manifestId}/receipts`)}>{t.closeReceipt}</button>
        </>}
      </div>}
    </section>
    {result && <div className="notice-card action-result" role="status"><strong>{t.result}</strong><span>{result}</span></div>}
  </Page>;
}

function Merchant({ token, identity, language }: { token: string; identity: Identity; language: Language }) {
  const t = copy[language]; const [result, setResult] = useState(""); const [busy, setBusy] = useState(false);
  const merchantIds = identity.merchant_ids ?? [];
  const [merchantId, setMerchantId] = useState(merchantIds[0] ?? "");
  const [shipments, setShipments] = useState<{ id: string; tracking_number: string; canonical_status: string; version: number; created_at: string }[]>([]);
  const [shipmentLabel, setShipmentLabel] = useState<MerchantLabel | null>(null);
  const [labelBusy, setLabelBusy] = useState(false);
  const [customers, setCustomers] = useState<MerchantCustomer[]>([]);
  const [stations, setStations] = useState<MerchantStation[]>([]);
  const [customerTotal, setCustomerTotal] = useState(0);
  const [customerOffset, setCustomerOffset] = useState(0);
  const [shipmentError, setShipmentError] = useState("");
  const [customerError, setCustomerError] = useState("");
  const [customerNotice, setCustomerNotice] = useState("");
  const [customerBusy, setCustomerBusy] = useState(false);
  async function loadCustomers(offset = 0) {
    if (!merchantId) return;
    setCustomerError("");
    try {
      const page = await apiRequest<{ items: MerchantCustomer[]; total: number }>(`/merchants/${encodeURIComponent(merchantId)}/customers?offset=${offset}&limit=50`, token);
      setCustomers(page.items); setCustomerTotal(page.total);
      setCustomerOffset(offset);
    }
    catch (error) { setCustomerError(error instanceof Error ? error.message : t.error); }
  }
  async function loadStations() {
    if (!merchantId) return;
    try {
      const result = await apiRequest<MerchantStation[]>(`/merchants/${encodeURIComponent(merchantId)}/stations`, token);
      setStations(result);
    } catch (error) { setCustomerError(error instanceof Error ? error.message : t.error); }
  }
  async function loadShipments() {
    if (!merchantId) return;
    setShipmentError("");
    try {
      const response = await apiRequest<{ items: typeof shipments }>(`/merchants/${encodeURIComponent(merchantId)}/parcels?limit=50`, token);
      setShipments(response.items);
    } catch (error) { setShipmentError(error instanceof Error ? error.message : t.error); }
  }
  async function exportShipments() {
    if (!merchantId) return;
    setShipmentError("");
    try {
      await downloadCsv(
        `/merchants/${encodeURIComponent(merchantId)}/parcels/export.csv?limit=2000`,
        token,
        "al-ramsha-merchant-shipments.csv",
      );
    } catch (error) { setShipmentError(error instanceof Error ? error.message : t.error); }
  }
  async function loadShipmentLabel(parcelId: string) {
    setLabelBusy(true); setShipmentError(""); setShipmentLabel(null);
    try {
      const label = await apiRequest<Omit<MerchantLabel, "qr_data_url">>(`/parcels/${encodeURIComponent(parcelId)}/label`, token);
      const qr_data_url = await QRCode.toDataURL(label.qr_payload, { errorCorrectionLevel: "M", margin: 2, width: 320 });
      setShipmentLabel({ ...label, qr_data_url });
    } catch (error) { setShipmentError(error instanceof Error ? error.message : t.loadLabelError); }
    finally { setLabelBusy(false); }
  }
  useEffect(() => { setCustomers([]); setStations([]); void loadShipments(); void loadCustomers(); void loadStations(); }, [token, merchantId]);
  async function createCustomer(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = event.currentTarget; const values = new FormData(form); setCustomerBusy(true); setCustomerError(""); setCustomerNotice("");
    try {
      await apiRequest(`/merchants/${encodeURIComponent(merchantId)}/customers`, token, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: values.get("customer_name"), phone: values.get("customer_phone") || null, email: values.get("customer_email") || null, address_text: values.get("customer_address") || null }) });
      setCustomerNotice(t.customerSaved); form.reset(); await loadCustomers(0);
    } catch (error) { setCustomerError(error instanceof Error ? error.message : t.error); }
    finally { setCustomerBusy(false); }
  }
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const form = new FormData(formElement); setBusy(true); setResult("");
    const optional = (key: string) => String(form.get(key) ?? "").trim() || null;
    const payload = { merchant_id: merchantId || null, sender_id: optional("sender_id"), recipient_id: optional("recipient_id"), origin_station_id: optional("origin_station_id"), destination_station_id: optional("destination_station_id") };
    try {
      const data = await apiRequest<Resource>("/parcels", token, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      setResult(`${t.created}: ${String(data.tracking_number)} (${String(data.id)})`); formElement.reset(); void loadShipments();
    } catch (error) { setResult(error instanceof Error && error.message === "permission_denied" ? t.denied : error instanceof Error ? error.message : t.error); }
    finally { setBusy(false); }
  }
  return <Page title={t.merchant}>{merchantIds.length ? <>
    <section className="info-card workflow-card"><h2>{t.merchantId}</h2><label className="workspace-field"><span>{t.merchantId}</span><select value={merchantId} onChange={(event) => setMerchantId(event.target.value)}>{merchantIds.map((id) => <option key={id} value={id}>{id}</option>)}</select></label></section>
    <section className="info-card workflow-card"><h2>{t.merchantCustomers}</h2><form className="action-form two-column" onSubmit={(event) => void createCustomer(event)}><Field label={t.customerName} name="customer_name" required /><Field label={t.customerPhone} name="customer_phone" /><Field label={t.customerEmail} name="customer_email" type="email" /><Field label={t.customerAddress} name="customer_address" /><button className="primary-button" disabled={customerBusy || !merchantId}>{customerBusy ? t.busy : t.addCustomer}</button></form>{customerError && <p className="form-error" role="alert">{customerError}</p>}{customerNotice && <p className="notice-card" role="status">{customerNotice}</p>}<p className="helper-copy">{t.contactsShown}: {Math.min(customerOffset + customers.length, customerTotal)} / {customerTotal}</p><div className="resource-list">{customers.map((customer) => <article className="resource-row" key={customer.id}><strong>{customer.name}</strong><span>{customer.phone ?? customer.email ?? "—"} · {customer.id}</span></article>)}</div><div className="section-heading"><button type="button" className="secondary-button" disabled={customerOffset === 0} onClick={() => void loadCustomers(Math.max(0, customerOffset - 50))}>{t.previousPage}</button><button type="button" className="secondary-button" disabled={customerOffset + customers.length >= customerTotal} onClick={() => void loadCustomers(customerOffset + 50)}>{t.nextPage}</button></div></section>
    <section className="info-card workflow-card"><h2>{t.shipment}</h2><form className="action-form two-column" onSubmit={(e) => void create(e)}>
    <label className="workspace-field"><span>{t.sender}</span><select name="sender_id" required defaultValue=""><option value="" disabled>—</option>{customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name} · {customer.phone ?? customer.id}</option>)}</select></label><label className="workspace-field"><span>{t.recipient}</span><select name="recipient_id" required defaultValue=""><option value="" disabled>—</option>{customers.map((customer) => <option key={customer.id} value={customer.id}>{customer.name} · {customer.phone ?? customer.id}</option>)}</select></label><label className="workspace-field"><span>{t.origin}</span><select name="origin_station_id" required defaultValue=""><option value="" disabled>—</option>{stations.map((station) => <option key={station.id} value={station.id}>{station.code} · {station.name}</option>)}</select></label><label className="workspace-field"><span>{t.destinationStation}</span><select name="destination_station_id" required defaultValue=""><option value="" disabled>—</option>{stations.map((station) => <option key={station.id} value={station.id}>{station.code} · {station.name}</option>)}</select></label><button className="primary-button" disabled={busy || !merchantId || customers.length === 0 || stations.length === 0}>{busy ? t.busy : t.create}</button>
  </form><p className="helper-copy">Choose from active stations. Add sender and recipient contacts above. No prices are collected here.</p></section>
    <MerchantAccountPanel token={token} language={language} merchantIds={merchantIds} merchantId={merchantId} />
    <MerchantBulkUpload token={token} language={language} merchantIds={merchantIds} merchantId={merchantId} />
    <section className="info-card workflow-card"><div className="section-heading"><h2>{t.merchantShipments}</h2><div><button className="secondary-button" type="button" onClick={() => void loadShipments()}>{t.refresh}</button> <button className="secondary-button" type="button" onClick={() => void exportShipments()}>{t.exportMerchantShipments}</button></div></div>{shipmentError && <p className="form-error" role="alert">{shipmentError}</p>}<div className="resource-list">{shipments.map((parcel) => <article className="resource-row shipment-row" key={parcel.id}><div><strong>{parcel.tracking_number} · {parcel.canonical_status}</strong><span>{new Date(parcel.created_at).toLocaleString(language === "ar" ? "ar-LY" : "en-GB")}</span></div><button className="secondary-button" type="button" disabled={labelBusy} onClick={() => void loadShipmentLabel(parcel.id)}>{labelBusy ? t.busy : t.printLabel}</button></article>)}{!shipments.length && <p>{t.merchantParcelsEmpty}</p>}</div></section>
    {shipmentLabel && <section className="info-card workflow-card label-preview-area"><div className="section-heading"><h2>{t.labelFor}</h2><div><button className="primary-button no-print" type="button" onClick={() => window.print()}>{t.printLabel}</button> <button className="secondary-button no-print" type="button" onClick={() => setShipmentLabel(null)}>{t.closeLabel}</button></div></div><article className="parcel-print-label" dir="ltr"><strong>AL-RAMSHA</strong><img src={shipmentLabel.qr_data_url} alt={`QR code for ${shipmentLabel.tracking_number}`} /><h3>{shipmentLabel.tracking_number}</h3><p>{shipmentLabel.barcode_value}</p></article></section>}
    </> : <section className="info-card workflow-card"><p>{t.noMerchantMembership}</p></section>}
    {merchantIds.length > 0 && <SupportTicketPanel token={token} language={language} manager={false} />}
    {result && <div className="notice-card action-result" role="status">{result}</div>}</Page>;
}

function MerchantAccountPanel({ token, language, merchantIds, merchantId }: { token: string; language: Language; merchantIds: string[]; merchantId: string }) {
  const t = copy[language];
  const [summary, setSummary] = useState<Resource | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function load(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setSummary(null); setBusy(true);
    try {
      setSummary(await apiRequest<Resource>(`/merchants/${encodeURIComponent(merchantId.trim())}/account-summary`, token));
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.error); }
    finally { setBusy(false); }
  }
  const subscription = summary?.subscription as Resource | null | undefined;
  const invoices = Array.isArray(summary?.invoices) ? summary.invoices as Resource[] : [];
  return <section className="info-card workflow-card">
    <h2>{t.merchantAccount}</h2>
    <form className="action-form two-column" onSubmit={(event) => void load(event)}>
      <select aria-label={t.merchantId} value={merchantId} disabled={merchantIds.length < 2}>{merchantIds.map((id) => <option key={id} value={id}>{id}</option>)}</select>
      <button className="primary-button" disabled={busy || !merchantId}>{busy ? t.loading : t.loadMerchantAccount}</button>
    </form>
    {error && <p className="form-error" role="alert">{error}</p>}
    {summary && (subscription ? <>
      <article className="resource-row"><strong>{String(subscription.plan_code)} · {String(subscription.status)}</strong><span>{String(subscription.plan_name)} · {Number(subscription.monthly_fee_minor ?? 0) / 1000} {String(subscription.currency)} / month · {t.currentUsage}: {String(summary.current_month_usage)} / {subscription.parcel_allowance == null ? "—" : String(subscription.parcel_allowance)}</span></article>
      <div className="resource-list">{invoices.map((invoice) => <article className="resource-row" key={String(invoice.code)}><strong>{String(invoice.code)} · {Number(invoice.amount_minor) / 1000} {String(invoice.currency)} · {String(invoice.status)}</strong><span>{String(invoice.period_start)} – {String(invoice.period_end)}</span></article>)}{!invoices.length && <p>{t.noItems}</p>}</div>
    </> : <p>{t.noSubscription}</p>)}
  </section>;
}

function MerchantBulkUpload({ token, language, merchantIds, merchantId }: { token: string; language: Language; merchantIds: string[]; merchantId: string }) {
  const t = copy[language];
  const [parcels, setParcels] = useState<MerchantBulkParcel[]>([]);
  const [error, setError] = useState("");
  const [result, setResult] = useState("");
  const [busy, setBusy] = useState(false);
  async function readFile(event: ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0];
    setParcels([]); setError(""); setResult("");
    if (!file) return;
    try { setParcels(parseMerchantParcelCsv(await file.text())); }
    catch (cause) { setError(cause instanceof Error ? cause.message : t.error); }
  }
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = event.currentTarget; setError(""); setResult(""); setBusy(true);
    try {
      const response = await apiRequest<{ count: number; parcels: { tracking_number: string }[] }>(
        `/merchants/${encodeURIComponent(merchantId.trim())}/parcels/bulk`, token,
        { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ parcels }) },
      );
      setResult(`${t.bulkSuccess}: ${response.count} · ${response.parcels.map((parcel) => parcel.tracking_number).join(", ")}`);
      setParcels([]);
      form.reset();
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.error); }
    finally { setBusy(false); }
  }
  return <section className="info-card workflow-card">
    <h2>{t.bulkShipment}</h2><p className="helper-copy">{t.bulkFormat}</p>
    <form className="action-form two-column" onSubmit={(event) => void submit(event)}>
      <select aria-label={t.merchantId} value={merchantId} disabled={merchantIds.length < 2}>{merchantIds.map((id) => <option key={id} value={id}>{id}</option>)}</select>
      <label className="workspace-field"><span>{t.bulkFile}</span><input type="file" accept=".csv,text/csv" onChange={(event) => void readFile(event)} required /></label>
      {parcels.length > 0 && <p role="status">{t.bulkRows}: {parcels.length}</p>}
      <button className="primary-button" disabled={busy || parcels.length === 0}>{busy ? t.busy : t.bulkUpload}</button>
    </form>
    {error && <p className="form-error" role="alert">{error}</p>}
    {result && <p className="notice-card action-result" role="status">{result}</p>}
  </section>;
}

function Support({ token, language }: { token: string; language: Language }) {
  const t = copy[language]; const [parcel, setParcel] = useState<Resource | null>(null); const [error, setError] = useState("");
  const [contact, setContact] = useState<{ owner_role: string; owner_email: string | null; coverage_timezone: string; coverage_start: string; coverage_end: string; escalation_role: string; escalation_email: string | null } | null>(null);
  useEffect(() => { void publicApiRequest<typeof contact>("/public/support-contact").then((result) => setContact(result)).catch(() => setContact(null)); }, []);
  async function lookup(event: FormEvent<HTMLFormElement>) { event.preventDefault(); const form = new FormData(event.currentTarget); setError(""); setParcel(null); try { setParcel(await apiRequest<Resource>(`/parcels/${encodeURIComponent(String(form.get("parcel_id")))}`, token)); } catch (cause) { setError(cause instanceof Error && cause.message === "permission_denied" ? t.workspaceApi : cause instanceof Error ? cause.message : t.error); } }
  return <Page title={t.support}><section className="info-card workflow-card"><h2>{t.supportOwner}</h2>{contact?.owner_email ? <p><a href={`mailto:${contact.owner_email}`}>{contact.owner_email}</a></p> : <p>{t.supportUnavailable}</p>}{contact && <><p>{t.supportHours}: {contact.coverage_start}–{contact.coverage_end} ({contact.coverage_timezone})</p><h3>{t.escalation}</h3><p>{t.urgentEscalation}</p>{contact.escalation_email && <p><a href={`mailto:${contact.escalation_email}`}>{contact.escalation_email}</a></p>}</>}</section><SupportTicketPanel token={token} language={language} manager /><section className="info-card workflow-card"><h2>{t.lookup}</h2><form className="action-form" onSubmit={(e) => void lookup(e)}><Field label={t.parcelUuid} name="parcel_id" required /><button className="primary-button">{t.search}</button></form>{error && <p className="form-error">{error}</p>}{parcel && <div className="resource-row lookup-result"><strong>{String(parcel.tracking_number)}</strong><span>{t.status}: {String(parcel.canonical_status ?? parcel.status)}</span></div>}</section></Page>;
}

type TicketMessage = { id: string; author_id: string; body: string; created_at: string };
type Ticket = { id: string; requester_id: string; subject: string; priority: string; status: "open" | "in_progress" | "resolved" | "closed"; escalation_due_at: string | null; escalated_at: string | null; messages: TicketMessage[] };

function SupportTicketPanel({ token, language, manager }: { token: string; language: Language; manager: boolean }) {
  const t = copy[language];
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function load() {
    try { setTickets(await apiRequest<Ticket[]>("/support/tickets", token)); setError(""); }
    catch { setError(t.ticketError); }
  }
  useEffect(() => { void load(); }, [token]);
  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const form = event.currentTarget; const values = new FormData(form); setBusy(true); setError("");
    try {
      await apiRequest<Ticket>("/support/tickets", token, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ subject: String(values.get("subject")), message: String(values.get("message")), priority: String(values.get("priority")) }) });
      form.reset(); await load();
    } catch { setError(t.ticketError); }
    finally { setBusy(false); }
  }
  async function reply(event: FormEvent<HTMLFormElement>, id: string) {
    event.preventDefault(); const form = event.currentTarget; const values = new FormData(form); setError("");
    try { await apiRequest<Ticket>(`/support/tickets/${encodeURIComponent(id)}/messages`, token, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ body: String(values.get("body")) }) }); form.reset(); await load(); }
    catch { setError(t.ticketError); }
  }
  async function update(id: string, next: string) {
    try { await apiRequest<Ticket>(`/support/tickets/${encodeURIComponent(id)}`, token, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: next }) }); await load(); }
    catch { setError(t.ticketError); }
  }
  const statusLabel = (value: string) => ({ open: t.ticketOpen, in_progress: t.ticketInProgress, resolved: t.ticketResolved, closed: t.ticketClosed }[value] ?? value);
  return <section className="info-card workflow-card">
    <h2>{manager ? t.ticketQueue : t.supportTickets}</h2>
    {!manager && <form className="action-form two-column" onSubmit={(event) => void create(event)}><Field label={t.ticketSubject} name="subject" minLength={3} required /><label className="workspace-field"><span>{t.ticketPriority}</span><select name="priority"><option value="standard">{t.standard}</option><option value="urgent">{t.urgent}</option></select></label><label className="workspace-field two-column-field"><span>{t.ticketMessage}</span><textarea name="message" maxLength={5000} required /></label><button className="primary-button" disabled={busy}>{busy ? t.busy : t.submitTicket}</button></form>}
    {error && <p className="form-error" role="alert">{error}</p>}
    {tickets.map((ticket) => <article className="schedule-section" key={ticket.id}><div className="section-heading"><h3>{ticket.subject}</h3><span className="status-pill">{statusLabel(ticket.status)} · {ticket.priority === "urgent" ? t.urgent : t.standard}</span></div>{ticket.escalated_at && <p>{t.ticketEscalated}</p>}{ticket.escalation_due_at && !ticket.escalated_at && <p>{t.ticketDue}: {new Date(ticket.escalation_due_at).toLocaleString(language === "ar" ? "ar-LY" : "en-GB")}</p>}<div className="schedule-list">{ticket.messages.map((message) => <div className="schedule-row" key={message.id}><p>{message.body}</p><small>{new Date(message.created_at).toLocaleString(language === "ar" ? "ar-LY" : "en-GB")}</small></div>)}</div>{manager && ticket.status !== "closed" && <label className="workspace-field"><span>{t.ticketUpdate}</span><select value={ticket.status} onChange={(event) => void update(ticket.id, event.target.value)}>{(["open", "in_progress", "resolved", "closed"] as const).map((state) => <option key={state} value={state} disabled={state === ticket.status || !ticketTransitions[ticket.status].includes(state)}>{statusLabel(state)}</option>)}</select></label>}{ticket.status !== "closed" && <form className="action-form" onSubmit={(event) => void reply(event, ticket.id)}><Field label={t.ticketReply} name="body" required /><button className="secondary-button">{t.ticketSendReply}</button></form>}</article>)}
    {!tickets.length && <p>{t.ticketEmpty}</p>}
  </section>;
}

type AdminUser = { id: string; email: string; full_name: string; is_active: boolean; station_id: string | null; role_keys: string[]; created_at: string };
type AdminRole = { id: string; key: string; name: string; permission_keys: string[] };
type AdminPermission = { key: string; description: string };
type AdminAuditEvent = { id: string; actor_id: string; target_user_id: string | null; action: string; details: Resource; created_at: string };
const adminUserProfileCopy: Record<Language, { save: string; saved: string }> = {
  en: { save: "Save user details", saved: "User details updated." },
  ar: { save: "حفظ بيانات المستخدم", saved: "تم تحديث بيانات المستخدم." },
};

function Administration({ token, identity, language }: { token: string; identity: Identity; language: Language }) {
  const t = copy[language];
  const profileText = adminUserProfileCopy[language];
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [roles, setRoles] = useState<AdminRole[]>([]);
  const [permissions, setPermissions] = useState<AdminPermission[]>([]);
  const [audit, setAudit] = useState<AdminAuditEvent[]>([]);
  const [selectedRole, setSelectedRole] = useState("");
  const [selectedPermissions, setSelectedPermissions] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function exportCsv(path: string, filename: string) {
    setError("");
    try { await downloadCsv(path, token, filename); }
    catch { setError(t.adminFailure); }
  }

  const load = useCallback(async () => {
    setError("");
    try {
      const [nextUsers, nextRoles, nextPermissions, nextAudit] = await Promise.all([
        apiRequest<AdminUser[]>("/admin/users", token),
        apiRequest<AdminRole[]>("/admin/roles", token),
        apiRequest<AdminPermission[]>("/admin/permissions", token),
        apiRequest<AdminAuditEvent[]>("/admin/audit-events?limit=50", token),
      ]);
      setUsers(nextUsers); setRoles(nextRoles); setPermissions(nextPermissions); setAudit(nextAudit);
      setSelectedRole((current) => current || nextRoles[0]?.key || "");
    } catch { setError(t.adminFailure); }
  }, [token, t.adminFailure]);

  useEffect(() => { void load(); }, [load]);
  useEffect(() => { setSelectedPermissions(roles.find((role) => role.key === selectedRole)?.permission_keys ?? []); }, [roles, selectedRole]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const stationCode = String(form.get("station_code") ?? "").trim();
    try {
      await apiRequest<AdminUser>("/admin/users", token, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: form.get("email"), full_name: form.get("full_name"), password: form.get("password"), role_keys: [form.get("role_key")], station_code: stationCode || null }) });
      formElement.reset(); setNotice(t.userCreated); await load();
    } catch { setError(t.adminFailure); }
    finally { setBusy(false); }
  }

  async function toggleActive(user: AdminUser) {
    setBusy(true); setError("");
    try {
      await apiRequest<AdminUser>(`/admin/users/${encodeURIComponent(user.id)}`, token, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ is_active: !user.is_active }) });
      await load();
    } catch { setError(t.adminFailure); }
    finally { setBusy(false); }
  }

  async function updateUserProfile(event: FormEvent<HTMLFormElement>, user: AdminUser) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    const form = event.currentTarget;
    const values = new FormData(form);
    try {
      await apiRequest<AdminUser>(`/admin/users/${encodeURIComponent(user.id)}`, token, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ full_name: values.get("full_name"), email: values.get("email") }),
      });
      setNotice(profileText.saved); await load();
    } catch { setError(t.adminFailure); }
    finally { setBusy(false); }
  }

  async function savePermissions(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!selectedRole) return;
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest<AdminRole>(`/admin/roles/${encodeURIComponent(selectedRole)}/permissions`, token, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ permission_keys: selectedPermissions }) });
      setNotice(t.saved); await load();
    } catch { setError(t.adminFailure); }
    finally { setBusy(false); }
  }

  return <Page title={t.administration}>
    {error && <p className="form-error" role="alert">{error}</p>}{notice && <p className="notice-card" role="status">{notice}</p>}
    <section className="info-card workflow-card"><div className="section-heading"><h2>{t.userManagement}</h2><button className="secondary-button" type="button" onClick={() => void exportCsv("/admin/users/export.csv", "al-ramsha-users.csv")}>{t.exportUsers}</button></div>
      <form className="action-form two-column" onSubmit={(event) => void create(event)}>
        <Field label={t.userFullName} name="full_name" required /><Field label={t.userEmail} name="email" type="email" required />
        <Field label={t.userPassword} name="password" type="password" minLength={12} required />
        <label className="workspace-field"><span>{t.userRole}</span><select name="role_key" required>{roles.filter((role) => !["individual_customer", "merchant_user", "driver"].includes(role.key)).map((role) => <option key={role.key} value={role.key}>{role.name}</option>)}</select></label>
        <Field label={t.userStationCode} name="station_code" /><button className="primary-button" disabled={busy || roles.length === 0}>{t.createUser}</button>
      </form>
      <div className="resource-list">{users.map((user) => <article className="schedule-section" key={user.id}>
        <div className="section-heading"><strong>{user.full_name} · {user.email}</strong><span>{user.role_keys.join(", ")} · {user.is_active ? t.userActive : t.inactive} · {user.station_id ?? "—"}</span></div>
        {!user.role_keys.some((role) => ["individual_customer", "merchant_user", "driver"].includes(role)) && <form className="action-form two-column" onSubmit={(event) => void updateUserProfile(event, user)}>
          <Field label={t.userFullName} name="full_name" defaultValue={user.full_name} required />
          <Field label={t.userEmail} name="email" type="email" defaultValue={user.email} required readOnly={user.id === identity.id} />
          <button className="secondary-button" disabled={busy}>{profileText.save}</button>
        </form>}
        <button className="secondary-button" disabled={busy || user.id === identity.id} onClick={() => void toggleActive(user)}>{user.is_active ? t.deactivate : t.reactivate}</button>
      </article>)}{users.length === 0 && <p>{t.noItems}</p>}</div>
    </section>
    <section className="info-card workflow-card"><h2>{t.roleManagement}</h2><form className="action-form" onSubmit={(event) => void savePermissions(event)}>
      <label className="workspace-field"><span>{t.userRole}</span><select value={selectedRole} onChange={(event) => setSelectedRole(event.target.value)}>{roles.map((role) => <option key={role.key} value={role.key}>{role.name}</option>)}</select></label>
      <div className="resource-list">{permissions.map((permission) => <label className="check-option" key={permission.key}><input type="checkbox" checked={selectedPermissions.includes(permission.key)} onChange={(event) => setSelectedPermissions((current) => event.target.checked ? [...current, permission.key] : current.filter((key) => key !== permission.key))} /><span>{permission.key} · {permission.description}</span></label>)}</div>
      <button className="primary-button" disabled={busy || !selectedRole}>{t.savePermissions}</button>
    </form></section>
    <section className="info-card workflow-card"><div className="section-heading"><h2>{t.auditHistory}</h2><button className="secondary-button" type="button" onClick={() => void exportCsv("/admin/audit-events/export.csv", "al-ramsha-admin-audit.csv")}>{t.exportAudit}</button></div><div className="resource-list">{audit.map((event) => <article className="resource-row" key={event.id}><strong>{event.action}</strong><span>{event.actor_id} · {event.target_user_id ?? "—"} · {new Date(event.created_at).toLocaleString(language === "ar" ? "ar-LY" : "en-GB")}</span></article>)}{audit.length === 0 && <p>{t.noAudit}</p>}</div></section>
  </Page>;
}

const ticketTransitions: Record<Ticket["status"], Ticket["status"][]> = {
  open: ["in_progress", "closed"],
  in_progress: ["open", "resolved", "closed"],
  resolved: ["in_progress", "closed"],
  closed: [],
};

type FinanceSetupData = {
  merchants: Resource[];
  accounts: Resource[];
  configurations: Resource[];
  plans: Resource[];
  subscriptions: Resource[];
  invoices: Resource[];
  vouchers: Resource[];
  journals: Resource[];
  reversals: Resource[];
  trialBalance: { lines: Resource[]; totals_by_currency: Record<string, Resource> };
};

const financeAccountMappingKeys = [
  "cod_cash_accounts",
  "settlement_cash_accounts",
  "subscription_cash_accounts",
  "subscription_revenue_accounts",
  "home_delivery_cash_accounts",
  "home_delivery_revenue_accounts",
] as const;

function FinanceWorkspace({ token, language }: { token: string; language: Language }) {
  const t = copy[language];
  const [data, setData] = useState<FinanceSetupData>({ merchants: [], accounts: [], configurations: [], plans: [], subscriptions: [], invoices: [], vouchers: [], journals: [], reversals: [], trialBalance: { lines: [], totals_by_currency: {} } });
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [mappingKey, setMappingKey] = useState<(typeof financeAccountMappingKeys)[number]>("cod_cash_accounts");
  const [ledger, setLedger] = useState<Resource | null>(null);
  const [ledgerQuery, setLedgerQuery] = useState<{ account_id: string; period_start: string; period_end: string } | null>(null);
  const [ledgerOffset, setLedgerOffset] = useState(0);
  const ledgerPageSize = 50;
  async function load() {
    setBusy(true); setError("");
    try {
      const [accounts, configurations, plans, subscriptions, invoices, vouchers, journals, reversals, trialBalance] = await Promise.all([
        apiRequest<Resource[]>("/finance/accounts", token),
        apiRequest<Resource[]>("/finance/configurations", token),
        apiRequest<Resource[]>("/finance/plans", token),
        apiRequest<Resource[]>("/finance/subscriptions", token),
        apiRequest<Resource[]>("/finance/invoices", token),
        apiRequest<Resource[]>("/finance/vouchers", token),
        apiRequest<Resource[]>("/finance/journals", token),
        apiRequest<Resource[]>("/finance/reversals", token),
        apiRequest<{ lines: Resource[]; totals_by_currency: Record<string, Resource> }>("/finance/reports/trial-balance", token),
      ]);
      let merchants: Resource[] = [];
      try { merchants = await apiRequest<Resource[]>("/merchants", token); } catch { /* Finance-only users can enter a merchant UUID when merchant listing is not permitted. */ }
      setData({ merchants, accounts, configurations, plans, subscriptions, invoices, vouchers, journals, reversals, trialBalance });
    } catch { setError(t.loadFinanceError); }
    finally { setBusy(false); }
  }
  useEffect(() => { void load(); }, [token]);
  async function submit(path: string, payload: Resource): Promise<boolean> {
    setBusy(true); setError(""); setNotice("");
    try {
      await apiRequest(path, token, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      setNotice(t.saved); await load();
      return true;
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.error); return false; }
    finally { setBusy(false); }
  }
  async function makeAccount(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const f = new FormData(formElement);
    const merchant = String(f.get("merchant_id") ?? "").trim();
    if (await submit("/finance/accounts", { code: f.get("code"), name: f.get("name"), account_type: f.get("account_type"), currency: f.get("currency"), merchant_id: merchant || null })) formElement.reset();
  }
  async function makeConfiguration(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const f = new FormData(formElement);
    try {
      const value = JSON.parse(String(f.get("value"))) as Resource;
      if (await submit("/finance/configurations", { key: f.get("key"), value })) formElement.reset();
    } catch { setError("Configuration value must be valid JSON."); }
  }
  async function makeAccountMapping(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const f = new FormData(formElement);
    const accountId = String(f.get("account_id") ?? "");
    const account = data.accounts.find((item) => String(item.id) === accountId);
    const requiredType = mappingKey.includes("revenue") ? "revenue" : "asset";
    if (!account || account.account_type !== requiredType) {
      setError(`Select an active ${requiredType} account.`); return;
    }
    if (await submit("/finance/configurations", { key: mappingKey, value: { [String(account.currency)]: String(account.id) } })) formElement.reset();
  }
  async function makePlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const f = new FormData(formElement);
    const fee = String(f.get("monthly_fee_minor") ?? "").trim(); const allowance = String(f.get("parcel_allowance") ?? "").trim();
    const currency = String(f.get("currency") ?? "").trim();
    if (await submit("/finance/plans", { code: f.get("code"), name: f.get("name"), currency: currency || null, monthly_fee_minor: fee ? Number(fee) : null, parcel_allowance: allowance ? Number(allowance) : null, rules: {}, effective_from: f.get("effective_from") })) formElement.reset();
  }
  async function makeSubscription(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const f = new FormData(formElement);
    if (await submit("/finance/subscriptions", { merchant_id: f.get("merchant_id"), plan_id: f.get("plan_id"), starts_on: f.get("starts_on"), ends_on: f.get("ends_on") })) formElement.reset();
  }
  async function issueSubscriptionInvoice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const f = new FormData(formElement);
    const subscriptionId = String(f.get("subscription_id") ?? "");
    if (await submit(`/finance/subscriptions/${encodeURIComponent(subscriptionId)}/invoices`, { period_start: f.get("period_start"), period_end: f.get("period_end") })) formElement.reset();
  }
  async function recordInvoicePayment(invoice: Resource) {
    const paymentReference = window.prompt(t.paymentReference)?.trim();
    if (!paymentReference) return;
    const paymentMethod = window.prompt(t.paymentMethod)?.trim();
    if (!paymentMethod || !window.confirm(t.confirmInvoicePayment)) return;
    await submit(`/finance/invoices/${encodeURIComponent(String(invoice.id))}/payments`, { payment_reference: paymentReference, payment_method: paymentMethod });
  }
  async function makeVoucher(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const f = new FormData(formElement);
    const driver = String(f.get("driver_id") ?? "").trim();
    if (await submit("/finance/vouchers", { kind: f.get("kind"), amount_minor: Number(f.get("amount_minor")), currency: f.get("currency"), description: f.get("description"), debit_account_id: f.get("debit_account_id"), credit_account_id: f.get("credit_account_id"), driver_id: driver || null })) formElement.reset();
  }
  async function requestReversal(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const f = new FormData(formElement);
    if (await submit(`/finance/journals/${String(f.get("source_journal_id"))}/reversals`, { reason: f.get("reason") })) formElement.reset();
  }
  async function fetchLedger(query: { account_id: string; period_start: string; period_end: string }, offset: number) {
    setBusy(true); setError("");
    const params = new URLSearchParams({ account_id: query.account_id, offset: String(offset), limit: String(ledgerPageSize) });
    if (query.period_start) params.set("period_start", query.period_start);
    if (query.period_end) params.set("period_end", query.period_end);
    try {
      const report = await apiRequest<Resource>(`/finance/reports/general-ledger?${params.toString()}`, token);
      setLedger(report); setLedgerQuery(query); setLedgerOffset(offset);
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.loadFinanceError); }
    finally { setBusy(false); }
  }
  async function exportTrialBalance() {
    setError("");
    try {
      await downloadCsv(
        "/finance/reports/trial-balance/export.csv",
        token,
        "al-ramsha-trial-balance.csv",
      );
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.loadFinanceError); }
  }
  async function exportLedgerPage() {
    if (!ledgerQuery) return;
    setError("");
    const params = new URLSearchParams({
      account_id: ledgerQuery.account_id,
      offset: String(ledgerOffset),
      limit: String(ledgerPageSize),
    });
    if (ledgerQuery.period_start) params.set("period_start", ledgerQuery.period_start);
    if (ledgerQuery.period_end) params.set("period_end", ledgerQuery.period_end);
    try {
      await downloadCsv(
        `/finance/reports/general-ledger/export.csv?${params.toString()}`,
        token,
        `al-ramsha-ledger-${ledgerQuery.account_id}-page-${ledgerOffset + 1}.csv`,
      );
    } catch (cause) { setError(cause instanceof Error ? cause.message : t.loadFinanceError); }
  }
  async function loadLedger(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    const account_id = String(values.get("account_id") ?? "");
    if (!account_id) return;
    await fetchLedger({ account_id, period_start: String(values.get("period_start") ?? ""), period_end: String(values.get("period_end") ?? "") }, 0);
  }
  return <Page title={t.financeSetup}>
    <div className="notice-card">{t.noLedger}</div>
    <div className="section-heading"><span>{busy ? t.loading : ""}</span><button className="secondary-button" onClick={() => void load()}>{t.refresh}</button></div>
    {error && <p className="form-error" role="alert">{error}</p>}{notice && <p className="success-message" role="status">{notice}</p>}
    <div className="ops-grid finance-grid">
      <section className="info-card workflow-card"><h2>{t.accountSetup}</h2><form className="action-form" onSubmit={(e) => void makeAccount(e)}>
        <Field label={t.accountCode} name="code" required /><Field label={t.accountName} name="name" required />
        <label className="workspace-field"><span>{t.accountType}</span><select name="account_type" required><option value="">—</option>{["asset", "liability", "equity", "revenue", "expense"].map((type) => <option key={type} value={type}>{type}</option>)}</select></label>
        <Field label={t.currency} name="currency" required /><Field label={t.merchantUuid} name="merchant_id" />
        <button className="primary-button" disabled={busy}>{t.addAccount}</button>
      </form><div className="resource-list">{data.accounts.map((a) => <article className="resource-row" key={String(a.id)}><strong>{String(a.code)} · {String(a.currency)}</strong><span>{String(a.account_type)}{a.merchant_id ? " · merchant" : ""}</span></article>)}{!data.accounts.length && <p>{t.noItems}</p>}</div></section>
      <section className="info-card workflow-card"><h2>{t.configurations}</h2><p className="helper-copy">{t.configHint}</p><form className="action-form" onSubmit={(e) => void makeConfiguration(e)}><Field label={t.configKey} name="key" required /><label className="workspace-field"><span>{t.configJson}</span><textarea name="value" required rows={4} placeholder={'{"LYD":"<configured asset account UUID>"}'} /></label><button className="primary-button" disabled={busy}>{t.addConfig}</button></form>
        <div className="resource-list">{data.configurations.map((c) => <article className="resource-row" key={String(c.id)}><strong>{String(c.key)} v{String(c.version)} · {String(c.status)}</strong>{c.status === "draft" && <button className="secondary-button" disabled={busy} onClick={() => void submit(`/finance/configurations/${String(c.id)}/activate`, { expected_version: c.version })}>{t.approve}</button>}</article>)}{!data.configurations.length && <p>{t.noItems}</p>}</div></section>
      <section className="info-card workflow-card"><h2>{t.mappingSetup}</h2><p className="helper-copy">{t.configHint}</p><form className="action-form" onSubmit={(e) => void makeAccountMapping(e)}>
        <label className="workspace-field"><span>{t.mappingKey}</span><select name="mapping_key" value={mappingKey} onChange={(e) => setMappingKey(e.target.value as (typeof financeAccountMappingKeys)[number])}>{financeAccountMappingKeys.map((key) => <option key={key} value={key}>{key}</option>)}</select></label>
        <label className="workspace-field"><span>{t.mappingAccount}</span><select name="account_id" required><option value="">—</option>{data.accounts.filter((account) => account.account_type === (mappingKey.includes("revenue") ? "revenue" : "asset")).map((account) => <option key={String(account.id)} value={String(account.id)}>{String(account.code)} · {String(account.name)} · {String(account.currency)}</option>)}</select></label>
        <button className="primary-button" disabled={busy}>{t.saveMappingDraft}</button>
      </form></section>
      <section className="info-card workflow-card"><h2>{t.plans}</h2><form className="action-form" onSubmit={(e) => void makePlan(e)}>
        <Field label={t.accountCode} name="code" required /><Field label={t.accountName} name="name" required /><Field label={t.currency} name="currency" /><Field label={t.feeMinor} name="monthly_fee_minor" type="number" min="0" /><Field label={t.allowance} name="parcel_allowance" type="number" min="1" /><Field label={t.effectiveFrom} name="effective_from" type="date" required /><button className="primary-button" disabled={busy}>{t.addPlan}</button>
      </form><div className="resource-list">{data.plans.map((plan) => <article className="resource-row" key={String(plan.id)}><strong>{String(plan.code)} v{String(plan.version)} · {String(plan.status)}</strong><span>{plan.monthly_fee_minor != null ? `${(Number(plan.monthly_fee_minor) / 1000).toFixed(3)} ${String(plan.currency)} / ${t.month} · ${String(plan.parcel_allowance)} ${t.parcels}` : t.negotiated}</span>{plan.status === "draft" && <button className="secondary-button" disabled={busy} onClick={() => void submit(`/finance/plans/${String(plan.id)}/activate`, { expected_version: plan.version })}>{t.approve}</button>}</article>)}{!data.plans.length && <p>{t.noItems}</p>}</div></section>
      <section className="info-card workflow-card"><h2>{t.subscriptions}</h2><form className="action-form" onSubmit={(e) => void makeSubscription(e)}>
        {data.merchants.length ? <label className="workspace-field"><span>{t.merchants}</span><select name="merchant_id" required><option value="">—</option>{data.merchants.map((merchant) => <option key={String(merchant.id)} value={String(merchant.id)}>{String(merchant.trading_name ?? merchant.legal_name ?? merchant.code)} · {String(merchant.code)}</option>)}</select></label> : <Field label={t.merchantUuid} name="merchant_id" required />}
        <label className="workspace-field"><span>{t.plans}</span><select name="plan_id" required><option value="">—</option>{data.plans.filter((plan) => plan.status === "active" && plan.monthly_fee_minor != null && plan.currency).map((plan) => <option key={String(plan.id)} value={String(plan.id)}>{String(plan.code)} v{String(plan.version)} · {(Number(plan.monthly_fee_minor) / 1000).toFixed(3)} {String(plan.currency)} / {t.month}</option>)}</select></label>
        <Field label={t.startsOn} name="starts_on" type="date" required /><Field label={t.endsOn} name="ends_on" type="date" required />
        <button className="primary-button" disabled={busy || data.plans.every((plan) => plan.status !== "active" || plan.monthly_fee_minor == null)}>{t.addSubscription}</button>
      </form><div className="resource-list">{data.subscriptions.map((subscription) => {
        const merchant = data.merchants.find((item) => String(item.id) === String(subscription.merchant_id));
        const plan = data.plans.find((item) => String(item.id) === String(subscription.plan_id));
        return <article className="resource-row" key={String(subscription.id)}><strong>{String(merchant?.trading_name ?? merchant?.legal_name ?? subscription.merchant_id)} · {String(plan?.code ?? subscription.plan_id)} · {String(subscription.status)}</strong><span>{String(subscription.starts_on)} – {String(subscription.ends_on)}</span></article>;
      })}{!data.subscriptions.length && <p>{t.noItems}</p>}</div></section>
      <section className="info-card workflow-card"><h2>{t.invoices}</h2><form className="action-form" onSubmit={(e) => void issueSubscriptionInvoice(e)}>
        <label className="workspace-field"><span>{t.subscriptions}</span><select name="subscription_id" required><option value="">—</option>{data.subscriptions.map((subscription) => <option key={String(subscription.id)} value={String(subscription.id)}>{String(data.merchants.find((item) => String(item.id) === String(subscription.merchant_id))?.code ?? subscription.merchant_id)} · {String(subscription.starts_on)} – {String(subscription.ends_on)}</option>)}</select></label>
        <Field label={t.invoicePeriodStart} name="period_start" type="date" required /><Field label={t.invoicePeriodEnd} name="period_end" type="date" required />
        <button className="primary-button" disabled={busy || data.subscriptions.length === 0}>{t.issueInvoice}</button>
      </form><div className="resource-list">{data.invoices.map((invoice) => <article className="resource-row" key={String(invoice.id)}><strong>{String(invoice.code)} · {(Number(invoice.amount_minor) / 1000).toFixed(3)} {String(invoice.currency)} · {String(invoice.status)}</strong><span>{String(invoice.period_start)} – {String(invoice.period_end)}</span>{invoice.status === "issued" && <button className="secondary-button" disabled={busy} onClick={() => void recordInvoicePayment(invoice)}>{t.recordInvoicePayment}</button>}</article>)}{!data.invoices.length && <p>{t.noItems}</p>}</div></section>
      <section className="info-card workflow-card"><h2>{t.vouchers}</h2><form className="action-form" onSubmit={(e) => void makeVoucher(e)}>
        <label className="workspace-field"><span>{t.voucherKind}</span><select name="kind" required><option value="operating_expense">{t.operatingExpense}</option><option value="driver_payment">{t.driverPayment}</option></select></label>
        <Field label={t.amountMinor} name="amount_minor" type="number" min="1" required /><Field label={t.currency} name="currency" required /><Field label={t.description} name="description" required />
        <label className="workspace-field"><span>{t.debitAccount}</span><select name="debit_account_id" required><option value="">—</option>{data.accounts.filter((a) => a.account_type === "expense").map((a) => <option key={String(a.id)} value={String(a.id)}>{String(a.code)} · {String(a.currency)}</option>)}</select></label>
        <label className="workspace-field"><span>{t.creditAccount}</span><select name="credit_account_id" required><option value="">—</option>{data.accounts.filter((a) => a.account_type === "asset").map((a) => <option key={String(a.id)} value={String(a.id)}>{String(a.code)} · {String(a.currency)}</option>)}</select></label>
        <Field label={t.driverUuid} name="driver_id" /><button className="primary-button" disabled={busy}>{t.createVoucher}</button>
      </form><div className="resource-list">{data.vouchers.map((voucher) => <article className="resource-row" key={String(voucher.id)}><strong>{String(voucher.code)} · {String(voucher.kind)} · {String(voucher.amount_minor)} {String(voucher.currency)} · {String(voucher.status)}</strong><span className="voucher-actions">
        {voucher.status === "draft" && <button className="secondary-button" disabled={busy} onClick={() => void submit(`/finance/vouchers/${String(voucher.id)}/approve`, {})}>{t.approveVoucher}</button>}
        {voucher.status === "approved" && <button className="secondary-button" disabled={busy} onClick={() => { const payment_reference = window.prompt(t.paymentReference); if (payment_reference?.trim()) void submit(`/finance/vouchers/${String(voucher.id)}/pay`, { payment_reference: payment_reference.trim() }); }}>{t.payVoucher}</button>}
      </span></article>)}{!data.vouchers.length && <p>{t.noItems}</p>}</div></section>
      <section className="info-card workflow-card"><h2>{t.reversals}</h2><p className="helper-copy">{t.reversalOnlyFull}</p><form className="action-form" onSubmit={(e) => void requestReversal(e)}>
        <label className="workspace-field"><span>{t.reversalSource}</span><select name="source_journal_id" required><option value="">—</option>{data.journals.filter((journal) => journal.reference_type !== "journal_reversal").map((journal) => <option key={String(journal.id)} value={String(journal.id)}>{String(journal.description)} · {String(journal.currency)} · {String(journal.id)}</option>)}</select></label>
        <Field label={t.reversalReason} name="reason" required /><button className="primary-button" disabled={busy || data.journals.length === 0}>{t.requestReversal}</button>
      </form><div className="resource-list">{data.reversals.map((reversal) => <article className="resource-row" key={String(reversal.id)}><strong>{String(reversal.status)} · {String(reversal.reason)} · {String(reversal.source_journal_id)}</strong><span className="voucher-actions">
        {reversal.status === "draft" && <button className="secondary-button" disabled={busy} onClick={() => void submit(`/finance/reversals/${String(reversal.id)}/approve`, {})}>{t.approveVoucher}</button>}
        {reversal.status === "approved" && <button className="secondary-button" disabled={busy} onClick={() => { const payment_reference = window.prompt(t.reversalReference); if (payment_reference?.trim()) void submit(`/finance/reversals/${String(reversal.id)}/post`, { payment_reference: payment_reference.trim() }); }}>{t.payVoucher}</button>}
      </span></article>)}{!data.reversals.length && <p>{t.noItems}</p>}</div></section>
      <section className="info-card workflow-card"><h2>{t.generalLedger}</h2><form className="action-form" onSubmit={(event) => void loadLedger(event)}>
        <label className="workspace-field"><span>{t.ledgerAccount}</span><select name="account_id" required defaultValue=""><option value="">—</option>{data.accounts.map((account) => <option key={String(account.id)} value={String(account.id)}>{String(account.code)} · {String(account.name)} · {String(account.currency)}</option>)}</select></label>
        <Field label={t.ledgerStart} name="period_start" type="date" /><Field label={t.ledgerEnd} name="period_end" type="date" />
        <button className="primary-button" disabled={busy || data.accounts.length === 0}>{t.loadLedger}</button>
      </form>{ledger && <>
        <div className="section-heading"><span>{String(ledger.account_code)} · {String(ledger.currency)}</span><button className="secondary-button" type="button" disabled={busy} onClick={() => void exportLedgerPage()}>{language === "ar" ? "تنزيل صفحة دفتر الأستاذ CSV" : "Download ledger page CSV"}</button></div><div className="resource-list"><article className="resource-row"><strong>{String(ledger.account_code)} · {String(ledger.currency)}</strong><span>{t.ledgerOpening}: {String(ledger.opening_net_debit_minor)} · {t.ledgerDebits}: {String(ledger.period_debits_minor)} · {t.ledgerCredits}: {String(ledger.period_credits_minor)} · {t.ledgerClosing}: {String(ledger.closing_net_debit_minor)}</span></article></div>
        <div className="resource-list">{(Array.isArray(ledger.entries) ? ledger.entries as Resource[] : []).map((entry) => <article className="resource-row" key={String(entry.journal_line_id)}><strong>{String(entry.posted_at)} · {String(entry.reference_type)} · {String(entry.reference_id ?? "")}</strong><span>{String(entry.description)} · {String(entry.side)} {String(entry.amount_minor)} · {t.ledgerRunning}: {String(entry.running_net_debit_minor)}</span></article>)}{Number(ledger.total ?? 0) === 0 && <p>{t.ledgerEmpty}</p>}</div>
        <div className="section-heading"><button className="secondary-button" disabled={busy || ledgerOffset === 0 || !ledgerQuery} onClick={() => ledgerQuery && void fetchLedger(ledgerQuery, Math.max(0, ledgerOffset - ledgerPageSize))}>{t.previousPage}</button><span>{ledgerOffset + 1}–{Math.min(ledgerOffset + ledgerPageSize, Number(ledger.total ?? 0))} {t.inventoryOf} {String(ledger.total ?? 0)}</span><button className="secondary-button" disabled={busy || ledgerOffset + ledgerPageSize >= Number(ledger.total ?? 0) || !ledgerQuery} onClick={() => ledgerQuery && void fetchLedger(ledgerQuery, ledgerOffset + ledgerPageSize)}>{t.nextPage}</button></div>
      </>}</section>
      <section className="info-card workflow-card"><div className="section-heading"><h2>{t.trialBalance}</h2><button className="secondary-button" type="button" disabled={busy} onClick={() => void exportTrialBalance()}>{language === "ar" ? "تنزيل ميزان المراجعة CSV" : "Download trial balance CSV"}</button></div><div className="resource-list">{data.trialBalance.lines.map((line) => <article className="resource-row" key={String(line.account_id)}><strong>{String(line.account_code)} · {String(line.currency)}</strong><span>{t.netDebit}: {String(line.net_debit_minor)}</span></article>)}{!data.trialBalance.lines.length && <p>{t.noLedgerRows}</p>}</div><div className="resource-list">{Object.entries(data.trialBalance.totals_by_currency).map(([currency, total]) => <article className="resource-row" key={currency}><strong>{currency}</strong><span>Dr {String(total.debits_minor)} / Cr {String(total.credits_minor)}</span></article>)}</div></section>
    </div>
  </Page>;
}

function Field(props: { label: string; name: string; required?: boolean; type?: string; min?: string; minLength?: number; autoComplete?: string; defaultValue?: string; value?: string; readOnly?: boolean; onChange?: (value: string) => void }) {
  return <label className="workspace-field"><span>{props.label}</span><input name={props.name} type={props.type ?? "text"} min={props.min} minLength={props.minLength} required={props.required} defaultValue={props.defaultValue} value={props.value} readOnly={props.readOnly} onChange={props.onChange ? (event) => props.onChange?.(event.target.value) : undefined} autoComplete={props.autoComplete ?? "off"} /></label>;
}

function displayTrackingNumbers(value: unknown, emptyLabel: string): string {
  return Array.isArray(value) && value.length ? value.map(String).join(", ") : emptyLabel;
}

function inventoryStatusLabel(labels: typeof copy.en, status: string): string {
  switch (status) {
    case "at_origin_station": return labels.inventoryAtOrigin;
    case "sorted": return labels.inventorySorted;
    case "at_destination_station": return labels.inventoryAtDestination;
    case "ready_for_collection": return labels.inventoryReady;
    default: return status;
  }
}
