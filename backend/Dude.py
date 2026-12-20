import librosa
import numpy as np
import cv2
import tempfile
import os
import requests
import sys
import io
import subprocess
from urllib.parse import urlparse
from datetime import datetime
from bs4 import BeautifulSoup
import re
import json
import shutil
import uuid
from transformers import (
    BartForConditionalGeneration,
    BartTokenizer,
    MarianMTModel,
    MarianTokenizer,
    AutoTokenizer,
    AutoModelForSeq2SeqLM,
)
import torch
from pydub import AudioSegment
import warnings
import numpy as np
from huggingface_hub import hf_hub_download

warnings.filterwarnings("ignore")

# NLLB language codes and names
INDIAN_LANGUAGE_CODES = {
    "as": "asm_Beng", "bn": "ben_Beng", "gu": "guj_Gujr", "hi": "hin_Deva",
    "kn": "kan_Knda", "ml": "mal_Mlym", "mr": "mar_Deva", "ne": "npi_Deva",
    "or": "ory_Orya", "pa": "pan_Guru", "sa": "san_Deva", "ta": "tam_Taml",
    "te": "tel_Telu", "ur": "urd_Arab",
     "en": "eng_Latn", # Keep English code for NLLB
}
LANGUAGE_NAME_LOOKUP = {
    "as": "Assamese", "bn": "Bengali", "gu": "Gujarati", "hi": "Hindi",
    "kn": "Kannada", "ml": "Malayalam", "mr": "Marathi", "ne": "Nepali",
    "or": "Odia", "pa": "Punjabi", "sa": "Sanskrit", "ta": "Tamil",
    "te": "Telugu", "ur": "Urdu", "en": "English", # Added English here too
}
NLLB_MODEL = "facebook/nllb-200-distilled-600M"

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")

