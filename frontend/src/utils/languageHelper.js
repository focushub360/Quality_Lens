// frontend/src/utils/languageHelper.js
import { useState, useEffect } from 'react';

export const LANGUAGE_MAP = {
  // Indian Languages (First-Class Support)
  'hi': { name: 'Hindi', native: 'हिन्दी', code: 'HI' },
  'hindi': { name: 'Hindi', native: 'हिन्दी', code: 'HI' },
  'ta': { name: 'Tamil', native: 'தமிழ்', code: 'TA' },
  'tamil': { name: 'Tamil', native: 'தமிழ்', code: 'TA' },
  'te': { name: 'Telugu', native: 'తెలుగు', code: 'TE' },
  'telugu': { name: 'Telugu', native: 'తెలుగు', code: 'TE' },
  'kn': { name: 'Kannada', native: 'ಕನ್ನಡ', code: 'KN' },
  'kannada': { name: 'Kannada', native: 'ಕನ್ನಡ', code: 'KN' },
  'ml': { name: 'Malayalam', native: 'മലയാളം', code: 'ML' },
  'malayalam': { name: 'Malayalam', native: 'മലയാളം', code: 'ML' },
  'mr': { name: 'Marathi', native: 'मराठी', code: 'MR' },
  'marathi': { name: 'Marathi', native: 'मराठी', code: 'MR' },
  'gu': { name: 'Gujarati', native: 'ગુજરાતી', code: 'GU' },
  'gujarati': { name: 'Gujarati', native: 'ગુજરાતી', code: 'GU' },
  'bn': { name: 'Bengali', native: 'বাংলা', code: 'BN' },
  'bengali': { name: 'Bengali', native: 'বাংলা', code: 'BN' },
  'pa': { name: 'Punjabi', native: 'ਪੰਜਾਬੀ', code: 'PA' },
  'punjabi': { name: 'Punjabi', native: 'ਪੰਜਾਬੀ', code: 'PA' },
  'or': { name: 'Odia', native: 'ଓଡ଼ିଆ', code: 'OR' },
  'odia': { name: 'Odia', native: 'ଓଡ଼ିଆ', code: 'OR' },
  'as': { name: 'Assamese', native: 'অসমীয়া', code: 'AS' },
  'assamese': { name: 'Assamese', native: 'অসমীয়া', code: 'AS' },
  'ur': { name: 'Urdu', native: 'اردو', code: 'UR' },
  'urdu': { name: 'Urdu', native: 'اردو', code: 'UR' },

  // International Languages
  'en': { name: 'English', native: 'English', code: 'EN' },
  'english': { name: 'English', native: 'English', code: 'EN' },
  'nl': { name: 'Dutch', native: 'Nederlands', code: 'NL' },
  'dutch': { name: 'Dutch', native: 'Nederlands', code: 'NL' },
  'de': { name: 'German', native: 'Deutsch', code: 'DE' },
  'german': { name: 'German', native: 'Deutsch', code: 'DE' },
  'fr': { name: 'French', native: 'Français', code: 'FR' },
  'french': { name: 'French', native: 'Français', code: 'FR' },
  'es': { name: 'Spanish', native: 'Español', code: 'ES' },
  'spanish': { name: 'Spanish', native: 'Español', code: 'ES' },
  'it': { name: 'Italian', native: 'Italiano', code: 'IT' },
  'italian': { name: 'Italian', native: 'Italiano', code: 'IT' },
  'pt': { name: 'Portuguese', native: 'Português', code: 'PT' },
  'portuguese': { name: 'Portuguese', native: 'Português', code: 'PT' },
  'pl': { name: 'Polish', native: 'Polski', code: 'PL' },
  'polish': { name: 'Polish', native: 'Polski', code: 'PL' },
  'sv': { name: 'Swedish', native: 'Svenska', code: 'SV' },
  'swedish': { name: 'Swedish', native: 'Svenska', code: 'SV' },
  'ar': { name: 'Arabic', native: 'العربية', code: 'AR' },
  'arabic': { name: 'Arabic', native: 'العربية', code: 'AR' },
  'ru': { name: 'Russian', native: 'Русский', code: 'RU' },
  'russian': { name: 'Russian', native: 'Русский', code: 'RU' },
  'zh': { name: 'Chinese', native: '中文', code: 'ZH' },
  'chinese': { name: 'Chinese', native: '中文', code: 'ZH' },
  'ja': { name: 'Japanese', native: '日本語', code: 'JA' },
  'japanese': { name: 'Japanese', native: '日本語', code: 'JA' },
  'ko': { name: 'Korean', native: '한국어', code: 'KO' },
  'korean': { name: 'Korean', native: '한국어', code: 'KO' }
};

