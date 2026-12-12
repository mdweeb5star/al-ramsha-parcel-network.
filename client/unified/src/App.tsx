import { useEffect, useState, type FormEvent } from "react";
import { readIdentity, signIn, type Identity } from "./api";
import { DriverWorkspace } from "./features/driver/DriverWorkspace";
import { OtherWorkspace } from "./features/workspaces/OtherWorkspaces";

type Language = "en" | "ar";

const copy = {
  en: {
    brand: "Al-Ramsha",
    subtitle: "Parcel Network",
    signIn: "Sign in",
    email: "Email address",
    password: "Password",
    forgotPassword: "Forgot password? Contact the manager",
    continue: "Continue",
    signingIn: "Signing in…",
    chooseWorkspace: "Choose a workspace",
    driver: "Driver",
    operations: "Operations",
    warehouse: "Warehouse",
    merchant: "Merchant",
    customer: "Customer",
    finance: "Finance",
    support: "Support",
    unavailable: "This workspace has not been added to this build yet.",
    signOut: "Sign out",
    back: "Workspaces",
    invalidCredentials: "The email or password is incorrect.",
    requestFailed: "Could not connect to Al-Ramsha. Check the API address and try again.",
    selectRole: "No workspace is assigned to this account. Contact an administrator.",
  },
  ar: {
    brand: "الرمشة",
    subtitle: "شبكة الطرود",
    signIn: "تسجيل الدخول",
    email: "البريد الإلكتروني",
    password: "كلمة المرور",
    forgotPassword: "نسيت كلمة المرور؟ تواصل مع المدير",
    continue: "متابعة",
    signingIn: "جارٍ تسجيل الدخول…",
    chooseWorkspace: "اختر مساحة العمل",
    driver: "السائق",
    operations: "العمليات",
    warehouse: "المستودع",
    merchant: "التاجر",
    customer: "العميل",
    finance: "المالية",
    support: "الدعم",
    unavailable: "مساحة العمل هذه غير متاحة في هذا الإصدار بعد.",
    signOut: "تسجيل الخروج",
    back: "مساحات العمل",
    invalidCredentials: "البريد الإلكتروني أو كلمة المرور غير صحيحة.",
    requestFailed: "تعذر الاتصال بالرمشة. تحقق من عنوان API ثم أعد المحاولة.",
    selectRole: "لا توجد مساحة عمل مرتبطة بهذا الحساب. تواصل مع المسؤول.",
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
};

export default function App() {
  const [language, setLanguage] = useState<Language>("en");
  const [token, setToken] = useState<string | null>(null);
  const [identity, setIdentity] = useState<Identity | null>(null);
  const [workspace, setWorkspace] = useState<string | null>(null);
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
    setError(null);
  }

  if (!token || !identity) {
    return (
      <LoginPage
        language={language}
        setLanguage={setLanguage}
        busy={busy}
        error={error}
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
          <button className="text-button" onClick={signOut}>{t.signOut}</button>
        </div>
      </header>

      {identity.workspaces.length === 0 ? (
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
  onSubmit,
}: {
  language: Language;
  setLanguage: (language: Language) => void;
  busy: boolean;
  error: string | null;
  onSubmit: (email: string, password: string) => Promise<void>;
}) {
  const t = copy[language];
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await onSubmit(email.trim(), password);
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
          <h2>{t.signIn}</h2>
          <form onSubmit={handleSubmit}>
            <label>
              <span>{t.email}</span>
              <input type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
            </label>
            <label>
              <span>{t.password}</span>
              <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
            </label>
            {error && <p className="form-error" role="alert">{error}</p>}
            <button className="primary-button" type="submit" disabled={busy}>
              {busy ? t.signingIn : t.continue}
              {!busy && <span aria-hidden="true">→</span>}
            </button>
          </form>
          <a
            className="text-button login-reset-link"
            href="mailto:mdweeb5star@gmail.com?subject=Al-Ramsha%20password%20reset%20request"
          >
            {t.forgotPassword}
          </a>
        </div>
        <footer className="login-footer">© Al-Ramsha Parcel Network</footer>
      </section>
    </main>
  );
}

function LanguageToggle({ language, setLanguage }: { language: Language; setLanguage: (language: Language) => void }) {
  return (
    <div className="language-toggle" aria-label="Language">
      <button aria-pressed={language === "en"} onClick={() => setLanguage("en")}>EN</button>
      <button aria-pressed={language === "ar"} onClick={() => setLanguage("ar")}>عربي</button>
    </div>
  );
}

