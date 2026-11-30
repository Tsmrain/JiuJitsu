import { useState, useEffect, useRef } from 'react';
import { getTranslation } from '../i18n/translations';
import { API_BASE } from '../api/config';
import { compressImageToDataUrl } from '../utils/imageCompress';
import PendingPassesPanel from '../components/PendingPassesPanel';

const WEEK_DAYS_BY_LANG = {
  es: [
    { key: 'L', pill: 'Lun', full: 'Lunes' },
    { key: 'M', pill: 'Mar', full: 'Martes' },
    { key: 'X', pill: 'Mié', full: 'Miércoles' },
    { key: 'J', pill: 'Jue', full: 'Jueves' },
    { key: 'V', pill: 'Vie', full: 'Viernes' },
    { key: 'S', pill: 'Sáb', full: 'Sábado' },
    { key: 'D', pill: 'Dom', full: 'Domingo' },
  ],
  pt: [
    { key: 'L', pill: 'Seg', full: 'Segunda-feira' },
    { key: 'M', pill: 'Ter', full: 'Terça-feira' },
    { key: 'X', pill: 'Qua', full: 'Quarta-feira' },
    { key: 'J', pill: 'Qui', full: 'Quinta-feira' },
    { key: 'V', pill: 'Sex', full: 'Sexta-feira' },
    { key: 'S', pill: 'Sáb', full: 'Sábado' },
    { key: 'D', pill: 'Dom', full: 'Domingo' },
  ],
  en: [
    { key: 'L', pill: 'Mon', full: 'Monday' },
    { key: 'M', pill: 'Tue', full: 'Tuesday' },
    { key: 'X', pill: 'Wed', full: 'Wednesday' },
    { key: 'J', pill: 'Thu', full: 'Thursday' },
    { key: 'V', pill: 'Fri', full: 'Friday' },
    { key: 'S', pill: 'Sat', full: 'Saturday' },
    { key: 'D', pill: 'Sun', full: 'Sunday' },
  ],
};

function getWeekDays(idioma = 'es') {
  const lang = (idioma || 'es').toLowerCase().slice(0, 2);
  return WEEK_DAYS_BY_LANG[lang] || WEEK_DAYS_BY_LANG.es;
}

const ALL_DAY_KEYS = ['L', 'M', 'X', 'J', 'V', 'S', 'D'];

const CURRENCY_OPTIONS = ['Bs', 'USD', 'BRL', 'EUR'];

const DEFAULT_SCHEDULE_SLOTS = [
  { dias: ['L', 'M', 'X', 'J', 'V'], inicio: '19:30', fin: '21:00' },
];

const DEFAULT_PRICE_PLANS = [
  { moneda: 'Bs', monto: '350', unidad: 'mes' },
];

function formatDaySelection(dayKeys, idioma = 'es') {
  const lang = (idioma || 'es').toLowerCase().slice(0, 2);
  const weekDays = getWeekDays(lang);
  const ordered = ALL_DAY_KEYS.filter((k) => Array.isArray(dayKeys) && dayKeys.includes(k));

  const labels = {
    es: { custom: 'Personalizado', all: 'Todos los días', weekdays: 'Lun a Vie', monSat: 'Lun a Sáb', sat: 'Sábados', sun: 'Domingos' },
    pt: { custom: 'Personalizado', all: 'Todos os dias', weekdays: 'Seg a Sex', monSat: 'Seg a Sáb', sat: 'Sábados', sun: 'Domingos' },
    en: { custom: 'Custom', all: 'Every day', weekdays: 'Mon–Fri', monSat: 'Mon–Sat', sat: 'Saturdays', sun: 'Sundays' },
  }[lang] || { custom: 'Personalizado', all: 'Todos los días', weekdays: 'Lun a Vie', monSat: 'Lun a Sáb', sat: 'Sábados', sun: 'Domingos' };

  if (ordered.length === 0) return labels.custom;
  if (ordered.length === 7) return labels.all;
  if (ordered.join('') === 'LMXJV') return labels.weekdays;
  if (ordered.join('') === 'LMXJVS') return labels.monSat;
  if (ordered.join('') === 'S') return labels.sat;
  if (ordered.join('') === 'D') return labels.sun;
  return ordered
    .map((k) => weekDays.find((d) => d.key === k)?.pill || k)
    .join(' · ');
}

function parseDayText(dayRaw) {
  const text = (dayRaw || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  if (!text) return ['L', 'M', 'X', 'J', 'V'];
  if (text.includes('todos') || text.includes('every')) return [...ALL_DAY_KEYS];
  if (text.includes('lun a vie') || text.includes('lunes a viernes') || text.includes('seg a sex') || text.includes('mon–fri') || text.includes('mon to fri')) return ['L', 'M', 'X', 'J', 'V'];
  if (text.includes('lun a sab') || text.includes('lunes a sabado') || text.includes('seg a sab') || text.includes('mon–sat') || text.includes('mon to sat')) return ['L', 'M', 'X', 'J', 'V', 'S'];

  const found = [];
  if (/\b(lun|seg|mon)/.test(text)) found.push('L');
  if (/\b(mar|ter|tue)/.test(text)) found.push('M');
  if (/\b(mie|qua|wed)/.test(text)) found.push('X');
  if (/\b(jue|qui|thu)/.test(text)) found.push('J');
  if (/\b(vie|sex|fri)/.test(text)) found.push('V');
  if (/\b(sab|sat)/.test(text)) found.push('S');
  if (/\b(dom|sun)/.test(text)) found.push('D');
  return found.length > 0 ? found : ['L', 'M', 'X', 'J', 'V'];
}

function formatScheduleSlots(slots, idioma = 'es') {
  if (!Array.isArray(slots) || slots.length === 0) return '';
  return slots
    .filter((slot) => Array.isArray(slot.dias) && slot.dias.length > 0 && slot.inicio && slot.fin)
    .map((slot) => `${formatDaySelection(slot.dias, idioma)}: ${slot.inicio}–${slot.fin}`)
    .join('\n');
}

function normalizeTimeTo24h(rawHourStr, ampm) {
  const parts = rawHourStr.split(':');
  let h = parseInt(parts[0], 10);
  const m = (parts[1] || '00').padStart(2, '0');
  const mod = (ampm || '').toLowerCase();
  if (mod === 'pm' && h < 12) h += 12;
  if (mod === 'am' && h === 12) h = 0;
  return `${String(Math.min(Math.max(h, 0), 23)).padStart(2, '0')}:${m}`;
}

function parseScheduleSlots(rawText) {
  if (!rawText || typeof rawText !== 'string' || !rawText.trim()) return [];
  const parsed = [];
  const lines = rawText.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  for (const line of lines) {
    const colonIdx = line.indexOf(':');
    const dayRaw = colonIdx > 0 ? line.slice(0, colonIdx).trim() : 'Lun a Vie';
    const timesRaw = colonIdx > 0 ? line.slice(colonIdx + 1).trim() : line;
    const dias = parseDayText(dayRaw);
    const segments = timesRaw.split(/[·,]/).map((s) => s.trim()).filter(Boolean);

    let matchedLine = false;
    for (const seg of segments) {
      const segClean = seg.replace(/\([^)]+\)\s*$/, '').trim();
      const mRange = segClean.match(/(\d{1,2}(?::\d{2})?)\s*(am|pm)?\s*[–-]\s*(\d{1,2}(?::\d{2})?)\s*(am|pm)?/i);
      if (mRange) {
        parsed.push({
          dias,
          inicio: normalizeTimeTo24h(mRange[1], mRange[2] || mRange[4]),
          fin: normalizeTimeTo24h(mRange[3], mRange[4] || mRange[2]),
        });
        matchedLine = true;
      } else {
        const mSingle = segClean.match(/(\d{1,2}(?::\d{2})?)\s*(am|pm)/i);
        if (mSingle) {
          const inicio = normalizeTimeTo24h(mSingle[1], mSingle[2]);
          const [ih, im] = inicio.split(':').map(Number);
          const endTotal = Math.min(ih * 60 + im + 90, 23 * 60 + 59);
          const fin = `${String(Math.floor(endTotal / 60)).padStart(2, '0')}:${String(endTotal % 60).padStart(2, '0')}`;
          parsed.push({ dias, inicio, fin });
          matchedLine = true;
        }
      }
    }
    if (!matchedLine && timesRaw) {
      parsed.push({ dias, inicio: '19:30', fin: '21:00' });
    }
  }
  return parsed;
}

function formatPricePlans(plans, idioma = 'es') {
  if (!Array.isArray(plans) || plans.length === 0) return '';
  const lang = (idioma || 'es').toLowerCase().slice(0, 2);
  const unitSuffixMap = {
    es: { hora: 'hora', dia: 'día', semana: 'semana', mes: 'mes' },
    pt: { hora: 'hora', dia: 'dia', semana: 'semana', mes: 'mês' },
    en: { hora: 'hour', dia: 'day', semana: 'week', mes: 'month' },
  };
  const unitSuffix = unitSuffixMap[lang] || unitSuffixMap.es;
  return plans
    .filter((p) => String(p.monto || '').trim() !== '')
    .map((p) => {
      const currency = (p.moneda || 'Bs').trim();
      const amount = String(p.monto).trim();
      const unit = unitSuffix[p.unidad] || unitSuffix.mes;
      return `${currency} ${amount} / ${unit}`;
    })
    .join('\n');
}

