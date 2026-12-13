import { useEffect, useState, type FormEvent } from "react";
import { changePassword, publicApiRequest, readIdentity, registerCustomerAccount, requestPasswordReset, resetPassword, signIn, verifyCustomerAccount, type Identity } from "./api";
import { DriverWorkspace } from "./features/driver/DriverWorkspace";
import { OtherWorkspace } from "./features/workspaces/OtherWorkspaces";

type Language = "en" | "ar";

const copy = {
  en: {
    brand: "Al-Ramsha",
    subtitle: "Parcel Network",
    signIn: "Sign in",
    trackParcel: "Track a parcel",
    trackingNumber: "Tracking number",
    findParcel: "Track parcel",
    backToLogin: "Back to sign in",
    trackingNotFound: "No parcel was found for that tracking number.",
    currentStatus: "Current status",
    statusHistory: "Status history",
    email: "Email address",
    loginIdentifier: "Email or phone number",
    password: "Password",
    forgotPassword: "Forgot password?",
    backToSignIn: "Back to sign in",
    resetRequestTitle: "Reset your password",
    resetRequestHelp: "Enter your registered email, or the phone number on your driver account. We’ll send a one-time reset link by email or SMS.",
    sendResetLink: "Send reset link",
    sendingResetLink: "Sending…",
    resetRequested: "If an account exists for that email or phone number, a reset message will be sent.",
    resetUnavailable: "Self-service password reset is not available yet. Please try again later.",
    resetRequestFailed: "Could not request a reset link. Check your connection and try again.",
    newPasswordTitle: "Choose a new password",
    newPassword: "New password (12 characters minimum)",
    confirmPassword: "Confirm new password",
    passwordsDoNotMatch: "The passwords do not match.",
    resetPassword: "Change password",
    resettingPassword: "Changing password…",
    resetSuccess: "Password changed. You can now sign in.",
    resetTokenInvalid: "This reset link is invalid or expired. Request a new one.",
    continue: "Continue",
    signingIn: "Signing in…",
    chooseWorkspace: "Choose a workspace",
    driver: "Driver",
    operations: "Operations",
    warehouse: "Warehouse",
    merchant: "Merchant",
    customer: "Customer",
    createCustomerAccount: "Create customer account",
    customerRegisterHelp: "Use the email address already registered on your Al-Ramsha customer contact. We will send a verification link before activating the account.",
    fullName: "Full name",
    register: "Request account",
    registrationRequested: "If this email matches an eligible customer record, a verification email will be sent.",
    registrationUnavailable: "Customer account registration is unavailable right now. Try again later.",
    registrationFailed: "Could not request customer account verification.",
    verifyCustomer: "Verify customer email",
    activateAccount: "Verify and activate account",
    accountVerified: "Email verified. You can now sign in.",
    accountVerificationInvalid: "This verification link is invalid or expired. Request a new link.",
    finance: "Finance",
    support: "Support",
    administration: "Administration",
    unavailable: "This workspace has not been added to this build yet.",
    signOut: "Sign out",
    back: "Workspaces",
    invalidCredentials: "The email/phone number or password is incorrect.",
    requestFailed: "Could not connect to Al-Ramsha. Check the API address and try again.",
    selectRole: "No workspace is assigned to this account. Contact an administrator.",
    changePassword: "Change password",
    currentPassword: "Current password",
    passwordChanged: "Password changed. Sign in again with your new password.",
    passwordChangeFailed: "Could not change the password. Check your current password and try again.",
    cancelPasswordChange: "Cancel",
  },
  ar: {
    brand: "الرمشة",
    subtitle: "شبكة الطرود",
    signIn: "تسجيل الدخول",
    trackParcel: "تتبع طرد",
    trackingNumber: "رقم التتبع",
    findParcel: "تتبع الطرد",
    backToLogin: "العودة إلى تسجيل الدخول",
    trackingNotFound: "لم يُعثر على طرد بهذا الرقم.",
    currentStatus: "الحالة الحالية",
    statusHistory: "سجل الحالات",
    email: "البريد الإلكتروني",
    loginIdentifier: "البريد الإلكتروني أو رقم الهاتف",
    password: "كلمة المرور",
    forgotPassword: "نسيت كلمة المرور؟",
    backToSignIn: "العودة إلى تسجيل الدخول",
    resetRequestTitle: "إعادة تعيين كلمة المرور",
    resetRequestHelp: "أدخل البريد الإلكتروني المسجل أو رقم الهاتف المرتبط بحساب السائق. سنرسل رابطاً لمرة واحدة عبر البريد أو رسالة نصية.",
    sendResetLink: "إرسال رابط إعادة التعيين",
    sendingResetLink: "جارٍ الإرسال…",
    resetRequested: "إذا كان هناك حساب بهذا البريد أو الرقم، فستُرسل رسالة إعادة التعيين.",
    resetUnavailable: "إعادة تعيين كلمة المرور ذاتياً غير متاحة حالياً. حاول لاحقاً.",
    resetRequestFailed: "تعذر طلب رابط إعادة التعيين. تحقق من الاتصال ثم أعد المحاولة.",
    newPasswordTitle: "اختر كلمة مرور جديدة",
    newPassword: "كلمة مرور جديدة (12 حرفاً على الأقل)",
    confirmPassword: "تأكيد كلمة المرور الجديدة",
    passwordsDoNotMatch: "كلمتا المرور غير متطابقتين.",
    resetPassword: "تغيير كلمة المرور",
    resettingPassword: "جارٍ تغيير كلمة المرور…",
    resetSuccess: "تم تغيير كلمة المرور. يمكنك تسجيل الدخول الآن.",
    resetTokenInvalid: "رابط إعادة التعيين غير صالح أو منتهي الصلاحية. اطلب رابطاً جديداً.",
    continue: "متابعة",
    signingIn: "جارٍ تسجيل الدخول…",
    chooseWorkspace: "اختر مساحة العمل",
    driver: "السائق",
    operations: "العمليات",
    warehouse: "المستودع",
    merchant: "التاجر",
    customer: "العميل",
    createCustomerAccount: "إنشاء حساب عميل",
    customerRegisterHelp: "استخدم البريد الإلكتروني المسجل مسبقاً في جهة اتصالك لدى الرمش. سنرسل رابط تأكيد قبل تفعيل الحساب.",
    fullName: "الاسم الكامل",
    register: "طلب إنشاء حساب",
    registrationRequested: "إذا كان البريد يطابق سجل عميل مؤهلاً، فستُرسل رسالة تأكيد.",
    registrationUnavailable: "تسجيل حساب العميل غير متاح حالياً. حاول لاحقاً.",
    registrationFailed: "تعذر طلب تأكيد حساب العميل.",
    verifyCustomer: "تأكيد بريد العميل",
    activateAccount: "تأكيد البريد وتفعيل الحساب",
    accountVerified: "تم تأكيد البريد. يمكنك تسجيل الدخول الآن.",
    accountVerificationInvalid: "رابط التأكيد غير صالح أو منتهي الصلاحية. اطلب رابطاً جديداً.",
    finance: "المالية",
    support: "الدعم",
    administration: "الإدارة",
    unavailable: "مساحة العمل هذه غير متاحة في هذا الإصدار بعد.",
    signOut: "تسجيل الخروج",
    back: "مساحات العمل",
    invalidCredentials: "البريد الإلكتروني أو رقم الهاتف أو كلمة المرور غير صحيحة.",
    requestFailed: "تعذر الاتصال بالرمشة. تحقق من عنوان API ثم أعد المحاولة.",
    selectRole: "لا توجد مساحة عمل مرتبطة بهذا الحساب. تواصل مع المسؤول.",
    changePassword: "تغيير كلمة المرور",
    currentPassword: "كلمة المرور الحالية",
    passwordChanged: "تم تغيير كلمة المرور. سجل الدخول مجدداً بكلمة المرور الجديدة.",
    passwordChangeFailed: "تعذر تغيير كلمة المرور. تحقق من كلمة المرور الحالية ثم حاول مجدداً.",
    cancelPasswordChange: "إلغاء",
  },
} satisfies Record<Language, Record<string, string>>;

