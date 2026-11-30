import { useState, useEffect } from 'react';
import { getTranslation } from '../i18n/translations';
import { API_BASE } from '../api/config';

export default function LoginModal({ isOpen, user, onClose, onLoginSuccess, idioma = 'es' }) {
  const [tab, setTab] = useState('login'); // 'login' | 'signup'
  const t = (key) => getTranslation(idioma, key);

  // Login form state (sin credenciales hardcodeadas por seguridad)
  const [loginUserOrEmail, setLoginUserOrEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [showLoginPassword, setShowLoginPassword] = useState(false);

  // Signup form state (restringido estrictamente a alumno en registro público)
  const [signupEmail, setSignupEmail] = useState('');
  const [signupUsername, setSignupUsername] = useState('');
  const [signupPassword, setSignupPassword] = useState('');
  const [showSignupPassword, setShowSignupPassword] = useState(false);
  const [signupSucursalId, setSignupSucursalId] = useState('');

  const [sucursales, setSucursales] = useState([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const isInvalidUsernameFormat = signupUsername.length > 0 && !/^[a-zA-Z0-9_]+$/.test(signupUsername);

  const resetModalState = () => {
    setTab('login');
    setLoginUserOrEmail('');
    setLoginPassword('');
    setShowLoginPassword(false);
    setSignupEmail('');
    setSignupUsername('');
    setSignupPassword('');
    setShowSignupPassword(false);
    setErrorMsg('');
  };

  useEffect(() => {
    resetModalState();
    if (isOpen) {
      // Load branches for signup form (prefer branches that have >= 1 instructor)
      fetch(`${API_BASE}/api/v1/sucursales`)
        .then(res => res.json())
        .then(data => {
          if (Array.isArray(data)) {
            setSucursales(data);
            const firstAvailable = data.find(s => (s.profesores_count ?? 0) > 0);
            setSignupSucursalId(firstAvailable ? firstAvailable.id : '');
          }
        })
        .catch(err => console.error("Error loading branches:", err));
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const handleLoginSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg('');

    try {
      const response = await fetch(`${API_BASE}/api/v1/auth/login`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          username_or_email: loginUserOrEmail,
          password: loginPassword,
        }),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({ detail: t('incorrectCredentials') }));
        setErrorMsg(errData.detail || t('incorrectCredentials'));
        setLoading(false);
        return;
      }

      const userData = await response.json();
      // Respetar idioma_preferido del backend o idioma actual en localStorage (nunca forzar 'en')
      const targetIdioma = userData?.idioma_preferido || idioma || localStorage.getItem('app_idioma') || 'es';
      onLoginSuccess({
        ...userData,
        idioma_preferido: targetIdioma
      });
      resetModalState();
      onClose();
    } catch (err) {
      console.error("Error connecting to Auth API:", err);
      setErrorMsg(t('connectionError'));
      setLoading(false);
    } finally {
      setLoading(false);
    }
  };

  const selectedBranchObj = sucursales.find(s => s.id === signupSucursalId);
  const availableSignupBranches = sucursales.filter(s => (s.profesores_count ?? 0) > 0);
  const canSignupInSelectedBranch = Boolean(selectedBranchObj && (selectedBranchObj.profesores_count ?? 0) > 0);

  const handleSignupSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setErrorMsg('');

    if (isInvalidUsernameFormat) {
      setErrorMsg(t('usernameFormatError'));
      setLoading(false);
      return;
    }

    if (!canSignupInSelectedBranch) {
      setErrorMsg(t('branchWithoutInstructorsError'));
      setLoading(false);
      return;
    }

    try {
      const response = await fetch(`${API_BASE}/api/v1/auth/signup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          email: signupEmail.trim().toLowerCase(),
          username: signupUsername.trim(),
          password: signupPassword,
          rol: 'alumno',
          sucursal_id: signupSucursalId || null,
        }),
      });

      if (!response.ok) {
        const errData = await response.json().catch(() => ({ detail: t('errorRegistering') }));
        setErrorMsg(errData.detail || t('errorRegistering'));
        setLoading(false);
        return;
      }

      const userData = await response.json();
      const targetIdioma = userData?.idioma_preferido || idioma || localStorage.getItem('app_idioma') || 'es';
      onLoginSuccess({
        ...userData,
        idioma_preferido: targetIdioma
      });
      resetModalState();
      onClose();
    } catch (err) {
      console.error("Error registering account:", err);
      alert(err.message || t('errorRegistering'));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
      background: 'rgba(0, 0, 0, 0.85)', backdropFilter: 'blur(10px)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      zIndex: 1000, padding: '1rem', boxSizing: 'border-box'
    }}>
      <div className="glass-panel" style={{
        width: '100%', maxWidth: '440px', padding: '2rem', borderRadius: '16px',
        border: '1px solid rgba(208, 17, 24, 0.3)', position: 'relative',
        maxHeight: '90vh', overflowY: 'auto', boxSizing: 'border-box'
      }}>
        <button 
          onClick={onClose}
          style={{ position: 'absolute', top: '0.75rem', right: '0.75rem', width: '44px', height: '44px', background: 'none', border: 'none', color: 'white', fontSize: '1.25rem', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
          title={t('close')}
        >
          ✕
        </button>

        {/* Tabs header */}
        <div style={{ display: 'flex', borderBottom: '1px solid rgba(255,255,255,0.1)', marginBottom: '1.5rem' }}>
          <button
            type="button"
            data-testid="tab-login-btn"
            onClick={() => { setTab('login'); setErrorMsg(''); }}
            style={{
              flex: 1, padding: '0.75rem', background: 'none', border: 'none',
              borderBottom: tab === 'login' ? '3px solid var(--brand-red)' : '3px solid transparent',
              color: tab === 'login' ? 'white' : 'var(--text-secondary)',
              fontWeight: 'bold', fontSize: '1rem', cursor: 'pointer', minHeight: '44px'
            }}
          >
            {t('loginTab')}
          </button>
          <button
            type="button"
            data-testid="tab-signup-btn"
            onClick={() => { setTab('signup'); setErrorMsg(''); }}
            style={{
              flex: 1, padding: '0.75rem', background: 'none', border: 'none',
              borderBottom: tab === 'signup' ? '3px solid var(--brand-red)' : '3px solid transparent',
              color: tab === 'signup' ? 'white' : 'var(--text-secondary)',
              fontWeight: 'bold', fontSize: '1rem', cursor: 'pointer', minHeight: '44px'
            }}
          >
            {t('createStudentAccount')}
          </button>
        </div>

        {errorMsg && (
          <div style={{
            background: 'rgba(208, 17, 24, 0.2)', border: '1px solid var(--brand-red)',
            color: '#ff6b6b', padding: '0.75rem', borderRadius: '8px', fontSize: '0.85rem',
            marginBottom: '1rem', textAlign: 'center'
          }}>
             {errorMsg}
          </div>
        )}

        {/* Login Form */}
        {tab === 'login' && (
          <form onSubmit={handleLoginSubmit} autoComplete="off" style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
            <div>
              <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.3rem' }}>
                {t('usernameOrEmail')}
              </label>
              <input 
                type="text" required 
                name="corpocmente_login_user"
                autoComplete="off"
                data-testid="login-username-input"
                value={loginUserOrEmail} 
                onChange={e => setLoginUserOrEmail(e.target.value)}
                placeholder="admin or student@email.com"
                style={{ width: '100%', padding: '0.75rem', borderRadius: '8px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
              />
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.3rem' }}>
                {t('password')}
              </label>
              <div style={{ position: 'relative', display: 'flex', alignItems: 'center', width: '100%' }}>
                <input 
                  type={showLoginPassword ? "text" : "password"} 
                  required 
                  name="corpocmente_login_pass"
                  autoComplete="new-password"
                  data-testid="login-password-input"
                  value={loginPassword} 
                  onChange={e => setLoginPassword(e.target.value)}
                  placeholder="••••••••"
                  style={{ width: '100%', padding: '0.75rem 2.8rem 0.75rem 0.75rem', borderRadius: '8px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
                />
                <button
                  type="button"
                  data-testid="toggle-login-password-btn"
                  onClick={() => setShowLoginPassword(!showLoginPassword)}
                  aria-label={showLoginPassword ? "Ocultar contraseña" : "Mostrar contraseña"}
                  title={showLoginPassword ? "Ocultar contraseña" : "Mostrar contraseña"}
                  style={{
                    position: 'absolute',
                    right: '0.3rem',
                    background: 'transparent',
                    border: 'none',
                    cursor: 'pointer',
                    padding: '0.4rem',
                    minWidth: '44px',
                    minHeight: '44px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: 'rgba(255,255,255,0.7)',
                    outline: 'none'
                  }}
                >
                  {showLoginPassword ? (
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"></path>
                      <line x1="1" y1="1" x2="23" y2="23"></line>
                    </svg>
                  ) : (
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                      <circle cx="12" cy="12" r="3"></circle>
                    </svg>
                  )}
                </button>
              </div>
            </div>

            <button 
              type="submit" 
              disabled={loading}
              data-testid="login-submit-btn"
              className="btn btn-primary" style={{ marginTop: '0.5rem', width: '100%', padding: '0.85rem', minHeight: '44px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}
            >
              {loading ? t('signingIn') : t('signIn')}
            </button>
          </form>
        )}

        {/* Signup Form */}
        {tab === 'signup' && (
          <form onSubmit={handleSignupSubmit} autoComplete="off" style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
            <div>
              <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.2rem' }}>
                {t('emailAddress')}
              </label>
              <input 
                type="email"
                required
                name="corpocmente_signup_email"
                autoComplete="off"
                data-testid="signup-email-input"
                value={signupEmail}
                onChange={e => setSignupEmail(e.target.value)}
                placeholder="ejemplo@correo.com"
                style={{ width: '100%', padding: '0.65rem', borderRadius: '8px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '0.5rem' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.2rem' }}>
                  {t('usernameField')}
                </label>
                <input 
                  type="text" 
                  required 
                  pattern="[a-zA-Z0-9_]+"
                  data-testid="signup-username-input"
                  value={signupUsername} 
                  onChange={e => setSignupUsername(e.target.value)}
                  placeholder="lucas_jiujitsu"
                  style={{ 
                    width: '100%', 
                    padding: '0.65rem', 
                    borderRadius: '8px', 
                    background: 'rgba(255,255,255,0.05)', 
                    border: isInvalidUsernameFormat ? '1px solid #ff6b6b' : '1px solid rgba(255,255,255,0.2)', 
                    color: 'white',
                    boxSizing: 'border-box'
                  }}
                />
                {isInvalidUsernameFormat && (
                  <span data-testid="username-error-msg" style={{ display: 'block', fontSize: '0.75rem', color: '#ff6b6b', marginTop: '0.25rem' }}>
                    {t('usernameFormatError')}
                  </span>
                )}
              </div>
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.2rem' }}>
                {t('password')}
              </label>
              <div style={{ position: 'relative', display: 'flex', alignItems: 'center', width: '100%' }}>
                <input 
                  type={showSignupPassword ? "text" : "password"} 
                  required 
                  data-testid="signup-password-input"
                  value={signupPassword} 
                  onChange={e => setSignupPassword(e.target.value)}
                  placeholder="••••••••"
                  style={{ width: '100%', padding: '0.65rem 2.8rem 0.65rem 0.65rem', borderRadius: '8px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
                />
                <button
                  type="button"
                  data-testid="toggle-signup-password-btn"
                  onClick={() => setShowSignupPassword(!showSignupPassword)}
                  aria-label={showSignupPassword ? "Ocultar contraseña" : "Mostrar contraseña"}
                  title={showSignupPassword ? "Ocultar contraseña" : "Mostrar contraseña"}
                  style={{
                    position: 'absolute',
                    right: '0.3rem',
                    background: 'transparent',
                    border: 'none',
                    cursor: 'pointer',
                    padding: '0.4rem',
                    minWidth: '44px',
                    minHeight: '44px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    color: 'rgba(255,255,255,0.7)',
                    outline: 'none'
                  }}
                >
                  {showSignupPassword ? (
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"></path>
                      <line x1="1" y1="1" x2="23" y2="23"></line>
                    </svg>
                  ) : (
                    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                      <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"></path>
                      <circle cx="12" cy="12" r="3"></circle>
                    </svg>
                  )}
                </button>
              </div>
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '0.8rem', color: 'var(--text-secondary)', marginBottom: '0.2rem' }}>
                {t('branchAcademy')}
              </label>
              <select
                value={signupSucursalId}
                onChange={e => setSignupSucursalId(e.target.value)}
                required
                style={{ width: '100%', padding: '0.65rem', borderRadius: '8px', background: '#1e1e2d', border: '1px solid rgba(255,255,255,0.2)', color: 'white' }}
              >
                {availableSignupBranches.length === 0 && (
                  <option value="">{t('noBranchesWithInstructors')}</option>
                )}
                {sucursales.map(s => {
                  const hasProfs = (s.profesores_count ?? 0) > 0;
                  return (
                    <option key={s.id} value={s.id} disabled={!hasProfs}>
                      {s.nombre} ({s.ciudad}, {s.pais}){!hasProfs ? ` — ${t('noInstructorsLabel')}` : ''}
                    </option>
                  );
                })}
              </select>
              {availableSignupBranches.length === 0 && (
                <span style={{ display: 'block', fontSize: '0.75rem', color: '#ff8787', marginTop: '0.3rem' }}>
                  {t('branchWithoutInstructorsError')}
                </span>
              )}
            </div>

            <button 
              type="submit" 
              disabled={loading || isInvalidUsernameFormat || !canSignupInSelectedBranch}
              data-testid="signup-submit-btn"
              className="btn btn-primary" 
              style={{ 
                marginTop: '0.5rem', 
                width: '100%', 
                padding: '0.85rem', 
                minHeight: '44px', 
                display: 'flex', 
                alignItems: 'center', 
                justifyContent: 'center',
                opacity: (loading || isInvalidUsernameFormat || !canSignupInSelectedBranch) ? 0.6 : 1,
                cursor: (loading || isInvalidUsernameFormat || !canSignupInSelectedBranch) ? 'not-allowed' : 'pointer'
              }}
            >
              {loading ? t('creatingAccount') : t('createStudentAccount')}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