function parsePricePlans(rawText) {
  if (!rawText || typeof rawText !== 'string' || !rawText.trim()) return [];
  const lines = rawText.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  const parsed = [];
  for (const line of lines) {
    const main = line.replace(/\([^)]+\)\s*$/, '').trim();
    const currMatch = main.match(/\b(Bs|USD|BRL|EUR)\b/i);
    const moneda = currMatch ? (currMatch[1].toLowerCase() === 'bs' ? 'Bs' : currMatch[1].toUpperCase()) : 'Bs';
    const numMatch = main.match(/(\d+(?:[.,]\d+)?)/);
    const monto = numMatch ? numMatch[1].replace(',', '.') : '350';
    const lower = main.toLowerCase();
    let unidad = 'mes';
    if (lower.includes('hora') || lower.includes('hour')) unidad = 'hora';
    else if (lower.includes('día') || lower.includes('dia') || lower.includes('day')) unidad = 'dia';
    else if (lower.includes('semana') || lower.includes('week')) unidad = 'semana';
    parsed.push({ moneda, monto, unidad });
  }
  return parsed;
}

// Función para extraer Latitud, Longitud, Nombre y Código de Plus Code desde cualquier URL de Google Maps o texto
function parseGoogleMapsUrl(input) {
  if (!input) return null;
  const str = input.trim();

  let placeName = null;
  let plusCode = null;

  // Extraer Plus Code si existe (ej. 6RW2+Q64, Santa Cruz de la Sierra)
  const plusMatch = str.match(/([2-9A-Z]{4,8}(?:\+|\%2[bB])[2-9A-Z]{2,4}(?:,\s*[^&/]+)?)/i);
  if (plusMatch) {
    try {
      plusCode = decodeURIComponent(plusMatch[1].replace(/\+/g, ' '));
    } catch (e) {
      plusCode = plusMatch[1];
    }
  }

  // Extraer el nombre del lugar del path /place/NOMBRE_DEL_LUGAR/
  const placeMatch = str.match(/\/place\/([^/@]+)/);
  if (placeMatch) {
    try {
      const decoded = decodeURIComponent(placeMatch[1].replace(/\+/g, ' '));
      // Si el decoded contiene un Plus Code (tiene signo + o código), guardarlo en plusCode y no como nombre comercial
      if (/[2-9A-Z]{4,8}\+[2-9A-Z]{2,4}/i.test(decoded)) {
        plusCode = decoded;
      } else {
        placeName = decoded;
      }
    } catch (e) {
      placeName = placeMatch[1].replace(/\+/g, ' ');
    }
  }

  // 1. PRIORIDAD MÁXIMA: Coordenadas exactas del PIN del lugar (!3dLatitud!4dLongitud)
  const pinMatch = str.match(/!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)/);
  if (pinMatch) {
    return { lat: parseFloat(pinMatch[1]), lng: parseFloat(pinMatch[2]), placeName, plusCode };
  }

  // 2. Coordenadas en parametros query q=lat,lng, query=lat,lng o ll=lat,lng
  const queryMatch = str.match(/(?:q|query|ll)=(-?\d+\.\d+),(-?\d+\.\d+)/);
  if (queryMatch) {
    return { lat: parseFloat(queryMatch[1]), lng: parseFloat(queryMatch[2]), placeName, plusCode };
  }

  // 3. Coordenadas del centro de la camara / encuadre visual (@lat,lng)
  const atMatch = str.match(/@(-?\d+\.\d+),(-?\d+\.\d+)/);
  if (atMatch) {
    return { lat: parseFloat(atMatch[1]), lng: parseFloat(atMatch[2]), placeName, plusCode };
  }

  // 4. Coordenadas brutas separadas por coma (Ej. "-17.7530773, -63.1993584")
  const plainMatch = str.match(/^(-?\d+(?:\.\d+)?)\s*,\s*(-?\d+(?:\.\d+)?)$/);
  if (plainMatch) {
    return { lat: parseFloat(plainMatch[1]), lng: parseFloat(plainMatch[2]), placeName, plusCode };
  }

  return null;
}