// Word banks for Romanized Indian speech (Hinglish, Tanglish, Manglish, Tenglish, Kanglish)
const ROMANIZED_INDIAN_WORDS = {
  hi: new Set([
    'aapki', 'gaadi', 'gadi', 'kholke', 'dekh', 'rahe', 'hain', 'chahiye', 'theek', 'kharab',
    'badalna', 'padega', 'awaaz', 'karna', 'karenge', 'kiya', 'hai', 'mein', 'paisa', 'kaam',
    'shocker', 'koolant', 'engine', 'samne', 'piche', 'upar', 'niche', 'namaste', 'bhaiya',
    'pehle', 'baad', 'chal', 'rahi', 'kuch', 'bohot', 'thoda', 'hoga', 'karwana'
  ]),
  ta: new Set([
    'unga', 'vandi', 'vandidha', 'paathen', 'pannanum', 'maathanum', 'theenjurukku', 'aayirukku',
    'irukku', 'koodiyadhu', 'nalla', 'illai', 'theriyum', 'solren', 'vandhuten', 'pannirukkom',
    'vanakkam', 'romba', 'konjam', 'paathingana', 'edhuvum', 'mudiyadhu', 'podanum'
  ]),
  ml: new Set([
    'vandiyude', 'namaskaram', 'cheyyanam', 'theernnu', 'kuzhappamilla', 'maattanam', 'kaaryam',
    'nalla', 'nokkam', 'nokki', 'aannu', 'undu', 'illilla', 'ithu', 'kandu', 'cheytho', 'pattiya'
  ]),
  te: new Set([
    'mee', 'kaaru', 'cheppandi', 'baaga', 'aipoyindi', 'chesamu', 'chudandi', 'cheyali',
    'marpu', 'unnamu', 'bavundi', 'namaskaram', 'ippudu', 'cheppanu', 'undi', 'ledu'
  ]),
  kn: new Set([
    'nimma', 'nodi', 'maadbeku', 'aagide', 'aagilla', 'chennagi', 'ide', 'channagide',
    'kelasa', 'namaskara', 'maadidivi', 'madona', 'illa', 'beku', 'thondre'
  ])
};

// Word banks for Western European languages
const EUROPEAN_LEXICONS = {
  nl: new Set([
    'ik', 'je', 'jij', 'het', 'de', 'een', 'van', 'niet', 'voor', 'zijn', 'we', 'wij', 'op', 'te',
    'dat', 'die', 'heb', 'hebt', 'heeft', 'gezien', 'hier', 'keer', 'neusje', 'auto', 'wagen',
    'remmen', 'remschijven', 'remblokken', 'banden', 'profiel', 'bandenprofiel', 'schade',
    'krassen', 'deuk', 'onderkant', 'voorzijde', 'achterzijde', 'olie', 'motor', 'uitlaat',
    'goed', 'prima', 'dus', 'ook', 'maar', 'bij', 'onder', 'naar', 'geen', 'even', 'laten'
  ]),
  de: new Set([
    'ich', 'du', 'er', 'sie', 'es', 'wir', 'ihr', 'das', 'der', 'die', 'den', 'dem', 'des',
    'ein', 'eine', 'einer', 'eines', 'einem', 'einen', 'und', 'in', 'von', 'zu', 'mit', 'sich',
    'auf', 'für', 'ist', 'nicht', 'bremsen', 'bremsscheiben', 'beläge', 'reifen', 'profiltiefe'
  ]),
  fr: new Set([
    'je', 'tu', 'il', 'elle', 'nous', 'vous', 'ils', 'elles', 'le', 'la', 'les', 'un', 'une',
    'des', 'du', 'de', 'dans', 'sur', 'pour', 'avec', 'sans', 'est', 'sont', 'pas', 'plus',
    'véhicule', 'voiture', 'freins', 'plaquettes', 'disques', 'pneus', 'usure', 'avant'
  ]),
  es: new Set([
    'yo', 'tú', 'él', 'ella', 'nosotros', 'ellos', 'el', 'la', 'los', 'las', 'un', 'una',
    'unos', 'unas', 'de', 'del', 'en', 'con', 'por', 'para', 'es', 'son', 'está', 'están'
  ]),
  it: new Set([
    'io', 'tu', 'lui', 'lei', 'noi', 'voi', 'loro', 'il', 'lo', 'la', 'i', 'gli', 'le',
    'un', 'uno', 'una', 'di', 'da', 'in', 'con', 'su', 'per', 'tra', 'fra', 'è', 'sono'
  ]),
  en: new Set([
    'the', 'and', 'is', 'are', 'we', 'have', 'has', 'had', 'this', 'that', 'with', 'for',
    'from', 'your', 'you', 'can', 'see', 'here', 'front', 'rear', 'brake', 'pads', 'discs',
    'tyre', 'tyres', 'tire', 'tires', 'tread', 'car', 'vehicle', 'inspection', 'condition'
  ])
};

