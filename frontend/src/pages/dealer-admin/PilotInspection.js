import React, { useEffect, useRef, useState, useCallback } from 'react';
import {
  Box,
  Button,
  Card,
  CardContent,
  Chip,
  FormControl,
  FormControlLabel,
  InputLabel,
  LinearProgress,
  MenuItem,
  Paper,
  Select,
  Switch,
  Tab,
  Tabs,
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableRow,
  TextField,
  Typography,
  Alert,
  Stack
} from '@mui/material';
import {
  CameraAlt,
  Videocam,
  VideocamOff,
  FlipCameraIos,
  FiberManualRecord,
  Stop,
  Analytics,
  UploadFile,
  CheckCircle,
  Cancel,
  RemoveCircleOutline
} from '@mui/icons-material';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
  Cell,
  PieChart,
  Pie,
  Legend
} from 'recharts';
import api from '../../services/api';

const CAPTION_LANGUAGES = [
  { code: 'en-IN', label: 'English (India)' },
  { code: 'hi-IN', label: 'Hindi (हिन्दी)' },
  { code: 'ta-IN', label: 'Tamil (தமிழ்)' },
  { code: 'te-IN', label: 'Telugu (తెలుగు)' },
  { code: 'ml-IN', label: 'Malayalam (മലയാളം)' },
  { code: 'kn-IN', label: 'Kannada (ಕನ್ನಡ)' },
  { code: 'mr-IN', label: 'Marathi (मराठी)' },
  { code: 'gu-IN', label: 'Gujarati (ગુજરાતી)' },
  { code: 'bn-IN', label: 'Bengali (বাংলা)' }
];

const RELEVANCE_COLORS = {
  High: { bg: 'rgba(239, 68, 68, 0.12)', color: '#DC2626', weight: 3 },
  Medium: { bg: 'rgba(245, 158, 11, 0.14)', color: '#D97706', weight: 2 },
  Low: { bg: 'rgba(100, 116, 139, 0.14)', color: '#475569', weight: 1 }
};

const DEFAULT_CRITERIA_LIST = [
  { id: 1, category: 'Introduction and tonality', description: 'Video is introduced with a proper salutation (eg: good morning, good afternoon...)', relevance: 'High', weight: 3 },
  { id: 2, category: 'Introduction and tonality', description: 'Video taker mentions customer name during video introduction', relevance: 'Medium', weight: 2 },
  { id: 3, category: 'Introduction and tonality', description: "Video taker mentions the dealer's name during the video introduction", relevance: 'High', weight: 3 },
  { id: 4, category: 'Introduction and tonality', description: 'Video taker introduces himself (using the name or role at dealer) during video introduction', relevance: 'Medium', weight: 2 },
  { id: 5, category: 'Introduction and tonality', description: 'Video taker explains what a Personalized Service Video is', relevance: 'Low', weight: 1 },
  { id: 6, category: 'Introduction and tonality', description: 'Video taker explains the purpose of the video', relevance: 'Medium', weight: 2 },
  { id: 7, category: 'Introduction and tonality', description: 'Video taker speaks with a proper speed, not too fast, not too slow', relevance: 'High', weight: 3 },
  { id: 8, category: 'Introduction and tonality', description: 'Video taker thanks to the customer at the end of the video', relevance: 'High', weight: 3 },
  { id: 9, category: 'Content', description: 'License plate is displayed at the beginning of the video', relevance: 'High', weight: 3 },
  { id: 10, category: 'Content', description: 'Video length is not lower than 40 seconds and not higher than 2 minutes', relevance: 'High', weight: 3 },
  { id: 11, category: 'Content', description: 'Video taker mentions at least 2 key items (tyres, brake discs & pads, suspension, steering, exhaust, brake pipes, fuel lines; or for BEV: high voltage battery unit)', relevance: 'High', weight: 3 },
  { id: 12, category: 'Content', description: 'Video taker provides some context for the measurements (eg: Tyre tread depth is at 3mm and legal limit is 1.6mm)', relevance: 'Medium', weight: 2 },
  { id: 13, category: 'Content', description: 'Video taker explains the reason why additional works are required and potential risks of not doing it (only applicable for upsell videos)', relevance: 'Medium', weight: 2 },
  { id: 14, category: 'Content', description: 'Video taker explains no further actions are needed by customer (only applicable for green videos)', relevance: 'Medium', weight: 2 },
  { id: 15, category: 'Content', description: 'Video taker explains next steps to be done by customer (only applicable for upsell videos)', relevance: 'High', weight: 3 },
  { id: 16, category: 'Technical and equipment', description: 'Latest version of provider software is being used', relevance: 'Low', weight: 1 },
  { id: 17, category: 'Technical and equipment', description: 'Recording device has, as a minimum, HD recording with minimum camera quality of 12 mp', relevance: 'Low', weight: 1 },
  { id: 18, category: 'Technical and equipment', description: 'Video recording runs smoothly (no judder or shaking)', relevance: 'High', weight: 3 },
  { id: 19, category: 'Technical and equipment', description: 'Sound quality is clear with no loud background noise', relevance: 'High', weight: 3 },
  { id: 20, category: 'Technical and equipment', description: 'Proper lighting is present', relevance: 'High', weight: 3 },
  { id: 21, category: 'Technical and equipment', description: 'Technician is wearing gloves', relevance: 'High', weight: 3 },
  { id: 22, category: 'Technical and equipment', description: 'Visual aid has been used (tyres gauge, laser pointer, brake pad gauge, torch)', relevance: 'Medium', weight: 2 }
];