export default function AdminSucursales({ user, onClose, onImpersonate, idioma = 'es', branchCatalogTrigger = 0 }) {
  const t = (key) => getTranslation(idioma, key);
  const [activeTab, setActiveTab] = useState('sucursales'); // 'sucursales' | 'usuarios'
  
  // -- BRANCH STATES --
  const [sucursales, setSucursales] = useState([]);
  const [editingId, setEditingId] = useState(null); // null = Create Mode, UUID = Edit Mode
  const [errorSucursales, setErrorSucursales] = useState(null);
  
  // -- USER STATES --
  const [usuarios, setUsuarios] = useState([]);
  const [loadingUsuarios, setLoadingUsuarios] = useState(false);
  const [pendientesCount, setPendientesCount] = useState(0);
  const [pasesRefreshKey, setPasesRefreshKey] = useState(0);

  // -- PROFESSOR CRUD STATES --
  const [editingProfId, setEditingProfId] = useState(null);
  const [profNombre, setProfNombre] = useState('');
  const [profUsername, setProfUsername] = useState('');
  const [profEmail, setProfEmail] = useState('');
  const [profPassword, setProfPassword] = useState('');
  const [profSucursalesIds, setProfSucursalesIds] = useState([]);
  const [profIdioma, setProfIdioma] = useState('es');
  const [savingProf, setSavingProf] = useState(false);
  const [profFeedback, setProfFeedback] = useState(null);
  
  // Form fields
  const [nombre, setNombre] = useState('');
  const [pais, setPais] = useState('');
  const [ciudad, setCiudad] = useState('');
  const [direccion, setDireccion] = useState('');
  const [logoUrl, setLogoUrl] = useState('');
  const [latitud, setLatitud] = useState(-22.9711);
  const [longitud, setLongitud] = useState(-43.1822);
  const [googleMapsUrl, setGoogleMapsUrl] = useState('');
  const [scheduleSlots, setScheduleSlots] = useState(DEFAULT_SCHEDULE_SLOTS);
  const [pricePlans, setPricePlans] = useState(DEFAULT_PRICE_PLANS);

  const [loading, setLoading] = useState(false);
  const [mapsFeedback, setMapsFeedback] = useState('');

  const catalogSectionRef = useRef(null);
  const logoFileInputRef = useRef(null);
  const mapRef = useRef(null);
  const mapInstanceRef = useRef(null);
  const markerRef = useRef(null);

  // Smart reverse geocoding (OpenStreetMap + Plus Codes)
  const reverseGeocode = async (lat, lng, fallbackName = null, urlPlusCode = null) => {
    try {
      setMapsFeedback(' Loading address from location...');
      
      if (urlPlusCode) {
        setDireccion(urlPlusCode);
      }

      const res = await fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lng}&addressdetails=1`);
      if (res.ok) {
        const data = await res.json();
        if (data && data.address) {
          const addr = data.address;
          
          const road = addr.road || addr.pedestrian || addr.building || addr.amenity || '';
          const houseNumber = addr.house_number ? ` #${addr.house_number}` : '';
          const fullRoad = road ? `${road}${houseNumber}` : '';

          const city = addr.city || addr.town || addr.village || addr.municipality || addr.state || '';
          const country = addr.country || '';

          if (fullRoad && !urlPlusCode) {
            setDireccion(fullRoad);
          }
          if (city) setCiudad(city);
          if (country) setPais(country);
          if (fallbackName && !nombre) setNombre(fallbackName);

          setMapsFeedback(` Address loaded: ${city}, ${country}`);
          return;
        }
      }
    } catch (e) {
      console.error("Error obtaining reverse address:", e);
    }
    if (urlPlusCode) setDireccion(urlPlusCode);
    setMapsFeedback(` Coordinates extracted: (${lat}, ${lng})`);
  };

  // 1. Cargar datos del backend
  const fetchSucursales = async () => {
    setErrorSucursales(null);
    try {
      const res = await fetch(`${API_BASE}/api/v1/sucursales`);
      if (res.ok) {
        setSucursales(await res.json());
      } else {
        const errorMsg = "Error de conexión con el servidor. Revisa tu red.";
        setErrorSucursales(errorMsg);
        console.error("Failed to load branches:", res.status, res.statusText);
      }
    } catch (e) {
      console.error("Error loading branches:", e);
      const errorMsg = "Error de conexión con el servidor. Revisa tu red.";
      setErrorSucursales(errorMsg);
    }
  };

  const fetchUsuarios = async () => {
    setLoadingUsuarios(true);
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/usuarios`, {
        headers: { "Authorization": `Bearer ${user.token}` }
      });
      if (res.ok) setUsuarios(await res.json());
    } catch (e) {
      console.error("Error loading users:", e);
    } finally {
      setLoadingUsuarios(false);
    }
  };

  const fetchPendientesCount = async () => {
    if (user?.rol !== 'admin' || !user?.token) return;
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/alumnos/pendientes`, {
        headers: { "Authorization": `Bearer ${user.token}` }
      });
      if (res.ok) {
        const data = await res.json();
        setPendientesCount(Array.isArray(data) ? data.length : 0);
      }
    } catch (e) {
      console.error("Error loading pending passes count:", e);
    }
  };

  useEffect(() => {
    if (activeTab === 'sucursales') {
      fetchSucursales();
      fetchPendientesCount();
    }
    if (activeTab === 'pases') {
      setPasesRefreshKey((k) => k + 1);
    }
    if (activeTab === 'profesores') {
      fetchSucursales();
      fetchUsuarios();
    }
    if (activeTab === 'usuarios') fetchUsuarios();
  }, [activeTab]);

  useEffect(() => {
    if (profSucursalesIds.length === 0 && sucursales.length > 0) {
      setProfSucursalesIds([sucursales[0].id]);
    }
  }, [sucursales, profSucursalesIds.length]);

  useEffect(() => {
    if (branchCatalogTrigger > 0) {
      setActiveTab('sucursales');
      fetchSucursales();
      setTimeout(() => {
        if (user?.rol === 'admin' && catalogSectionRef.current) {
          catalogSectionRef.current.scrollIntoView({ behavior: 'smooth', block: 'start' });
        } else {
          window.scrollTo({ top: 0, behavior: 'smooth' });
        }
      }, 40);
    }
  }, [branchCatalogTrigger]);

  // 2. Inyección dinámica de Leaflet (OpenStreetMap 100% Gratis sin API Key)
  useEffect(() => {
    if (!document.getElementById('leaflet-css')) {
      const link = document.createElement('link');
      link.id = 'leaflet-css';
      link.rel = 'stylesheet';
      link.href = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.css';
      document.head.appendChild(link);
    }

    const loadLeafletScript = () => {
      if (window.L && mapRef.current && !mapInstanceRef.current) {
        initMap();
        return;
      }
      if (!document.getElementById('leaflet-js')) {
        const script = document.createElement('script');
        script.id = 'leaflet-js';
        script.src = 'https://unpkg.com/leaflet@1.9.4/dist/leaflet.js';
        script.onload = () => initMap();
        document.body.appendChild(script);
      }
    };

    const initMap = () => {
      if (!window.L || !mapRef.current || mapInstanceRef.current) return;

      const L = window.L;
      const map = L.map(mapRef.current).setView([latitud, longitud], 4);
      mapInstanceRef.current = map;

      L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors'
      }).addTo(map);

      const marker = L.marker([latitud, longitud], { draggable: true }).addTo(map);
      markerRef.current = marker;

      marker.on('dragend', function (e) {
        const coord = e.target.getLatLng();
        const newLat = parseFloat(coord.lat.toFixed(6));
        const newLng = parseFloat(coord.lng.toFixed(6));
        setLatitud(newLat);
        setLongitud(newLng);
        reverseGeocode(newLat, newLng);
      });

      map.on('click', function (e) {
        const coord = e.latlng;
        const newLat = parseFloat(coord.lat.toFixed(6));
        const newLng = parseFloat(coord.lng.toFixed(6));
        marker.setLatLng(coord);
        setLatitud(newLat);
        setLongitud(newLng);
        reverseGeocode(newLat, newLng);
      });
    };

    loadLeafletScript();

    return () => {
      if (mapInstanceRef.current) {
        mapInstanceRef.current.remove();
        mapInstanceRef.current = null;
      }
    };
  }, []);

  // Actualizar posición del mapa y marcador al modificar lat/lng programáticamente
  const updateMapPosition = (newLat, newLng) => {
    if (markerRef.current) {
      markerRef.current.setLatLng([newLat, newLng]);
    }
    if (mapInstanceRef.current) {
      mapInstanceRef.current.setView([newLat, newLng], 15);
    }
  };

  // Manejar pegado de enlace de Google Maps con Backend Scraping + Geocoding
  const handleGoogleMapsUrlChange = async (val) => {
    const rawTrimmed = (val || '').trim().replace(/^["']+|["']+$/g, '');
    const urlMatch = rawTrimmed.match(/https?:\/\/[^\s"'<>]+/i);
    const cleanInput = urlMatch ? urlMatch[0] : rawTrimmed;

    setGoogleMapsUrl(cleanInput);
    if (!cleanInput) {
      setMapsFeedback('');
      return;
    }

    setMapsFeedback('⏳ Analizando enlace de Google Maps...');

    try {
      // 1. Intentar analizar con el backend scraper / geocoder
      const res = await fetch(`${API_BASE}/api/v1/sucursales/parse-gmaps-link`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(user?.token ? { "Authorization": `Bearer ${user.token}` } : {}),
        },
        body: JSON.stringify({ url: cleanInput })
      });

      if (res.ok) {
        const data = await res.json();
        setLatitud(data.latitud);
        setLongitud(data.longitud);
        if (data.nombre) setNombre(data.nombre);
        if (data.direccion) setDireccion(data.direccion);
        if (data.ciudad) setCiudad(data.ciudad);
        if (data.pais) setPais(data.pais);

        updateMapPosition(data.latitud, data.longitud);
        if (!data.ciudad || !data.pais) {
          await reverseGeocode(data.latitud, data.longitud, data.nombre, data.direccion);
        } else {
          setMapsFeedback(`✅ ¡Ubicación obtenida con precisión! ${data.ciudad}, ${data.pais}`);
        }
        return;
      }
    } catch (e) {
      console.warn("Backend parser no disponible, usando fallback cliente:", e);
    }

    // 2. Fallback a parser cliente si falla la conexión o el backend
    const coords = parseGoogleMapsUrl(cleanInput);
    if (coords) {
      setLatitud(coords.lat);
      setLongitud(coords.lng);
      if (coords.placeName) setNombre(coords.placeName);
      if (coords.plusCode) setDireccion(coords.plusCode);
      updateMapPosition(coords.lat, coords.lng);
      reverseGeocode(coords.lat, coords.lng, coords.placeName, coords.plusCode);
    } else {
      setMapsFeedback('⚠️ No se detectó un enlace válido con coordenadas de Google Maps.');
    }
  };

  const handleLogoFileChange = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const compressed = await compressImageToDataUrl(file, {
        maxDimension: 512,
        preserveTransparency: true,
      });
      setLogoUrl(compressed);
    } catch (err) {
      alert(err?.message || "No se pudo procesar el logo seleccionado.");
    }
  };

  const handleAddScheduleSlot = () => {
    const nextSlot = scheduleSlots.length === 0
      ? { dias: ['L', 'M', 'X', 'J', 'V'], inicio: '19:30', fin: '21:00' }
      : scheduleSlots.some((s) => Array.isArray(s.dias) && s.dias.includes('S') && s.dias.length === 1)
        ? { dias: ['L', 'M', 'X', 'J', 'V'], inicio: '07:00', fin: '08:30' }
        : { dias: ['S'], inicio: '10:00', fin: '11:30' };
    setScheduleSlots((prev) => [...prev, nextSlot]);
  };

  const handleToggleScheduleDay = (slotIndex, dayKey) => {
    setScheduleSlots((prev) =>
      prev.map((slot, idx) => {
        if (idx !== slotIndex) return slot;
        const current = Array.isArray(slot.dias) ? slot.dias : [];
        const exists = current.includes(dayKey);
        const nextDays = exists
          ? current.filter((d) => d !== dayKey)
          : ALL_DAY_KEYS.filter((k) => k === dayKey || current.includes(k));
        return { ...slot, dias: nextDays.length > 0 ? nextDays : current };
      })
    );
  };

  const handleUpdateScheduleSlot = (index, field, value) => {
    setScheduleSlots((prev) =>
      prev.map((slot, idx) => {
        if (idx !== index) return slot;
        return { ...slot, [field]: value };
      })
    );
  };

  const handleRemoveScheduleSlot = (index) => {
    setScheduleSlots((prev) => prev.filter((_, idx) => idx !== index));
  };

  const handleAddPricePlan = () => {
    const fallbackUnit = pricePlans.length === 0
      ? 'mes'
      : pricePlans.some((p) => p.unidad === 'dia')
        ? 'semana'
        : 'dia';
    const defaultAmount = fallbackUnit === 'mes' ? '350' : fallbackUnit === 'semana' ? '100' : '40';
    setPricePlans((prev) => [
      ...prev,
      { moneda: 'Bs', monto: defaultAmount, unidad: fallbackUnit },
    ]);
  };

  const handleUpdatePricePlan = (index, field, value) => {
    setPricePlans((prev) =>
      prev.map((plan, idx) => (idx === index ? { ...plan, [field]: value } : plan))
    );
  };

  const handleRemovePricePlan = (index) => {
    setPricePlans((prev) => prev.filter((_, idx) => idx !== index));
  };

  // Reset form to creation mode
  const resetForm = () => {
    setEditingId(null);
    setNombre('');
    setPais('');
    setCiudad('');
    setDireccion('');
    setLogoUrl('');
    if (logoFileInputRef.current) logoFileInputRef.current.value = '';
    setLatitud(-22.9711);
    setLongitud(-43.1822);
    setGoogleMapsUrl('');
    setScheduleSlots(DEFAULT_SCHEDULE_SLOTS);
    setPricePlans(DEFAULT_PRICE_PLANS);
    setMapsFeedback('');
    updateMapPosition(-22.9711, -43.1822);
  };

  // Start editing existing branch
  const handleStartEdit = (sucursal) => {
    setEditingId(sucursal.id);
    setNombre(sucursal.nombre);
    setPais(sucursal.pais);
    setCiudad(sucursal.ciudad);
    setDireccion(sucursal.direccion || '');
    setLogoUrl(sucursal.logo_url || '');
    if (logoFileInputRef.current) logoFileInputRef.current.value = '';
    setLatitud(sucursal.latitud);
    setLongitud(sucursal.longitud);
    setGoogleMapsUrl(sucursal.google_maps_url || '');
    setScheduleSlots(parseScheduleSlots(sucursal.horarios));
    setPricePlans(parsePricePlans(sucursal.precios));
    setMapsFeedback('');
    updateMapPosition(sucursal.latitud, sucursal.longitud);
  };

  // Save (Create or Update)
  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!nombre || !pais || !ciudad) {
      alert("Please fill in the required fields.");
      return;
    }

    setLoading(true);
    const formattedHorarios = formatScheduleSlots(scheduleSlots, idioma);
    const formattedPrecios = formatPricePlans(pricePlans, idioma);
    const payload = {
      nombre: nombre.trim().slice(0, 100),
      pais: pais.trim().slice(0, 50),
      ciudad: ciudad.trim().slice(0, 50),
      direccion: direccion ? direccion.trim().slice(0, 200) || null : null,
      latitud,
      longitud,
      google_maps_url: googleMapsUrl.trim() || null,
      horarios: formattedHorarios || null,
      precios: formattedPrecios || null,
      logo_url: logoUrl.trim() || null,
    };
    const url = editingId 
      ? `${API_BASE}/api/v1/sucursales/${editingId}`
      : `${API_BASE}/api/v1/sucursales`;
    const method = editingId ? "PUT" : "POST";

    try {
      const res = await fetch(url, {
        method,
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${user.token}`
        },
        body: JSON.stringify(payload)
      });

      if (res.ok) {
        alert(editingId ? t('updateSuccess') : t('createSuccess'));
        resetForm();
        fetchSucursales();
      } else {
        const errData = await res.json().catch(() => ({}));
        alert(errData.detail || "Error processing branch.");
      }
    } catch (e) {
      console.error("Error saving branch:", e);
      alert(t('connectionError'));
    } finally {
      setLoading(false);
    }
  };

  // Delete Branch
  const handleDelete = async (sucursalId, sucursalNombre) => {
    if (!confirm(`${t('deleteConfirm')} "${sucursalNombre}"?`)) return;

    try {
      const res = await fetch(`${API_BASE}/api/v1/sucursales/${sucursalId}`, {
        method: "DELETE",
        headers: { "Authorization": `Bearer ${user.token}` }
      });

      if (res.ok) {
        alert(t('deleteSuccess'));
        if (editingId === sucursalId) resetForm();
        fetchSucursales();
      } else {
        alert("Could not delete branch.");
      }
    } catch (e) {
      console.error("Error deleting branch:", e);
      alert(t('connectionError'));
    }
  };

  const handleImpersonate = async (targetUserId) => {
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/impersonate/${targetUserId}`, {
        method: 'POST',
        headers: { "Authorization": `Bearer ${user.token}` }
      });
      if (res.ok) {
        const targetUser = await res.json();
        if (onImpersonate) onImpersonate(targetUser, user);
      } else {
        alert("Error attempting to impersonate user.");
      }
    } catch (e) {
      console.error("Error impersonating:", e);
      alert("Connection error to server.");
    }
  };

  const handleDeleteUser = async (targetUser) => {
    const label = targetUser.nombre_completo || targetUser.username || targetUser.email;
    if (!confirm(`${t('confirmDeleteUser')} "${label}"?`)) return;

    try {
      let res = await fetch(`${API_BASE}/api/v1/auth/usuarios/${targetUser.user_id}`, {
        method: 'DELETE',
        headers: { "Authorization": `Bearer ${user.token}` }
      });

      if (res.status === 409) {
        if (!confirm(t('confirmReassignUser'))) return;
        res = await fetch(`${API_BASE}/api/v1/auth/usuarios/${targetUser.user_id}?auto_reasignar=true`, {
          method: 'DELETE',
          headers: { "Authorization": `Bearer ${user.token}` }
        });
      }

      if (res.ok) {
        if (editingProfId === targetUser.user_id) resetProfForm();
        fetchUsuarios();
      } else {
        const errData = await res.json().catch(() => ({}));
        alert(errData.detail || t('errorDeletingUser'));
      }
    } catch (e) {
      console.error("Error deleting user:", e);
      alert(t('connectionError'));
    }
  };

  const handleToggleProfBranch = (branchId) => {
    setProfSucursalesIds((prev) => {
      if (prev.includes(branchId)) {
        return prev.length > 1 ? prev.filter((id) => id !== branchId) : prev;
      }
      return [...prev, branchId];
    });
  };

  const resetProfForm = () => {
    setEditingProfId(null);
    setProfNombre('');
    setProfUsername('');
    setProfEmail('');
    setProfPassword('');
    setProfSucursalesIds(sucursales[0]?.id ? [sucursales[0].id] : []);
    setProfIdioma('es');
    setProfFeedback(null);
  };

  const handleStartEditProf = (prof) => {
    setEditingProfId(prof.user_id);
    setProfNombre(prof.nombre_completo || '');
    setProfUsername(prof.username || '');
    setProfEmail(prof.email || '');
    setProfPassword('');
    const assigned = Array.isArray(prof.sucursales_ids) && prof.sucursales_ids.length > 0
      ? prof.sucursales_ids
      : (prof.sucursal_id ? [prof.sucursal_id] : (sucursales[0]?.id ? [sucursales[0].id] : []));
    setProfSucursalesIds(assigned);
    setProfIdioma((prof.idioma_preferido || 'es').toLowerCase());
    setProfFeedback(null);
    setActiveTab('profesores');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleProfSubmit = async (e) => {
    e.preventDefault();
    setProfFeedback(null);

    if (!profNombre.trim() || !profUsername.trim() || profSucursalesIds.length === 0) {
      setProfFeedback({ type: 'error', text: t('errorSavingInstructor') });
      return;
    }
    if (!editingProfId && (!profPassword || profPassword.trim().length < 6)) {
      setProfFeedback({ type: 'error', text: 'La contraseña debe tener al menos 6 caracteres.' });
      return;
    }

    setSavingProf(true);
    const payload = {
      nombre_completo: profNombre.trim(),
      username: profUsername.trim(),
      email: profEmail.trim() || undefined,
      sucursal_id: profSucursalesIds[0],
      sucursales_ids: profSucursalesIds,
      idioma_preferido: profIdioma,
    };
    if (profPassword && profPassword.trim() !== '') {
      payload.password = profPassword;
    }

    const url = editingProfId
      ? `${API_BASE}/api/v1/auth/profesores/${editingProfId}`
      : `${API_BASE}/api/v1/auth/profesores`;
    const method = editingProfId ? 'PUT' : 'POST';

    try {
      const res = await fetch(url, {
        method,
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${user.token}`
        },
        body: JSON.stringify(payload)
      });

      if (res.ok) {
        const msg = editingProfId ? t('instructorUpdatedSuccess') : t('instructorCreatedSuccess');
        resetProfForm();
        setProfFeedback({ type: 'ok', text: msg });
        fetchUsuarios();
      } else {
        const errData = await res.json().catch(() => ({}));
        setProfFeedback({ type: 'error', text: errData.detail || t('errorSavingInstructor') });
      }
    } catch (err) {
      console.error("Error saving instructor:", err);
      setProfFeedback({ type: 'error', text: t('connectionError') });
    } finally {
      setSavingProf(false);
    }
  };

  const handlePromoteStudent = async (student) => {
    const label = student.nombre_completo || student.username;
    if (!confirm(`¿Ascender a "${label}" al rol de Profesor?`)) return;
    try {
      const res = await fetch(`${API_BASE}/api/v1/auth/profesores/${student.user_id}`, {
        method: 'PUT',
        headers: {
          "Content-Type": "application/json",
          "Authorization": `Bearer ${user.token}`
        },
        body: JSON.stringify({ rol: 'profesor' })
      });
      if (res.ok) {
        fetchUsuarios();
      } else {
        const errData = await res.json().catch(() => ({}));
        alert(errData.detail || t('errorSavingInstructor'));
      }
    } catch (e) {
      console.error("Error promoting user:", e);
      alert(t('connectionError'));
    }
  };

  return (
    <div style={{ padding: '1rem 0.5rem', width: '100%', maxWidth: '100%', margin: '0 auto', color: 'white', boxSizing: 'border-box' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1.5rem', flexWrap: 'wrap', gap: '1rem' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: '1.75rem', color: 'var(--brand-red)' }}>
            {user?.rol === 'admin' ? t('globalAcademyManagement') : t('branchCatalog')}
          </h2>
        </div>
        <button 
          className="btn-primary" 
          onClick={onClose} 
          style={{ 
            padding: '0.75rem 1.6rem', 
            fontSize: '1rem', 
            fontWeight: 'bold', 
            borderRadius: '30px', 
            boxShadow: '0 0 20px rgba(208,17,24,0.7)', 
            display: 'inline-flex', 
            alignItems: 'center', 
            justifyContent: 'center',
            minHeight: '44px',
            gap: '0.5rem',
            cursor: 'pointer',
            transition: 'transform 0.2s ease, box-shadow 0.2s ease'
          }}
          onMouseEnter={e => e.currentTarget.style.transform = 'scale(1.05)'}
          onMouseLeave={e => e.currentTarget.style.transform = 'scale(1.0)'}
        >
          {t('startTraining')}
        </button>
      </div>

      <div style={{ display: 'flex', borderBottom: '1px solid rgba(255,255,255,0.1)', marginBottom: '1.5rem' }}>
        <button
          onClick={() => setActiveTab('sucursales')}
          style={{
            flex: 1, padding: '0.75rem', background: 'none', border: 'none',
            borderBottom: activeTab === 'sucursales' ? '3px solid var(--brand-red)' : '3px solid transparent',
            color: activeTab === 'sucursales' ? 'white' : 'var(--text-secondary)',
            fontWeight: 'bold', fontSize: '1rem', cursor: 'pointer'
          }}
        >
          {user?.rol === 'admin' ? t('branchManagement') : t('ourBranches')}
        </button>
        {user?.rol === 'admin' && (
          <button
            data-testid="admin-tab-pases-pendientes"
            onClick={() => setActiveTab('pases')}
            style={{
              flex: 1, padding: '0.75rem', background: 'none', border: 'none',
              borderBottom: activeTab === 'pases' ? '3px solid var(--brand-red)' : '3px solid transparent',
              color: activeTab === 'pases' ? 'white' : 'var(--text-secondary)',
              fontWeight: 'bold', fontSize: '1rem', cursor: 'pointer'
            }}
          >
            🥋 {t('pendingPassesTab')} ({pendientesCount})
          </button>
        )}
        {user?.rol === 'admin' && (
          <button
            onClick={() => setActiveTab('profesores')}
            style={{
              flex: 1, padding: '0.75rem', background: 'none', border: 'none',
              borderBottom: activeTab === 'profesores' ? '3px solid var(--brand-red)' : '3px solid transparent',
              color: activeTab === 'profesores' ? 'white' : 'var(--text-secondary)',
              fontWeight: 'bold', fontSize: '1rem', cursor: 'pointer'
            }}
          >
            {t('instructorsTab')}
          </button>
        )}
        {user?.rol === 'admin' && (
          <button
            onClick={() => setActiveTab('usuarios')}
            style={{
              flex: 1, padding: '0.75rem', background: 'none', border: 'none',
              borderBottom: activeTab === 'usuarios' ? '3px solid var(--brand-red)' : '3px solid transparent',
              color: activeTab === 'usuarios' ? 'white' : 'var(--text-secondary)',
              fontWeight: 'bold', fontSize: '1rem', cursor: 'pointer'
            }}
          >
            {t('usersTab')}
          </button>
        )}
      </div>

      <div style={{ display: activeTab === 'sucursales' ? 'block' : 'none' }}>
        {/* Branch registration/edit form */}
        {user?.rol === 'admin' && (
          <div className="glass-panel" style={{ padding: '1.5rem', borderRadius: '12px', width: '100%', boxSizing: 'border-box', marginBottom: '2rem' }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem' }}>
            <h3 style={{ margin: 0, fontSize: '1.1rem', color: 'white' }}>
              {editingId ? t('editBranch') : t('registerNewBranch')}
            </h3>
            {editingId && (
              <button 
                type="button" 
                onClick={resetForm}
                style={{ background: 'rgba(255,255,255,0.1)', border: 'none', color: 'white', padding: '0.3rem 0.6rem', borderRadius: '4px', fontSize: '0.75rem', cursor: 'pointer' }}
              >
                ✕ {t('close')}
              </button>
            )}
          </div>
          
          <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
            {/* Google Maps Link Parser */}
            <div style={{ background: 'rgba(255,255,255,0.03)', padding: '0.75rem', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.15)', boxSizing: 'border-box' }}>
              <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', color: '#4da6ff', marginBottom: '0.25rem' }}>
                {t('mapUrlHelper')}:
              </label>
              <input 
                type="text" 
                value={googleMapsUrl} 
                onChange={e => handleGoogleMapsUrlChange(e.target.value)}
                placeholder="Google Maps link (e.g. https://www.google.com/maps/...)"
                style={{ width: '100%', padding: '0.6rem', borderRadius: '6px', background: 'rgba(0,0,0,0.3)', border: '1px solid rgba(77,166,255,0.4)', color: 'white', fontSize: '0.8rem', boxSizing: 'border-box' }}
              />
              {mapsFeedback && (
                <div style={{ fontSize: '0.75rem', marginTop: '0.3rem', color: mapsFeedback.startsWith('⚠️') ? '#ff8787' : '#69db7c' }}>
                  {mapsFeedback}
                </div>
              )}
            </div>

            <div>
              <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.25rem' }}>
                {t('branchName')}
              </label>
              <input 
                type="text" required value={nombre} onChange={e => setNombre(e.target.value)}
                placeholder="e.g. Corpo e Mente - Downtown"
                style={{ width: '100%', padding: '0.6rem', borderRadius: '6px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))', gap: '0.5rem' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.25rem' }}>{t('country')}</label>
                <input 
                  type="text" required value={pais} onChange={e => setPais(e.target.value)}
                  placeholder="e.g. Bolivia"
                  style={{ width: '100%', padding: '0.6rem', borderRadius: '6px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
                />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.25rem' }}>{t('city')}</label>
                <input 
                  type="text" required value={ciudad} onChange={e => setCiudad(e.target.value)}
                  placeholder="e.g. Santa Cruz de la Sierra"
                  style={{ width: '100%', padding: '0.6rem', borderRadius: '6px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
                />
              </div>
            </div>

            {/* Logo del GYM (Opcional) */}
            <div style={{ background: 'rgba(255,255,255,0.03)', padding: '0.75rem', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.12)', boxSizing: 'border-box' }}>
              <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.45rem' }}>
                🥋 {t('gymLogoOptional')}
              </label>
              <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.6rem' }}>
                {logoUrl && (
                  <img
                    src={logoUrl}
                    alt="Logo GYM"
                    style={{
                      width: '46px',
                      height: '46px',
                      borderRadius: '10px',
                      objectFit: 'cover',
                      border: '1px solid rgba(255,255,255,0.25)',
                      background: 'rgba(0,0,0,0.4)'
                    }}
                  />
                )}
                <label
                  style={{
                    padding: '0.5rem 0.85rem',
                    borderRadius: '6px',
                    background: 'rgba(255,255,255,0.08)',
                    border: '1px solid rgba(255,255,255,0.2)',
                    color: 'white',
                    fontSize: '0.8rem',
                    cursor: 'pointer',
                    whiteSpace: 'nowrap',
                  }}
                >
                  📁 {t('gymLogoUpload')}
                  <input
                    ref={logoFileInputRef}
                    type="file"
                    accept="image/*"
                    onChange={handleLogoFileChange}
                    style={{ display: 'none' }}
                  />
                </label>
                <input
                  type="text"
                  value={logoUrl}
                  onChange={e => setLogoUrl(e.target.value)}
                  placeholder={t('gymLogoUrlPlaceholder')}
                  style={{ flex: 1, minWidth: '180px', padding: '0.55rem 0.65rem', borderRadius: '6px', background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', fontSize: '0.82rem', boxSizing: 'border-box' }}
                />
                {logoUrl && (
                  <button
                    type="button"
                    onClick={() => {
                      setLogoUrl('');
                      if (logoFileInputRef.current) logoFileInputRef.current.value = '';
                    }}
                    style={{
                      padding: '0.5rem 0.7rem',
                      borderRadius: '6px',
                      background: 'rgba(208,17,24,0.2)',
                      border: '1px solid rgba(208,17,24,0.6)',
                      color: '#ff8787',
                      fontSize: '0.78rem',
                      cursor: 'pointer',
                    }}
                  >
                    ✕ {t('gymLogoRemove')}
                  </button>
                )}
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '0.75rem' }}>
              {/* Horarios personalizables por academia */}
              <div style={{ background: 'rgba(255,255,255,0.03)', padding: '0.75rem', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.12)', boxSizing: 'border-box' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem', gap: '0.5rem' }}>
                  <label style={{ fontSize: '0.75rem', fontWeight: 'bold' }}>🕒 {t('branchSchedules')}</label>
                  <button
                    type="button"
                    onClick={handleAddScheduleSlot}
                    style={{
                      padding: '0.28rem 0.65rem',
                      borderRadius: '6px',
                      background: 'rgba(255, 212, 59, 0.16)',
                      border: '1px solid rgba(255, 212, 59, 0.45)',
                      color: '#ffd43b',
                      fontSize: '0.75rem',
                      fontWeight: 'bold',
                      cursor: 'pointer',
                    }}
                  >
                    {t('addScheduleSlot')}
                  </button>
                </div>

                {scheduleSlots.length === 0 ? (
                  <div style={{ fontSize: '0.78rem', color: 'rgba(255,255,255,0.55)', padding: '0.35rem 0' }}>
                    {t('noSchedulesSelected')}
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                    {scheduleSlots.map((slot, idx) => (
                      <div
                        key={idx}
                        style={{
                          display: 'flex',
                          flexDirection: 'column',
                          gap: '0.45rem',
                          background: 'rgba(0,0,0,0.28)',
                          padding: '0.55rem',
                          borderRadius: '6px',
                          border: '1px solid rgba(255,255,255,0.1)',
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.4rem', flexWrap: 'wrap' }}>
                          <div style={{ display: 'flex', gap: '0.25rem', flexWrap: 'wrap' }}>
                            {getWeekDays(idioma).map((day) => {
                              const active = Array.isArray(slot.dias) && slot.dias.includes(day.key);
                              return (
                                <button
                                  key={day.key}
                                  type="button"
                                  title={day.full}
                                  aria-label={day.full}
                                  aria-pressed={active}
                                  onClick={() => handleToggleScheduleDay(idx, day.key)}
                                  style={{
                                    minWidth: '34px',
                                    height: '28px',
                                    padding: '0 0.35rem',
                                    borderRadius: '6px',
                                    border: active ? '1px solid var(--brand-red)' : '1px solid rgba(255,255,255,0.18)',
                                    background: active ? 'rgba(208,17,24,0.35)' : 'rgba(255,255,255,0.04)',
                                    color: active ? 'white' : 'rgba(255,255,255,0.55)',
                                    fontSize: '0.72rem',
                                    fontWeight: 'bold',
                                    cursor: 'pointer',
                                  }}
                                >
                                  {day.pill}
                                </button>
                              );
                            })}
                          </div>
                          <button
                            type="button"
                            onClick={() => handleRemoveScheduleSlot(idx)}
                            title="Quitar horario"
                            style={{
                              padding: '0.25rem 0.5rem',
                              borderRadius: '5px',
                              background: 'rgba(208,17,24,0.2)',
                              border: '1px solid rgba(208,17,24,0.5)',
                              color: '#ff8787',
                              fontSize: '0.72rem',
                              cursor: 'pointer',
                            }}
                          >
                            ✕
                          </button>
                        </div>

                        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.35rem' }}>
                          <input
                            type="time"
                            aria-label={`${t('scheduleStart')} ${idx + 1}`}
                            value={slot.inicio}
                            onChange={(e) => handleUpdateScheduleSlot(idx, 'inicio', e.target.value)}
                            style={{ padding: '0.35rem 0.45rem', borderRadius: '5px', background: '#17191e', border: '1px solid rgba(255,255,255,0.2)', color: 'white', fontSize: '0.78rem', colorScheme: 'dark' }}
                          />
                          <span style={{ opacity: 0.7, fontSize: '0.8rem' }}>–</span>
                          <input
                            type="time"
                            aria-label={`${t('scheduleEnd')} ${idx + 1}`}
                            value={slot.fin}
                            onChange={(e) => handleUpdateScheduleSlot(idx, 'fin', e.target.value)}
                            style={{ padding: '0.35rem 0.45rem', borderRadius: '5px', background: '#17191e', border: '1px solid rgba(255,255,255,0.2)', color: 'white', fontSize: '0.78rem', colorScheme: 'dark' }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* Tarifas / Precios flexibles (por hora, día, semana o mes) */}
              <div style={{ background: 'rgba(255,255,255,0.03)', padding: '0.75rem', borderRadius: '8px', border: '1px solid rgba(255,255,255,0.12)', boxSizing: 'border-box' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem', gap: '0.5rem' }}>
                  <label style={{ fontSize: '0.75rem', fontWeight: 'bold' }}>💳 {t('branchPrices')}</label>
                  <button
                    type="button"
                    onClick={handleAddPricePlan}
                    style={{
                      padding: '0.28rem 0.65rem',
                      borderRadius: '6px',
                      background: 'rgba(74, 222, 128, 0.14)',
                      border: '1px solid rgba(74, 222, 128, 0.45)',
                      color: '#4ade80',
                      fontSize: '0.75rem',
                      fontWeight: 'bold',
                      cursor: 'pointer',
                    }}
                  >
                    {t('addPricePlan')}
                  </button>
                </div>

                {pricePlans.length === 0 ? (
                  <div style={{ fontSize: '0.78rem', color: 'rgba(255,255,255,0.55)', padding: '0.35rem 0' }}>
                    {t('noPricesSelected')}
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
                    {pricePlans.map((plan, idx) => (
                      <div
                        key={idx}
                        style={{
                          display: 'flex',
                          flexDirection: 'column',
                          gap: '0.35rem',
                          background: 'rgba(0,0,0,0.28)',
                          padding: '0.55rem',
                          borderRadius: '6px',
                          border: '1px solid rgba(255,255,255,0.1)',
                        }}
                      >
                        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '0.35rem' }}>
                          <select
                            aria-label={`Moneda ${idx + 1}`}
                            value={plan.moneda}
                            onChange={(e) => handleUpdatePricePlan(idx, 'moneda', e.target.value)}
                            style={{ padding: '0.38rem', borderRadius: '5px', background: '#17191e', border: '1px solid rgba(255,255,255,0.2)', color: 'white', fontSize: '0.78rem' }}
                          >
                            {CURRENCY_OPTIONS.map((c) => (
                              <option key={c} value={c}>{c}</option>
                            ))}
                          </select>
                          <input
                            type="number"
                            min="0"
                            step="any"
                            aria-label={`Monto ${idx + 1}`}
                            value={plan.monto}
                            onChange={(e) => handleUpdatePricePlan(idx, 'monto', e.target.value)}
                            placeholder="350"
                            style={{ width: '82px', padding: '0.38rem 0.45rem', borderRadius: '5px', background: '#17191e', border: '1px solid rgba(255,255,255,0.2)', color: 'white', fontSize: '0.8rem' }}
                          />
                          <select
                            aria-label={`Unidad ${idx + 1}`}
                            value={plan.unidad}
                            onChange={(e) => handleUpdatePricePlan(idx, 'unidad', e.target.value)}
                            style={{ flex: '1 1 105px', padding: '0.38rem', borderRadius: '5px', background: '#17191e', border: '1px solid rgba(255,255,255,0.2)', color: 'white', fontSize: '0.78rem' }}
                          >
                            <option value="hora">{t('unitHour')}</option>
                            <option value="dia">{t('unitDay')}</option>
                            <option value="semana">{t('unitWeek')}</option>
                            <option value="mes">{t('unitMonth')}</option>
                          </select>
                          <button
                            type="button"
                            onClick={() => handleRemovePricePlan(idx)}
                            title="Quitar tarifa"
                            style={{
                              padding: '0.25rem 0.5rem',
                              borderRadius: '5px',
                              background: 'rgba(208,17,24,0.2)',
                              border: '1px solid rgba(208,17,24,0.5)',
                              color: '#ff8787',
                              fontSize: '0.72rem',
                              cursor: 'pointer',
                            }}
                          >
                            ✕
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '0.5rem', background: 'rgba(208,17,24,0.1)', padding: '0.75rem', borderRadius: '8px', border: '1px solid rgba(208,17,24,0.3)', boxSizing: 'border-box' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', color: 'var(--brand-red)' }}>Latitud</label>
                <input type="text" readOnly value={latitud} style={{ width: '100%', background: 'transparent', border: 'none', color: 'white', fontWeight: 'bold', boxSizing: 'border-box' }} />
              </div>
              <div>
                <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', color: 'var(--brand-red)' }}>Longitud</label>
                <input type="text" readOnly value={longitud} style={{ width: '100%', background: 'transparent', border: 'none', color: 'white', fontWeight: 'bold', boxSizing: 'border-box' }} />
              </div>
            </div>

              <button type="submit" disabled={loading} className="btn-primary" style={{ marginTop: '0.5rem', padding: '0.75rem', width: '100%' }}>
                {loading ? t('processing') : (editingId ? t('updateBranch') : t('saveGlobalBranch'))}
              </button>
            </form>
          </div>
        )}

      {/* Registered Branches List with CRUD */}
      <div ref={catalogSectionRef} className="glass-panel" style={{ padding: '1.5rem', borderRadius: '12px', width: '100%', boxSizing: 'border-box' }}>
        <h3 style={{ margin: '0 0 1rem 0', fontSize: '1.1rem' }}>
          {user?.rol === 'admin' ? `${t('registeredBranches')} (${sucursales.length})` : `${t('exploreOurBranches')} (${sucursales.length})`}
        </h3>

        {errorSucursales && (
          <div style={{
            background: 'rgba(208, 17, 24, 0.2)',
            border: '1px solid var(--brand-red)',
            color: '#ff8787',
            padding: '0.85rem 1.25rem',
            borderRadius: '8px',
            marginBottom: '1rem',
            textAlign: 'center',
            fontWeight: 'bold',
            fontSize: '0.9rem'
          }}>
            ⚠️ {errorSucursales}
          </div>
        )}
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 280px), 1fr))', gap: '1rem' }}>
          {sucursales.map((s) => {
            const mapsHref = (s.google_maps_url && /^https?:\/\//i.test(s.google_maps_url.trim()))
              ? s.google_maps_url.trim()
              : `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(`${s.latitud},${s.longitud}`)}`;

            const handleOpenGoogleMaps = () => {
              window.open(mapsHref, '_blank', 'noopener,noreferrer');
            };

            return (
              <div 
                key={s.id}
                role="link"
                tabIndex={0}
                title={t('openInGoogleMaps')}
                onClick={handleOpenGoogleMaps}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    handleOpenGoogleMaps();
                  }
                }}
                style={{ 
                  background: editingId === s.id ? 'rgba(208,17,24,0.15)' : 'rgba(255,255,255,0.04)', 
                  padding: '1rem', borderRadius: '8px', 
                  border: editingId === s.id ? '2px solid var(--brand-red)' : '1px solid rgba(255,255,255,0.1)',
                  display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
                  boxSizing: 'border-box',
                  cursor: 'pointer',
                  transition: 'transform 0.18s ease, border-color 0.18s ease',
                }}
                onMouseEnter={(e) => {
                  if (editingId !== s.id) e.currentTarget.style.borderColor = 'rgba(208, 17, 24, 0.7)';
                  e.currentTarget.style.transform = 'translateY(-2px)';
                }}
                onMouseLeave={(e) => {
                  if (editingId !== s.id) e.currentTarget.style.borderColor = 'rgba(255,255,255,0.1)';
                  e.currentTarget.style.transform = 'translateY(0)';
                }}
              >
                <div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '0.35rem' }}>
                    {s.logo_url && (
                      <img
                        src={s.logo_url}
                        alt={`Logo ${s.nombre}`}
                        style={{
                          width: '44px',
                          height: '44px',
                          borderRadius: '10px',
                          objectFit: 'cover',
                          border: '1px solid rgba(255,255,255,0.2)',
                          background: 'rgba(0,0,0,0.4)',
                          flexShrink: 0,
                        }}
                      />
                    )}
                    <div>
                      <h4 style={{ margin: '0 0 0.15rem 0', color: 'var(--brand-red)' }}>{s.nombre}</h4>
                      <p style={{ margin: 0, fontSize: '0.85rem', opacity: 0.85 }}>{s.ciudad}, {s.pais}</p>
                    </div>
                  </div>
                  {s.direccion && <p style={{ margin: '0.2rem 0 0 0', fontSize: '0.8rem', opacity: 0.75 }}>{s.direccion}</p>}

                  {(s.horarios || s.precios) && (
                    <div style={{
                      marginTop: '0.75rem',
                      padding: '0.65rem 0.75rem',
                      borderRadius: '8px',
                      background: 'rgba(255, 255, 255, 0.04)',
                      border: '1px solid rgba(255, 255, 255, 0.09)',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '0.45rem',
                      fontSize: '0.82rem',
                    }}>
                      {s.horarios && (
                        <div>
                          <strong style={{ color: '#ffd43b' }}>🕒 {t('branchSchedules')}:</strong>
                          <div style={{ color: 'rgba(255,255,255,0.88)', whiteSpace: 'pre-line', marginTop: '0.15rem', lineHeight: 1.35 }}>
                            {s.horarios}
                          </div>
                        </div>
                      )}
                      {s.precios && (
                        <div>
                          <strong style={{ color: '#4ade80' }}>💳 {t('branchPrices')}:</strong>
                          <div style={{ color: 'rgba(255,255,255,0.9)', whiteSpace: 'pre-line', marginTop: '0.15rem', lineHeight: 1.35 }}>
                            {s.precios}
                          </div>
                        </div>
                      )}
                    </div>
                  )}

                  <div style={{ marginTop: '0.85rem', borderRadius: '8px', overflow: 'hidden', position: 'relative' }}>
                    <iframe 
                      title={`Mapa ${s.nombre}`}
                      width="100%" 
                      height="180" 
                      frameBorder="0" 
                      scrolling="no" 
                      marginHeight="0" 
                      marginWidth="0" 
                      src={`https://www.openstreetmap.org/export/embed.html?bbox=${s.longitud-0.005},${s.latitud-0.005},${s.longitud+0.005},${s.latitud+0.005}&layer=mapnik&marker=${s.latitud},${s.longitud}`} 
                      style={{ border: '1px solid rgba(255,255,255,0.1)', pointerEvents: 'none', display: 'block' }}
                    ></iframe>
                  </div>

                  <div style={{
                    marginTop: '0.55rem',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '0.35rem',
                    fontSize: '0.78rem',
                    fontWeight: 600,
                    color: '#4da6ff',
                  }}>
                    📍 {t('openInGoogleMaps')} ↗
                  </div>
                </div>

                {user?.rol === 'admin' && (
                  <div
                    onClick={(e) => e.stopPropagation()}
                    style={{ display: 'flex', gap: '0.5rem', marginTop: '0.85rem', borderTop: '1px solid rgba(255,255,255,0.1)', paddingTop: '0.75rem' }}
                  >
                    <button
                      type="button"
                      onClick={(e) => { e.stopPropagation(); handleStartEdit(s); }}
                      style={{ flex: 1, padding: '0.4rem', borderRadius: '6px', background: 'rgba(77,166,255,0.2)', border: '1px solid #4da6ff', color: '#4da6ff', fontSize: '0.8rem', cursor: 'pointer' }}
                    >
                      {t('editBranch')}
                    </button>
                    <button
                      type="button"
                      onClick={(e) => { e.stopPropagation(); handleDelete(s.id, s.nombre); }}
                      style={{ flex: 1, padding: '0.4rem', borderRadius: '6px', background: 'rgba(208,17,24,0.2)', border: '1px solid var(--brand-red)', color: '#ff6b6b', fontSize: '0.8rem', cursor: 'pointer' }}
                    >
                      {t('deleteConfirm')}
                    </button>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      </div>
      </div>

      {activeTab === 'pases' && user?.rol === 'admin' && (
        <div className="glass-panel" style={{ padding: '1.5rem', borderRadius: '12px', width: '100%', boxSizing: 'border-box' }}>
          <PendingPassesPanel
            user={user}
            idioma={idioma}
            refreshKey={pasesRefreshKey}
            onCountChange={setPendientesCount}
            onPassActivated={() => fetchUsuarios()}
          />
        </div>
      )}

      {activeTab === 'profesores' && user?.rol === 'admin' && (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem', width: '100%' }}>
          <div className="glass-panel" style={{ padding: '1.5rem', borderRadius: '12px', width: '100%', boxSizing: 'border-box' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', gap: '0.5rem', flexWrap: 'wrap' }}>
              <h3 style={{ margin: 0, fontSize: '1.15rem', color: 'white' }}>
                {editingProfId ? `✏️ ${t('editInstructor')}` : `➕ ${t('registerNewInstructor')}`}
              </h3>
              {editingProfId && (
                <button
                  type="button"
                  onClick={resetProfForm}
                  style={{ background: 'rgba(255,255,255,0.1)', border: 'none', color: 'white', padding: '0.45rem 0.85rem', borderRadius: '6px', fontSize: '0.85rem', cursor: 'pointer', minHeight: '36px' }}
                >
                  ✕ {t('cancelEdit')}
                </button>
              )}
            </div>

            {profFeedback && (
              <div style={{
                marginBottom: '1rem',
                padding: '0.75rem 1rem',
                borderRadius: '8px',
                fontSize: '0.9rem',
                background: profFeedback.type === 'ok' ? 'rgba(34, 197, 94, 0.14)' : 'rgba(239, 68, 68, 0.16)',
                border: profFeedback.type === 'ok' ? '1px solid rgba(34, 197, 94, 0.4)' : '1px solid rgba(239, 68, 68, 0.4)',
                color: profFeedback.type === 'ok' ? '#86efac' : '#fca5a5',
              }}>
                {profFeedback.text}
              </div>
            )}

            <form onSubmit={handleProfSubmit} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '0.9rem' }}>
              <div>
                <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.3rem' }}>{t('instructorName')}</label>
                <input
                  type="text"
                  required
                  value={profNombre}
                  onChange={e => setProfNombre(e.target.value)}
                  placeholder="Ej. Carlos Gracie Jr."
                  style={{ width: '100%', padding: '0.65rem', minHeight: '44px', borderRadius: '6px', background: 'rgba(255,255,255,0.06)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.3rem' }}>{t('instructorUsername')}</label>
                <input
                  type="text"
                  required
                  pattern="^[a-zA-Z0-9_]+$"
                  value={profUsername}
                  onChange={e => setProfUsername(e.target.value)}
                  placeholder="ej. carlos_bjj"
                  style={{ width: '100%', padding: '0.65rem', minHeight: '44px', borderRadius: '6px', background: 'rgba(255,255,255,0.06)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.3rem' }}>{t('instructorEmail')}</label>
                <input
                  type="email"
                  value={profEmail}
                  onChange={e => setProfEmail(e.target.value)}
                  placeholder="profesor@corpocmente.com"
                  style={{ width: '100%', padding: '0.65rem', minHeight: '44px', borderRadius: '6px', background: 'rgba(255,255,255,0.06)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
                />
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.3rem' }}>
                  {editingProfId ? t('passwordOptionalEdit') : t('instructorPassword')}
                </label>
                <input
                  type="password"
                  required={!editingProfId}
                  minLength={6}
                  value={profPassword}
                  onChange={e => setProfPassword(e.target.value)}
                  placeholder={editingProfId ? "••••••" : "Mínimo 6 caracteres"}
                  style={{ width: '100%', padding: '0.65rem', minHeight: '44px', borderRadius: '6px', background: 'rgba(255,255,255,0.06)', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
                />
              </div>

              <div style={{ gridColumn: '1 / -1' }}>
                <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.4rem' }}>
                  {t('assignedBranchesMulti')}
                </label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
                  {sucursales.map((s) => {
                    const checked = profSucursalesIds.includes(s.id);
                    return (
                      <label
                        key={s.id}
                        style={{
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: '0.45rem',
                          padding: '0.45rem 0.75rem',
                          borderRadius: '8px',
                          cursor: 'pointer',
                          fontSize: '0.82rem',
                          border: checked ? '1px solid var(--brand-red)' : '1px solid rgba(255,255,255,0.18)',
                          background: checked ? 'rgba(208,17,24,0.22)' : 'rgba(255,255,255,0.04)',
                          color: 'white',
                        }}
                      >
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => handleToggleProfBranch(s.id)}
                          style={{ accentColor: 'var(--brand-red)' }}
                        />
                        <span>{s.nombre} ({s.ciudad})</span>
                      </label>
                    );
                  })}
                </div>
              </div>

              <div>
                <label style={{ display: 'block', fontSize: '0.75rem', fontWeight: 'bold', marginBottom: '0.3rem' }}>{t('preferredLanguage')}</label>
                <select
                  value={profIdioma}
                  onChange={e => setProfIdioma(e.target.value)}
                  style={{ width: '100%', padding: '0.65rem', minHeight: '44px', borderRadius: '6px', background: '#18181b', border: '1px solid rgba(255,255,255,0.2)', color: 'white', boxSizing: 'border-box' }}
                >
                  <option value="es">Español (es)</option>
                  <option value="pt">Português (pt)</option>
                  <option value="en">English (en)</option>
                </select>
              </div>

              <div style={{ gridColumn: '1 / -1', display: 'flex', gap: '0.75rem', marginTop: '0.25rem', flexWrap: 'wrap' }}>
                <button
                  type="submit"
                  disabled={savingProf}
                  className="btn-primary"
                  style={{ minHeight: '44px', padding: '0.65rem 1.4rem', fontWeight: 'bold', cursor: 'pointer' }}
                >
                  {savingProf ? '...' : (editingProfId ? `💾 ${t('saveChanges')}` : `➕ ${t('createInstructor')}`)}
                </button>
                {editingProfId && (
                  <button
                    type="button"
                    onClick={resetProfForm}
                    className="btn-secondary"
                    style={{ minHeight: '44px', padding: '0.65rem 1.2rem', cursor: 'pointer' }}
                  >
                    {t('cancelEdit')}
                  </button>
                )}
              </div>
            </form>
          </div>

          <div className="glass-panel" style={{ padding: '1.5rem', borderRadius: '12px', width: '100%', boxSizing: 'border-box' }}>
            {(() => {
              const profesoresList = usuarios.filter(u => u.rol === 'profesor');
              return (
                <>
                  <h3 style={{ margin: '0 0 1rem 0', fontSize: '1.1rem' }}>
                    {t('registeredInstructors')} ({profesoresList.length})
                  </h3>
                  {loadingUsuarios ? (
                    <p>{t('loadingStudents')}</p>
                  ) : profesoresList.length === 0 ? (
                    <p style={{ color: 'var(--text-secondary)' }}>{t('noInstructorsYet')}</p>
                  ) : (
                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: '1rem' }}>
                      {profesoresList.map(prof => (
                        <div key={prof.user_id} style={{
                          background: 'rgba(255,255,255,0.04)', padding: '1rem', borderRadius: '8px',
                          border: editingProfId === prof.user_id ? '1px solid var(--brand-red)' : '1px solid rgba(255,255,255,0.1)',
                          display: 'flex', flexDirection: 'column', gap: '0.45rem'
                        }}>
                          <div style={{ fontWeight: 'bold', fontSize: '1.1rem' }}>{prof.nombre_completo}</div>
                          <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>@{prof.username} · {prof.email}</div>
                          <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>
                            {t('branchAcademy')}:{' '}
                            <strong style={{ color: 'white' }}>
                              {Array.isArray(prof.sucursales_nombres) && prof.sucursales_nombres.length > 0
                                ? prof.sucursales_nombres.join(' · ')
                                : prof.sucursal_nombre}
                            </strong>
                          </div>
                          <div style={{ fontSize: '0.8rem', color: '#4da6ff' }}>
                            {t('preferredLanguage')}: {(prof.idioma_preferido || 'es').toUpperCase()}
                          </div>

                          <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.6rem', flexWrap: 'wrap' }}>
                            <button
                              onClick={() => handleStartEditProf(prof)}
                              className="btn-secondary"
                              style={{ padding: '0.5rem 0.75rem', fontSize: '0.82rem', minHeight: '40px', cursor: 'pointer' }}
                            >
                              ✏️ {t('edit')}
                            </button>
                            <button
                              onClick={() => handleImpersonate(prof.user_id)}
                              className="btn-primary"
                              style={{ flex: 1, padding: '0.5rem', fontSize: '0.82rem', minHeight: '40px', background: 'var(--brand-red)', border: 'none', cursor: 'pointer' }}
                            >
                              {t('impersonateInstructor')}
                            </button>
                            <button
                              onClick={() => handleDeleteUser(prof)}
                              className="btn-secondary"
                              style={{
                                padding: '0.5rem 0.75rem',
                                fontSize: '0.82rem',
                                minHeight: '40px',
                                background: 'rgba(239, 68, 68, 0.14)',
                                color: '#fca5a5',
                                border: '1px solid rgba(239, 68, 68, 0.35)',
                                cursor: 'pointer',
                              }}
                              title={t('deleteUser')}
                            >
                              🗑️ {t('deleteUser')}
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </>
              );
            })()}
          </div>
        </div>
      )}

      {activeTab === 'usuarios' && (
        <div className="glass-panel" style={{ padding: '1.5rem', borderRadius: '12px', width: '100%', boxSizing: 'border-box' }}>
          <h3 style={{ margin: '0 0 1rem 0', fontSize: '1.1rem' }}>{t('usersTab')} ({usuarios.length})</h3>
          {loadingUsuarios ? (
            <p>{t('loadingStudents')}</p>
          ) : (
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(300px, 1fr))', gap: '1rem' }}>
              {usuarios.map(u => (
                <div key={u.user_id} style={{
                  background: 'rgba(255,255,255,0.04)', padding: '1rem', borderRadius: '8px',
                  border: '1px solid rgba(255,255,255,0.1)', display: 'flex', flexDirection: 'column', gap: '0.5rem'
                }}>
                  <div style={{ fontWeight: 'bold', fontSize: '1.1rem' }}>{u.nombre_completo}</div>
                  <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)' }}>@{u.username}</div>
                  <div style={{ fontSize: '0.85rem' }}>
                    <span style={{ 
                      padding: '0.2rem 0.5rem', borderRadius: '4px', fontSize: '0.75rem', fontWeight: 'bold', textTransform: 'uppercase',
                      background: u.rol === 'admin' ? 'rgba(208,17,24,0.2)' : (u.rol === 'profesor' ? 'rgba(77,166,255,0.2)' : 'rgba(255,255,255,0.1)'),
                      color: u.rol === 'admin' ? '#ff6b6b' : (u.rol === 'profesor' ? '#4da6ff' : 'white')
                    }}>
                      {u.rol}
                    </span>
                  </div>
                  <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', marginTop: '0.5rem' }}>
                    {t('branchAcademy')}:{' '}
                    {u.rol === 'profesor' && Array.isArray(u.sucursales_nombres) && u.sucursales_nombres.length > 0
                      ? u.sucursales_nombres.join(' · ')
                      : u.sucursal_nombre}
                  </div>
                  
                  {u.rol !== 'admin' && (
                    <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.5rem', flexWrap: 'wrap' }}>
                      {u.rol === 'profesor' && (
                        <button
                          onClick={() => handleStartEditProf(u)}
                          className="btn-secondary"
                          style={{ padding: '0.5rem 0.75rem', fontSize: '0.8rem', cursor: 'pointer' }}
                        >
                          ✏️ {t('edit')}
                        </button>
                      )}
                      {u.rol === 'alumno' && (
                        <button
                          onClick={() => handlePromoteStudent(u)}
                          className="btn-secondary"
                          style={{ padding: '0.5rem 0.75rem', fontSize: '0.8rem', cursor: 'pointer' }}
                        >
                          ⬆️ {t('promoteToInstructor')}
                        </button>
                      )}
                      <button 
                        onClick={() => handleImpersonate(u.user_id)}
                        className="btn-primary"
                        style={{ flex: 1, padding: '0.5rem', fontSize: '0.8rem', background: 'var(--brand-red)', border: 'none' }}
                      >
                        {u.rol === 'profesor' ? t('impersonateInstructor') : t('impersonateStudent')}
                      </button>
                      {u.user_id !== user?.user_id && (
                        <button
                          onClick={() => handleDeleteUser(u)}
                          className="btn-secondary"
                          style={{
                            padding: '0.5rem 0.75rem',
                            fontSize: '0.8rem',
                            background: 'rgba(239, 68, 68, 0.14)',
                            color: '#fca5a5',
                            border: '1px solid rgba(239, 68, 68, 0.35)',
                          }}
                          title={t('deleteUser')}
                        >
                          🗑️ {t('deleteUser')}
                        </button>
                      )}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