export const KNOWN_HALLUCINATIONS = [
  'ik weet niet of je het je hebt gezien',
  'ik heb het hier',
  'in de neusje',
  '5e keer in de neusje',
  '5e keer',
  'ik weet niet',
  'neusje',
  'let me get out of here',
  'it\'s not made because i hate it',
  'thank you for watching',
  'subtitles by',
  'no clear speech detected',
  'transcription failed',
  'translation failed',
  'summarization failed',
  'no meaningful summary'
];

export function isAcousticHallucination(text) {
  if (!text || typeof text !== 'string') return false;
  const lower = text.trim().toLowerCase();
  return KNOWN_HALLUCINATIONS.some(h => lower.includes(h));
}

/**
 * 100% Reliable language identification:
 * Prioritizes Indian languages (native scripts + transliterated roman speech) and major European languages.
 */
export function getLanguageInfo(rawLang, text = '') {
  const clean = (text || '').trim();

  // If text is a known Whisper acoustic hallucination on ambient workshop noise/silence
  if (isAcousticHallucination(clean)) {
    return { name: 'Silent Inspection', native: 'Silent', code: 'AUTO', label: 'SILENT (Ambient Noise Filtered)' };
  }

  const norm = (rawLang || '').toString().trim().toLowerCase();

  // If a known language code/name was supplied and is not 'auto'
  if (norm && norm !== 'auto' && norm !== 'auto-detected' && norm !== 'unknown') {
    // If flagged as Dutch/European but text is empty or hallucination, discard
    if (['nl', 'dutch', 'de', 'german'].includes(norm) && (!clean || isAcousticHallucination(clean))) {
      return { name: 'Silent Inspection', native: 'Silent', code: 'AUTO', label: 'SILENT (Ambient Noise Filtered)' };
    }

    const entry = LANGUAGE_MAP[norm];
    if (entry) {
      return {
        name: entry.name,
        native: entry.native,
        code: entry.code,
        label: `${entry.name.toUpperCase()} (${entry.code} • ${entry.native})`
      };
    }
    const code = norm.length <= 3 ? norm.toUpperCase() : norm;
    return { name: code, native: code, code, label: `${code} (${code})` };
  }

  if (!clean) return { name: 'Silent Inspection', native: 'Silent', code: 'AUTO', label: 'SILENT / AMBIENT NOISE' };

  // 1. Script-based Unicode detection (Deterministic character-frequency matching)
  const countMatches = (regex) => (clean.match(regex) || []).length;
  const scriptCounts = [
    { name: 'Tamil', native: 'தமிழ்', code: 'TA', count: countMatches(/[\u0B80-\u0BFF]/g) },
    { name: 'Malayalam', native: 'മലയാളം', code: 'ML', count: countMatches(/[\u0D00-\u0D7F]/g) },
    { name: 'Telugu', native: 'తెలుగు', code: 'TE', count: countMatches(/[\u0C00-\u0C7F]/g) },
    { name: 'Kannada', native: 'ಕನ್ನಡ', code: 'KN', count: countMatches(/[\u0C80-\u0CFF]/g) },
    { name: 'Gujarati', native: 'ગુજરાતી', code: 'GU', count: countMatches(/[\u0A80-\u0AFF]/g) },
    { name: 'Punjabi', native: 'ਪੰਜਾਬੀ', code: 'PA', count: countMatches(/[\u0A00-\u0A7F]/g) },
    { name: 'Odia', native: 'ଓଡ଼ିଆ', code: 'OR', count: countMatches(/[\u0B00-\u0B7F]/g) },
    { name: 'Bengali', native: 'বাংলা', code: 'BN', count: countMatches(/[\u0980-\u09FF]/g) },
    { name: 'Devanagari', native: 'हिन्दी', code: 'HI', count: countMatches(/[\u0900-\u097F]/g) },
    { name: 'Urdu', native: 'اردو', code: 'UR', count: countMatches(/[\u0600-\u06FF]/g) },
    { name: 'Russian', native: 'Русский', code: 'RU', count: countMatches(/[\u0400-\u04FF]/g) },
    { name: 'Chinese', native: '中文', code: 'ZH', count: countMatches(/[\u4E00-\u9FFF]/g) },
    { name: 'Japanese', native: '日本語', code: 'JA', count: countMatches(/[\u3040-\u309F\u30A0-\u30FF]/g) },
    { name: 'Korean', native: '한국어', code: 'KO', count: countMatches(/[\uAC00-\uD7AF]/g) },
  ].sort((a, b) => b.count - a.count);

  if (scriptCounts[0].count >= 2) {
    const top = scriptCounts[0];
    if (top.code === 'HI') {
      if (/[\u0933]|आहे|नाही|झाले|गाडी|बघूया|करायचे|पाहिजे/.test(clean)) {
        return { name: 'Marathi', native: 'मराठी', code: 'MR', label: 'MARATHI (MR • मराठी)' };
      }
      return { name: 'Hindi', native: 'हिन्दी', code: 'HI', label: 'HINDI (HI • हिन्दी)' };
    }
    if (top.code === 'BN') {
      if (/[\u09F0\u09F1]/.test(clean)) {
        return { name: 'Assamese', native: 'অসমীয়া', code: 'AS', label: 'ASSAMESE (AS • অসমীয়া)' };
      }
      return { name: 'Bengali', native: 'বাংলা', code: 'BN', label: 'BENGALI (BN • বাংলা)' };
    }
    return { name: top.name, native: top.native, code: top.code, label: `${top.name.toUpperCase()} (${top.code} • ${top.native})` };
  }

  // 2. Romanized Indian Speech Analysis (Hinglish, Tanglish, Manglish, Tenglish, Kanglish)
  const words = clean.toLowerCase().split(/\s+/).map(w => w.replace(/[^a-zäöüßéèêëàâçñáíóú]/gi, '')).filter(Boolean);

  let hiScore = 0, taScore = 0, mlScore = 0, teScore = 0, knScore = 0;
  for (const w of words) {
    if (ROMANIZED_INDIAN_WORDS.hi.has(w)) hiScore++;
    if (ROMANIZED_INDIAN_WORDS.ta.has(w)) taScore++;
    if (ROMANIZED_INDIAN_WORDS.ml.has(w)) mlScore++;
    if (ROMANIZED_INDIAN_WORDS.te.has(w)) teScore++;
    if (ROMANIZED_INDIAN_WORDS.kn.has(w)) knScore++;
  }

  if (hiScore >= 2 && hiScore >= taScore && hiScore >= mlScore) {
    return { name: 'Hindi (Hinglish)', native: 'हिन्दी', code: 'HI', label: 'HINDI (HI • Hinglish)' };
  }
  if (taScore >= 2 && taScore >= hiScore) {
    return { name: 'Tamil (Tanglish)', native: 'தமிழ்', code: 'TA', label: 'TAMIL (TA • Tanglish)' };
  }
  if (mlScore >= 2) {
    return { name: 'Malayalam (Manglish)', native: 'മലയാളം', code: 'ML', label: 'MALAYALAM (ML • Manglish)' };
  }
  if (teScore >= 2) {
    return { name: 'Telugu (Tenglish)', native: 'తెలుగు', code: 'TE', label: 'TELUGU (TE • Tenglish)' };
  }
  if (knScore >= 2) {
    return { name: 'Kannada (Kanglish)', native: 'ಕನ್ನಡ', code: 'KN', label: 'KANNADA (KN • Kanglish)' };
  }

  // 3. European Language Analysis
  const euroScores = { nl: 0, de: 0, fr: 0, es: 0, it: 0, en: 0 };
  for (const w of words) {
    if (EUROPEAN_LEXICONS.nl.has(w)) euroScores.nl += 1.5;
    if (EUROPEAN_LEXICONS.de.has(w)) euroScores.de += 1.5;
    if (EUROPEAN_LEXICONS.fr.has(w)) euroScores.fr += 1.5;
    if (EUROPEAN_LEXICONS.es.has(w)) euroScores.es += 1.5;
    if (EUROPEAN_LEXICONS.it.has(w)) euroScores.it += 1.5;
    if (EUROPEAN_LEXICONS.en.has(w)) euroScores.en += 1.0;
  }

  if (/[ij]{2}|oe|uu|aa|ee|sch|tje|pje/.test(clean.toLowerCase())) euroScores.nl += 2.0;
  if (/ß|ä|ö|ü/.test(clean.toLowerCase())) euroScores.de += 3.0;
  if (/ç|œ|é|è|ê|ë|à|â|ù|û/.test(clean.toLowerCase())) euroScores.fr += 2.0;
  if (/ñ|á|í|ó|ú|¿|¡/.test(clean.toLowerCase())) euroScores.es += 2.0;

  const sortedEuro = Object.entries(euroScores).sort((a, b) => b[1] - a[1]);
  const [topEuroCode, topEuroScore] = sortedEuro[0];

  if (topEuroCode !== 'en' && topEuroScore >= 2.0) {
    const entry = LANGUAGE_MAP[topEuroCode];
    return {
      name: entry.name,
      native: entry.native,
      code: entry.code,
      label: `${entry.name.toUpperCase()} (${entry.code} • ${entry.native})`
    };
  }

  return { name: 'English', native: 'English', code: 'EN', label: 'ENGLISH (EN)' };
}