const workspaceNames: Record<string, keyof typeof copy.en> = {
  driver: "driver",
  operations: "operations",
  warehouse: "warehouse",
  merchant: "merchant",
  customer: "customer",
  finance: "finance",
  support: "support",
  administration: "administration",
};

export default function App() {
  const [language, setLanguage] = useState<Language>("en");
  const [token, setToken] = useState<string | null>(null);
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [workspace, setWorkspace] = useState<string | null>(null);
  const [showPasswordChange, setShowPasswordChange] = useState(false);
  const [loginNotice, setLoginNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const t = copy[language];

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
  }, [language]);

  async function submitLogin(email: string, password: string) {
    setBusy(true);
    setError(null);
    setLoginNotice(null);
    try {
      const accessToken = await signIn(email, password);
      const user = await readIdentity(accessToken);
      setToken(accessToken);
      setIdentity(user);
      setWorkspace(user.workspaces.length === 1 ? user.workspaces[0] : null);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "request_failed";
      setError(message === "invalid_credentials" ? t.invalidCredentials : t.requestFailed);
    } finally {
      setBusy(false);
    }
  }

  function signOut() {
    setToken(null);
    setIdentity(null);
    setWorkspace(null);
    setShowPasswordChange(false);
    setError(null);
  }

  async function submitPasswordChange(currentPassword: string, newPassword: string) {
    if (!token) return;
    await changePassword(token, currentPassword, newPassword);
    setLoginNotice(t.passwordChanged);
    setShowPasswordChange(false);
    signOut();
  }

  if (!token || !identity) {
    return (
      <LoginPage
        language={language}
        setLanguage={setLanguage}
        busy={busy}
        error={error}
        notice={loginNotice}
        onSubmit={submitLogin}
      />
    );
  }

  return (
    <div className="app-frame">
      <header className="topbar">
        <div className="brand-lockup">
          <div className="brand-mark" aria-hidden="true">ر</div>
          <div>
            <strong>{t.brand}</strong>
            <span>{t.subtitle}</span>
          </div>
        </div>
        <div className="topbar-actions">
          <LanguageToggle language={language} setLanguage={setLanguage} />
          <button className="text-button" onClick={() => setShowPasswordChange(true)}>{t.changePassword}</button>
          <button className="text-button" onClick={signOut}>{t.signOut}</button>
        </div>
      </header>

      {showPasswordChange ? (
        <main className="content narrow">
          <PasswordChangeForm language={language} onSubmit={submitPasswordChange} onCancel={() => setShowPasswordChange(false)} />
        </main>
      ) : identity.workspaces.length === 0 ? (
        <main className="content narrow"><div className="notice-card">{t.selectRole}</div></main>
      ) : workspace === null ? (
        <main className="content">
          <div className="page-heading"><p className="eyebrow">{identity.full_name}</p><h1>{t.chooseWorkspace}</h1></div>
          <div className="workspace-grid">
            {identity.workspaces.map((key) => (
              <button className="workspace-card" key={key} onClick={() => setWorkspace(key)}>
                <span className="workspace-icon" aria-hidden="true">{key === "driver" ? "↗" : "◇"}</span>
                <strong>{t[workspaceNames[key] ?? "chooseWorkspace"]}</strong>
                <span className="workspace-arrow" aria-hidden="true">→</span>
              </button>
            ))}
          </div>
        </main>
      ) : workspace === "driver" ? (
        <main className="content">
          {identity.workspaces.length > 1 && <button className="back-button" onClick={() => setWorkspace(null)}>← {t.back}</button>}
          <DriverWorkspace token={token} language={language} />
        </main>
      ) : (
        <main className="content narrow">
          <button className="back-button" onClick={() => setWorkspace(null)}>← {t.back}</button>
          <OtherWorkspace workspace={workspace} token={token} identity={identity} language={language} />
        </main>
      )}
    </div>
  );
}