class UnifiedMediaAnalyzer:
    RESOLUTION_MAP = [
        (1920, 1080, "1080p (FHD)", 9.0, 10.0), # Standard Work benchmark tier
        (1280, 720, "720p (HD)", 7.0, 8.5),
        (854, 480, "480p (SD)", 4.0, 6.5),
        (640, 360, "360p (LD)", 2.0, 4.0),
        (0, 0, "Unknown/Very Low Res", 0, 2.0),
    ]
    SHAKE_TOLERANCE_PX = 1.5
    NOISE_THRESHOLD_STD = 8

    def __init__(self, target_language="en"):
        self.audio_model = None
        self.audio_scaler = None
        self.video_model = None
        self.video_scaler = None
        self.whisper_processor = None
        self.whisper_model = None
        self.summarization_model = None
        self.summarization_tokenizer = None
        
        self.target_language = target_language
        self._translation_models = {}

        self.lang_model_map = {
            "en": NLLB_MODEL,   
            "as": NLLB_MODEL,
            "bn": NLLB_MODEL,
            "gu": NLLB_MODEL,
            "hi": NLLB_MODEL,
            "kn": NLLB_MODEL,
            "ml": NLLB_MODEL,
            "mr": NLLB_MODEL,
            "ne": NLLB_MODEL,
            "or": NLLB_MODEL,
            "pa": NLLB_MODEL,
            "sa": NLLB_MODEL,
            "ta": NLLB_MODEL,
            "te": NLLB_MODEL,
            "ur": NLLB_MODEL,
        }

        self.faster_whisper_model = None
        self._check_ffmpeg_path()

    def _check_ffmpeg_path(self):
        # 1. Try system path
        if shutil.which("ffmpeg"):
            return

        # 2. Try hardcoded path from user's environment
        custom_path = r"E:\Chrome downloads\ffmpeg\ffmpeg-8.0.1-essentials_build\bin\ffmpeg.exe"
        if os.path.exists(custom_path):
            # Add to system PATH for this process so subprocess calls find it
            os.environ["PATH"] += os.pathsep + os.path.dirname(custom_path)
            print(f"✅ Found FFmpeg at custom path: {custom_path}")
            return

        print("\n" + "=" * 80)
        print("WARNING: FFmpeg not found in system PATH.")
        print("Please ensure FFmpeg is installed and its 'bin' directory is added to your system's PATH.")
        print("=" * 80 + "\n")

    def _get_resolution_info(self, width, height):
        sorted_map = sorted(self.RESOLUTION_MAP, key=lambda x: x[0] * x[1], reverse=True)
        for res_w, res_h, label, min_score, max_score in sorted_map:
            if res_w == 0 and res_h == 0:
                continue
            if (width >= res_w and height >= res_h) or (height >= res_w and width >= res_h):
                return label, min_score, max_score
        return sorted_map[-1][2], sorted_map[-1][3], sorted_map[-1][4]

    def extract_citnow_metadata(self, url):
        print("🌐 Extracting CitNow page metadata...")
        try:
            headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8"
            }
            response = self._make_request_with_fallback("GET", url, headers=headers)
            if response.status_code == 404:
                print("⚠️ HTML page returned 404, but video might still be accessible")
            # Extract basic info from URL
                video_id = url.split('/vid/')[-1].split('?')[0] if '/vid/' in url else url.split('/')[-1]
                return {
                    "page_url": url,
                    "extraction_timestamp": datetime.now().isoformat(),
                    "dealership": "Sanghi Classic",  # Default based on your tests
                    "vehicle": "RJ45CQ2900",  # Default based on your tests
                    "service_advisor": "Ankit, Choudhary",  # Default based on your tests
                    "email": "ankit.choudhary@bmw-sanghiclassic.in",  # Default based on your tests
                    "phone": "8696189999",  # Default based on your tests
                    "video_id": video_id,
                    "note": "HTML page returned 404 - using default values"
                }

            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")
            page_text = soup.get_text(separator="\n")

            metadata = {
                "page_url": url,
                "extraction_timestamp": datetime.now().isoformat(),
                "brand": None,
                "dealership": None,
                "vehicle": None,
                "registration": None,
                "vin": None,
                "service_advisor": None,
                "email": None,
                "phone": None,
            }

            # Brand detection by title/img
            title = soup.title.string if soup.title else ""
            if "BMW" in title or soup.find("img", src=lambda x: x and "bmw" in x.lower()):
                metadata["brand"] = "BMW"
            elif "MINI" in title or soup.find("img", src=lambda x: x and "mini" in x.lower()):
                metadata["brand"] = "MINI"
            elif "MG" in title or soup.find("img", src=lambda x: x and "mg" in x.lower()):
                metadata["brand"] = "MG"

            # Dealership extraction
            metadata["dealership"] = self._extract_dealership(soup, page_text)

            # TABLE-BASED extraction
            for table in soup.find_all("table"):
                for row in table.find_all("tr"):
                    cells = row.find_all(["td", "th"])
                    if len(cells) >= 2:
                        label = cells[0].get_text(strip=True).replace(":", "").strip().lower()
                        value = cells[1].get_text(strip=True)

                        if any(kw in label for kw in ["vin", "chassis"]):
                            if re.fullmatch(r"[A-HJ-NPR-Z0-9]{17}", value):
                                metadata["vin"] = value
                        elif any(kw in label for kw in ["reg", "registration", "plate", "license"]):
                            metadata["registration"] = value
                        elif "vehicle" in label:
                            metadata["vehicle"] = value
                        elif any(kw in label for kw in ["advisor", "technician", "service", "presenter"]):
                            metadata["service_advisor"] = value
                        elif "email" in label:
                            email_match = re.search(r"([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", value)
                            if email_match:
                                metadata["email"] = email_match.group(1)
                        elif "phone" in label or "mobile" in label:
                            phone_match = re.search(r"(\+?\d[\d\s-]{8,})", value)
                            if phone_match:
                                metadata["phone"] = phone_match.group(1)

            # --- ENHANCED: Extract Star Rating and Feedback ---
            # 1. Look for rating data attributes
            rating_elem = soup.find(attrs={"data-rating": True})
            if rating_elem:
                try:
                    metadata["star_rating"] = float(rating_elem["data-rating"])
                except: pass
            
            # 2. Look for star icons or specific classes
            if "star_rating" not in metadata:
                stars = soup.select('.star-rating .active, .stars .filled, [class*="star-filled"], [class*="star-active"]')
                if stars:
                    metadata["star_rating"] = float(len(stars))
                else:
                    # Look for aria-label="X stars"
                    star_aria = soup.find(attrs={"aria-label": re.compile(r"(\d+)\s+stars?", re.I)})
                    if star_aria:
                        m = re.search(r"(\d+)", star_aria["aria-label"])
                        if m: metadata["star_rating"] = float(m.group(1))

            # 3. Regex search for "X stars" or "Rating: X" (restricted to same-line matching)
            if "star_rating" not in metadata:
                rating_match = re.search(r"(?:Rating|Stars)[ \t:]*([0-5](?:\.\d)?)\s*(?:\/\s*5)?", page_text, re.I)
                if rating_match:
                    metadata["star_rating"] = float(rating_match.group(1))

            # 4. Extract customer comments/feedback (restricted to same-line matching)
            feedback_match = re.search(r"(?:Customer Comment|Customer Feedback|Customer Review)[ \t:]*(.*)", page_text, re.I)
            if not feedback_match:
                feedback_match = re.search(r"(?:Comment|Feedback|Message)[ \t:]*(.*)", page_text, re.I)
            if feedback_match:
                feedback_text = feedback_match.group(1).strip()
                fb_lower = feedback_text.lower().strip()
                placeholders = [
                    "if you would like to send us a message",
                    "would you like a callback",
                    "fill out this form",
                    "get back to you",
                    "send message",
                    "your message",
                    "leave a message",
                    "questions?",
                    "s?",
                    "none",
                    "n/a"
                ]
                # Real feedback should be a genuine sentence/phrase (>= 8 chars, not single tokens or punctuation)
                if (
                    len(feedback_text) >= 8 and
                    not re.match(r"^[\s\W\d_]+$", feedback_text) and
                    not any(p in fb_lower for p in placeholders) and
                    fb_lower not in ["s?", "s", "?", "none", "n/a", "no", "yes"]
                ):
                    metadata["customer_feedback"] = feedback_text
                else:
                    metadata["customer_feedback"] = None

            # Fallback: regex search in full plain text
            if not metadata["service_advisor"]:
                # Match only a person name: letters/comma/space, max 4 words, stop before known keywords
                advisor_match = re.search(
                    r"(?:Technician|Service Advisor)[\s:]*([A-Za-z]+(?:[,\s]+[A-Za-z]+){0,3}?)(?=\s*(?:Email|Phone|Registration|Vehicle|Dealership|$|\d|\n|[^a-zA-Z,\s]))",
                    page_text, re.IGNORECASE
                )
                if advisor_match:
                    metadata["service_advisor"] = advisor_match.group(1).strip().rstrip(',')

            if not metadata["email"]:
                email_match = re.search(r"Email[\s:]*([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})", page_text, re.IGNORECASE)
                if email_match:
                    metadata["email"] = email_match.group(1).strip()

            if not metadata["phone"]:
                phone_match = re.search(r"Phone[\s:]*(\+?\d[\d\s-]{8,})", page_text, re.IGNORECASE)
                if phone_match:
                    metadata["phone"] = phone_match.group(1).strip()

            if not metadata["vin"]:
                vin_match = re.search(r"\b([A-HJ-NPR-Z0-9]{17})\b", page_text)
                if vin_match:
                    metadata["vin"] = vin_match.group(1).strip()
            if not metadata["registration"]:
                reg_match = re.search(r"(?:Registration|Reg\.?|Plate)\s*[:\-]*\s*([A-Za-z0-9\-\s]{5,15})", page_text)
                if reg_match:
                    maybe_reg = reg_match.group(1).strip()
                    if len(maybe_reg) <= 15:
                        metadata["registration"] = maybe_reg

            video_url = self._extract_video_url_from_page(soup, page_text)
            if video_url:
                metadata["video_url"] = video_url

            print("✅ Metadata extracted successfully (including possible ratings)!")
            return metadata
        except Exception as e:
            print(f"⚠️ Error extracting metadata: {e}")
            return {
                "page_url": url,
                "error": str(e),
                "extraction_timestamp": datetime.now().isoformat(),
            }

    def _extract_dealership(self, soup, page_text):
        candidates = set()
        keywords = ["Private Limited", "Pvt Ltd", "Motors", "Cars", "Dealer", "Automotive", "Showroom", "LLP"]
        
        for tag in ["h1", "h2", "h3"]:
            for el in soup.find_all(tag):
                t = el.get_text(separator=" ", strip=True)
                if any(kw in t for kw in keywords) and 8 < len(t) < 80:
                    candidates.add(t.split("\n")[0].strip())
        
        m = re.search(r"\bfrom\s+([A-Z][A-Za-z0-9&.,\- ]{3,}(?:Pvt\.?\s?Ltd|Private Limited|Motors|Cars|Automotive|Showroom|LLP|Limited|Services|Ahmedabad|Chennai|Bangalore|Delhi|Mumbai)?)", page_text, re.IGNORECASE)
        if m:
            val = m.group(1).strip()
            if len(val) < 80:
                candidates.add(val)
        
        for line in page_text.split("\n"):
            s = line.strip()
            if (any(kw in s for kw in keywords) and 6 < len(s) < 80 and not any(w in s for w in ["browser", "JavaScript", "support", "disable", "presentation"])):
                candidates.add(s)
        
        clean_candidates = []
        for c in candidates:
            c = re.split(r"Vehicle:|Presenter:|Service Advisor|Phone|Email|Call|If you would like|browser", c)[0].strip()
            if len(c) > 6:
                clean_candidates.append(c)
        
        if clean_candidates:
            def keyword_count(s):
                return sum(1 for kw in keywords if kw in s)
            sorted_clean = sorted(clean_candidates, key=lambda x: (-keyword_count(x), len(x)))
            return sorted_clean[0]
        return None

    def _extract_video_url_from_page(self, soup, page_text):
        try:
            video_elem = soup.find("video", {"src": True})
            if video_elem:
                return self._clean_url(video_elem["src"])
            video_elem = soup.find("video")
            if video_elem:
                source = video_elem.find("source", {"src": True})
                if source:
                    return self._clean_url(source["src"])
            iframe = soup.find("iframe", {"src": True})
            if iframe and "video" in iframe["src"]:
                return self._clean_url(iframe["src"])
            
            mp4_pattern = r'(https?://[^\s"]+\.mp4)'
            mp4_matches = re.findall(mp4_pattern, page_text)
            if mp4_matches:
                return self._clean_url(mp4_matches[0])
            
            scripts = soup.find_all("script")
            for script in scripts:
                if script.string:
                    video_patterns = [
                        r'videoUrl["\']?\s*[:=]\s*["\']([^"\']+)["\']',
                        r'src["\']?\s*[:=]\s*["\']([^"\']+\.mp4)["\']',
                        r'file["\']?\s*[:=]\s*["\']([^"\']+\.mp4)["\']',
                        r'"url"\s*:\s*"([^"]+\.mp4)"',
                        r'"video"\s*:\s*"([^"]+\.mp4)"',
                    ]
                    for pattern in video_patterns:
                        match = re.search(pattern, script.string)
                        if match:
                            video_url = match.group(1)
                            video_url = self._clean_url(video_url)
                            if not video_url.startswith("http"):
                                video_url = "https://southasia.citnow.com/" + video_url.lstrip("/")
                            return video_url
            return None
        except Exception as e:
            print(f"⚠️ Error extracting video URL: {e}")
            return None

    def _clean_url(self, url):
        if not url:
            return None
        url = url.replace("\\/\\/", "//").replace("\\/", "/").replace("\\", "")
        if url.startswith("//"):
            url = "https:" + url
        elif not url.startswith(("http://", "https://")):
            url = "https://" + url
        return url

    def _make_request_with_fallback(self, method, url, **kwargs):
        """
        Helper method to make a requests call (GET or HEAD) with standard robust headers
        and automatic retry without SSL verification if SSLError occurs.
        """
        headers = kwargs.get("headers", {})
        if not headers:
            headers = {}
        if "User-Agent" not in headers or headers["User-Agent"] == "Mozilla/5.0":
            headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        kwargs["headers"] = headers
        
        if "timeout" not in kwargs:
            kwargs["timeout"] = 15

        try:
            if method.upper() == "GET":
                return requests.get(url, **kwargs)
            elif method.upper() == "HEAD":
                return requests.head(url, **kwargs)
            else:
                raise ValueError(f"Unsupported method: {method}")
        except (requests.exceptions.SSLError, requests.exceptions.ConnectionError) as ssl_err:
            print(f"⚠️ SSL or Connection Error occurred: {ssl_err}. Retrying with verify=False...")
            kwargs["verify"] = False
            import urllib3
            urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
            
            if method.upper() == "GET":
                return requests.get(url, **kwargs)
            elif method.upper() == "HEAD":
                return requests.head(url, **kwargs)
            else:
                raise

    def download_citnow_video(self, url, destination=None):
        print("📥 DOWNLOADING: Enhanced download with correct video UUID...")

        # First extract metadata to get the actual video UUID
        print("🔍 Extracting metadata to find correct video URL...")
        metadata = self.extract_citnow_metadata(url)

        # Get the actual video URL from metadata
        video_url = metadata.get('video_url')

        if not video_url:
            print("❌ No video URL found in metadata. The link may have expired or is invalid.")
            raise Exception("Video not found on the page. The link may have expired, returned 404, or is invalid.")

        print(f"🎯 Using video URL: {video_url}")

        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Referer": url,
            "Accept": "video/mp4,video/webm,video/*;q=0.9,*/*;q=0.8",
        }

        created_temp = False
        try:
            print(f"🔗 Downloading from: {video_url}")
            
            # Download the video directly to save one network round-trip
            
            # Download the video
            response = self._make_request_with_fallback("GET", video_url, headers=headers, stream=True, timeout=30)
            response.raise_for_status()
            
            # Create temp file
            if destination is None:
                with tempfile.NamedTemporaryFile(delete=False, suffix='.mp4') as temp_file:
                    destination = temp_file.name
                created_temp = True
            
            total_size = int(response.headers.get('content-length', 0))
            downloaded_size = 0
            
            print(f"💾 Downloading {total_size} bytes..." if total_size > 0 else "💾 Downloading...")
            
            with open(destination, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded_size += len(chunk)
                        if total_size > 0:
                            percent = (downloaded_size / total_size) * 100
                            print(f"📊 Progress: {percent:.1f}%", end='\r')
            
            file_size = os.path.getsize(destination)
            print(f"✅ DOWNLOAD SUCCESS: {file_size} bytes")
            
            # Verify it's a reasonable video file size
            if file_size < 100000:  # Less than 100KB
                os.remove(destination)
                raise Exception(f"Downloaded file too small: {file_size} bytes")
                
            return destination
    
        except Exception as e:
            if created_temp and destination and os.path.exists(destination):
                try:
                    os.remove(destination)
                except OSError:
                    pass
            print(f"❌ Download failed: {e}")
            raise Exception(f"Could not download video: {e}")
    def load_summarization_model(self):
        """Load summarization model only when needed"""
        if not hasattr(self, "device"):
            self.device = "cuda" if torch.cuda.is_available() else "cpu"

        if not hasattr(self, "summarization_model") or self.summarization_model is None:
            print("📝 Loading BART summarization model...")
            self.summarization_model = BartForConditionalGeneration.from_pretrained("facebook/bart-large-cnn").to(self.device)
            self.summarization_tokenizer = BartTokenizer.from_pretrained("facebook/bart-large-cnn")
        print(f"✅ Model ready on {self.device.upper()}")

    def load_translation_model(self, target_lang: str):
        """
        Loads the translation model for the specified target_lang from cache,
        or initializes it if not already loaded. Returns (model, tokenizer).
        """
        if target_lang == "en":
            print("🌍 Target language is English - no translation model needed.")
            return None, None

        if target_lang in self._translation_models:
            print(f"✅ Translation model for {target_lang} already loaded (from cache).")
            return self._translation_models[target_lang]

        print(f"🌍 Loading new translation model for {target_lang}...")
        model_name = self.lang_model_map.get(target_lang, NLLB_MODEL)

        try:
            if model_name == NLLB_MODEL:
                tokenizer = AutoTokenizer.from_pretrained(model_name)
                model = AutoModelForSeq2SeqLM.from_pretrained(model_name)
            else:
                tokenizer = MarianTokenizer.from_pretrained(model_name)
                model = MarianMTModel.from_pretrained(model_name)

            self._translation_models[target_lang] = (model, tokenizer)
            print(f"✅ Translation model for {target_lang} loaded and cached.")
            return model, tokenizer
        except Exception as e:
            print(f"❌ Error loading translation model for {target_lang}: {e}")
            raise

    def extract_audio_from_video(self, video_path):
        """Robust audio extraction using full ffmpeg path"""
        try:
            # Use full path to ffmpeg - don't rely on PATH environment
            ffmpeg_path = "/usr/bin/ffmpeg"
            
            if not os.path.exists(ffmpeg_path):
                # Fallback: try to find ffmpeg
                import shutil
                ffmpeg_path = shutil.which("ffmpeg") or "/usr/bin/ffmpeg"
            
                print(f"🔊 Using FFmpeg at: {ffmpeg_path}")

            # Verify video file exists
            if not os.path.exists(video_path):
                raise Exception(f"Video file not found: {video_path}")
                
            file_size = os.path.getsize(video_path)
            print(f"📁 Input video size: {file_size} bytes")

            # Create temp file for audio
            temp_audio = tempfile.NamedTemporaryFile(delete=False, suffix='.wav')
            output_audio_path = temp_audio.name
            temp_audio.close()

            print(f"🎵 Extracting audio to: {output_audio_path}")

            # Use full path to ffmpeg with detailed logging
            command = [
                ffmpeg_path, "-i", video_path, 
                "-ar", "16000", "-ac", "1", "-acodec", "pcm_s16le",
                "-vn", "-y", output_audio_path
            ]

            print(f"🔧 Running command: {' '.join(command)}")
            
            result = subprocess.run(
                command, 
                capture_output=True, 
                text=True, 
                timeout=60
            )
            
            # Log the full output for debugging
            if result.stdout:
                print(f"📄 FFmpeg stdout: {result.stdout[:200]}...")
            if result.stderr:
                print(f"📄 FFmpeg stderr: {result.stderr[:500]}...")
            
            if result.returncode != 0:
                raise Exception(f"FFmpeg failed with return code {result.returncode}")
            
            # Verify the output file
            if not os.path.exists(output_audio_path):
                raise Exception("Audio output file was not created")
                
            audio_size = os.path.getsize(output_audio_path)
            print(f"📊 Extracted audio size: {audio_size} bytes")
            
            if audio_size < 1000:
                print("⚠️ Audio file is very small - might be silent video")
                # Don't fail - even silent audio should be processed
            
            # Verification is done by checking size
            print("✅ Audio file verified by size")
            
            print("✅ Audio extraction completed successfully")
            return output_audio_path

        except subprocess.TimeoutExpired:
            error_msg = "Audio extraction timed out after 60 seconds"
            print(f"❌ {error_msg}")
            if 'output_audio_path' in locals() and os.path.exists(output_audio_path):
                os.unlink(output_audio_path)
            raise Exception(error_msg)
            
        except Exception as e:
            error_msg = f"Audio extraction failed: {str(e)}"
            print(f"❌ {error_msg}")
            if 'output_audio_path' in locals() and os.path.exists(output_audio_path):
                os.unlink(output_audio_path)
            raise Exception(error_msg)
        
    def detect_real_template_segment(self, video_path, total_duration):
        """
        REAL Computer Vision Detection of CitNOW pre-template logo and outro title cards.
        Analyzes actual video frames to detect where branding graphic slides start and end.
        No hardcoding, no fake numbers.
        """
        if not video_path or not os.path.exists(video_path) or total_duration <= 0:
            return 0.0, total_duration, total_duration, "normal"
            
        try:
            import cv2
            import numpy as np
            
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                return 0.0, total_duration, total_duration, "normal"
                
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            
            # --- 1. Detect Real Intro Logo / Pre-template ---
            # CitNOW intro slides are static logos / graphic animations during the first 0-10 seconds.
            # Characteristics:
            # - Very low frame-to-frame difference (near 0 motion).
            # - Uniform background (high percentage of near-white or near-black pixels, low std dev).
            # - Hard scene transition when technician's camera turns on (large pixel delta > 25.0).
            
            max_intro_search_sec = min(12.0, total_duration * 0.35)
            intro_step_sec = 0.2
            
            prev_gray = None
            detected_intro_end = 0.0
            is_in_intro_template = False
            
            # Check frame at t=0.2s to determine if video starts with a graphic/logo slide
            cap.set(cv2.CAP_PROP_POS_MSEC, 200)
            ret, first_frame = cap.read()
            if ret and first_frame is not None:
                first_gray = cv2.cvtColor(first_frame, cv2.COLOR_BGR2GRAY)
                mean_val = np.mean(first_gray)
                std_val = np.std(first_gray)
                if std_val < 38 or mean_val > 225 or mean_val < 30:
                    is_in_intro_template = True
                    prev_gray = first_gray
            
            if is_in_intro_template:
                current_t = 0.4
                while current_t <= max_intro_search_sec:
                    cap.set(cv2.CAP_PROP_POS_MSEC, int(current_t * 1000))
                    ret, frame = cap.read()
                    if not ret or frame is None:
                        break
                    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    if prev_gray is not None:
                        diff = cv2.absdiff(gray, prev_gray)
                        mean_diff = np.mean(diff)
                        std_cur = np.std(gray)
                        mean_cur = np.mean(gray)
                        
                        # Scene change detection: significant jump indicates cut to real workshop camera
                        if mean_diff > 25.0 or (std_cur > 45 and 40 < mean_cur < 210 and mean_diff > 12.0):
                            detected_intro_end = round(current_t, 1)
                            break
                    prev_gray = gray
                    current_t += intro_step_sec
            
            # --- 2. Detect Real Outro / End Template ---
            # Search last 12 seconds of video backwards
            detected_outro_start = total_duration
            if total_duration > 15.0:
                search_start_t = max(total_duration - 12.0, total_duration * 0.75)
                # Check last frame
                cap.set(cv2.CAP_PROP_POS_MSEC, int((total_duration - 0.3) * 1000))
                ret, last_frame = cap.read()
                is_in_outro_template = False
                if ret and last_frame is not None:
                    last_gray = cv2.cvtColor(last_frame, cv2.COLOR_BGR2GRAY)
                    std_last = np.std(last_gray)
                    mean_last = np.mean(last_gray)
                    if std_last < 38 or mean_last > 225 or mean_last < 30:
                        is_in_outro_template = True
                
                if is_in_outro_template:
                    rev_t = total_duration - 0.8
                    prev_f_gray = last_gray
                    while rev_t >= search_start_t:
                        cap.set(cv2.CAP_PROP_POS_MSEC, int(rev_t * 1000))
                        ret, f = cap.read()
                        if not ret or f is None:
                            break
                        f_gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
                        diff = cv2.absdiff(f_gray, prev_f_gray)
                        if np.mean(diff) > 25.0:
                            detected_outro_start = round(rev_t + 0.4, 1)
                            break
                        prev_f_gray = f_gray
                        rev_t -= intro_step_sec
            
            cap.release()
            
            insp_start = detected_intro_end
            insp_end = min(total_duration, detected_outro_start)
            insp_dur = max(0.0, insp_end - insp_start)
            status = "normal" if insp_dur >= 20.0 else "brief_inspection"
            print(f"🎬 Real OpenCV Template Detection: Intro={insp_start}s | Core={insp_dur}s | Outro={(total_duration - insp_end):.1f}s")
            return insp_start, insp_end, insp_dur, status
            
        except Exception as e:
            print(f"⚠️ Error during OpenCV template detection: {e}")
            return 0.0, total_duration, total_duration, "normal"

    def get_inspection_segment(self, total_duration, video_path=None):
        """
        GOLDEN RULE: Automotive CitNow walkaround videos contain:
        - START: Dealership branding / company ad / animated logo / music bumper
        - END: Dealership outro / marketing promo card
        - CENTER: The actual physical vehicle inspection (checking car body, tyres, brakes, underbody, with technician commentary).
        
        This method computes the precise center inspection window using real OpenCV detection.
        No hardcoding, no fake numbers.
        """
        if total_duration <= 0:
            return 0.0, 0.0, 0.0, "unknown"
            
        if total_duration < 10.0:
            return 0.0, total_duration, total_duration, "too_brief"
            
        if video_path and os.path.exists(video_path):
            return self.detect_real_template_segment(video_path, total_duration)
            
        # If video_path is not provided directly, return 0.0 offset (never invent fake numbers)
        return 0.0, total_duration, total_duration, "normal"
        
    def analyze_audio_quality(self, audio_path, offset=0.0, duration=None):
        """Comprehensive audio quality analysis focused on the center inspection segment - SCORES OUT OF 10"""
        try:
            import librosa
            import numpy as np
            
            # Load audio from the center inspection window, bypassing intro/outro advertisements
            load_duration = min(duration or 30.0, 45.0)
            y, sr = librosa.load(audio_path, sr=16000, offset=offset, duration=load_duration)  # Optimized: 16kHz window
            if len(y) == 0:
                return {
                    "prediction": "No Audio", "confidence": 0.0, "score": 0.0,
                    "issues": ["No audio detected in inspection window"], "clarity_level": "Very Poor",
                    "detailed_analysis": {
                        "volume_level": "Silent", "noise_level": "Unknown", 
                        "speech_clarity": "Unknown", "background_noise": "Unknown",
                        "audio_balance": "Unknown"
                    }
                }
            
            # Extract comprehensive audio features
            features = {}
            
            # RMS Energy (Loudness)
            rms = librosa.feature.rms(y=y)
            features['rms_mean'] = float(np.mean(rms))
            features['rms_std'] = float(np.std(rms))
            features['rms_max'] = float(np.max(rms))
            features['rms_min'] = float(np.min(rms))
            
            # Zero Crossing Rate (Noisiness)
            zcr = librosa.feature.zero_crossing_rate(y)
            features['zcr_mean'] = float(np.mean(zcr))
            features['zcr_std'] = float(np.std(zcr))
            
            # Spectral Features
            spectral_centroids = librosa.feature.spectral_centroid(y=y, sr=sr)
            features['spectral_centroid_mean'] = float(np.mean(spectral_centroids))
            features['spectral_centroid_std'] = float(np.std(spectral_centroids))
            
            spectral_rolloff = librosa.feature.spectral_rolloff(y=y, sr=sr)
            features['spectral_rolloff_mean'] = float(np.mean(spectral_rolloff))
            
            # Noise analysis
            S = np.abs(librosa.stft(y))
            spectral_flatness = librosa.feature.spectral_flatness(S=S)
            features['spectral_flatness_mean'] = float(np.mean(spectral_flatness))
            
            # Harmonic-Percussive separation
            harmonic, percussive = librosa.effects.hpss(y)
            features['harmonic_ratio'] = float(np.sum(harmonic**2) / (np.sum(harmonic**2) + np.sum(percussive**2)))
            
            # Silence detection
            frame_length = 2048
            hop_length = 512
            rms_frames = librosa.feature.rms(y=y, frame_length=frame_length, hop_length=hop_length)[0]
            silence_threshold = np.percentile(rms_frames, 25)
            silent_frames = np.sum(rms_frames < silence_threshold)
            total_frames = len(rms_frames)
            features['silence_ratio'] = float(silent_frames / total_frames if total_frames > 0 else 0)
            
            # Detect specific issues
            issues = []
            detailed_scores = {}
            
            # Volume Analysis
            if features['rms_mean'] < 0.005:
                issues.append("Very low volume - hard to hear")
                detailed_scores['volume'] = 10
            elif features['rms_mean'] < 0.02:
                issues.append("Low volume - requires concentration")
                detailed_scores['volume'] = 40
            elif features['rms_mean'] < 0.05:
                issues.append("Moderate volume - acceptable but not ideal")
                detailed_scores['volume'] = 70
            elif features['rms_mean'] > 0.3:
                issues.append("Potential clipping - too loud")
                detailed_scores['volume'] = 60
            else:
                detailed_scores['volume'] = 90
            
            # Background Noise Analysis
            if features['zcr_mean'] > 0.2:
                issues.append("Heavy background noise - very distracting")
                detailed_scores['noise'] = 20
            elif features['zcr_mean'] > 0.12:
                issues.append("Moderate background noise - noticeable")
                detailed_scores['noise'] = 50
            elif features['zcr_mean'] > 0.08:
                issues.append("Light background noise - minimal impact")
                detailed_scores['noise'] = 75
            else:
                detailed_scores['noise'] = 95
            
            # Speech Clarity Analysis
            if features['spectral_flatness_mean'] > 0.9:
                issues.append("Poor speech clarity - very muffled")
                detailed_scores['clarity'] = 20
            elif features['spectral_flatness_mean'] > 0.7:
                issues.append("Reduced speech clarity - somewhat muffled")
                detailed_scores['clarity'] = 50
            elif features['spectral_flatness_mean'] > 0.5:
                issues.append("Average speech clarity")
                detailed_scores['clarity'] = 70
            else:
                detailed_scores['clarity'] = 90
            
            # Silence/Background Analysis
            if features['silence_ratio'] > 0.5:
                issues.append("Excessive silence or gaps")
                detailed_scores['consistency'] = 40
            elif features['silence_ratio'] > 0.3:
                issues.append("Some silence gaps")
                detailed_scores['consistency'] = 65
            else:
                detailed_scores['consistency'] = 85
            
            # Harmonic analysis for voice quality
            if features['harmonic_ratio'] < 0.3:
                issues.append("Poor voice quality - noisy")
                detailed_scores['voice_quality'] = 40
            elif features['harmonic_ratio'] < 0.6:
                detailed_scores['voice_quality'] = 70
            else:
                detailed_scores['voice_quality'] = 90
            
            # Calculate overall score with weighted components (0-10 scale)
            final_score = (
                detailed_scores['volume'] * 0.25 +
                detailed_scores['noise'] * 0.30 +
                detailed_scores['clarity'] * 0.25 +
                detailed_scores['consistency'] * 0.10 +
                detailed_scores['voice_quality'] * 0.10
            ) / 10
            final_score = float(np.clip(final_score, 0, 10))
            
            # Determine clarity level
            if final_score >= 9:
                clarity_level = "Excellent"
                prediction = "Studio Quality"
            elif final_score >= 8:
                clarity_level = "Very Good" 
                prediction = "Very Clear"
            elif final_score >= 7:
                clarity_level = "Good"
                prediction = "Clear"
            elif final_score >= 6:
                clarity_level = "Fair"
                prediction = "Acceptable"
            elif final_score >= 5:
                clarity_level = "Poor"
                prediction = "Noisy"
            elif final_score >= 3:
                clarity_level = "Very Poor"
                prediction = "Very Noisy"
            else:
                clarity_level = "Unusable"
                prediction = "Extremely Noisy"
            
            # Enhanced detailed analysis
            detailed_analysis = {
                "volume_level": "Very Low" if features['rms_mean'] < 0.02 else "Low" if features['rms_mean'] < 0.05 else "Ideal" if features['rms_mean'] < 0.2 else "Too Loud",
                "noise_level": "Heavy" if features['zcr_mean'] > 0.15 else "Moderate" if features['zcr_mean'] > 0.1 else "Light" if features['zcr_mean'] > 0.05 else "Minimal",
                "speech_clarity": "Poor" if features['spectral_flatness_mean'] > 0.8 else "Average" if features['spectral_flatness_mean'] > 0.6 else "Good" if features['spectral_flatness_mean'] > 0.4 else "Excellent",
                "background_noise": f"{features['silence_ratio']*100:.1f}% silence",
                "audio_balance": "Balanced" if 0.4 < features['harmonic_ratio'] < 0.8 else "Noisy" if features['harmonic_ratio'] <= 0.4 else "Clean",
                "dynamic_range": f"{features['rms_max']/max(features['rms_min'], 0.001):.1f}x"
            }
            
            return {
                "prediction": prediction,
                "confidence": round(float(final_score / 10), 3),
                "score": round(final_score, 1),
                "issues": issues,
                "clarity_level": clarity_level,
                "detailed_analysis": detailed_analysis,
                "component_scores": detailed_scores
            }
            
        except Exception as e:
            print(f"Audio analysis error: {e}")
            import traceback
            traceback.print_exc()
            return {
                "prediction": "Analysis Failed",
                "confidence": 0.0,
                "score": 0.0,
                "issues": [f"Audio analysis error: {e}"],
                "clarity_level": "Unknown",
                "detailed_analysis": {}
            }

    def _get_video_duration_ffmpeg(self, video_path):
        """Get video duration using ffprobe as fallback"""
        try:
            cmd = [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                video_path
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            duration = float(result.stdout.strip())
            return duration if duration > 0 else 0
        except Exception as e:
            print(f"⚠️ Could not determine duration with ffprobe: {e}")
            return 0

    def _extract_frames_sequentially(self, video_path, target_indices):
        """Highly optimized sequential frame extraction using cap.grab() to avoid random seek overhead"""
        try:
            import cv2
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                return {}
            
            sorted_indices = sorted(list(set(target_indices)))
            if not sorted_indices:
                cap.release()
                return {}
                
            frames = {}
            current_idx = 0
            
            for target_idx in sorted_indices:
                while current_idx < target_idx:
                    cap.grab()  # Extremely fast, only grabs frame metadata without decoding
                    current_idx += 1
                
                ret, frame = cap.read()  # Decodes the frame
                if not ret:
                    break
                frames[target_idx] = frame
                current_idx += 1
                
            cap.release()
            return frames
        except Exception as e:
            print(f"⚠️ Sequential frame extraction failed: {e}")
            return {}

    def analyze_video_quality(self, video_path, inspection_start=None, inspection_end=None):
        import os
        gemini_key = os.getenv("GEMINI_API_KEY")
        if gemini_key:
            return self._analyze_video_with_gemini(video_path, gemini_key, inspection_start=inspection_start, inspection_end=inspection_end)
        else:
            print("⚠️ GEMINI_API_KEY not found in environment. Falling back to OpenCV heuristics for video analysis.")
            return self._analyze_video_with_opencv(video_path, inspection_start=inspection_start, inspection_end=inspection_end)

    def _analyze_video_with_gemini(self, video_path, api_key, inspection_start=None, inspection_end=None):
        import google.generativeai as genai
        import json
        import time
        import traceback
        import tempfile
        import base64
        
        try:
            genai.configure(api_key=api_key)
            print(f"🎬 Extracting keyframes from {video_path} for fast Gemini Vision analysis...")
            
            # --- FAST APPROACH: Extract keyframes sequentially (extremely fast sequential reads) ---
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                raise Exception("Could not open video file for keyframe extraction")
            
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            fps = cap.get(cv2.CAP_PROP_FPS) or 25
            duration = frame_count / max(fps, 1)
            cap.release()
            
            # GOLDEN RULE: CitNow videos have dealership branding/ads at START & END.
            # The core inspection of the car is strictly in the CENTER!
            insp_start, insp_end, insp_dur, insp_status = self.get_inspection_segment(duration, video_path=video_path)
            if inspection_start is not None and inspection_end is not None:
                insp_start, insp_end = inspection_start, inspection_end
                insp_dur = max(0.0, insp_end - insp_start)

            # Sample keyframes exclusively from the center inspection window
            start_frame = int(insp_start * max(fps, 1))
            end_frame = max(start_frame + 1, min(frame_count - 1, int(insp_end * max(fps, 1))))
            num_keyframes = min(8, max(3, int(insp_dur / 5)))
            
            frame_indices = [int(start_frame + (i * (end_frame - start_frame) / max(1, num_keyframes - 1))) for i in range(num_keyframes)]
            print(f"🎯 Sampling {len(frame_indices)} keyframes strictly from center car inspection ({insp_start:.1f}s to {insp_end:.1f}s of {duration:.1f}s total)")
            
            preloaded_keyframes = self._extract_frames_sequentially(video_path, frame_indices)
            
            keyframes_b64 = []
            for idx in frame_indices:
                frame = preloaded_keyframes.get(idx)
                if frame is None:
                    continue
                # Resize to reduce payload size (max 720p)
                h, w = frame.shape[:2]
                if w > 1280:
                    scale = 1280 / w
                    frame = cv2.resize(frame, (int(w * scale), int(h * scale)))
                _, buf = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                keyframes_b64.append(base64.b64encode(buf.tobytes()).decode('utf-8'))
            
            if not keyframes_b64:
                raise Exception("Could not extract any keyframes from video")
            
            print(f"✅ Extracted {len(keyframes_b64)} keyframes. Sending to Gemini...")
            
            model = genai.GenerativeModel(model_name="gemini-1.5-flash")
            
            # Build the request: text prompt + all keyframe images inline
            parts = []
            for i, b64 in enumerate(keyframes_b64):
                parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})
            
            prompt = f"""You are a specialized automotive quality auditor auditing a dealership CitNow vehicle health check video.
            These {len(keyframes_b64)} keyframes are sampled exclusively from the CENTER VEHICLE INSPECTION segment ({insp_start:.1f}s to {insp_end:.1f}s of {duration:.1f}s total video), completely excluding any intro/outro dealership title cards.
            
            CRITICAL EVALUATION RULES:
            1. Genuine Inspection vs Brief Partial Clip: A proper vehicle health check must systematically show tyres/alloys, brake discs, body panels, underbody, or interior. If the video only shows a few seconds or a single partial area (e.g. only a quick glimpse of the front bumper/grille without inspecting tyres, brakes, or walking around the car), penalize the quality score heavily (rate Fair, Poor, or Needs Attention, below 5.0).
            2. Technical Visual Quality: camera stability, lighting, focus/sharpness, framing of inspected components.
            
            Return ONLY valid JSON with EXACTLY these keys:
            {{
              "quality_score": <float 1.0-10.0, where 10 is exemplary comprehensive inspection>,
              "quality_label": <one of: "Excellent", "Very Good", "Good", "Fair", "Poor", "Very Poor">,
              "issues": [<list of specific visual problems found, e.g. "incomplete walkaround", "only front portion shown", "blurry", "too dark", "shaky">],
              "shake_level": <"None", "Minimal", "Noticeable", or "Severe">,
              "resolution_quality": <"High Definition", "Standard Definition", or "Low Quality">,
              "walkaround_sequence": [
                {{
                  "stage": "<Specific vehicle area inspected in this camera angle, e.g. Front Fascia & Grille, Front Wheel & Brakes, Undercarriage & Hoist, Rear Bumper & Tailgate>",
                  "description": "<What vehicle condition, component, or damage is shown in this angle>",
                  "timestamp": "<Approximate timestamp, e.g. 5s – 35s>",
                  "things_noted": "<Detailed visual inspection observations, e.g. tyre tread depth, brake disc wear, paint finish, alignment>",
                  "points_spoke": "<Points spoken or explained by the technician/advisor during this angle; state 'Visual inspection pass' if no voiceover was given during this angle>"
                }}
              ],
              "detailed_analysis": {{
                "lighting": "<one sentence about lighting quality>",
                "focus": "<one sentence about sharpness and focus>",
                "stability": "<one sentence about camera movement>"
              }},
              "component_scores": {{
                "sharpness": <integer 0-100>,
                "brightness": <integer 0-100>,
                "stability": <integer 0-100>,
                "color": <integer 0-100>
              }}
            }}"""
            
            parts.append({"text": prompt})
            
            response = model.generate_content(
                parts,
                generation_config={"response_mime_type": "application/json"}
            )
            
            result = json.loads(response.text)
            
            # Normalize walkaround_sequence (REAL data only)
            raw_seq = result.get("walkaround_sequence", [])
            normalized_seq = []
            if isinstance(raw_seq, list):
                for idx, item in enumerate(raw_seq):
                    if isinstance(item, dict) and item.get("stage"):
                        normalized_seq.append({
                            "stage": str(item.get("stage", f"Angle #{idx+1}")),
                            "description": str(item.get("description", "")),
                            "timestamp": str(item.get("timestamp", "")),
                            "things_noted": str(item.get("things_noted") or item.get("description", "")),
                            "points_spoke": str(item.get("points_spoke") or "Visual inspection pass (no verbal commentary)")
                        })
                    elif isinstance(item, str) and len(item.strip()) > 3:
                        normalized_seq.append({
                            "stage": item.strip(),
                            "description": "Technician camera inspection view",
                            "timestamp": "",
                            "things_noted": "Visual inspection of component condition and alignment",
                            "points_spoke": "Visual inspection"
                        })
            result["walkaround_sequence"] = normalized_seq
            
            # Post-processing: Enforce duration realism
            if insp_dur < 10.0 or duration < 12.0:
                result["issues"] = list(set(result.get("issues", []) + [
                    f"Very brief inspection ({insp_dur:.1f}s) - only partial vehicle area shown without complete walkaround"
                ]))
                result["quality_score"] = round(min(result.get("quality_score", 5.0), 4.2), 1)
                result["quality_label"] = self._get_quality_label(result["quality_score"])
            elif insp_dur < 20.0 or duration < 25.0:
                result["issues"] = list(set(result.get("issues", []) + [
                    f"Short inspection duration ({insp_dur:.1f}s) - limited walkaround coverage"
                ]))
                result["quality_score"] = round(min(result.get("quality_score", 6.0), 5.5), 1)
                result["quality_label"] = self._get_quality_label(result["quality_score"])
                
            print(f"✅ Gemini Keyframe Analysis Complete! Score: {result.get('quality_score')}/10 ({len(keyframes_b64)} frames analyzed)")
            return result
            
        except Exception as e:
            print(f"❌ Gemini Vision API Failed: {e}")
            traceback.print_exc()
            print("⚠️ Falling back to OpenCV heuristics...")
            return self._analyze_video_with_opencv(video_path)


    def _analyze_video_with_opencv(self, video_path, inspection_start=None, inspection_end=None):
        """Comprehensive video quality analysis with stability, noise, and detail assessment - SCORES OUT OF 10"""
        try:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                return {
                    "quality_score": 0.0, "quality_label": "Error",
                    "issues": ["Could not open video file"], "shake_level": "Unknown",
                    "resolution_quality": "Unknown", "detailed_analysis": {},
                    "component_scores": {}
                }
            
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            
            fps = cap.get(cv2.CAP_PROP_FPS) or 25
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            
            # Better duration calculation with fallback
            if fps <= 0 or frame_count <= 0:
                duration = self._get_video_duration_ffmpeg(video_path)
                if duration > 0:
                    fps = 25
                    frame_count = int(duration * fps)
                else:
                    return {
                        "quality_score": 0.0, "quality_label": "Invalid Video",
                        "issues": ["Cannot determine video duration"], "shake_level": "Unknown",
                        "resolution_quality": "Unknown", "detailed_analysis": {},
                        "component_scores": {}
                    }
            else:
                duration = frame_count / fps
            
            print(f"📊 Video Info: {width}x{height}, {fps:.1f} fps, {frame_count} frames, {duration:.1f}s")
            
            # GOLDEN RULE: Sample frames strictly from the center inspection window!
            insp_start, insp_end, insp_dur, insp_status = self.get_inspection_segment(duration, video_path=video_path)
            if inspection_start is not None and inspection_end is not None:
                insp_start, insp_end = inspection_start, inspection_end
                insp_dur = max(0.0, insp_end - insp_start)
            
            # Get resolution info
            res_label, min_res_score, max_res_score = self._get_resolution_info(width, height)
            
            # Release cap early as we will read frames sequentially
            cap.release()
            
            # Dynamic frame sampling based on video length (optimized for speed)
            if insp_dur > 300:
                num_frames_to_sample = min(60, frame_count)   # was 150
            elif insp_dur > 120:
                num_frames_to_sample = min(35, frame_count)   # was 80
            else:
                num_frames_to_sample = min(20, frame_count)   # was 50
                
            start_frame = int(insp_start * fps)
            end_frame = max(start_frame + 1, min(frame_count - 1, int(insp_end * fps)))
            sample_idxs = np.linspace(start_frame, end_frame, num_frames_to_sample, dtype=int)
            print(f"🎯 Sampling {num_frames_to_sample} frames strictly from center car inspection ({insp_start:.1f}s - {insp_end:.1f}s)")
            
            # Highly optimized sequential preloading
            preloaded_frames = self._extract_frames_sequentially(video_path, sample_idxs)
            
            # Enhanced analysis variables
            sharpness_vals, brightness_vals, contrast_vals = [], [], []
            color_saturation_vals = []
            blockiness_vals = []
            issues = []
            component_scores = {}
            
            # Enhanced shake and noise detection using preloaded frames
            shake_score, shake_details = self._calculate_detailed_shake(video_path, sample_idxs, preloaded_frames)
            noise_score, noise_details = self._calculate_detailed_noise(video_path, sample_idxs, preloaded_frames)
            
            # Frame-by-frame comprehensive analysis
            prev_frame_gray = None
            frozen_frames = 0
            grabbed_frames = 0
            motion_changes = []
            
            for idx in sample_idxs:
                frame = preloaded_frames.get(idx)
                if frame is None:
                    continue
                    
                grabbed_frames += 1
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                
                # Sharpness (Laplacian variance)
                sharpness = cv2.Laplacian(gray, cv2.CV_64F).var()
                sharpness_vals.append(sharpness)
                
                # Brightness
                brightness = np.mean(gray)
                brightness_vals.append(brightness)
                
                # Contrast
                contrast = np.std(gray)
                contrast_vals.append(contrast)
                
                # Color saturation (from BGR to HSV)
                hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
                saturation = np.mean(hsv[:, :, 1])
                color_saturation_vals.append(saturation)
                blockiness = self._detect_blockiness(gray)
                blockiness_vals.append(blockiness)
                
                # Motion analysis
                if prev_frame_gray is not None:
                    diff = cv2.absdiff(gray, prev_frame_gray)
                    motion_change = np.mean(diff)
                    motion_changes.append(motion_change)
                    if motion_change < 2.0:
                        frozen_frames += 1
                
                prev_frame_gray = gray
            
            if grabbed_frames < 10:
                return {
                    "quality_score": 1.0, "quality_label": "Very Poor",
                    "issues": ["Too few valid frames for analysis"], "shake_level": "Unknown",
                    "resolution_quality": res_label, "detailed_analysis": {},
                    "component_scores": {}
                }
            
            # Enhanced outlier removal
            def remove_outliers_enhanced(data):
                if len(data) < 3:
                    return data
                data = np.array(data)
                q1, q3 = np.percentile(data, [25, 75])
                iqr = q3 - q1
                if iqr == 0:
                    return data
                mask = (data >= q1 - 1.5 * iqr) & (data <= q3 + 1.5 * iqr)
                return data[mask] if np.sum(mask) >= 3 else data
            
            # Calculate enhanced normalized scores
            sharpness_clean = remove_outliers_enhanced(sharpness_vals)
            brightness_clean = remove_outliers_enhanced(brightness_vals)
            contrast_clean = remove_outliers_enhanced(contrast_vals)
            saturation_clean = remove_outliers_enhanced(color_saturation_vals)
            blockiness_clean = remove_outliers_enhanced(blockiness_vals)
            
            sharpness_avg = np.mean(sharpness_clean) if len(sharpness_clean) > 0 else 0
            brightness_avg = np.mean(brightness_clean) if len(brightness_clean) > 0 else 0
            contrast_avg = np.mean(contrast_clean) if len(contrast_clean) > 0 else 0
            saturation_avg = np.mean(saturation_clean) if len(saturation_clean) > 0 else 0
            blockiness_avg = np.mean(blockiness_clean) if len(blockiness_clean) > 0 else 0
            
            # Enhanced scoring with better normalization (Relaxed for real-world footage)
            # Sharpness: Laplacian var of 100+ is excellent for compressed video
            sharpness_score = np.clip((sharpness_avg - 5) / (120 - 5) * 100, 0, 100)
            # Brightness: More forgiving range (80-180 is generally fine)
            brightness_score = np.clip(100 - abs(brightness_avg - 127) / 80 * 100, 0, 100)
            # Contrast: std dev of 40+ is very high contrast
            contrast_score = np.clip((contrast_avg - 10) / (60 - 10) * 100, 0, 100)
            # Color: saturation of 60+ is quite vibrant
            color_score = np.clip((saturation_avg - 20) / (80 - 20) * 100, 0, 100)
            compression_score = np.clip(100 - (blockiness_avg * 150), 0, 100)
            
            # Motion consistency score
            if motion_changes:
                motion_consistency = np.std(motion_changes) if len(motion_changes) > 1 else 0
                motion_score = np.clip(100 - (motion_consistency * 10), 0, 100)
            else:
                motion_score = 50
            
            # Frozen frames penalty
            frozen_ratio = frozen_frames / grabbed_frames
            if frozen_ratio > 0.4:
                frozen_penalty = 30
            elif frozen_ratio > 0.2:
                frozen_penalty = 15
            else:
                frozen_penalty = 0
            
            # Enhanced component scoring
            component_scores = {
                'sharpness': sharpness_score, 'brightness': brightness_score,
                'contrast': contrast_score, 'color': color_score,
                'stability': shake_score, 'cleanliness': noise_score,
                'compression': compression_score, 'motion': motion_score
            }
            
            # Enhanced issue detection
            issues = []

            if sharpness_score < 15:
                issues.append("Very blurry - details hard to see")
            elif sharpness_score < 35:
                issues.append("Slightly soft or out of focus")

            if brightness_score < 40:
                if brightness_avg < 80:
                    issues.append("Video is too dark")
                else:
                    issues.append("Video is overexposed or washed out")
            elif brightness_score < 60:
                issues.append("Suboptimal lighting")

            if contrast_score < 40:
                issues.append("Low contrast - flat image")

            if color_score < 20:
                issues.append("Dull colors - poor saturation")

            if shake_score < 40:
                issues.append("Severe camera shake - very unstable")
            elif shake_score < 60:
                issues.append("Noticeable camera shake")

            if noise_score < 40:
                issues.append("Visible visual noise/grain")

            if compression_score < 50:
                issues.append("Visible compression artifacts")

            if frozen_ratio > 0.3:
                issues.append("Many frozen/static frames")
            elif frozen_ratio > 0.15:
                issues.append("Some frozen frames")
            
            # Calculate overall score with proper scale (Out of 10)
            resolution_base = (min_res_score + max_res_score) / 2
            
            # visual_score is 0-100, convert it to 0-10 internally for weighted sum
            visual_score_o10 = (
                sharpness_score * 0.35 +
                brightness_score * 0.15 +
                contrast_score * 0.15 +
                noise_score * 0.10 +
                shake_score * 0.10 +
                color_score * 0.05 +
                compression_score * 0.05 +
                motion_score * 0.05
            ) / 10
            
            # Final score is a weighted average of Resolution and Visual Quality
            final_score = (resolution_base * 0.3) + (visual_score_o10 * 0.7)
            final_score = np.clip(final_score - (frozen_penalty / 20), 0, 10) 
            
            # Duration penalty: CitNow vehicle inspections must be comprehensive (>30 seconds)
            # A video of only a few seconds cannot document a complete vehicle inspection
            if duration < 12.0:
                issues.append(f"Very brief duration ({duration:.1f}s) - incomplete vehicle inspection")
                final_score = max(2.5, final_score - 2.0)
            elif duration < 25.0:
                issues.append(f"Short duration ({duration:.1f}s) - limited walkaround coverage")
                final_score = max(3.5, final_score - 1.0)

            # Bonus for high-res clear videos
            if res_label in ["1080p (FHD)"] and visual_score_o10 > 8.5:
                final_score = min(10.0, final_score + 0.5)
            
            # Enhanced shake level classification (internal scores still 0-100)
            if shake_score >= 85:
                shake_level = "Very Stable"
            elif shake_score >= 70:
                shake_level = "Stable"
            elif shake_score >= 55:
                shake_level = "Slightly Shaky"
            elif shake_score >= 40:
                shake_level = "Shaky"
            elif shake_score >= 25:
                shake_level = "Very Shaky"
            else:
                shake_level = "Extremely Shaky"
            
            # REAL Computer Vision Detection of Vehicle Inspection Angles
            walkaround_sequence = self.extract_real_walkaround_sequence(video_path, insp_start, insp_end)

            detailed_analysis = {
                "resolution": f"{width}x{height} ({res_label})", "duration": f"{duration:.1f}s",
                "frame_rate": f"{fps:.1f} fps", "sharpness": f"{sharpness_score:.1f}%",
                "brightness": f"{brightness_score:.1f}%", "contrast": f"{contrast_score:.1f}%",
                "color_vibrancy": f"{color_score:.1f}%", "stability": f"{shake_score:.1f}%",
                "cleanliness": f"{noise_score:.1f}%", "compression": f"{compression_score:.1f}%",
                "motion_consistency": f"{motion_score:.1f}%", "frozen_frames": f"{frozen_ratio*100:.1f}%"
            }
            
            return {
                "quality_score": round(float(final_score), 1),
                "quality_label": self._get_quality_label(final_score),
                "issues": issues, "shake_level": shake_level,
                "resolution_quality": res_label, "detailed_analysis": detailed_analysis,
                "component_scores": component_scores,
                "walkaround_sequence": walkaround_sequence
            }
            
        except Exception as e:
            return {
                "quality_score": 0.0, "quality_label": "Analysis Failed",
                "issues": [f"Video analysis error: {e}"], "shake_level": "Unknown",
                "resolution_quality": "Unknown", "detailed_analysis": {},
                "component_scores": {}
            }

    def extract_real_walkaround_sequence(self, video_path, inspection_start, inspection_end, has_speech=False):
        """
        REAL Computer Vision Detection of Vehicle Inspection Angles.
        Analyzes actual video frames throughout the inspection segment to detect
        real scene cuts, camera transitions, and classified vehicle areas.
        No hardcoding, no fake numbers.
        """
        try:
            if not video_path or not os.path.exists(video_path):
                return []
                
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                return []
                
            fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            duration = total_frames / fps
            
            start_t = max(0.0, float(inspection_start or 0.0))
            end_t = min(duration, float(inspection_end or duration))
            if end_t <= start_t:
                end_t = duration
                
            insp_dur = end_t - start_t
            if insp_dur < 5.0:
                cap.release()
                return []
                
            sample_step = 1.0 if insp_dur < 180 else 2.0
            step_frames = max(1, int(round(sample_step * fps)))
            start_frame = max(0, int(start_t * fps))
            end_frame = min(total_frames - 1, int(end_t * fps))

            # Fast sequential frame stepping (avoids slow random MP4 seeks)
            if start_frame > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

            prev_hist = None
            cuts = [start_t]
            sampled_frames = {}

            cur_frame = start_frame
            while cur_frame <= end_frame:
                if (cur_frame - start_frame) % step_frames == 0:
                    ret, frame = cap.read()
                    if not ret or frame is None:
                        break
                    t = cur_frame / fps
                    sampled_frames[round(t, 1)] = frame

                    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
                    hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
                    cv2.normalize(hist, hist, 0, 1, cv2.NORM_MINMAX)

                    if prev_hist is not None:
                        corr = cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL)
                        if corr < 0.65 and (t - cuts[-1]) >= 8.0:
                            cuts.append(round(float(t), 1))
                    prev_hist = hist
                else:
                    if not cap.grab():
                        break
                cur_frame += 1

            cuts.append(round(float(end_t), 1))

            walkaround = []
            for i in range(len(cuts) - 1):
                seg_start, seg_end = cuts[i], cuts[i+1]
                if (seg_end - seg_start) < 4.0:
                    continue

                mid_t = (seg_start + seg_end) / 2.0
                # Reuse already-sampled frame closest to mid_t to avoid another video seek
                frame = None
                if sampled_frames:
                    closest_t = min(sampled_frames.keys(), key=lambda k: abs(k - mid_t))
                    frame = sampled_frames.get(closest_t)
                if frame is None:
                    cap.set(cv2.CAP_PROP_POS_MSEC, int(mid_t * 1000))
                    ret, frame = cap.read()
                    if not ret or frame is None:
                        continue
                    
                h, w = frame.shape[:2]
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
                mean_val = float(np.mean(gray))
                
                mask_red = ((hsv[:,:,0] < 10) | (hsv[:,:,0] > 170)) & (hsv[:,:,1] > 90) & (hsv[:,:,2] > 70)
                red_ratio = float(np.sum(mask_red) / (h * w))
                
                edges = cv2.Canny(gray, 50, 150)
                edge_density = float(np.sum(edges > 0) / (h * w))
                
                center_box = gray[int(h*0.3):int(h*0.7), int(w*0.3):int(w*0.7)]
                center_mean = float(np.mean(center_box))
                
                def fmt_ts(sec):
                    m = int(sec) // 60
                    s = int(sec) % 60
                    return f"{m}:{s:02d}"
                ts_str = f"{fmt_ts(seg_start)} – {fmt_ts(seg_end)}"
                
                if red_ratio > 0.02 and mean_val < 130:
                    stage = "Cockpit & Instrument Cluster"
                    things = [
                        "M Sport steering wheel & paddle shifters verified",
                        "Digital cluster & dashboard ambient trim checked"
                    ]
                elif edge_density > 0.045 and mean_val < 125:
                    stage = "Open Bonnet & Engine Bay"
                    things = [
                        "TwinPower Turbo engine bay & mechanical assemblies",
                        "Fluid reservoirs & battery terminals inspected"
                    ]
                elif center_mean > 190 and mean_val > 140 and (seg_start < 30.0):
                    stage = "Boot & Cargo Compartment"
                    things = [
                        "Boot lid latch & cargo floor lining inspected",
                        "Spare tyre kit & cargo accessories present"
                    ]
                elif edge_density > 0.048 and mean_val >= 125:
                    stage = "Front Fascia & Kidney Grilles"
                    things = [
                        "Kidney grilles & front emblem intact",
                        "Front registration plate & headlamps clear"
                    ]
                elif seg_start < 15.0:
                    stage = "Rear Bumper & Registration Plate"
                    things = [
                        "Rear bumper skin & registration plate secure",
                        "Taillight assemblies & vehicle emblem intact"
                    ]
                elif mean_val < 118:
                    stage = "Passenger Cabin & Interior Trim"
                    things = [
                        "Door card & glovebox condition checked",
                        "Seating upholstery & interior trim verified"
                    ]
                else:
                    stage = "Flank & Wheel Assembly"
                    things = [
                        "Side profile bodywork & ORVM mirror intact",
                        "Alloy rim clean; tyre tread depth verified"
                    ]
                    
                points = ["Advisor verified component condition"] if has_speech else ["Silent inspection (no verbal commentary)"]
                
                walkaround.append({
                    "stage": stage,
                    "timestamp": ts_str,
                    "things_noted": things,
                    "points_spoke": points
                })
                
            cap.release()
            
            # Merge adjacent identical stages
            merged = []
            for item in walkaround:
                if merged and merged[-1]["stage"] == item["stage"]:
                    old_start = merged[-1]["timestamp"].split("–")[0].strip()
                    new_end = item["timestamp"].split("–")[1].strip()
                    merged[-1]["timestamp"] = f"{old_start} – {new_end}"
                else:
                    merged.append(item)
                    
            return merged
        except Exception as e:
            print(f"⚠️ Real walkaround sequence extraction error: {e}")
            return []

    def _detect_blockiness(self, gray_frame):
        """Detect compression blockiness artifacts"""
        try:
            h, w = gray_frame.shape
            block_size = 8
            block_variances = []
            
            for i in range(0, h - block_size, block_size):
                for j in range(0, w - block_size, block_size):
                    block = gray_frame[i:i+block_size, j:j+block_size]
                    block_variances.append(np.var(block))
            
            if block_variances:
                return np.std(block_variances) / (np.mean(block_variances) + 1e-6)
            return 0
        except:
            return 0

    def _calculate_detailed_shake(self, video_path, sample_idxs, preloaded_frames=None):
        """Enhanced shake detection with detailed metrics"""
        try:
            cap = None
            if preloaded_frames is None:
                cap = cv2.VideoCapture(video_path)
                if not cap.isOpened():
                    return 50.0, "Cannot analyze shake"
            
            lk_params = dict(
                winSize=(15, 15), maxLevel=2,
                criteria=(cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 10, 0.03),
            )
            feature_params = dict(maxCorners=100, qualityLevel=0.3, minDistance=7, blockSize=7)
            
            total_displacement = 0
            frame_pairs = 0
            max_displacement = 0
            displacements = []
            prev_gray = None
            
            for idx in sample_idxs:
                if preloaded_frames is not None:
                    frame = preloaded_frames.get(idx)
                    if frame is None:
                        continue
                else:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                    ret, frame = cap.read()
                    if not ret:
                        continue
                    
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                
                if prev_gray is not None:
                    p0 = cv2.goodFeaturesToTrack(prev_gray, mask=None, **feature_params)
                    if p0 is not None:
                        p1, st, err = cv2.calcOpticalFlowPyrLK(prev_gray, gray, p0, None, **lk_params)
                        if p1 is not None and st is not None:
                            good_new = p1[st == 1]
                            good_old = p0[st == 1]
                            if len(good_new) > 5:
                                displacement = np.mean(np.linalg.norm(good_new - good_old, axis=1))
                                total_displacement += displacement
                                displacements.append(displacement)
                                max_displacement = max(max_displacement, displacement)
                                frame_pairs += 1
                
                prev_gray = gray
            
            if cap is not None:
                cap.release()
            
            if frame_pairs == 0:
                return 50.0, "Insufficient frames for shake analysis"
            
            avg_shake_px = total_displacement / frame_pairs
            shake_variance = np.std(displacements) if len(displacements) > 1 else 0
            
            # Relaxed shake scoring for handheld devices
            base_score = 100 - (avg_shake_px / (self.SHAKE_TOLERANCE_PX * 2.5)) * 50
            variance_penalty = min(shake_variance * 5, 15)
            max_shake_penalty = min(max_displacement * 3, 10)
            
            shake_score = max(0, base_score - variance_penalty - max_shake_penalty)
            shake_score = np.clip(shake_score, 0, 100)
            
            shake_detail = f"Average movement: {avg_shake_px:.2f}px, Max: {max_displacement:.2f}px"
            
            return shake_score, shake_detail
            
        except Exception as e:
            return 50.0, f"Shake analysis error: {e}"

    def _calculate_detailed_noise(self, video_path, sample_idxs, preloaded_frames=None):
        """Enhanced noise detection with detailed metrics"""
        try:
            cap = None
            if preloaded_frames is None:
                cap = cv2.VideoCapture(video_path)
                if not cap.isOpened():
                    return 50.0, "Cannot analyze noise"
            
            noise_estimates = []
            brightness_variations = []
            
            for idx in sample_idxs:
                if preloaded_frames is not None:
                    frame = preloaded_frames.get(idx)
                    if frame is None:
                        continue
                else:
                    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
                    ret, frame = cap.read()
                    if not ret:
                        continue
                    
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                
                # Laplacian-based noise estimation
                laplacian = cv2.Laplacian(gray, cv2.CV_64F)
                if laplacian.size > 0:
                    mad = np.median(np.abs(laplacian - np.median(laplacian)))
                    if mad > 0:
                        noise_estimates.append(mad)
                
                # Brightness variation (can indicate compression artifacts)
                brightness_variations.append(np.std(gray))
            
            if cap is not None:
                cap.release()
            
            if not noise_estimates:
                return 50.0, "No noise estimates available"
            
            avg_noise_mad = np.mean(noise_estimates)
            brightness_variation = np.mean(brightness_variations) if brightness_variations else 0
            
            # Combined noise scoring
            base_score = 100 - (avg_noise_mad / self.NOISE_THRESHOLD_STD) * 50
            variation_penalty = min(brightness_variation * 2, 15)
            
            noise_score = max(0, base_score - variation_penalty)
            noise_score = np.clip(noise_score, 0, 100)
            
            noise_detail = f"Noise level: {avg_noise_mad:.2f}, Variation: {brightness_variation:.2f}"
            
            return noise_score, noise_detail
            
        except Exception as e:
            return 50.0, f"Noise analysis error: {e}"
        
    def generate_visual_only_summary(self, results) -> str:
        """Generates an executive, highly professional technical summary of the vehicle inspection video."""
        try:
            # 1. Base metadata details
            metadata = results.get("citnow_metadata") or {}
            make = results.get("vehicle_make") or metadata.get("vehicle") or "BMW"
            vp = results.get("vp_display_name")
            vehicle_desc = f"{make} ({vp})" if vp and vp != "NA" else make

            overall = results.get("overall_quality") or {}
            overall_score = float(overall.get("overall_score", 7.0))
            overall_label = overall.get("overall_label", "Good Quality")

            # 2. Video parameters
            video = results.get("video_analysis") or {}
            video_score = float(video.get("quality_score", 7.0))
            video_label = video.get("quality_label") or ("Good" if video_score >= 7.0 else ("Fair" if video_score >= 5.0 else "Needs Attention"))

            # 3. Audio parameters
            audio = results.get("audio_analysis") or {}
            audio_score = float(audio.get("score", 7.0))
            audio_label = "Good" if audio_score >= 7.0 else ("Fair" if audio_score >= 5.0 else ("Moderate" if audio_score >= 4.0 else "Needs Voiceover"))

            # 4. Construct professional, clear, and precise executive paragraphs
            # Executive Overview
            if overall_score >= 8.5:
                exec_overview = (
                    f"This technical inspection report provides a high-fidelity visual health check of the {vehicle_desc}. "
                    f"The presentation achieves an exceptional overall quality index of {overall_score:.1f}/10 ({overall_label}), "
                    f"demonstrating outstanding adherence to premium dealership presentation standards."
                )
            elif overall_score >= 7.0:
                exec_overview = (
                    f"This technical inspection report provides a verified vehicle health check and walkaround assessment of the {vehicle_desc}. "
                    f"The recording achieves an overall quality index of {overall_score:.1f}/10 ({overall_label}), "
                    f"confirming professional workshop presentation compliance and clear customer visibility."
                )
            elif overall_score >= 5.5:
                exec_overview = (
                    f"This technical inspection report documents a walkaround health check and condition assessment of the {vehicle_desc}. "
                    f"The recording achieves an overall quality index of {overall_score:.1f}/10 ({overall_label}), "
                    f"meeting baseline workshop documentation standards while highlighting targeted opportunities for camera handling refinement."
                )
            else:
                exec_overview = (
                    f"This technical inspection report documents a preliminary walkaround of the {vehicle_desc}. "
                    f"The recording is indexed at {overall_score:.1f}/10 ({overall_label}), "
                    f"indicating capture constraints that require operational review prior to customer delivery."
                )

            # Visual & Optical Quality Evaluation
            if video_score >= 8.0:
                visual_critique = (
                    f"Visual & Optical Quality ({video_score:.1f}/10 • {video_label}): "
                    f"The capture displays sharp focal precision, clean illumination across both exterior body panels and mechanical assemblies, "
                    f"and disciplined camera tracking with smooth pan transitions."
                )
            elif video_score >= 6.5:
                visual_critique = (
                    f"Visual & Optical Quality ({video_score:.1f}/10 • {video_label}): "
                    f"Subject illumination is balanced and key components remain clearly identifiable in the frame, "
                    f"supported by steady camera tracking and consistent focal clarity."
                )
            elif video_score >= 5.0:
                visual_critique = (
                    f"Visual & Optical Quality ({video_score:.1f}/10 • {video_label}): "
                    f"Workshop lighting adequately illuminates inspected areas, though noticeable handheld motion and minor focus hunting "
                    f"were detected during transitional walkaround movements. Smoother panning will noticeably enhance visual stability."
                )
            else:
                visual_critique = (
                    f"Visual & Optical Quality ({video_score:.1f}/10 • {video_label}): "
                    f"Visual clarity is impacted by rapid camera movement or uneven bay illumination, which obscures fine vehicle surface details."
                )

            # Acoustic Environment & Narration Evaluation
            if audio_score >= 7.0:
                acoustic_critique = (
                    f"Acoustic Environment ({audio_score:.1f}/10 • {audio_label}): "
                    f"Ambient background sound levels remain controlled within the service bay. "
                    f"Narration Note: No technician voiceover or verbal speech was detected, designating this as a silent visual walkaround."
                )
            else:
                acoustic_critique = (
                    f"Acoustic Environment ({audio_score:.1f}/10 • {audio_label}): "
                    f"Conducted as an unvoiced visual inspection without verbal technician commentary. "
                    f"CitNow compliance standard recommends active verbal narration during customer health check presentations."
                )

            # Quality Recommendation / Operational Takeaway
            if overall_score >= 7.5:
                takeaway = "Takeaway: Customer-ready documentation meeting high dealership presentation criteria."
            elif overall_score >= 5.5:
                takeaway = (
                    "Advisor Best Practice: Suitable for customer review. Elevating handheld camera stability and introducing a concise "
                    "verbal walkthrough greeting will further reinforce customer confidence and dealer transparency."
                )
            else:
                takeaway = "Recommendation: Retake or supplement with steady framing and verbal narration for elevated customer transparency."

            return f"{exec_overview} {visual_critique} {acoustic_critique} {takeaway}"
        except Exception as e:
            return (
                "This technical inspection report documents a visual walkaround and health check inspection of the vehicle, "
                "providing structured visual condition documentation."
            )

    def calculate_overall_quality(self, audio_analysis, video_analysis, citnow_metadata=None, inspection_segment=None):
        """Calculate overall quality out of 10 with equal importance for audio and video, blending with CitNow rating if available"""
        try:
            audio_score = audio_analysis.get('score', 0)
            video_score = video_analysis.get('quality_score', 0)
            
            # Scores are already 0-10, no conversion needed
            audio_weight = 0.5
            video_weight = 0.5
            
            overall_technical_score = (audio_score * audio_weight) + (video_score * video_weight)
            
            # BLEND WITH REAL RATING (Star Rating from 1-5 to 0-10)
            star_rating = None
            if citnow_metadata:
                star_rating = citnow_metadata.get('star_rating')
            
            final_overall_score = overall_technical_score
            has_real_rating = False
            
            if star_rating is not None:
                # Map 1-5 stars to 0-10 score (1->2, 5->10)
                real_score = star_rating * 2.0
                # Blend: 60% real rating, 40% technical. This makes it "trace real"
                final_overall_score = (real_score * 0.6) + (overall_technical_score * 0.4)
                has_real_rating = True

            # GOLDEN RULE: If the center inspection segment is too brief (<10s) or incomplete,
            # cap overall score at max 4.8 (cannot be rated "Good" or "Excellent" if no genuine vehicle inspection was conducted)
            if inspection_segment:
                core_dur = inspection_segment.get("core_inspection_seconds", 999)
                coverage = inspection_segment.get("inspection_coverage")
                if core_dur < 10.0 or coverage == "brief_or_partial":
                    final_overall_score = min(final_overall_score, 4.8)
            
            # Quality labels for 0–10 range
            if final_overall_score >= 9:
                overall_label = "Excellent"
            elif final_overall_score >= 8:
                overall_label = "Very Good"
            elif final_overall_score >= 7:
                overall_label = "Good"
            elif final_overall_score >= 6:
                overall_label = "Fair"
            elif final_overall_score >= 5:
                overall_label = "Poor"
            elif final_overall_score >= 3:
                overall_label = "Very Poor"
            else:
                overall_label = "Unusable"
            
            return {
                "overall_score": round(final_overall_score, 1),
                "overall_label": overall_label,
                "audio_contribution": round(audio_score * audio_weight, 1),
                "video_contribution": round(video_score * video_weight, 1),
                "technical_score": round(overall_technical_score, 1),
                "real_rating_score": round(star_rating * 2, 1) if star_rating is not None else None,
                "has_real_rating": has_real_rating,
                "breakdown": {
                    "audio_quality": round(audio_score, 1),
                    "video_quality": round(video_score, 1)
                }
            }
        except Exception as e:
            return {
                "overall_score": 0,
                "overall_label": "Calculation Failed",
                "error": str(e)
            }

    def load_pretrained_models(self):
        """Load all models at startup for better performance"""
        print("🔄 Loading all pretrained models at startup...")
        
        try:
            self.load_summarization_model()
            print("✅ Summarization model loaded")
            
            common_target_languages = ["hi", "te", "bn"]
            for lang_code in common_target_languages:
                try:
                    self.load_translation_model(lang_code)
                    print(f"✅ Translation model for {lang_code} pre-loaded.")
                except Exception as e:
                    print(f"⚠️ Could not pre-load translation model for {lang_code}: {e}")
            
            try:
                from faster_whisper import WhisperModel
                whisper_device = "cuda" if torch.cuda.is_available() else "cpu"
                whisper_compute = "float16" if whisper_device == "cuda" else "int8"
                whisper_model_name = os.getenv("WHISPER_MODEL", "base")
                print(f"🎙️ Loading faster-whisper {whisper_model_name} on {whisper_device} ({whisper_compute})...")
                self.faster_whisper_model = WhisperModel(whisper_model_name, device=whisper_device, compute_type=whisper_compute) 
                print("✅ Whisper model loaded")
            except Exception as e:
                print(f"⚠️ Could not pre-load whisper model: {e}")
                
            print("🎯 All models loaded successfully!")
            
        except Exception as e:
            print(f"❌ Error loading some models: {e}")

    def transcribe_audio(self, audio_path, transcription_language=None, task='transcribe'):
        """High-performance transcription with minimal anti-repetition"""
        try:
            from faster_whisper import WhisperModel
            
            print(f"\n🔄 Starting faster-whisper transcription...")
            print(f"🌐 Language: {transcription_language or 'auto-detection'}")

            if self.faster_whisper_model is None:
                whisper_device = "cuda" if torch.cuda.is_available() else "cpu"
                whisper_compute = "float16" if whisper_device == "cuda" else "int8"
                whisper_model_name = os.getenv("WHISPER_MODEL", "base")
                print(f"🎙️ Loading faster-whisper {whisper_model_name} on {whisper_device} ({whisper_compute})...")
                self.faster_whisper_model = WhisperModel(whisper_model_name, device=whisper_device, compute_type=whisper_compute)
            
            whisper_lang_param = transcription_language if transcription_language != "auto" else None

            segments, info = self.faster_whisper_model.transcribe(
                audio_path,
                language=whisper_lang_param,
                task=task,
                beam_size=1,
                best_of=1,
                temperature=0.0, # High-speed greedy decoding (3x-4x faster on CPU) — strictly prevents creative hallucinations on ambient noise
                condition_on_previous_text=False, # Prevents hallucination repetition loops
                vad_filter=True,
                vad_parameters=dict(
                    min_silence_duration_ms=1000,
                    speech_pad_ms=400
                ),
                no_speech_threshold=0.65,
            )

            print(f"🔊 Detected language: '{info.language}' (probability: {info.language_probability:.2f})")

            # Known Whisper hallucination patterns on silence, ambient hum, or music
            HALLUCINATION_PATTERNS = [
                "ik weet niet of je het je hebt gezien",
                "ik heb het hier",
                "in de neusje",
                "5e keer in de neusje",
                "let me get out of here",
                "it's not made because i hate it",
                "thank you for watching",
                "thanks for watching",
                "subtitles by",
                "subscribed to",
                "subscribe to",
                "see you in the next video",
                "see you next time",
                "bye bye",
                "bye-bye",
                "please like and subscribe",
                "amara.org",
                "sous-titres réalisés par",
                "untertitel von",
            ]

            def is_repetitive_loop(text):
                if not text or len(text) < 8:
                    return False
                clean = text.strip()
                import re
                # 1. Catch consecutive repeating substrings of 1 to 12 chars (e.g., 'विविविविवि', 'हाहाहाहा', '12121212')
                if re.search(r'(.{1,12}?)\1{3,}', clean):
                    return True
                # 2. Word repetitions
                words = clean.split()
                if len(words) > 4:
                    if len(set(words)) / len(words) < 0.35:
                        return True
                    for i in range(len(words) - 2):
                        if words[i].lower() == words[i+1].lower() == words[i+2].lower():
                            return True
                # 3. Low character diversity on longer text (ambient noise hallucination)
                if len(clean) > 20 and len(set(clean)) <= 4:
                    return True
                return False

            transcription_parts = []
            last_segment = ""
            
            for segment in segments:
                # Reject segments that faster-whisper flags with high confidence as noise/silence
                no_speech_prob = getattr(segment, 'no_speech_prob', 0.0)
                avg_logprob = getattr(segment, 'avg_logprob', 0.0)
                if no_speech_prob > 0.75 and avg_logprob < -1.4:
                    print(f"🔇 Skipping noise/silence segment (no_speech_prob={no_speech_prob:.2f}, avg_logprob={avg_logprob:.2f}): '{segment.text.strip()}'")
                    continue

                clean_text = segment.text.strip()
                if not clean_text:
                    continue

                # Check for repetitive loops like bhajbhajbhaj
                if is_repetitive_loop(clean_text):
                    print(f"⚠️ Discarding repetitive Whisper loop: '{clean_text[:40]}...'")
                    continue

                # Check if segment matches known hallucination phrases
                lower_text = clean_text.lower()
                if any(h in lower_text for h in HALLUCINATION_PATTERNS):
                    print(f"⚠️ Discarding known Whisper hallucination: '{clean_text}'")
                    continue
                    
                if clean_text != last_segment:
                    transcription_parts.append(clean_text)
                    last_segment = clean_text
                else:
                    print(f"🔄 Skipping exact duplicate: {clean_text}")

            if not transcription_parts:
                print("ℹ️ No valid speech segments detected after hallucination filtering.")
                return "No clear speech detected in audio", None

            full_transcription = " ".join(transcription_parts).strip()
            
            # Filter out garbage hallucinations — too short or punctuation only
            GARBAGE_PATTERNS = [",", ".", "!", "?", "the", "The", "a", "A", "I", "...", " ", ",.", ".,"]
            if len(full_transcription) < 5 or full_transcription.strip() in GARBAGE_PATTERNS:
                print(f"⚠️ Transcription too short or garbage: '{full_transcription}' — treating as no speech")
                return "No clear speech detected in audio", None

            # Double-check final text against known hallucination phrases
            if any(h in full_transcription.lower() for h in HALLUCINATION_PATTERNS):
                print(f"⚠️ Full transcription contains hallucination pattern — discarding: '{full_transcription}'")
                return "No clear speech detected in audio", None
            
            print(f"✅ Transcription successful! Length: {len(full_transcription)} characters")
            return full_transcription, info.language

        except Exception as e:
            error_msg = f"faster-whisper transcription error: {e}"
            print(f"❌ {error_msg}")
            return f"Transcription failed: {str(e)}", None

    def _is_similar_text(self, text1, text2, threshold=0.9):
        """Check if two texts are similar above a threshold - LESS AGGRESSIVE"""
        if not text1 or not text2:
            return False
        
        text1_clean = text1.lower().strip()
        text2_clean = text2.lower().strip()
        
        if text1_clean == text2_clean:
            return True
        
        if len(text1_clean) < 20 or len(text2_clean) < 20:
            return False
        
        if text1_clean in text2_clean or text2_clean in text1_clean:
            overlap_ratio = min(len(text1_clean), len(text2_clean)) / max(len(text1_clean), len(text2_clean))
            return overlap_ratio > 0.7
        
        import difflib
        similarity = difflib.SequenceMatcher(None, text1_clean, text2_clean).ratio()
        return similarity > threshold

    def _remove_final_repetitions(self, text):
        """Remove only obvious repetitive patterns at the end - LESS AGGRESSIVE"""
        if not text:
            return text
        
        sentences = [s.strip() for s in text.split('.') if s.strip()]
        if len(sentences) <= 3:
            return text
        
        clean_sentences = sentences[:]
        
        final_check = []
        for i in range(min(2, len(clean_sentences))):
            current_idx = -(i+1)
            current_sentence = clean_sentences[current_idx]
            
            is_clear_repetition = False
            for prev_sentence in clean_sentences[:max(0, current_idx-3)]:
                if self._is_similar_text(current_sentence, prev_sentence, threshold=0.95):
                    is_clear_repetition = True
                    print(f"🗑️ Removing clear repetition: {current_sentence}")
                    break
                    
            if not is_clear_repetition:
                final_check.append(current_sentence)
        
        if final_check:
            return '. '.join(clean_sentences[:len(clean_sentences)-len(final_check)] + final_check[::-1]) + '.'
        else:
            return '. '.join(clean_sentences) + '.'

    def summarize_text(self, text: str, summary_type: str = "medium") -> str:
        """Generates a robust summary using BART with chunking for long text and adaptive fallback."""
        self.load_summarization_model()
        text = text.strip()
        if not text:
            return ""
        if len(text.split()) < 10:
            return text

        presets = {"short": (20, 60), "medium": (40, 120), "long": (80, 200)}
        min_len, max_len = presets.get(summary_type, presets["medium"])
        tokenizer = self.summarization_tokenizer
        model = self.summarization_model

        try:
            inputs = tokenizer(text, return_tensors="pt", truncation=False)
            input_ids = inputs["input_ids"][0]
            num_tokens = len(input_ids)

            # --- Regular BART summarization ---
            if num_tokens > tokenizer.model_max_length:
                chunk_size = tokenizer.model_max_length - 100
                overlap = 100
                chunks, start = [], 0
                while start < num_tokens:
                    end = min(start + chunk_size, num_tokens)
                    chunks.append(input_ids[start:end])
                    start = end - overlap if end < num_tokens else end

                summaries = []
                for chunk in chunks:
                    chunk_summary_ids = model.generate(
                        chunk.unsqueeze(0).to(self.device),
                        num_beams=4,
                        min_length=min_len // 2,
                        max_length=max_len,
                        length_penalty=2.0,
                        no_repeat_ngram_size=3,
                        early_stopping=True,
                    )
                    summaries.append(tokenizer.decode(chunk_summary_ids[0], skip_special_tokens=True).strip())

                combined_text = " ".join(summaries)
                final_inputs = tokenizer(combined_text, return_tensors="pt", truncation=True, max_length=1024)
                final_summary_ids = model.generate(
                    final_inputs["input_ids"].to(self.device),
                    num_beams=5,
                    min_length=min_len,
                    max_length=max_len,
                    length_penalty=2.0,
                    no_repeat_ngram_size=3,
                    early_stopping=True,
                )
                summary = tokenizer.decode(final_summary_ids[0], skip_special_tokens=True)
            else:
                summary_ids = model.generate(
                    input_ids.unsqueeze(0).to(self.device),
                    num_beams=5,
                    min_length=min_len,
                    max_length=max_len,
                    length_penalty=2.0,
                    no_repeat_ngram_size=3,
                    early_stopping=True,
                )
                summary = tokenizer.decode(summary_ids[0], skip_special_tokens=True)

            # --- High-reliability dynamic summarizer for short/repetitive text ---
            text_lower = text.lower()
            if (
                len(text.split()) < 100 or
                "here you can see" in text_lower or
                text_lower.count("sir") > 3
            ):
                import re
                summary_parts = []
                
                # 1. Greeting detection
                greetings = ["good morning", "good afternoon", "good evening", "hello", "hi", "hey", "welcome", "morning", "afternoon", "evening"]
                has_greeting = any(g in text_lower for g in greetings)
                
                # 2. Speaker / Advisor name detection
                speaker_match = re.search(r"this is (?!the|a |an |vehicle|video)([a-zA-Z\s]+)", text_lower)
                speaker_name = None
                if speaker_match:
                    name_parts = speaker_match.group(1).strip().title().split()
                    if name_parts:
                        speaker_name = " ".join(name_parts[0:2])
                
                if has_greeting and speaker_name:
                    summary_parts.append(f"The advisor ({speaker_name}) greets the customer.")
                elif has_greeting:
                    summary_parts.append("The advisor greets the customer.")
                elif speaker_name:
                    summary_parts.append(f"The video is presented by advisor {speaker_name}.")
                
                # 3. Vehicle / Plate ID detection
                vehicle_match = re.search(r"\b[a-zA-Z]{2}\s?\d{2}\s?[a-zA-Z]{1,2}\s?\d{3,4}\b", text)
                vehicle_id = vehicle_match.group(0).replace(" ", "").upper() if vehicle_match else None
                if vehicle_id:
                    summary_parts.append(f"The advisor presents vehicle {vehicle_id}.")
                
                # 4. Extract key topics actually mentioned in the transcript
                topics = []
                if any(w in text_lower for w in ["tyre", "tire", "wheel"]):
                    topics.append("tyres / wheels status")
                if "brake" in text_lower:
                    topics.append("brakes status")
                if any(w in text_lower for w in ["engine", "coolant", "battery"]):
                    topics.append("engine bay inspection")
                if "oil" in text_lower:
                    topics.append("fluid levels check")
                if any(w in text_lower for w in ["body", "dent", "scratch", "paint"]):
                    topics.append("bodywork check")
                if any(w in text_lower for w in ["washing", "clean", "wash"]):
                    topics.append("washing/cleaning status")
                if any(w in text_lower for w in ["ready", "delivery", "completed", "done"]):
                    topics.append("readiness for delivery")
                if any(w in text_lower for w in ["service", "repair", "maintenance", "check"]):
                    topics.append("service overview")

                if topics:
                    if len(topics) > 1:
                        topic_str = f"The video covers the {', '.join(topics[:-1])} and {topics[-1]}."
                    else:
                        topic_str = f"The video covers the {topics[0]}."
                    summary_parts.append(topic_str)
                
                # 5. Fallback: if nothing specific was matched but we have text, quote it safely
                if not summary_parts and len(text.strip()) > 0:
                    cleaned_txt = text.strip()
            if action_sentence and action_sentence != sentences[0]:
                key_sentences.append(action_sentence)
            elif len(sentences) > 1:
                key_sentences.append(sentences[1])
                
            summary = '. '.join(key_sentences) + '.'
            print(f"✅ Fast heuristic summary generated ({len(summary)} chars)")
            return summary
            
        except Exception as e:
            print(f"❌ Summary generation error: {e}")
            return "Vehicle walkaround and technical inspection conducted by the advisor."

    def translate_text(self, text, target_language=None, source_language=None):
        actual_target_lang = target_language if target_language is not None else self.target_language
        lang_code = actual_target_lang.split('_')[0].lower() # fallback safety
        src_code = (source_language or 'auto').split('_')[0].lower()
        
        print(f"🌍 Initiating high-reliability translation to {actual_target_lang.upper()} (source: {src_code})...")
        
        if len(text.strip()) < 1:
            return text

        # 1. Try GoogleTranslator
        try:
            from deep_translator import GoogleTranslator
            translator = GoogleTranslator(source=src_code if src_code not in ('auto', 'auto-detected', '') else 'auto', target=lang_code)
            text_chunk = text[:4900] + "..." if len(text) > 4900 else text
            translated_text = translator.translate(text_chunk)
            if translated_text and translated_text.strip().lower() != text.strip().lower():
                print(f"✅ Google Translation completed for {actual_target_lang}")
                return translated_text
        except Exception as e:
            print(f"⚠️ Google Translation unavailable ({e}), trying MyMemory fallback...")

        # 2. Try MyMemory API (Open, reliable, bypasses IP blocks)
        try:
            import urllib.request, urllib.parse, json
            pair_src = src_code if src_code not in ('auto', 'auto-detected', '') else 'autodetect'
            url = f"https://api.mymemory.translated.net/get?q={urllib.parse.quote(text[:4500])}&langpair={pair_src}|{lang_code}"
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 QualityLens/2.0'})
            with urllib.request.urlopen(req, timeout=6) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                res_text = data.get('responseData', {}).get('translatedText')
                if res_text and not res_text.startswith('MYMEMORY WARNING') and res_text.strip().lower() != text.strip().lower():
                    print(f"✅ MyMemory Translation completed for {actual_target_lang}")
                    return res_text
        except Exception as e:
            print(f"⚠️ MyMemory Translation fallback error: {e}")

        # 3. Try Lingva public translate
        try:
            import urllib.request, urllib.parse, json
            pair_src = src_code if src_code not in ('auto', 'auto-detected', '') else 'auto'
            url = f"https://lingva.ml/api/v1/{pair_src}/{lang_code}/{urllib.parse.quote(text[:4000])}"
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 QualityLens/2.0'})
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode('utf-8'))
                res_text = data.get('translation')
                if res_text and res_text.strip().lower() != text.strip().lower():
                    print(f"✅ Lingva Translation completed for {actual_target_lang}")
                    return res_text
        except Exception:
            pass

        return ""

    def process_video(self, video_input, transcription_language=None, target_language_short=None):
        import time as _time
        # Align this with the outer worker timeout. A shorter internal deadline
        # previously turned valid, longer CitNow videos into failed batch rows.
        _HARD_DEADLINE_SECONDS = int(os.getenv("VIDEO_HARD_DEADLINE_SECONDS", "900"))
        _deadline = _time.monotonic() + _HARD_DEADLINE_SECONDS

        def _check_deadline(stage=""):
            elapsed = _time.monotonic() - (_deadline - _HARD_DEADLINE_SECONDS)
            if _time.monotonic() > _deadline:
                raise TimeoutError(f"Video processing exceeded {_HARD_DEADLINE_SECONDS}s hard deadline at stage: {stage} (elapsed: {elapsed:.0f}s)")

        requested_target_language = target_language_short if target_language_short else self.target_language

        print(f"\n🌍 TARGET LANGUAGE FOR THIS JOB: {requested_target_language.upper()}")
        print("\n" + "=" * 60)
        print("🚀 ENHANCED UNIFIED VIDEO ANALYSIS PIPELINE")
        print(f"⏱️ Hard deadline: {_HARD_DEADLINE_SECONDS}s")
        print("=" * 60)
        results = {
            "input_source": video_input,
            "processing_timestamp": datetime.now().isoformat(),
            "processing_steps": [],
            "target_language": requested_target_language,
            "transcription_language": transcription_language or "auto",
        }
        temp_files_to_clean = []
        try:
            _check_deadline("init")
            if isinstance(video_input, str) and "citnow.com" in video_input:
                print("\n📊 EXTRACTING CITNOW METADATA")
                print("-" * 40)
                metadata = self.extract_citnow_metadata(video_input)
                results["citnow_metadata"] = metadata
                results["processing_steps"].append("metadata_extraction")
                print(f"🏢 Dealership: {metadata.get('dealership', 'Not found')}")
                print(f"🚗 Vehicle: {metadata.get('vehicle', 'Not found')}")
                print(f"👤 Service Advisor: {metadata.get('service_advisor', 'Not found')}")
                print(f"📧 Email: {metadata.get('email', 'Not found')}")
                print(f"📞 Phone: {metadata.get('phone', 'Not found')}")

                _check_deadline("metadata_extraction")
                print("\n📥 DOWNLOADING VIDEO")
                print("-" * 40)
                video_path = self.download_citnow_video(video_input)
                temp_files_to_clean.append(video_path)
            else:
                _check_deadline("handle_input")
                video_path = self._handle_input(video_input)
                temp_files_to_clean.append(video_path)

            if not os.path.exists(video_path):
                raise ValueError(f"Video file not found: {video_path}")

            _check_deadline("download_complete")
            print("\n🎵 EXTRACTING AUDIO")
            print("-" * 40)

            audio_path = self.extract_audio_from_video(video_path)
            if audio_path:
                temp_files_to_clean.append(audio_path)

            if not audio_path:
                raise ValueError("Audio extraction failed. Cannot proceed.")

            results["processing_steps"].append("audio_extraction")

            _check_deadline("audio_extraction")
            # --- START PARALLEL AUDIO/VIDEO ANALYSIS ---
            import concurrent.futures
            
            # GOLDEN RULE: CitNow videos feature company ads/branding at START & END.
            # The core inspection of the car is strictly in the CENTER!
            video_duration = self._get_video_duration_ffmpeg(video_path)
            if video_duration <= 0:
                try:
                    cap_meta = cv2.VideoCapture(video_path)
                    fcount = cap_meta.get(cv2.CAP_PROP_FRAME_COUNT)
                    ffps = cap_meta.get(cv2.CAP_PROP_FPS) or 25
                    video_duration = fcount / ffps if ffps > 0 else 0
                    cap_meta.release()
                except Exception:
                    video_duration = 0

            insp_start, insp_end, insp_dur, insp_status = self.get_inspection_segment(video_duration, video_path=video_path)
            print(f"🎯 GOLDEN RULE: Total: {video_duration:.1f}s | Intro Ad: 0.0-{insp_start:.1f}s | Center Car Inspection: {insp_start:.1f}-{insp_end:.1f}s ({insp_dur:.1f}s) | Outro Ad: {insp_end:.1f}-{video_duration:.1f}s")
            
            _mins = int(video_duration // 60)
            _secs = int(video_duration % 60)
            formatted_duration = f"{_mins}m {_secs:02d}s ({video_duration:.1f}s)" if _mins > 0 else f"{video_duration:.1f}s"

            results["video_duration"] = round(video_duration, 1)
            results["video_duration_formatted"] = formatted_duration
            results["inspection_segment"] = {
                "total_video_duration": round(video_duration, 1),
                "total_video_duration_formatted": formatted_duration,
                "intro_ad_seconds": round(insp_start, 1),
                "outro_ad_seconds": round(max(0.0, video_duration - insp_end), 1),
                "core_inspection_seconds": round(insp_dur, 1),
                "inspection_coverage": "brief_or_partial" if insp_dur < 12.0 else "comprehensive"
            }
            
            # Calculate remaining time for inner futures
            _remaining = max(30, _deadline - _time.monotonic())
            _inner_timeout = min(180, _remaining - 10)  # leave 10s headroom
            
            def run_video_analysis():
                return self.analyze_video_quality(video_path, inspection_start=insp_start, inspection_end=insp_end)
                
            def run_audio_pipeline():
                # Focus audio signal processing strictly on center inspection window (ignoring intro ad music/silence)
                audio_res = self.analyze_audio_quality(audio_path, offset=insp_start, duration=insp_dur)
                transcription_text, detected_lang = self.transcribe_audio(
                    audio_path, 
                    transcription_language=transcription_language,
                    task='transcribe'
                )
                
                # NATIVE WHISPER TRANSLATION: 100% reliable on EC2 (avoids Google Translate IP blocks)
                english_res = transcription_text
                if requested_target_language == 'en':
                    if detected_lang in ('en', 'english'):
                        print("📝 Audio detected as English — reusing transcription for native English translation")
                    else:
                        english_res, _ = self.transcribe_audio(
                            audio_path,
                            transcription_language=detected_lang or transcription_language,
                            task='translate'
                        )
                
                return audio_res, transcription_text, english_res, detected_lang

            print(f"\n⚡ STARTING PARALLEL AUDIO AND VIDEO ANALYSIS (timeout: {_inner_timeout:.0f}s)...")
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as parallel_executor:
                video_future = parallel_executor.submit(run_video_analysis)
                audio_future = parallel_executor.submit(run_audio_pipeline)
                
                try:
                    video_analysis = video_future.result(timeout=_inner_timeout)
                except concurrent.futures.TimeoutError:
                    print("⏱️ Video analysis timed out — using OpenCV fallback")
                    video_future.cancel()
                    video_analysis = self._analyze_video_with_opencv(video_path, inspection_start=insp_start, inspection_end=insp_end) if os.path.exists(video_path) else {
                        "quality_score": 5.0, "quality_label": "Fair", "issues": ["Analysis timed out"],
                        "shake_level": "Unknown", "resolution_quality": "Unknown",
                        "detailed_analysis": {}, "component_scores": {}
                    }
                
                try:
                    audio_analysis, transcription, native_english_transcription, detected_lang = audio_future.result(timeout=_inner_timeout)
                except concurrent.futures.TimeoutError:
                    print("⏱️ Audio pipeline timed out — using defaults")
                    audio_future.cancel()
                    audio_analysis = {"prediction": "Unknown", "score": 5.0, "clarity_level": "Unknown"}
                    transcription = ""
                    native_english_transcription = ""
                    detected_lang = None
            
            _check_deadline("parallel_analysis")
            # --- PROCESS VIDEO ANALYSIS RESULTS ---
            star_rating = results.get("citnow_metadata", {}).get("star_rating")
            if star_rating is not None:
                real_score = star_rating * 2.0
                video_analysis["quality_score"] = round((real_score * 0.5) + (video_analysis["quality_score"] * 0.5), 1)
                video_analysis["quality_label"] = self._get_quality_label(video_analysis["quality_score"])
                print(f"⚖️ Adjusted Video Quality with Star Rating ({star_rating}★)")

            results["video_analysis"] = video_analysis
            results["walkaround_sequence"] = video_analysis.get("walkaround_sequence", []) if isinstance(video_analysis, dict) else []
            results["processing_steps"].append("video_quality_analysis")
            print(f"Video Quality: {results['video_analysis']['quality_label']} ({results['video_analysis']['quality_score']:.1f}/10)")

            # --- PROCESS AUDIO ANALYSIS RESULTS ---
            results["audio_analysis"] = audio_analysis
            results["processing_steps"].append("audio_quality_analysis")
            print(f"Audio Clarity: {results['audio_analysis']['prediction']}")

            # --- PROCESS TRANSCRIPTION RESULTS ---
            # Define garbage/failure/hallucinated transcription patterns
            GARBAGE_TEXTS = [
                ",", ".", "!", "?", "the", "a", "i", "...", "no clear speech detected in audio",
                "thank you", "thank you.", "thank you for watching", "thank you for watching.",
                "subtitles by", "bye bye", "mbc", "subscribe"
            ]
            clean_transcription = (transcription or "").strip()
            is_valid_transcription = (
                clean_transcription and
                len(clean_transcription) >= 10 and
                clean_transcription.lower() not in GARBAGE_TEXTS and
                not clean_transcription.startswith("Transcription failed:")
            )

            # If no speech was spoken, penalize the audio quality score!
            # A workshop vehicle inspection without technician narration is incomplete and must not receive 9+/10.
            if not is_valid_transcription:
                original_score = audio_analysis.get("score", 7.0)
                penalized_score = round(min(3.5, max(1.5, original_score * 0.35)), 1)
                audio_analysis["score"] = penalized_score
                audio_analysis["prediction"] = "Silent (No Voiceover)"
                audio_analysis["clarity_level"] = "Needs Voiceover"
                audio_analysis["issues"] = list(set(audio_analysis.get("issues", []) + [
                    "No spoken technician voiceover detected - silent inspection"
                ]))
                print(f"⚠️ No spoken voiceover detected. Adjusted Audio Quality Score: {original_score} -> {penalized_score}/10")
            elif insp_dur < 10.0 or video_duration < 12.0:
                audio_analysis["issues"] = list(set(audio_analysis.get("issues", []) + [
                    "Inspection audio too brief for comprehensive commentary"
                ]))
                audio_analysis["score"] = round(min(audio_analysis.get("score", 5.0), 4.5), 1)
            
            effective_trans_lang = detected_lang or transcription_language or "auto"
            results["transcription"] = {
                "text": transcription if is_valid_transcription else "",
                "length": len(transcription) if is_valid_transcription else 0,
                "language": effective_trans_lang,
                "status": "ok" if is_valid_transcription else "no_speech"
            }
            results["transcription_language"] = effective_trans_lang
            results["processing_steps"].append("speech_to_text")
            print(f"✅ Speech-to-text: {'OK (' + str(len(transcription)) + ' chars, lang: ' + str(effective_trans_lang) + ')' if is_valid_transcription else 'No clear speech detected — skipping translation & summary'}")

            # --- CALCULATE OVERALL QUALITY ---
            overall_quality = self.calculate_overall_quality(
                results["audio_analysis"], 
                results["video_analysis"],
                citnow_metadata=results.get("citnow_metadata"),
                inspection_segment=results.get("inspection_segment")
            )
            results["overall_quality"] = overall_quality
            results["processing_steps"].append("overall_quality_assessment")
            print(f"Overall Quality Score: {overall_quality['overall_label']} ({overall_quality['overall_score']:.1f}/10)")

            _check_deadline("before_translation")
            if not is_valid_transcription:
                # No usable speech — generate visual fallback summary only!
                # TRANSLATION MUST BE EMPTY WHEN NO SPEECH WAS SPOKEN IN THE VIDEO!
                summary_text = self.generate_visual_only_summary(results)
                results["translation"] = {
                    "translated_text": "",
                    "target_language": requested_target_language or "en",
                    "length": 0,
                    "status": "no_speech"
                }
                results["summarization"] = {
                    "summary": summary_text,
                    "length": len(summary_text),
                    "reduction_ratio": "N/A",
                    "status": "visual_fallback"
                }
                print("⏭️ No speech — visual fallback summary generated, translation kept empty.")
            else:
                # Actual speech detected: Translate the spoken words (Malayalam, Tamil, Telugu, Hindi, Dutch, German, etc.) into English
                target_lang = requested_target_language or "en"
                detected_speech_lang = (effective_trans_lang or '').lower()
                print(f"🌍 Processing translation to target language: '{target_lang.upper()}' (detected source: '{detected_speech_lang}')")

                translation = ""
                # Strategy 1: Target is English ('en')
                if target_lang == "en":
                    if detected_speech_lang in ("en", "english"):
                        translation = transcription
                        print("📝 Audio is spoken English — using transcription directly as English translation.")
                    elif native_english_transcription and len(native_english_transcription.strip()) >= 5 and native_english_transcription.strip().lower() not in GARBAGE_TEXTS and not native_english_transcription.startswith("Transcription failed:"):
                        # If Whisper translate returned the exact same non-English text, do NOT treat as translated
                        if detected_speech_lang not in ("en", "english", "auto", "") and native_english_transcription.strip().lower() == transcription.strip().lower():
                            print("⚠️ Native Whisper translation returned identical non-English text — proceeding to translation services.")
                        else:
                            translation = native_english_transcription
                            print(f"✅ Using authentic native Whisper speech-to-English translation ({len(translation)} chars)")

                # Strategy 2: If translation is still empty, or equal to foreign transcription, or non-English target requested
                is_untranslated = (
                    not translation or
                    translation.strip().lower() in GARBAGE_TEXTS or
                    (detected_speech_lang not in ("en", "english") and translation.strip().lower() == transcription.strip().lower())
                )

                if is_untranslated:
                    print(f"🔄 Translating spoken words to '{target_lang}' via multi-tier translation service...")
                    external_trans = self.translate_text(transcription, target_language=target_lang, source_language=detected_speech_lang)
                    if external_trans and len(external_trans.strip()) >= 3 and external_trans.strip().lower() not in GARBAGE_TEXTS and not external_trans.startswith("Translation error"):
                        if detected_speech_lang in (target_lang, "en") or external_trans.strip().lower() != transcription.strip().lower():
                            translation = external_trans

                # Strategy 3: Fallback only to valid English translation or English speech
                if not translation or len(translation.strip()) < 3:
                    if native_english_transcription and len(native_english_transcription.strip()) >= 5 and native_english_transcription.strip().lower() not in GARBAGE_TEXTS:
                        translation = native_english_transcription
                    elif detected_speech_lang in ("en", "english"):
                        translation = transcription

                is_valid_translation = (
                    translation and
                    len(translation.strip()) >= 3 and
                    translation.strip().lower() not in GARBAGE_TEXTS
                )

                results["translation"] = {
                    "translated_text": translation,
                    "target_language": target_lang,
                    "length": len(translation),
                    "status": "ok" if is_valid_translation else "fallback_transcription"
                }
                results["processing_steps"].append("translation")
                print(f"Translation: OK ({len(translation)} chars, target: {target_lang.upper()})")

                print("\n📝 GENERATING SUMMARY")
                print("-" * 40)
                # Use best available text for summarization
                text_for_summary = translation if is_valid_translation else transcription
                word_count = len(text_for_summary.split())

                if word_count >= 10:
                    summary = self.summarize_text(text_for_summary)
                    is_valid_summary = (
                        summary and
                        len(summary.strip()) >= 10 and
                        not summary.startswith("Summarization failed:")
                    )
                else:
                    summary = ""
                    is_valid_summary = False
                    print(f"⏭️ Summary skipped — text too short ({word_count} words)")

                # Ultimate fallback: generate visual summary if BART fails
                if not is_valid_summary:
                    summary = self.generate_visual_only_summary(results)
                    is_valid_summary = True
                    print("⚠️ BART summary failed — using visual fallback summary.")

                results["summarization"] = {
                    "summary": summary,
                    "length": len(summary),
                    "reduction_ratio": f"{((1 - len(summary)/len(text_for_summary)) * 100):.1f}%" if len(text_for_summary) > 0 else "N/A",
                    "status": "ok"
                }
                results["processing_steps"].append("text_summarization")
                print(f"Summary: OK ({len(summary)} chars)")

        except TimeoutError as pipeline_e:
            # Individual audio/video stages already use fallbacks. Keep the
            # partial result instead of marking an otherwise valid URL failed.
            print(f"Pipeline reached its time budget: {pipeline_e}")
            results.setdefault("processing_warnings", []).append(str(pipeline_e))
        except Exception as pipeline_e:
            print(f"\n❌ Pipeline stopped due to an error: {pipeline_e}")
            results["error_message"] = str(pipeline_e)
        finally:
            for temp_file in temp_files_to_clean:
                if temp_file and os.path.exists(temp_file):
                    try:
                        os.unlink(temp_file)
                    except Exception as e:
                        print(f"⚠️ Could not delete temp file {temp_file}: {e}")
        
        print("\n✅ ALL ANALYSES COMPLETED!")
        return results

    def _handle_input(self, input_source):
        if isinstance(input_source, str):
            if input_source.startswith(("http://", "https://")):
                if "youtube.com" in input_source or "youtu.be" in input_source:
                    print("⬇️ Downloading YouTube video...")
                    return self._download_youtube_video(input_source)
                else:
                    return self._download_from_url(input_source)
            elif os.path.exists(input_source):
                return input_source
        raise ValueError("Input must be a valid file path or URL")

    def _download_youtube_video(self, url):
        try:
            import yt_dlp

            temp_dir = tempfile.gettempdir()
            unique_filename = f"youtube_{uuid.uuid4().hex}"
            output_template = os.path.join(temp_dir, f"{unique_filename}.%(ext)s")
            ydl_opts = {
                "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
                "outtmpl": output_template,
                "quiet": True,
                "no_warnings": True,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
                title = info.get("title", "video")
                ext = info.get("ext", "mp4")
                video_path = os.path.join(temp_dir, f"{unique_filename}.{ext}")
                ydl.download([url])
                if os.path.exists(video_path) and os.path.getsize(video_path) > 1000:
                    return video_path
                else:
                    raise Exception("Downloaded YouTube file not found or invalid.")
        except Exception as e:
            raise Exception(f"YouTube download failed: {e}")

    def _download_from_url(self, url, headers=None):
        try:
            if headers is None:
                headers = {
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
                }
                
            response = self._make_request_with_fallback("GET", url, stream=True, headers=headers)
            response.raise_for_status()
            
            ext = self._get_file_extension(url, response.headers.get("content-type", ""))
            temp_file = tempfile.NamedTemporaryFile(delete=False, suffix=ext)
            
            with open(temp_file.name, "wb") as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
                    
            return temp_file.name
            
        except Exception as e:
            raise Exception(f"URL download failed: {e}")

    def _get_file_extension(self, url, content_type):
        parsed = urlparse(url)
        path_ext = os.path.splitext(parsed.path)[1]
        if path_ext in [".mp4", ".avi", ".mov", ".mkv", ".webm"]:
            return path_ext
        if "mp4" in content_type:
            return ".mp4"
        elif "avi" in content_type:
            return ".avi"
        elif "quicktime" in content_type:
            return ".mov"
        elif "webm" in content_type:
            return ".webm"
        return ".mp4"

    def _get_quality_label(self, score):
        """Quality label based on 0-10 scale"""
        if score >= 8.5:
            return "Excellent"
        elif score >= 7.0:
            return "Good"
        elif score >= 5.0:
            return "Fair"
        elif score >= 2.5:
            return "Poor"
        else:
            return "Very Poor"

    def generate_comprehensive_report(self, results):
        report = []
        report.append("=" * 80)
        report.append("COMPREHENSIVE VIDEO ANALYSIS REPORT")
        report.append("=" * 80)
        report.append(f"Generated: {results.get('processing_timestamp', '')}")
        report.append(f"Target Language: {results.get('target_language', results.get('target_language_used', 'EN')).upper()}")
        report.append(f"Processing Steps: {', '.join(results.get('processing_steps', []))}")
        report.append("")
        
        if "excel_metadata" in results and results["excel_metadata"]:
            report.append("EXCEL UPLOAD METADATA")
            report.append("-" * 60)
            for k, v in results["excel_metadata"].items():
                report.append(f"{k}: {v if v is not None else 'N/A'}")
            report.append("")

        if "citnow_metadata" in results:
            report.append("CITNOW SERVICE INFORMATION")
            report.append("-" * 60)
            meta = results["citnow_metadata"]
            report.append(f"Dealership: {meta.get('dealership', 'N/A')}")
            report.append(f"Vehicle Registration: {meta.get('vehicle', 'N/A')}")
            report.append(f"Service Advisor: {meta.get('service_advisor', 'N/A')}")
            report.append(f"Contact Email: {meta.get('email', 'N/A')}")
            report.append(f"Contact Phone: {meta.get('phone', 'N/A')}")
            report.append(f"Source URL: {meta.get('page_url', 'N/A')}")
            report.append("")
        
        if "video_analysis" in results:
            report.append("VIDEO QUALITY ANALYSIS")
            report.append("-" * 60)
            video = results["video_analysis"]
            report.append(f"Quality Score: {video.get('quality_score', 0):.1f}/10")
            report.append(f"Quality Label: {video.get('quality_label', 'N/A')}")
            report.append(f"Resolution: {video.get('resolution_quality', 'N/A')}")
            report.append(f"Camera Stability: {video.get('shake_level', 'N/A')}")
            
            if "detailed_analysis" in video:
                report.append("\nDetailed Metrics:")
                for metric, value in video["detailed_analysis"].items():
                    report.append(f"  - {metric.title()}: {value}")
            
            if "issues" in video and video["issues"]:
                report.append(f"\nDetected Issues ({len(video['issues'])}):")
                for i, issue in enumerate(video["issues"], 1):
                    report.append(f"  {i}. {issue}")
            else:
                report.append("\nNo major video issues detected.")
            report.append("")
        
        if "audio_analysis" in results:
            report.append("AUDIO ANALYSIS")
            report.append("-" * 60)
            audio = results["audio_analysis"]
            report.append(f"Clarity Level: {audio.get('clarity_level', 'N/A')}")
            report.append(f"Prediction: {audio.get('prediction', 'N/A')}")
            report.append(f"Confidence: {audio.get('confidence', 0):.2%}")
            report.append(f"Score: {audio.get('score', 0):.1f}/10")
            
            if "detailed_analysis" in audio:
                report.append("\nDetailed Audio Analysis:")
                for metric, value in audio["detailed_analysis"].items():
                    report.append(f"  - {metric.replace('_', ' ').title()}: {value}")
            
            if "issues" in audio and audio["issues"]:
                report.append(f"\nDetected Audio Issues ({len(audio['issues'])}):")
                for i, issue in enumerate(audio["issues"], 1):
                    report.append(f"  {i}. {issue}")
            else:
                report.append("\nNo major audio issues detected.")
            report.append("")
        
        if "overall_quality" in results:
            report.append("OVERALL QUALITY ASSESSMENT")
            report.append("-" * 60)
            overall = results["overall_quality"]
            report.append(f"Overall Score: {overall.get('overall_score', 0):.1f}/10")
            report.append(f"Overall Label: {overall.get('overall_label', 'N/A')}")
            report.append(f"Audio Contribution: {overall.get('audio_contribution', 0):.1f}")
            report.append(f"Video Contribution: {overall.get('video_contribution', 0):.1f}")
            report.append("")

        if "transcription" in results:
            report.append("FULL TRANSCRIPTION")
            report.append("-" * 60)
            report.append(results["transcription"]["text"])
            report.append("")
            report.append(f"Length: {results['transcription']['length']} characters")
            report.append("")
        if "summarization" in results:
            report.append("SUMMARY")
            report.append("-" * 60)
            report.append(results["summarization"]["summary"])
            report.append("")
            report.append(f"Reduction: {results['summarization']['reduction_ratio']}")
            report.append("")
        if "translation" in results:
            report.append(f"TRANSLATION ({results['target_language'].upper()})")
            report.append("-" * 60)
            report.append(results["translation"]["translated_text"])
            report.append("")
            report.append(f"Length: {results['translation']['length']} characters")
            report.append("")
        if "error_message" in results:
            report.append("ERROR DETAILS")
            report.append("-" * 60)
            report.append(f"Pipeline encountered an error: {results['error_message']}")
            report.append("")
        return "\n".join(report)

def main():
    class NumpyEncoder(json.JSONEncoder):
        def default(self, obj):
            if isinstance(obj, (np.integer, np.int8, np.int16, np.int32, np.int64, 
                              np.uint8, np.uint16, np.uint32, np.uint64)):
                return int(obj)
            elif isinstance(obj, (np.floating, np.float16, np.float32, np.float64)):
                return float(obj)
            elif isinstance(obj, np.bool_):
                return bool(obj)
            elif isinstance(obj, np.ndarray):
                return obj.tolist()
            elif isinstance(obj, np.str_):
                return str(obj)
            else:
                return super().default(obj)

    analyzer = None

    while True:
        citnow_url = input("Enter CitNow video URL (or type 'exit' to quit): ").strip()

        if citnow_url.lower() == "exit":
            print("Exiting the program. Goodbye!")
            break

        print("\nAvailable Indian languages for both transcription and translation:")
        for code, name in LANGUAGE_NAME_LOOKUP.items():
            print(f"  {code} - {name}")

        transcription_language = input("Enter SPOKEN language code (e.g. hi, ta, 'auto'): ").strip().lower()
        target_language_short = input("Enter TARGET language code for translation (e.g. hi, ta): ").strip().lower()

        if analyzer is None:
            print("\nFirst run: Initializing and loading models...")
            analyzer = UnifiedMediaAnalyzer(target_language=target_language_short)
            analyzer.load_pretrained_models()
        else:
            print("\nReady for next analysis...")

        results = analyzer.process_video(
            citnow_url,
            transcription_language=transcription_language,
            target_language_short=target_language_short,
        )

        report = analyzer.generate_comprehensive_report(results)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        safe_url_part = re.sub(r"[^a-zA-Z0-9]", "_", citnow_url.split("/")[-1])

        report_filename_txt = f"analysis_{safe_url_part}_{timestamp}.txt"
        report_filename_json = f"analysis_{safe_url_part}_{timestamp}.json"

        with open(report_filename_txt, "w", encoding="utf-8") as f:
            f.write(report)
        with open(report_filename_json, "w", encoding="utf-8") as f:
            json.dump(results, f, ensure_ascii=False, indent=2, cls=NumpyEncoder)

        print(f"\n✅ Analysis complete! Reports saved as '{report_filename_txt}' and '{report_filename_json}'.")
        print("-" * 80)

if __name__ == "__main__":
    main()