export default function PilotInspection() {
  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);
  const recorderRef = useRef(null);
  const chunksRef = useRef([]);
  const timerRef = useRef(null);
  const recognitionRef = useRef(null);
  const hudTimerRef = useRef(null);
  const prevLumaRef = useRef(null);
  const isRecordingRef = useRef(false);

  const [isCameraOn, setIsCameraOn] = useState(false);
  const [hasAudioTrack, setHasAudioTrack] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [recordSeconds, setRecordSeconds] = useState(0);
  const [devices, setDevices] = useState([]);
  const [selectedDeviceId, setSelectedDeviceId] = useState('');
  const [facingMode, setFacingMode] = useState('user');

  const [liveCaptionsEnabled, setLiveCaptionsEnabled] = useState(true);
  const [captionLanguage, setCaptionLanguage] = useState('en-IN');
  const [liveCaptionText, setLiveCaptionText] = useState('');
  const [liveHud, setLiveHud] = useState({
    lightingOk: null,
    smoothOk: null,
    salutation: false,
    keyItems: false,
    thanks: false
  });

  const [citnowLink, setCitnowLink] = useState('');
  const link = citnowLink.trim();
  const validLink = /^https:\/\/southasia\.citnow\.com\/(?:(?:vpl|vid|v|content)\/)?[a-zA-Z0-9_-]{5,}\/?(?:[?#][^\s]*)?$/.test(link);
  const [recordedBlob, setRecordedBlob] = useState(null);
  const [recordedUrl, setRecordedUrl] = useState('');
  const [capturedImage, setCapturedImage] = useState(null);

  const [videoType, setVideoType] = useState('auto');
  const [isBev, setIsBev] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [report, setReport] = useState(null);
  const [criteriaFilter, setCriteriaFilter] = useState('ALL');
  const [error, setError] = useState('');

  const stopLiveMonitors = useCallback(() => {
    isRecordingRef.current = false;
    if (hudTimerRef.current) {
      clearInterval(hudTimerRef.current);
      hudTimerRef.current = null;
    }
    if (recognitionRef.current) {
      try {
        recognitionRef.current.onend = null;
        recognitionRef.current.stop();
      } catch {
        // Ignore stop errors
      }
      recognitionRef.current = null;
    }
    prevLumaRef.current = null;
  }, []);

  const stopCamera = useCallback(() => {
    stopLiveMonitors();
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop();
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setIsRecording(false);
    setIsCameraOn(false);
    setHasAudioTrack(false);
  }, [stopLiveMonitors]);

  const refreshDevices = useCallback(async () => {
    if (!navigator.mediaDevices?.enumerateDevices) return;
    try {
      const all = await navigator.mediaDevices.enumerateDevices();
      const videoInputs = all.filter((d) => d.kind === 'videoinput');
      setDevices(videoInputs);
      if (videoInputs.length > 0 && !selectedDeviceId) {
        setSelectedDeviceId(videoInputs[0].deviceId);
      }
    } catch {
      // Ignore device enumeration errors prior to permission grant
    }
  }, [selectedDeviceId]);

  const startCamera = useCallback(async (overrideDeviceId = null, overrideFacing = null) => {
    setError('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setError('Camera access is not supported in this browser or requires HTTPS/localhost.');
      return;
    }

    stopCamera();

    const targetDevice = overrideDeviceId ?? selectedDeviceId;
    const videoPart = targetDevice
      ? { deviceId: { exact: targetDevice }, width: { ideal: 1280 }, height: { ideal: 720 } }
      : (overrideFacing ? { facingMode: { ideal: overrideFacing }, width: { ideal: 1280 }, height: { ideal: 720 } } : true);

    let stream = null;
    let micActive = false;

    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: videoPart, audio: true });
      micActive = stream.getAudioTracks().length > 0;
    } catch {
      // Fallback: try video-only if no microphone or strict constraint failed
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
        micActive = false;
      } catch (err2) {
        const msg = err2?.name === 'NotAllowedError'
          ? 'Camera permission denied. Please allow camera access in your browser.'
          : (err2?.name === 'NotFoundError'
            ? 'No webcam detected on this PC. You can connect a camera or use Upload Video or a SouthAsia link.'
            : (err2?.message || 'Unable to access camera.'));
        setError(msg);
        setIsCameraOn(false);
        return;
      }
    }

    streamRef.current = stream;
    setHasAudioTrack(micActive);
    if (videoRef.current) {
      videoRef.current.srcObject = stream;
      await videoRef.current.play();
    }
    setIsCameraOn(true);
    await refreshDevices();
  }, [refreshDevices, selectedDeviceId, stopCamera]);

  useEffect(() => {
    startCamera();
    return () => {
      stopCamera();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const analyzeVideo = useCallback(async (blobToAnalyze, durationHint = 0, sourceUrl = '') => {
    if (!blobToAnalyze && !sourceUrl) return;
    setReport(null);
    setAnalyzing(true);
    setError('');
    try {
      const formData = new FormData();
      if (sourceUrl) {
        formData.append('citnow_url', sourceUrl);
      } else {
        const filename = blobToAnalyze.name || `pilot-recording-${Date.now()}.webm`;
        formData.append('file', blobToAnalyze, filename);
      }
      formData.append('video_type', videoType);
      formData.append('is_bev', isBev ? 'true' : 'false');
      formData.append('speech_language', captionLanguage || 'auto');
      formData.append('client_software', `QualityLens Web Studio (${navigator.userAgent.split(' ').slice(-1)[0] || 'Browser'})`);
      if (durationHint > 0) {
        formData.append('recorded_duration_sec', String(durationHint));
      }

      const res = await api.post('/pilot-inspection/analyze', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
        timeout: 180000
      });
      const data = res.data;
      const excluded = data?.video_type_detected === 'green' ? [13, 15]
        : data?.video_type_detected === 'upsell' ? [14] : [];
      if (data?.audit_version !== 2 || !Array.isArray(data.criteria) ||
          data.criteria.length !== DEFAULT_CRITERIA_LIST.length) {
        throw new Error('The analysis server did not return a complete evidence-based audit. No score issued.');
      }
      const criteria = DEFAULT_CRITERIA_LIST.map((definition) => {
        const row = data.criteria.find((item) => item?.id === definition.id);
        if (!row || !['PASS', 'FAIL', 'NA', 'UNVERIFIED'].includes(row.status) ||
            (row.status === 'NA') !== excluded.includes(row.id) ||
            ([9, 21, 22].includes(row.id) && row.status === 'PASS' && !row.frame_jpeg) ||
            typeof row.evidence !== 'string' || !row.evidence.trim()) {
          throw new Error('Incomplete inspection evidence. No score issued.');
        }
        return { ...row, ...definition };
      });
      const passed = ['green', 'upsell'].includes(data.video_type_detected) &&
        criteria.every((row) => ['PASS', 'NA'].includes(row.status));
      if (data.passed !== passed || (!passed && criteria.every((row) => ['PASS', 'NA'].includes(row.status)))) {
        throw new Error('Inconsistent inspection verdict. No score issued.');
      }
      setReport({ ...data, criteria });
      setCriteriaFilter('ALL');
    } catch (err) {
      const detail = err?.response?.data?.detail;
      if ([404, 405].includes(err?.response?.status)) {
        setError('Pilot Inspection is unavailable on the connected API. The backend update is required to analyze videos.');
      } else {
        setError(typeof detail === 'string' ? detail : err?.message || 'Failed to analyze pilot video.');
      }
    } finally {
      setAnalyzing(false);
    }
  }, [captionLanguage, isBev, videoType]);

  const startLiveMonitors = useCallback(() => {
    isRecordingRef.current = true;
    setLiveCaptionText('');
    setLiveHud({ lightingOk: null, smoothOk: null, salutation: false, keyItems: false, thanks: false });

    if (!liveCaptionsEnabled) return;

    // 1. Live Lighting & Smoothness sampler (120x68 canvas every 600ms)
    const sampleCanvas = document.createElement('canvas');
    sampleCanvas.width = 120;
    sampleCanvas.height = 68;
    const sCtx = sampleCanvas.getContext('2d', { willReadFrequently: true });

    hudTimerRef.current = setInterval(() => {
      const v = videoRef.current;
      if (!v || v.readyState < 2 || !sCtx) return;
      sCtx.drawImage(v, 0, 0, 120, 68);
      const data = sCtx.getImageData(0, 0, 120, 68).data;
      let sum = 0;
      let diffSum = 0;
      const lumaArr = new Uint8Array(120 * 68);
      for (let i = 0, p = 0; i < data.length; i += 4, p++) {
        const luma = (data[i] * 77 + data[i + 1] * 150 + data[i + 2] * 29) >> 8;
        lumaArr[p] = luma;
        sum += luma;
        if (prevLumaRef.current) {
          diffSum += Math.abs(luma - prevLumaRef.current[p]);
        }
      }
      const avgBright = sum / lumaArr.length;
      const avgDiff = prevLumaRef.current ? (diffSum / lumaArr.length) : 0;
      prevLumaRef.current = lumaArr;
      setLiveHud((prev) => ({
        ...prev,
        lightingOk: avgBright >= 55 && avgBright <= 220,
        smoothOk: prevLumaRef.current ? avgDiff < 28 : null
      }));
    }, 600);

    // 2. Browser SpeechRecognition for live Indic/English captions
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (SpeechRec) {
      const rec = new SpeechRec();
      rec.lang = captionLanguage || 'en-IN';
      rec.continuous = true;
      rec.interimResults = true;
      let committed = '';

      rec.onresult = (event) => {
        let interim = '';
        for (let i = event.resultIndex; i < event.results.length; i++) {
          const t = event.results[i][0]?.transcript || '';
          if (event.results[i].isFinal) {
            committed += `${t} `;
          } else {
            interim += t;
          }
        }
        const combined = `${committed}${interim}`.trim();
        setLiveCaptionText(combined.slice(-260));
        const low = combined.toLowerCase();
        setLiveHud((prev) => ({
          ...prev,
          salutation: prev.salutation || /good morning|good afternoon|good evening|hello|namaste|vanakkam/.test(low),
          keyItems: prev.keyItems || /tyre|tire|brake|disc|pad|suspension|battery|exhaust/.test(low),
          thanks: prev.thanks || /thank|thanks|appreciate|dhanyawad|nandri/.test(low)
        }));
      };

      rec.onend = () => {
        if (isRecordingRef.current) {
          try { rec.start(); } catch { /* ignore */ }
        }
      };

      try {
        rec.start();
        recognitionRef.current = rec;
      } catch {
        // Ignore if mic busy
      }
    }
  }, [captionLanguage, liveCaptionsEnabled]);

  const handleDeviceChange = (e) => {
    const devId = e.target.value;
    setSelectedDeviceId(devId);
    startCamera(devId, null);
  };

  const handleFlipCamera = () => {
    const nextFacing = facingMode === 'environment' ? 'user' : 'environment';
    setFacingMode(nextFacing);
    setSelectedDeviceId('');
    startCamera('', nextFacing);
  };

  const startRecording = () => {
    if (!streamRef.current || isRecording) return;
    setError('');
    setReport(null);
    if (recordedUrl) URL.revokeObjectURL(recordedUrl);
    setRecordedBlob(null);
    setRecordedUrl('');
    chunksRef.current = [];

    const mimeOptions = ['video/webm;codecs=vp8,opus', 'video/webm', 'video/mp4'];
    const mimeType = mimeOptions.find((m) => window.MediaRecorder?.isTypeSupported?.(m)) || '';

    try {
      const recorder = mimeType
        ? new MediaRecorder(streamRef.current, { mimeType })
        : new MediaRecorder(streamRef.current);

      recorder.ondataavailable = (e) => {
        if (e.data && e.data.size > 0) chunksRef.current.push(e.data);
      };

      const startedAt = Date.now();
      recorder.onstop = () => {
        const elapsed = Math.max(1, Math.round((Date.now() - startedAt) / 1000));
        const blob = new Blob(chunksRef.current, { type: mimeType || 'video/webm' });
        setRecordedBlob(blob);
        setRecordedUrl(URL.createObjectURL(blob));
        analyzeVideo(blob, elapsed);
      };

      recorder.start(1000);
      recorderRef.current = recorder;
      setRecordSeconds(0);
      setIsRecording(true);
      startLiveMonitors();

      timerRef.current = setInterval(() => {
        setRecordSeconds((prev) => prev + 1);
      }, 1000);
    } catch (err) {
      setError(`Unable to start recording: ${err?.message || 'Unsupported browser recorder'}`);
    }
  };

  const stopRecording = () => {
    stopLiveMonitors();
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }
    if (recorderRef.current && recorderRef.current.state !== 'inactive') {
      recorderRef.current.stop();
    }
    setIsRecording(false);
  };

  const handleCapture = () => {
    const video = videoRef.current;
    const canvas = canvasRef.current;
    if (!video || !canvas || !isCameraOn) return;
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    setCapturedImage(canvas.toDataURL('image/jpeg', 0.92));
  };

  const handleLinkSubmit = (event) => {
    event.preventDefault();
    if (!validLink || isRecording || analyzing) return;
    if (recordedUrl) URL.revokeObjectURL(recordedUrl);
    setRecordedBlob(null);
    setRecordedUrl('');
    setRecordSeconds(0);
    analyzeVideo(null, 0, link);
  };

  const handleVideoFileSelect = (e) => {
    const file = e.target.files?.[0];
    e.target.value = '';
    if (!file) return;
    if (recordedUrl) URL.revokeObjectURL(recordedUrl);
    setRecordedBlob(file);
    setRecordedUrl(URL.createObjectURL(file));
    setRecordSeconds(0);
    setReport(null);
    setError('');
    analyzeVideo(file, 0);
  };

  const formatTimer = (sec) => {
    const m = String(Math.floor(sec / 60)).padStart(2, '0');
    const s = String(sec % 60).padStart(2, '0');
    return `${m}:${s}`;
  };

  const activeCriteria = report?.criteria || DEFAULT_CRITERIA_LIST.map((c) => ({
    ...c,
    status: 'PENDING',
    evidence: 'Record or upload a video to evaluate this criterion.'
  }));

  const applicableCriteria = activeCriteria.filter((c) => c.status !== 'NA');
  const weightOf = (c) => c.weight || RELEVANCE_COLORS[c.relevance]?.weight || 1;
  const sumWeights = (items) => items.reduce((sum, c) => sum + weightOf(c), 0);
  const totalMaxWeight = sumWeights(applicableCriteria);
  const points = (weight) => totalMaxWeight ? Number((100 * weight / totalMaxWeight).toFixed(2)) : 0;
  const overallPoints = points(sumWeights(applicableCriteria.filter((c) => c.status === 'PASS')));

  const categoryBreakdown = ['Introduction and tonality', 'Content', 'Technical and equipment'].map((cat) => {
    const items = activeCriteria.filter((c) => c.category === cat);
    const appItems = items.filter((c) => c.status !== 'NA');
    const maxPts = sumWeights(appItems);
    const earnedPts = sumWeights(appItems.filter((c) => c.status === 'PASS'));
    const passed = appItems.filter((c) => c.status === 'PASS').length;
    const scorePct = (maxPts > 0 ? Math.round((earnedPts / maxPts) * 1000) / 10 : 0);
    return {
      category: cat,
      shortName: cat.replace(' and ', ' & '),
      score: scorePct,
      passed,
      applicable: appItems.length,
      earnedPts: points(earnedPts),
      maxPts: points(maxPts)
    };
  });

  const doneCount = activeCriteria.filter((c) => c.status === 'PASS').length;
  const notDoneCount = activeCriteria.filter((c) => c.status === 'FAIL').length;
  const unverifiedCount = activeCriteria.filter((c) => c.status === 'UNVERIFIED').length;
  const naCount = activeCriteria.filter((c) => c.status === 'NA').length;
  const pendingCount = activeCriteria.filter((c) => c.status === 'PENDING').length;

  const statusPieData = report
    ? [
        { name: 'Done (Pass)', value: doneCount, color: '#10B981' },
        { name: 'Not Done (Fail)', value: notDoneCount, color: '#EF4444' },
        ...(unverifiedCount ? [{ name: 'Unverified', value: unverifiedCount, color: '#D97706' }] : []),
        ...(naCount > 0 ? [{ name: 'N/A', value: naCount, color: '#94A3B8' }] : [])
      ]
    : [{ name: 'Pending Audit', value: pendingCount, color: '#CBD5E1' }];

  const filteredCriteria = activeCriteria.filter((c) => {
    if (criteriaFilter === 'PASS') return c.status === 'PASS';
    if (criteriaFilter === 'UNVERIFIED') return c.status === 'UNVERIFIED';
    if (criteriaFilter === 'FAIL') return c.status === 'FAIL';
    return true;
  });

  return (
    <Box sx={{ width: '100%', maxWidth: 1320, mx: 'auto' }}>
      <Card sx={{ borderRadius: 3, border: '1px solid rgba(15, 23, 42, 0.08)', boxShadow: '0 8px 28px rgba(15, 23, 42, 0.06)', mb: 3 }}>
        <CardContent sx={{ p: { xs: 2.5, md: 3.5 } }}>
          <Box sx={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 2, mb: 2.5 }}>
            <Box>
              <Stack direction="row" spacing={1.25} alignItems="center">
                <Typography variant="h6" sx={{ fontWeight: 700, color: '#0F172A' }}>
                  Pilot Inspection Camera & 22-Criteria Audit
                </Typography>
                <Chip
                  size="small"
                  label={isRecording ? `REC ${formatTimer(recordSeconds)}` : (isCameraOn ? (hasAudioTrack ? 'Camera + Mic Ready' : 'Camera Ready (No Mic)') : 'Camera Off')}
                  color={isRecording ? 'error' : (isCameraOn ? 'success' : 'default')}
                  sx={{ fontWeight: 700 }}
                />
              </Stack>
              <Typography variant="body2" sx={{ color: '#64748B', mt: 0.5 }}>
                Record an inspection video (40s – 2:00) or upload a video — all 22 criteria and part-by-part charts generate automatically when the video ends.
              </Typography>
            </Box>

            <Stack direction="row" spacing={1.25} flexWrap="wrap" alignItems="center">
              {devices.length > 0 && (
                <FormControl size="small" sx={{ minWidth: 190 }}>
                  <InputLabel id="camera-select-label">Camera Device</InputLabel>
                  <Select
                    labelId="camera-select-label"
                    label="Camera Device"
                    value={selectedDeviceId}
                    onChange={handleDeviceChange}
                    disabled={isRecording}
                  >
                    {devices.map((dev, idx) => (
                      <MenuItem key={dev.deviceId || idx} value={dev.deviceId}>
                        {dev.label || `Camera ${idx + 1}`}
                      </MenuItem>
                    ))}
                  </Select>
                </FormControl>
              )}

              <Button variant="outlined" startIcon={<FlipCameraIos />} onClick={handleFlipCamera} disabled={isRecording || analyzing} sx={{ borderRadius: 2, textTransform: 'none', fontWeight: 600 }}>
                Switch Camera
              </Button>

              {isCameraOn ? (
                <Button variant="outlined" color="error" startIcon={<VideocamOff />} onClick={stopCamera} disabled={isRecording || analyzing} sx={{ borderRadius: 2, textTransform: 'none', fontWeight: 600 }}>
                  Stop Camera
                </Button>
              ) : (
                <Button variant="contained" startIcon={<Videocam />} onClick={() => startCamera()} sx={{ borderRadius: 2, textTransform: 'none', fontWeight: 600, bgcolor: '#0DA1B8' }}>
                  Start Camera
                </Button>
              )}

              {!isRecording ? (
                <Button
                  variant="contained"
                  color="error"
                  startIcon={<FiberManualRecord />}
                  disabled={!isCameraOn || analyzing}
                  onClick={startRecording}
                  sx={{ borderRadius: 2, textTransform: 'none', fontWeight: 700 }}
                >
                  Start Recording
                </Button>
              ) : (
                <Button
                  variant="contained"
                  color="warning"
                  startIcon={<Stop />}
                  onClick={stopRecording}
                  sx={{ borderRadius: 2, textTransform: 'none', fontWeight: 700 }}
                >
                  Stop & Analyze ({formatTimer(recordSeconds)})
                </Button>
              )}

              <Button variant="outlined" startIcon={<CameraAlt />} disabled={!isCameraOn} onClick={handleCapture} sx={{ borderRadius: 2, textTransform: 'none', fontWeight: 600 }}>
                Snapshot
              </Button>

              <Button variant="outlined" component="label" startIcon={<UploadFile />} disabled={isRecording || analyzing} sx={{ borderRadius: 2, textTransform: 'none', fontWeight: 600 }}>
                Upload Video
                <input type="file" hidden accept="video/*" onChange={handleVideoFileSelect} />
              </Button>
            </Stack>
          </Box>

          <Stack component="form" onSubmit={handleLinkSubmit} direction={{ xs: 'column', sm: 'row' }}
            spacing={1.5} alignItems={{ sm: 'flex-start' }} sx={{ mb: 2.5 }}>
            <TextField fullWidth size="small" label="SouthAsia CitNow video link"
              placeholder="https://southasia.citnow.com/..."
              value={citnowLink} onChange={(event) => setCitnowLink(event.target.value)}
              disabled={isRecording || analyzing}
              error={Boolean(link && !validLink)}
              helperText={link && !validLink ? 'Paste the full HTTPS video link from southasia.citnow.com.' : ''}
              inputProps={{ inputMode: 'url', autoComplete: 'off' }} />
            <Button type="submit" variant="contained" disabled={!validLink || isRecording || analyzing}
              sx={{ minHeight: 40, minWidth: 145, textTransform: 'none', bgcolor: '#0C587D' }}>
              Analyze Link
            </Button>
          </Stack>

          <Stack direction="row" spacing={2.5} flexWrap="wrap" alignItems="center" sx={{ mb: 2.5, p: 1.5, borderRadius: 2, bgcolor: '#F8FAFC', border: '1px solid rgba(15, 23, 42, 0.06)' }}>
            <FormControl size="small" sx={{ minWidth: 210 }}>
              <InputLabel id="video-type-label">Video Type</InputLabel>
              <Select labelId="video-type-label" label="Video Type" value={videoType} onChange={(e) => setVideoType(e.target.value)}>
                <MenuItem value="auto">Auto-Detect (Green / Upsell)</MenuItem>
                <MenuItem value="green">Green Video (No Upsell)</MenuItem>
                <MenuItem value="upsell">Upsell Video (Additional Work)</MenuItem>
              </Select>
            </FormControl>

            <FormControlLabel
              control={<Switch checked={isBev} onChange={(e) => setIsBev(e.target.checked)} color="primary" />}
              label={<Typography variant="body2" sx={{ fontWeight: 600 }}>BEV (Battery Electric Vehicle)</Typography>}
            />

            <FormControlLabel
              control={<Switch checked={liveCaptionsEnabled} onChange={(e) => setLiveCaptionsEnabled(e.target.checked)} color="primary" disabled={isRecording} />}
              label={<Typography variant="body2" sx={{ fontWeight: 600 }}>Live hints only (unscored)</Typography>}
            />

            <FormControl size="small" sx={{ minWidth: 185 }}>
              <InputLabel id="caption-lang-label">Speech / Caption Language</InputLabel>
              <Select
                labelId="caption-lang-label"
                label="Speech / Caption Language"
                value={captionLanguage}
                onChange={(e) => setCaptionLanguage(e.target.value)}
                disabled={isRecording}
              >
                {CAPTION_LANGUAGES.map((l) => (
                  <MenuItem key={l.code} value={l.code}>{l.label}</MenuItem>
                ))}
              </Select>
            </FormControl>

            <Box sx={{ ml: 'auto !important' }}>
              <Button
                variant="contained"
                size="medium"
                startIcon={<Analytics />}
                disabled={!recordedBlob || isRecording || analyzing}
                onClick={() => analyzeVideo(recordedBlob, recordSeconds)}
                sx={{ borderRadius: 2, textTransform: 'none', fontWeight: 700, bgcolor: '#0C587D', px: 3 }}
              >
                {analyzing ? 'Analyzing 22 Criteria...' : 'Re-Analyze Video'}
              </Button>
            </Box>
          </Stack>

          {analyzing && <LinearProgress sx={{ mb: 2, borderRadius: 1 }} />}

          {error && (
            <Alert severity="warning" sx={{ mb: 2.5, borderRadius: 2 }}>
              {error}
            </Alert>
          )}

          <Box
            sx={{
              display: 'grid',
              gridTemplateColumns: recordedUrl ? { xs: '1fr', md: '1fr 1fr' } : '1fr',
              gap: 2.5
            }}
          >
            <Box
              sx={{
                position: 'relative',
                width: '100%',
                minHeight: 340,
                maxHeight: 460,
                bgcolor: '#0B1120',
                borderRadius: 2.5,
                overflow: 'hidden',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                border: isRecording ? '2px solid #EF4444' : '1px solid rgba(148, 163, 184, 0.2)'
              }}
            >
              <video
                ref={videoRef}
                playsInline
                muted
                autoPlay
                style={{ width: '100%', maxHeight: 460, objectFit: 'contain', display: isCameraOn ? 'block' : 'none' }}
              />
              {isRecording && liveCaptionsEnabled && (
                <>
                  <Box sx={{ position: 'absolute', top: 10, left: 10, right: 10, display: 'flex', flexWrap: 'wrap', gap: 0.75, pointerEvents: 'none' }}>
                    <Chip
                      size="small"
                      label={`Time ${formatTimer(recordSeconds)} (${recordSeconds >= 40 && recordSeconds <= 120 ? 'Optimal' : 'Target 40s-2m'})`}
                      sx={{ fontWeight: 700, bgcolor: recordSeconds >= 40 && recordSeconds <= 120 ? 'rgba(16,185,129,0.88)' : 'rgba(245,158,11,0.88)', color: '#fff' }}
                    />
                    {liveHud.lightingOk !== null && (
                      <Chip size="small" label={liveHud.lightingOk ? 'Lighting OK' : 'Low/High Light'} sx={{ fontWeight: 700, bgcolor: liveHud.lightingOk ? 'rgba(16,185,129,0.88)' : 'rgba(239,68,68,0.88)', color: '#fff' }} />
                    )}
                    {liveHud.smoothOk !== null && (
                      <Chip size="small" label={liveHud.smoothOk ? 'Smooth' : 'Shaky'} sx={{ fontWeight: 700, bgcolor: liveHud.smoothOk ? 'rgba(16,185,129,0.88)' : 'rgba(239,68,68,0.88)', color: '#fff' }} />
                    )}
                    {liveHud.salutation && <Chip size="small" label="Salutation ✓" sx={{ fontWeight: 700, bgcolor: 'rgba(16,185,129,0.88)', color: '#fff' }} />}
                    {liveHud.keyItems && <Chip size="small" label="Key Items ✓" sx={{ fontWeight: 700, bgcolor: 'rgba(16,185,129,0.88)', color: '#fff' }} />}
                    {liveHud.thanks && <Chip size="small" label="Thanks ✓" sx={{ fontWeight: 700, bgcolor: 'rgba(16,185,129,0.88)', color: '#fff' }} />}
                  </Box>
                  {liveCaptionText && (
                    <Box sx={{ position: 'absolute', bottom: 12, left: 16, right: 16, bgcolor: 'rgba(15, 23, 42, 0.78)', color: '#F8FAFC', px: 2, py: 1, borderRadius: 1.5, textAlign: 'center' }}>
                      <Typography variant="body2" sx={{ fontWeight: 600, fontSize: '0.88rem' }}>
                        {liveCaptionText}
                      </Typography>
                    </Box>
                  )}
                </>
              )}
              {!isCameraOn && (
                <Box sx={{ textAlign: 'center', color: '#94A3B8', p: 4 }}>
                  <VideocamOff sx={{ fontSize: 48, mb: 1, opacity: 0.7 }} />
                  <Typography variant="body1" sx={{ fontWeight: 600, color: '#E2E8F0' }}>
                    Camera preview is off
                  </Typography>
                  <Typography variant="caption" sx={{ display: 'block', mt: 0.5 }}>
                    Start the camera, upload a video or paste a SouthAsia link to run the audit.
                  </Typography>
                </Box>
              )}
            </Box>

            {recordedUrl && (
              <Box sx={{ bgcolor: '#0B1120', borderRadius: 2.5, overflow: 'hidden', border: '1px solid rgba(13, 161, 184, 0.35)', p: 1.5 }}>
                <Typography variant="caption" sx={{ color: '#38BDF8', fontWeight: 700, display: 'block', mb: 1 }}>
                  Recorded / Selected Video Preview {recordSeconds > 0 ? `(${formatTimer(recordSeconds)})` : ''}
                </Typography>
                <video src={recordedUrl} controls style={{ width: '100%', maxHeight: 410, borderRadius: 8 }} />
              </Box>
            )}
          </Box>

          <canvas ref={canvasRef} style={{ display: 'none' }} />

          {capturedImage && (
            <Box sx={{ mt: 2.5, p: 2, borderRadius: 2, bgcolor: '#F8FAFC', border: '1px solid rgba(15, 23, 42, 0.08)' }}>
              <Typography variant="caption" sx={{ fontWeight: 700, color: '#0F172A', display: 'block', mb: 1 }}>
                Captured Snapshot
              </Typography>
              <img src={capturedImage} alt="Snapshot" style={{ maxHeight: 220, borderRadius: 8 }} />
            </Box>
          )}
        </CardContent>
      </Card>

      <Card sx={{ borderRadius: 3, border: '1px solid rgba(15, 23, 42, 0.08)', boxShadow: '0 8px 28px rgba(15, 23, 42, 0.06)' }}>
        <CardContent sx={{ p: { xs: 2.5, md: 3.5 } }}>
          <Alert severity={!report ? 'info' : report.passed ? 'success' : notDoneCount ? 'error' : 'warning'} sx={{ mb: 2 }}>
            {!report ? 'Approval requires evidence for every applicable criterion. Missing evidence blocks approval.'
              : report.passed ? 'Passed. Every applicable criterion has supporting evidence.'
                : `Not approved. ${notDoneCount} failed, ${unverifiedCount} unverified. Review the evidence below.`}
          </Alert>
          <Box
            sx={{
              display: 'grid',
              gridTemplateColumns: { xs: '1fr', sm: '1fr 1fr', md: 'repeat(4, 1fr)' },
              gap: 2,
              mb: 3
            }}
          >
            <Paper
              elevation={0}
              sx={{
                p: 2.5,
                borderRadius: 2.5,
                background: 'linear-gradient(135deg, #0C587D 0%, #0DA1B8 100%)',
                color: '#FFFFFF',
                boxShadow: '0 6px 18px rgba(12, 88, 125, 0.18)'
              }}
            >
              <Typography variant="caption" sx={{ color: 'rgba(255,255,255,0.88)', fontWeight: 700, letterSpacing: '0.06em' }}>
                OVERALL WEIGHTED RATING
              </Typography>
              <Typography variant="h3" sx={{ fontWeight: 800, color: '#FFFFFF', mt: 0.75, lineHeight: 1.1 }}>
                {overallPoints}%
              </Typography>
              <Typography variant="body2" sx={{ color: 'rgba(255,255,255,0.92)', mt: 1, fontWeight: 600 }}>
                {overallPoints} / 100 pts • {doneCount}/{applicableCriteria.length} Done
              </Typography>
              {report && (
                <Typography variant="caption" sx={{ color: 'rgba(255,255,255,0.85)', display: 'block', mt: 0.25 }}>
                  • {report.video_type_detected?.toUpperCase()} {report.is_bev ? '• BEV' : ''}
                </Typography>
              )}
            </Paper>

            {categoryBreakdown.map((cb) => (
              <Paper
                key={cb.category}
                elevation={0}
                sx={{
                  p: 2.5,
                  borderRadius: 2.5,
                  bgcolor: '#F8FAFC',
                  border: '1px solid rgba(15, 23, 42, 0.08)'
                }}
              >
                <Typography variant="caption" sx={{ color: '#64748B', fontWeight: 700, letterSpacing: '0.05em', textTransform: 'uppercase' }}>
                  {cb.category}
                </Typography>
                <Typography variant="h4" sx={{ fontWeight: 800, color: '#0F172A', mt: 0.75, lineHeight: 1.15 }}>
                  {report ? `${cb.score}%` : `${cb.maxPts} pts`}
                </Typography>
                <Typography variant="body2" sx={{ color: cb.score >= 70 ? '#059669' : '#475569', fontWeight: 600, mt: 1 }}>
                  {cb.passed} / {cb.applicable} Done • {cb.earnedPts} / {cb.maxPts} pts
                </Typography>
              </Paper>
            ))}
          </Box>

          {/* Real Criteria Charts (Full-width CSS Grid) */}
          <Box
            sx={{
              display: 'grid',
              gridTemplateColumns: { xs: '1fr', md: '1.45fr 1fr' },
              gap: 2.5,
              mb: 3
            }}
          >
            <Paper elevation={0} sx={{ p: 2.5, borderRadius: 2.5, bgcolor: '#F8FAFC', border: '1px solid rgba(15, 23, 42, 0.08)', minWidth: 0 }}>
              <Typography variant="subtitle1" sx={{ fontWeight: 700, color: '#0F172A', mb: 1.5 }}>
                Rating by Each Part (%)
              </Typography>
              <Box sx={{ width: '100%', height: 260 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={categoryBreakdown} margin={{ top: 12, right: 24, left: 0, bottom: 8 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                    <XAxis dataKey="shortName" tick={{ fontSize: 12, fill: '#334155', fontWeight: 600 }} />
                    <YAxis domain={[0, 100]} unit="%" tick={{ fontSize: 12, fill: '#64748B' }} />
                    <Tooltip formatter={(val) => [`${val}%`, 'Weighted Score']} />
                    <Bar dataKey="score" radius={[8, 8, 0, 0]} maxBarSize={72}>
                      {categoryBreakdown.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={entry.score >= 75 ? '#10B981' : (entry.score >= 50 ? '#0DA1B8' : (report ? '#EF4444' : '#CBD5E1'))} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </Box>
            </Paper>

            <Paper elevation={0} sx={{ p: 2.5, borderRadius: 2.5, bgcolor: '#F8FAFC', border: '1px solid rgba(15, 23, 42, 0.08)', minWidth: 0 }}>
              <Typography variant="subtitle1" sx={{ fontWeight: 700, color: '#0F172A', mb: 1.5 }}>
                {report ? `Checklist (${doneCount} passed, ${notDoneCount} failed, ${unverifiedCount} unverified)` : `22-Criteria Checklist (100 points total)`}
              </Typography>
              <Box sx={{ width: '100%', height: 260 }}>
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={statusPieData}
                      dataKey="value"
                      nameKey="name"
                      cx="50%"
                      cy="48%"
                      innerRadius={56}
                      outerRadius={88}
                      paddingAngle={3}
                      label={({ value }) => `${value}`}
                    >
                      {statusPieData.map((entry, idx) => (
                        <Cell key={`pie-${idx}`} fill={entry.color} />
                      ))}
                    </Pie>
                    <Tooltip />
                    <Legend verticalAlign="bottom" height={32} />
                  </PieChart>
                </ResponsiveContainer>
              </Box>
            </Paper>
          </Box>

          <Stack direction="row" spacing={1.5} flexWrap="wrap" alignItems="center" sx={{ mb: 2 }}>
            {report && (
              <>
                <Chip size="small" label={`Duration: ${report.duration_sec}s (target 40–120s)`} sx={{ fontWeight: 600 }} />
                <Chip size="small" label={`Resolution: ${report.resolution}`} sx={{ fontWeight: 600 }} />
                <Chip size="small" label={`Speech Speed: ${report.wpm} WPM`} sx={{ fontWeight: 600 }} />
              </>
            )}
            <Chip size="small" label="Relative weights | High 3 | Medium 2 | Low 1" sx={{ fontWeight: 600, bgcolor: '#EFF6FF', color: '#1D4ED8' }} />
            <Box sx={{ ml: 'auto !important' }}>
              <Tabs value={criteriaFilter} onChange={(_, v) => setCriteriaFilter(v)} sx={{ minHeight: 34 }}>
                <Tab value="ALL" label={`All (${activeCriteria.length})`} sx={{ minHeight: 34, py: 0.5, textTransform: 'none', fontWeight: 700 }} />
                <Tab value="PASS" label={`Done (${doneCount})`} sx={{ minHeight: 34, py: 0.5, textTransform: 'none', fontWeight: 700, color: '#059669' }} />
                {unverifiedCount > 0 && <Tab value="UNVERIFIED" label={`Unverified (${unverifiedCount})`} />}
                <Tab value="FAIL" label={`Not Done (${notDoneCount})`} sx={{ minHeight: 34, py: 0.5, textTransform: 'none', fontWeight: 700, color: '#DC2626' }} />
              </Tabs>
            </Box>
          </Stack>

          <TableContainer component={Paper} elevation={0} sx={{ border: '1px solid rgba(15, 23, 42, 0.08)', borderRadius: 2 }}>
            <Table size="small">
              <TableHead>
                <TableRow sx={{ bgcolor: '#F1F5F9' }}>
                  <TableCell sx={{ fontWeight: 700 }}>#</TableCell>
                  <TableCell sx={{ fontWeight: 700 }}>Category</TableCell>
                  <TableCell sx={{ fontWeight: 700 }}>Criteria Description</TableCell>
                  <TableCell sx={{ fontWeight: 700 }}>Relevance</TableCell>
                  <TableCell sx={{ fontWeight: 700, whiteSpace: 'nowrap' }}>Points</TableCell>
                  <TableCell sx={{ fontWeight: 700 }}>Status</TableCell>
                  <TableCell sx={{ fontWeight: 700 }}>Evidence / Measurement</TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {filteredCriteria.map((c) => {
                  const relStyle = RELEVANCE_COLORS[c.relevance] || RELEVANCE_COLORS.Low;
                  const maxPoints = points(weightOf(c));
                  const earned = c.status === 'PASS' ? maxPoints : 0;
                  return (
                    <TableRow key={c.id} hover sx={{ '& td': { py: 1.35, fontSize: '0.84rem', color: '#1E293B', verticalAlign: 'middle' } }}>
                      <TableCell sx={{ fontWeight: 700, color: '#64748B' }}>{c.id}</TableCell>
                      <TableCell sx={{ fontWeight: 600, whiteSpace: 'nowrap', color: '#0F172A' }}>{c.category}</TableCell>
                      <TableCell sx={{ lineHeight: 1.5 }}>{c.description}</TableCell>
                      <TableCell>
                        <Chip size="small" label={c.relevance} sx={{ fontWeight: 700, fontSize: '0.72rem', bgcolor: relStyle.bg, color: relStyle.color }} />
                      </TableCell>
                      <TableCell sx={{ whiteSpace: 'nowrap', fontWeight: 700, color: '#0F172A', fontSize: '0.82rem' }}>
                        {c.status === 'NA' ? 'N/A' : report ? `${earned} / ${maxPoints}` : maxPoints}
                      </TableCell>
                      <TableCell>
                        {c.status === 'PASS' && <Chip size="small" icon={<CheckCircle />} label="DONE" color="success" sx={{ fontWeight: 700 }} />}
                        {c.status === 'FAIL' && <Chip size="small" icon={<Cancel />} label="NOT DONE" color="error" sx={{ fontWeight: 700 }} />}
                        {c.status === 'NA' && <Chip size="small" icon={<RemoveCircleOutline />} label="N/A" sx={{ fontWeight: 700 }} />}
                        {c.status === 'UNVERIFIED' && <Chip size="small" label="UNVERIFIED" color="warning" />}
                        {c.status === 'PENDING' && <Chip size="small" label="PENDING" sx={{ fontWeight: 700, bgcolor: '#E2E8F0', color: '#475569' }} />}
                      </TableCell>
                      <TableCell sx={{ color: '#475569', fontSize: '0.8rem', lineHeight: 1.45 }}>
                        {c.evidence}
                        {c.frame_jpeg && <img src={`data:image/jpeg;base64,${c.frame_jpeg}`} alt={c.evidence}
                          style={{ display: 'block', width: '100%', maxWidth: 320, marginTop: 6 }} />}
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </TableContainer>

          {report?.transcript && (
            <Box sx={{ mt: 2.5, p: 2, borderRadius: 2, bgcolor: '#F8FAFC', border: '1px solid rgba(15, 23, 42, 0.08)' }}>
              <Typography variant="caption" sx={{ fontWeight: 700, color: '#0F172A', display: 'block', mb: 0.5 }}>
                Whisper Speech Transcript
              </Typography>
              <Typography variant="body2" sx={{ color: '#334155', lineHeight: 1.6 }}>
                {report.transcript}
              </Typography>
            </Box>
          )}
        </CardContent>
      </Card>
    </Box>
  );
}