function LoginPage({
  language,
  setLanguage,
  busy,
  error,
  notice,
  onSubmit,
}: {
  language: Language;
  setLanguage: (language: Language) => void;
  busy: boolean;
  error: string | null;
  notice: string | null;
  onSubmit: (email: string, password: string) => Promise<void>;
}) {
  const t = copy[language];
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [resetToken, setResetToken] = useState(() => {
    return new URLSearchParams(window.location.hash.slice(1)).get("password-reset") ?? "";
  });
  const [customerVerificationToken] = useState(() => {
    return new URLSearchParams(window.location.hash.slice(1)).get("customer-verify") ?? "";
  });
  const [screen, setScreen] = useState<"login" | "request" | "reset" | "tracking" | "register" | "verify">(() => customerVerificationToken ? "verify" : resetToken ? "reset" : window.location.hash === "#track" ? "tracking" : "login");
  const [trackingNumber, setTrackingNumber] = useState("");
  const [tracking, setTracking] = useState<{ tracking_number: string; current_status: string; events: { status: string; recorded_at: string }[] } | null>(null);
  const [trackingError, setTrackingError] = useState<string | null>(null);
  const [resetBusy, setResetBusy] = useState(false);
  const [resetError, setResetError] = useState<string | null>(null);
  const [resetNotice, setResetNotice] = useState<string | null>(null);
  const [registrationName, setRegistrationName] = useState("");
  const [registrationEmail, setRegistrationEmail] = useState("");
  const [registrationPassword, setRegistrationPassword] = useState("");
  const [registrationPasswordConfirm, setRegistrationPasswordConfirm] = useState("");

  useEffect(() => {
    if (window.location.hash.includes("password-reset=") || window.location.hash.includes("customer-verify=")) {
      window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
    }
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await onSubmit(identifier.trim(), password);
  }

  async function handleResetRequest(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setResetBusy(true);
    setResetError(null);
    setResetNotice(null);
    try {
      await requestPasswordReset(identifier.trim());
      setResetNotice(t.resetRequested);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "request_failed";
      setResetError(
        message === "password_reset_unavailable" || message === "password_reset_sms_unavailable"
          ? t.resetUnavailable
          : t.resetRequestFailed,
      );
    } finally {
      setResetBusy(false);
    }
  }

  async function handlePasswordReset(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setResetError(null);
    setResetNotice(null);
    if (!resetToken) {
      setResetError(t.resetTokenInvalid);
      return;
    }
    if (newPassword !== confirmPassword) {
      setResetError(t.passwordsDoNotMatch);
      return;
    }
    setResetBusy(true);
    try {
      await resetPassword(resetToken, newPassword);
      setPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setResetToken("");
      setScreen("login");
      setResetNotice(t.resetSuccess);
    } catch {
      setResetError(t.resetTokenInvalid);
    } finally {
      setResetBusy(false);
    }
  }

  async function handleCustomerRegistration(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setResetError(null);
    setResetNotice(null);
    if (registrationPassword !== registrationPasswordConfirm) {
      setResetError(t.passwordsDoNotMatch);
      return;
    }
    setResetBusy(true);
    try {
      await registerCustomerAccount(
        registrationEmail.trim(),
        registrationName.trim(),
        registrationPassword,
      );
      setResetNotice(t.registrationRequested);
      setRegistrationPassword("");
      setRegistrationPasswordConfirm("");
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "request_failed";
      setResetError(message === "customer_registration_unavailable" ? t.registrationUnavailable : t.registrationFailed);
    } finally {
      setResetBusy(false);
    }
  }

  async function handleCustomerVerification() {
    setResetError(null);
    setResetBusy(true);
    try {
      await verifyCustomerAccount(customerVerificationToken);
      setScreen("login");
      setResetNotice(t.accountVerified);
    } catch {
      setResetError(t.accountVerificationInvalid);
    } finally {
      setResetBusy(false);
    }
  }

  async function handleTracking(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = trackingNumber.trim();
    setTracking(null);
    setTrackingError(null);
    try {
      setTracking(await publicApiRequest<{ tracking_number: string; current_status: string; events: { status: string; recorded_at: string }[] }>(`/public/tracking/${encodeURIComponent(value)}`));
      window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}#track`);
    } catch (cause) {
      const message = cause instanceof Error ? cause.message : "request_failed";
      setTrackingError(message === "tracking_number_not_found" ? t.trackingNotFound : t.requestFailed);
    }
  }

  function openTracking() {
    setTracking(null);
    setTrackingError(null);
    setScreen("tracking");
    window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}#track`);
  }

  function openResetRequest() {
    setResetError(null);
    setResetNotice(null);
    setScreen("request");
  }

  function backToLogin() {
    setResetError(null);
    setResetNotice(null);
    setResetToken("");
    setScreen("login");
    window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
  }

  return (
    <main className="login-layout">
      <section className="login-brand-panel">
        <div className="brand-mark large" aria-hidden="true">ر</div>
        <p className="eyebrow">{t.subtitle}</p>
        <h1>{t.brand}</h1>
        <div className="brand-rule" />
      </section>
      <section className="login-panel">
        <div className="login-topline"><LanguageToggle language={language} setLanguage={setLanguage} /></div>
        <div className="login-form-wrap">
          <p className="eyebrow">{t.brand}</p>
          <h2>{screen === "login" ? t.signIn : screen === "request" ? t.resetRequestTitle : screen === "reset" ? t.newPasswordTitle : screen === "register" ? t.createCustomerAccount : screen === "verify" ? t.verifyCustomer : t.trackParcel}</h2>
          {screen === "login" && <form onSubmit={handleSubmit}>
            <label>
              <span>{t.loginIdentifier}</span>
              <input type="text" autoComplete="username" required value={identifier} onChange={(e) => setIdentifier(e.target.value)} />
            </label>
            <label>
              <span>{t.password}</span>
              <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </label>
            {error && <p className="form-error" role="alert">{error}</p>}
            {notice && <p className="success-message" role="status">{notice}</p>}
            {resetNotice && <p className="success-message" role="status">{resetNotice}</p>}
            <button className="primary-button" type="submit" disabled={busy}>
              {busy ? t.signingIn : t.continue}
              {!busy && <span aria-hidden="true">→</span>}
            </button>
            <button className="text-button login-reset-link" type="button" onClick={openResetRequest}>{t.forgotPassword}</button>
            <button className="text-button login-reset-link" type="button" onClick={() => { setResetError(null); setResetNotice(null); setScreen("register"); }}>{t.createCustomerAccount}</button>
            <button className="text-button login-reset-link" type="button" onClick={openTracking}>{t.trackParcel}</button>
          </form>}
          {screen === "request" && <form onSubmit={(event) => void handleResetRequest(event)}>
            <p className="helper-copy">{t.resetRequestHelp}</p>
            <label>
              <span>{t.loginIdentifier}</span>
              <input type="text" autoComplete="username" required value={identifier} onChange={(e) => setIdentifier(e.target.value)} />
            </label>
            {resetError && <p className="form-error" role="alert">{resetError}</p>}
            {resetNotice && <p className="success-message" role="status">{resetNotice}</p>}
            <button className="primary-button" type="submit" disabled={resetBusy}>
              {resetBusy ? t.sendingResetLink : t.sendResetLink}
            </button>
            <button className="text-button login-reset-link" type="button" onClick={backToLogin}>{t.backToSignIn}</button>
          </form>}
          {screen === "reset" && <form onSubmit={(event) => void handlePasswordReset(event)}>
            <label>
              <span>{t.newPassword}</span>
              <input type="password" autoComplete="new-password" minLength={12} maxLength={128} required value={newPassword} onChange={(e) => setNewPassword(e.target.value)} />
            </label>
            <label>
              <span>{t.confirmPassword}</span>
              <input type="password" autoComplete="new-password" minLength={12} maxLength={128} required value={confirmPassword} onChange={(e) => setConfirmPassword(e.target.value)} />
            </label>
            {resetError && <p className="form-error" role="alert">{resetError}</p>}
            <button className="primary-button" type="submit" disabled={resetBusy}>
              {resetBusy ? t.resettingPassword : t.resetPassword}
            </button>
            <button className="text-button login-reset-link" type="button" onClick={backToLogin}>{t.backToSignIn}</button>
          </form>}
          {screen === "register" && <form onSubmit={(event) => void handleCustomerRegistration(event)}>
            <p className="helper-copy">{t.customerRegisterHelp}</p>
            <label><span>{t.fullName}</span><input autoComplete="name" required maxLength={160} value={registrationName} onChange={(event) => setRegistrationName(event.target.value)} /></label>
            <label><span>{t.email}</span><input type="email" autoComplete="email" required maxLength={320} value={registrationEmail} onChange={(event) => setRegistrationEmail(event.target.value)} /></label>
            <label><span>{t.newPassword}</span><input type="password" autoComplete="new-password" minLength={12} maxLength={128} required value={registrationPassword} onChange={(event) => setRegistrationPassword(event.target.value)} /></label>
            <label><span>{t.confirmPassword}</span><input type="password" autoComplete="new-password" minLength={12} maxLength={128} required value={registrationPasswordConfirm} onChange={(event) => setRegistrationPasswordConfirm(event.target.value)} /></label>
            {resetError && <p className="form-error" role="alert">{resetError}</p>}
            {resetNotice && <p className="success-message" role="status">{resetNotice}</p>}
            <button className="primary-button" type="submit" disabled={resetBusy}>{resetBusy ? t.sendingResetLink : t.register}</button>
            <button className="text-button login-reset-link" type="button" onClick={backToLogin}>{t.backToSignIn}</button>
          </form>}
          {screen === "verify" && <div>
            <p className="helper-copy">{t.customerRegisterHelp}</p>
            {resetError && <p className="form-error" role="alert">{resetError}</p>}
            <button className="primary-button" type="button" disabled={resetBusy || !customerVerificationToken} onClick={() => void handleCustomerVerification()}>{resetBusy ? t.sendingResetLink : t.activateAccount}</button>
            <button className="text-button login-reset-link" type="button" onClick={backToLogin}>{t.backToSignIn}</button>
          </div>}
          {screen === "tracking" && <>
            <form onSubmit={(event) => void handleTracking(event)}>
              <label><span>{t.trackingNumber}</span><input type="text" autoComplete="off" required value={trackingNumber} onChange={(event) => setTrackingNumber(event.target.value)} /></label>
              {trackingError && <p className="form-error" role="alert">{trackingError}</p>}
              <button className="primary-button" type="submit">{t.findParcel}</button>
            </form>
            {tracking && <section className="public-tracking-result" aria-live="polite">
              <h3>{t.currentStatus}: {tracking.current_status.replaceAll("_", " ")}</h3>
              <h4>{t.statusHistory}</h4>
              <ol>{tracking.events.map((item, index) => <li key={`${item.recorded_at}-${index}`}><strong>{item.status.replaceAll("_", " ")}</strong><time dateTime={item.recorded_at}>{new Date(item.recorded_at).toLocaleString(language === "ar" ? "ar" : "en")}</time></li>)}</ol>
            </section>}
            <button className="text-button login-reset-link" type="button" onClick={backToLogin}>{t.backToLogin}</button>
          </>}
        </div>
        <footer className="login-footer">© Al-Ramsha Parcel Network</footer>
      </section>
    </main>
  );
}