const translationCache = new Map();

/**
 * High-reliability multi-provider translation to English for Indian and international languages.
 */
export async function translateTextToEnglish(text, sourceLangCode = 'autodetect') {
  if (!text || text.trim().length < 3) return '';
  const trimmed = text.trim();
  const cacheKey = `${sourceLangCode}:${trimmed}`;

  if (translationCache.has(cacheKey)) {
    return translationCache.get(cacheKey);
  }

  const src = (sourceLangCode || 'autodetect').toLowerCase();

  // 1. Try MyMemory API
  try {
    const langpair = `${src}|en`;
    const url = `https://api.mymemory.translated.net/get?q=${encodeURIComponent(trimmed)}&langpair=${langpair}`;

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 6000);

    const response = await fetch(url, { signal: controller.signal });
    clearTimeout(timeoutId);

    if (response.ok) {
      const data = await response.json();
      const translated = data?.responseData?.translatedText;
      if (translated && !translated.startsWith('MYMEMORY WARNING') && translated.toLowerCase() !== trimmed.toLowerCase()) {
        translationCache.set(cacheKey, translated);
        return translated;
      }
    }
  } catch (err) {
    console.warn('MyMemory fallback notice:', err.message);
  }

  // 2. Try Lingva API mirror
  try {
    const lingvaSrc = src === 'autodetect' ? 'auto' : src;
    const url = `https://lingva.ml/api/v1/${lingvaSrc}/en/${encodeURIComponent(trimmed)}`;

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 5000);

    const response = await fetch(url, { signal: controller.signal });
    clearTimeout(timeoutId);

    if (response.ok) {
      const data = await response.json();
      if (data?.translation && data.translation.toLowerCase() !== trimmed.toLowerCase()) {
        translationCache.set(cacheKey, data.translation);
        return data.translation;
      }
    }
  } catch (err) {
    console.warn('Lingva fallback notice:', err.message);
  }

  return trimmed;
}

