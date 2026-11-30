import { useState, useEffect } from 'react';
import { getTranslation } from '../i18n/translations';
import { API_BASE } from '../api/config';

export default function PendingPassesPanel({ user, idioma = 'es', refreshKey = 0, onPassActivated, onCountChange }) {
  const t = (key) => getTranslation(idioma, key);
  const [pendientes, setPendientes] = useState([]);
  const [loadingPendientes, setLoadingPendientes] = useState(false);
  const [activandoId, setActivandoId] = useState(null);
  const [activacionSuccess, setActivacionSuccess] = useState(null);
  const [passDurations, setPassDurations] = useState({});

  const fetchPendientes = async () => {
    if (!user?.token) return;
    setLoadingPendientes(true);
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/alumnos/pendientes`, {
        headers: { Authorization: `Bearer ${user.token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setPendientes(data);
        if (onCountChange) onCountChange(Array.isArray(data) ? data.length : 0);
      }
    } catch (e) {
      console.error('Error loading pending students:', e);
    } finally {
      setLoadingPendientes(false);
    }
  };

  useEffect(() => {
    fetchPendientes();
  }, [user?.user_id, refreshKey]);

  const getPassDuration = (alumnoId) => passDurations[alumnoId] || { cantidad: 1, unidad: 'mes' };

  const setPassDuration = (alumnoId, patch) => {
    setPassDurations((prev) => ({
      ...prev,
      [alumnoId]: { ...getPassDuration(alumnoId), ...patch },
    }));
  };

  const handleActivarPase = async (alumnoId, alumnoNombre) => {
    const duration = getPassDuration(alumnoId);
    const cantidad = Math.max(1, parseInt(duration.cantidad, 10) || 1);
    const unidad = duration.unidad || 'mes';

    setActivandoId(alumnoId);
    setActivacionSuccess(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/alumnos/${alumnoId}/activar`, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${user.token}`,
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          cantidad,
          unidad,
          ...(unidad === 'mes' ? { dias: cantidad * 30 } : {}),
        }),
      });
      if (res.ok) {
        const msg = `${t('passActivatedSuccess')} (${alumnoNombre || t('studentLabel') || 'Alumno'})`;
        setActivacionSuccess(msg);
        alert(msg);
        await fetchPendientes();
        if (onPassActivated) onPassActivated();
      } else {
        const errData = await res.json().catch(() => ({}));
        alert(errData.detail || t('errorActivatingPass') || 'Error activando pase.');
      }
    } catch (e) {
      console.error('Error activando pase:', e);
      alert(t('connectionError') || 'Error de conexión al activar pase.');
    } finally {
      setActivandoId(null);
    }
  };

  const scopeBadge = user?.rol === 'admin'
    ? `🌐 ${t('allBranches')}`
    : (user?.sucursal_nombre ? `📍 ${user.sucursal_nombre}` : null);

  return (
    <div>
      <div style={{ marginBottom: '1.5rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.4rem' }}>
          <h3 style={{ margin: 0, fontSize: '1.25rem', color: 'white', display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            🥋 {t('pendingPassesHeading')}
          </h3>
          {scopeBadge && (
            <span style={{
              fontSize: '0.78rem',
              padding: '0.25rem 0.65rem',
              borderRadius: '999px',
              background: 'rgba(255,255,255,0.08)',
              border: '1px solid rgba(255,255,255,0.16)',
              color: '#e5e7eb',
            }}>
              {scopeBadge}
            </span>
          )}
        </div>
        <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--text-secondary)' }}>
          {t('pendingPassesDesc')}
        </p>
      </div>

      {activacionSuccess && (
        <div style={{
          background: 'rgba(34, 197, 94, 0.15)',
          border: '1px solid #22c55e',
          color: '#4ade80',
          padding: '0.85rem 1.25rem',
          borderRadius: '8px',
          marginBottom: '1rem',
          fontWeight: 'bold',
          textAlign: 'center',
        }}>
          {activacionSuccess}
        </div>
      )}

      {loadingPendientes ? (
        <p>{t('loadingStudents')}</p>
      ) : pendientes.length === 0 ? (
        <div className="glass-panel" style={{ padding: '2.5rem 1.5rem', textAlign: 'center', borderRadius: '12px', color: 'var(--text-secondary)' }}>
          <p style={{ margin: 0, fontSize: '1.1rem' }}>🎉 {t('noPendingPasses')}</p>
        </div>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 320px), 1fr))', gap: '1.25rem' }}>
          {pendientes.map((alumno) => (
            <div
              key={alumno.id}
              className="glass-panel"
              style={{
                padding: '1.25rem',
                borderRadius: '12px',
                border: '1px solid rgba(255,255,255,0.12)',
                display: 'flex',
                flexDirection: 'column',
                justifyContent: 'space-between',
                gap: '1rem',
              }}
            >
              <div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.75rem' }}>
                  <div style={{
                    width: '46px',
                    height: '46px',
                    borderRadius: '50%',
                    background: 'var(--brand-red)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    fontWeight: 'bold',
                    fontSize: '1.2rem',
                    overflow: 'hidden',
                    flexShrink: 0,
                  }}>
                    {alumno.avatar_url ? (
                      <img src={alumno.avatar_url} alt={alumno.nombre_completo} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
                    ) : (
                      (alumno.nombre_completo ? alumno.nombre_completo[0].toUpperCase() : 'A')
                    )}
                  </div>
                  <div style={{ overflow: 'hidden' }}>
                    <h4 style={{ margin: 0, fontSize: '1.05rem', color: 'white', whiteSpace: 'nowrap', textOverflow: 'ellipsis', overflow: 'hidden' }}>
                      {alumno.nombre_completo}
                    </h4>
                    <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                      @{alumno.username} • 📍 {alumno.sucursal_nombre}
                    </span>
                  </div>
                </div>

                <div style={{
                  background: 'rgba(255,255,255,0.03)',
                  padding: '0.75rem',
                  borderRadius: '8px',
                  fontSize: '0.85rem',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '0.4rem',
                }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                    <span style={{ color: 'var(--text-secondary)' }}>{t('studentStatus')}:</span>
                    <span style={{
                      fontWeight: 'bold',
                      color: alumno.estado_suscripcion === 'activo' ? '#4ade80' : (alumno.estado_suscripcion === 'expirado' ? '#ff6b6b' : '#ffd43b'),
                    }}>
                      {alumno.estado_suscripcion === 'activo' ? t('activeStatus') : (alumno.estado_suscripcion === 'expirado' ? t('expiredStatus') : t('pendingStatus'))}
                    </span>
                  </div>
                  {alumno.fecha_registro && (
                    <div style={{ display: 'flex', justifyContent: 'space-between' }}>
                      <span style={{ color: 'var(--text-secondary)' }}>{t('registrationDate')}:</span>
                      <span>{new Date(alumno.fecha_registro).toLocaleDateString()}</span>
                    </div>
                  )}
                </div>
              </div>

              <div>
                <div style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.45rem',
                  marginBottom: '0.6rem',
                  background: 'rgba(255,255,255,0.03)',
                  padding: '0.45rem 0.6rem',
                  borderRadius: '8px',
                  border: '1px solid rgba(255,255,255,0.08)',
                }}>
                  <span style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', whiteSpace: 'nowrap' }}>
                    {t('passDurationLabel')}:
                  </span>
                  <input
                    type="number"
                    min="1"
                    max="365"
                    value={getPassDuration(alumno.id).cantidad}
                    onChange={(e) => setPassDuration(alumno.id, { cantidad: Math.max(1, parseInt(e.target.value, 10) || 1) })}
                    style={{
                      width: '60px',
                      padding: '0.35rem 0.45rem',
                      borderRadius: '6px',
                      background: '#17191e',
                      border: '1px solid rgba(255,255,255,0.2)',
                      color: 'white',
                      fontSize: '0.85rem',
                      textAlign: 'center',
                    }}
                  />
                  <select
                    value={getPassDuration(alumno.id).unidad}
                    onChange={(e) => setPassDuration(alumno.id, { unidad: e.target.value })}
                    style={{
                      flex: 1,
                      padding: '0.38rem 0.5rem',
                      borderRadius: '6px',
                      background: '#17191e',
                      border: '1px solid rgba(255,255,255,0.2)',
                      color: 'white',
                      fontSize: '0.85rem',
                    }}
                  >
                    <option value="mes">{t('unitMonth')}</option>
                    <option value="semana">{t('unitWeek')}</option>
                    <option value="dia">{t('unitDay')}</option>
                    <option value="hora">{t('unitHour')}</option>
                  </select>
                </div>

                <button
                  data-testid="btn-activar-pase"
                  type="button"
                  className="btn-primary"
                  disabled={activandoId === alumno.id}
                  onClick={() => handleActivarPase(alumno.id, alumno.nombre_completo)}
                  style={{
                    width: '100%',
                    minHeight: '44px',
                    padding: '0.75rem 1rem',
                    fontSize: '0.95rem',
                    fontWeight: 'bold',
                    borderRadius: '8px',
                    cursor: activandoId === alumno.id ? 'not-allowed' : 'pointer',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    gap: '0.5rem',
                    background: '#22c55e',
                    borderColor: '#22c55e',
                    color: 'white',
                    boxShadow: '0 0 15px rgba(34, 197, 94, 0.4)',
                  }}
                >
                  {activandoId === alumno.id
                    ? `⏳ ${t('activating') || 'Activando...'}`
                    : (getPassDuration(alumno.id).unidad === 'mes' && getPassDuration(alumno.id).cantidad === 1
                      ? t('activatePass30Days')
                      : `${t('activatePassBtn')} (${getPassDuration(alumno.id).cantidad} ${getPassDuration(alumno.id).unidad === 'dia' ? 'día(s)' : `${getPassDuration(alumno.id).unidad}(s)`})`)}
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