function PasswordChangeForm({
  language,
  onSubmit,
  onCancel,
}: {
  language: Language;
  onSubmit: (currentPassword: string, newPassword: string) => Promise<void>;
  onCancel: () => void;
}) {
  const t = copy[language];
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError(null);
    if (newPassword !== confirmPassword) {
      setError(t.passwordsDoNotMatch);
      return;
    }
    setBusy(true);
    try {
      await onSubmit(currentPassword, newPassword);
    } catch {
      setError(t.passwordChangeFailed);
    } finally {
      setBusy(false);
    }
  }
  return <section className="login-form-wrap account-password-panel">
    <p className="eyebrow">{t.brand}</p>
    <h2>{t.changePassword}</h2>
    <form onSubmit={(event) => void submit(event)}>
      <label><span>{t.currentPassword}</span><input type="password" autoComplete="current-password" required value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} /></label>
      <label><span>{t.newPassword}</span><input type="password" autoComplete="new-password" minLength={12} maxLength={128} required value={newPassword} onChange={(event) => setNewPassword(event.target.value)} /></label>
      <label><span>{t.confirmPassword}</span><input type="password" autoComplete="new-password" minLength={12} maxLength={128} required value={confirmPassword} onChange={(event) => setConfirmPassword(event.target.value)} /></label>
      {error && <p className="form-error" role="alert">{error}</p>}
      <button className="primary-button" type="submit" disabled={busy}>{busy ? t.resettingPassword : t.changePassword}</button>
      <button className="text-button login-reset-link" type="button" onClick={onCancel}>{t.cancelPasswordChange}</button>
    </form>
  </section>;
}

function LanguageToggle({ language, setLanguage }: { language: Language; setLanguage: (language: Language) => void }) {
  return (
    <div className="language-toggle" aria-label="Language">
      <button aria-pressed={language === "en"} onClick={() => setLanguage("en")}>EN</button>
      <button aria-pressed={language === "ar"} onClick={() => setLanguage("ar")}>عربي</button>
    </div>
  );
}