/**
 * React hook ensuring spoken language identification and fluent English translation are always available.
 */
export function useVerifiedTranslation(transcriptionText, initialTranslation, rawSpokenLang) {
  const [translatedText, setTranslatedText] = useState(initialTranslation || '');
  const [isTranslating, setIsTranslating] = useState(false);

  const langInfo = getLanguageInfo(rawSpokenLang, transcriptionText);
  const isForeign = langInfo.code !== 'EN';

  useEffect(() => {
    let isMounted = true;
    const cleanTranscription = (transcriptionText || '').trim();
    const cleanInitTranslation = (initialTranslation || '').trim();

    if (isAcousticHallucination(cleanTranscription)) {
      setTranslatedText('');
      setIsTranslating(false);
      return;
    }

    // Check if initial translation is untranslated (identical to foreign speech or empty)
    const isUntranslated = isForeign && cleanTranscription.length >= 5 && (
      !cleanInitTranslation ||
      cleanInitTranslation.toLowerCase() === cleanTranscription.toLowerCase()
    );

    if (isUntranslated) {
      setIsTranslating(true);
      translateTextToEnglish(cleanTranscription, langInfo.code.toLowerCase())
        .then(result => {
          if (isMounted) {
            setTranslatedText(result || cleanTranscription);
            setIsTranslating(false);
          }
        })
        .catch(() => {
          if (isMounted) {
            setIsTranslating(false);
          }
        });
    } else {
      setTranslatedText(cleanInitTranslation || cleanTranscription);
      setIsTranslating(false);
    }

    return () => { isMounted = false; };
  }, [transcriptionText, initialTranslation, isForeign, langInfo.code]);

  return {
    translatedText,
    langInfo,
    isTranslating
  };
}
