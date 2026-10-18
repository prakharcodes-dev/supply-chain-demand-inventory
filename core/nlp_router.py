import os
import re

try:
    import joblib
    import numpy as np
except ImportError:  # pragma: no cover
    joblib = None
    np = None


class NLPRouter:
    """
    JARVIS Natural Language Understanding & Intent Classifier (Phase 8 & 9).
    Maps natural language queries ("Can you launch Chrome?", "What time is it?", "Hey JARVIS")
    into categorized intents and executable tool parameters.

    Intent Categories:
      1. GREETING -> Wake word / greeting ("Hey JARVIS", "Hello", "Hi JARVIS").
      2. ACTION -> System navigation, app execution, file search, drive opening, web launch.
      3. INFO -> System health diagnostics, IP geolocation, real-time news, clock/date, chat history.
      4. CONVERSATION -> General knowledge synthesis / LLM response.
      5. UNSUPPORTED -> Explicit capability missing.

    Trained TF-IDF + MLP intent labels (12): BATTERY_STATUS, CPU_STATUS, GPU_STATUS, GREETING,
    OPEN_APP, OPEN_WEBSITE, PLAY_YOUTUBE, RAM_STATUS, STOP, STORAGE_STATUS, UNKNOWN, WIKIPEDIA_SEARCH.
    """

    _MODEL_PATH = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "models",
        "intent_model",
        "intent_classifier.pkl",
    )
    # Minimum softmax probability from MLPClassifier.predict_proba; below this -> UNKNOWN.
    CONFIDENCE_THRESHOLD = 0.30

    _model_bundle = None
    _model_load_failed = False
    _model_missing_warned = False

    # Synonym mappings for natural language app/website normalization
    APP_SYNONYMS = {
        "browser": "chrome",
        "chrome": "chrome",
        "google": "chrome",
        "web browser": "chrome",
        "notepad": "notepad",
        "text editor": "notepad",
        "calculator": "calc",
        "terminal": "cmd",
        "command prompt": "cmd",
        "code": "code",
        "vs code": "code",
        "vscode": "code"
    }

    SITE_SYNONYMS = {
        "youtube": "youtube.com",
        "google": "google.com",
        "github": "github.com",
        "wikipedia": "wikipedia.org",
        "gmail": "mail.google.com"
    }

    GREETING_PHRASES = [
        "hey jarvis", "hey jardvis", "hey jarvius", "hi jarvis", "hi jardvis", "hi jarvius",
        "hello jarvis", "hello jardvis", "hello jarvius",
        "jarvis", "jardvis", "namaste jarvis", "namaste", "hello", "hi", "hey"
    ]

    _ML_INTENT_NAMES = frozenset({
        "BATTERY_STATUS", "CPU_STATUS", "GPU_STATUS", "GREETING", "OPEN_APP", "OPEN_WEBSITE",
        "PLAY_YOUTUBE", "RAM_STATUS", "STOP", "STORAGE_STATUS", "UNKNOWN", "WIKIPEDIA_SEARCH",
    })

    @classmethod
    def _load_intent_model(cls):
        if cls._model_bundle is not None or cls._model_load_failed:
            return cls._model_bundle
        if joblib is None or not os.path.isfile(cls._MODEL_PATH):
            cls._model_load_failed = True
            return None
        try:
            cls._model_bundle = joblib.load(cls._MODEL_PATH)
        except Exception:
            cls._model_load_failed = True
            cls._model_bundle = None
        return cls._model_bundle

    @classmethod
    def _predict_ml_intent(cls, query):
        """
        Returns (intent_label, confidence) using the trained classifier, or None if unavailable.
        """
        bundle = cls._load_intent_model()
        if not bundle or not query or not str(query).strip():
            return None

        vectorizer = bundle["vectorizer"]
        model = bundle["model"]
        id2label = bundle["id2label"]

        raw = str(query).lower().strip()
        normalized = re.sub(r'[^\w\s]', '', raw).strip()
        candidate_texts = [raw]
        stripped = cls._strip_wake_phrase(normalized)
        if stripped and stripped not in candidate_texts:
            candidate_texts.append(stripped)
        if normalized not in candidate_texts:
            candidate_texts.append(normalized)

        best_label = "UNKNOWN"
        best_confidence = 0.0
        for text in candidate_texts:
            if not text:
                continue
            vec = vectorizer.transform([text])
            probs = model.predict_proba(vec)[0]
            pred_id = int(np.argmax(probs))
            confidence = float(probs[pred_id])
            label = id2label[pred_id]
            if label not in cls._ML_INTENT_NAMES:
                label = "UNKNOWN"
            if confidence > best_confidence:
                best_confidence = confidence
                best_label = label
        return best_label, best_confidence

    @classmethod
    def _attach_ml_metadata(cls, result, ml_intent, confidence):
        enriched = dict(result)
        enriched["ml_intent"] = ml_intent
        enriched["ml_confidence"] = confidence
        return enriched

    @classmethod
    def _unknown_intent_result(cls, confidence):
        return {
            "intent_type": "UNSUPPORTED",
            "action_name": "unknown",
            "normalized_target": "",
            "requires_confirmation": False,
            "ml_intent": "UNKNOWN",
            "ml_confidence": confidence,
        }

    @classmethod
    def _normalize_text(cls, query):
        raw_text = query.lower().strip()
        text = re.sub(r'[^\w\s]', '', raw_text).strip()
        return raw_text, text

    @classmethod
    def _strip_wake_phrase(cls, text):
        for gp in [
            "hey jarvis", "hey jardvis", "hey jarvius", "hi jarvis", "hi jardvis", "hi jarvius",
            "hello jarvis", "hello jardvis", "hello jarvius", "namaste jarvis", "jarvis", "jardvis",
        ]:
            if text.startswith(gp + " "):
                return text[len(gp):].strip()
        return text

    @classmethod
    def _extract_app_target(cls, text):
        text = cls._strip_wake_phrase(text)
        if any(text.startswith(prefix) for prefix in [
            "open ", "launch ", "run ", "start ", "can you open ", "could you launch ",
            "please open ", "would you run ",
        ]):
            target = re.sub(
                r'^(can you open|could you launch|please open|would you run|open|launch|run|start)\s+(my\s+)?',
                '',
                text,
            ).strip()
            return cls.APP_SYNONYMS.get(target, target)
        for key, normalized in cls.APP_SYNONYMS.items():
            if key in text.split():
                return normalized
        return text.strip() or "application"

    @classmethod
    def _extract_folder_search_target(cls, text):
        text = cls._strip_wake_phrase(text)
        match = re.search(
            r"\b(?:find|locate|search for)\s+(.+?)\s+folder\b",
            text,
        )
        if match:
            target = match.group(1).strip()
        else:
            match = re.search(r"\b(?:find|locate|search for)\s+(?:the\s+)?folder\s+(.+)$", text)
            target = match.group(1).strip() if match else None
        if target:
            target = re.sub(r"\s+(?:in|on|from)\s+(?:the\s+)?[a-z]\s+drive\b.*$", "", target)
            target = re.sub(r"\s+(?:in|on|from)\s+(?:my\s+)?(?:computer|pc|laptop)\b.*$", "", target)
            target = re.sub(r"^(?:(?:please|can you|could you)\s+)+", "", target)
            target = re.sub(r"^(?:(?:me|my|the|a|an)\s+)+", "", target)
            target = re.sub(r"\s+", " ", target).strip(" .?!\t")
            return target or None
        return None

    @classmethod
    def _extract_folder_count_target(cls, text):
        text = cls._strip_wake_phrase(text)
        if not re.search(r"\b(?:how many|count|number of)\b", text):
            return None
        if not re.search(r"\bfolders?\b", text):
            return None
        drive_match = re.search(r"\b([a-z])\s+drive\b|\bdrive\s+([a-z])\b", text)
        if drive_match:
            return (drive_match.group(1) or drive_match.group(2)).upper()
        return "C"

    @classmethod
    def _extract_website_target(cls, text):
        text = cls._strip_wake_phrase(text)

        # 1. Check known site synonyms as whole words
        for s_key, s_domain in cls.SITE_SYNONYMS.items():
            if re.search(r'\b' + re.escape(s_key) + r'\b', text):
                return s_domain

        # 2. Check explicit domain pattern (e.g. stackoverflow.com, reddit.com)
        domain_match = re.search(r'\b([a-zA-Z0-9-]+\.(?:com|org|net|io|edu|gov|co|in|dev|app|ai|me))\b', text, re.IGNORECASE)
        if domain_match:
            return domain_match.group(1)

        # 3. Check explicit navigation command prefix (e.g., "visit github", "navigate to google.com", "open website ...")
        nav_match = re.search(r'^(?:go to|visit|navigate to|open|launch|take me to)\s+(?:the\s+)?(?:website\s+|site\s+)?([a-zA-Z0-9.-]+)$', text, re.IGNORECASE)
        if nav_match:
            target = nav_match.group(1).strip()
            if target and target not in ["bathroom", "next", "one", "school", "store", "work", "sleep", "bed", "home", "house"]:
                return cls.SITE_SYNONYMS.get(target, target)

        return None

    @classmethod
    def _map_ml_intent_to_result(cls, ml_intent, query, text):
        """Maps a confident ML intent label to the legacy Jarvius router response shape."""
        if ml_intent == "GREETING":
            return {
                "intent_type": "GREETING",
                "action_name": "greeting",
                "normalized_target": "jarvis",
                "requires_confirmation": False,
            }
        if ml_intent == "OPEN_APP":
            return {
                "intent_type": "ACTION",
                "action_name": "open_application",
                "normalized_target": cls._extract_app_target(text),
                "requires_confirmation": False,
            }
        if ml_intent == "OPEN_WEBSITE":
            target = cls._extract_website_target(text)
            if not target:
                return None
            return {
                "intent_type": "ACTION",
                "action_name": "launch_website",
                "normalized_target": target,
                "requires_confirmation": False,
            }
        if ml_intent == "PLAY_YOUTUBE":
            return {
                "intent_type": "ACTION",
                "action_name": "launch_website",
                "normalized_target": "youtube.com",
                "requires_confirmation": False,
            }
        if ml_intent in ("BATTERY_STATUS", "CPU_STATUS", "GPU_STATUS", "RAM_STATUS", "STORAGE_STATUS"):
            return {
                "intent_type": "INFO",
                "action_name": "system_health",
                "normalized_target": ml_intent.lower(),
                "requires_confirmation": False,
            }
        if ml_intent == "WIKIPEDIA_SEARCH":
            return {
                "intent_type": "CONVERSATION",
                "action_name": "general_topic",
                "normalized_target": query.strip(),
                "requires_confirmation": False,
            }
        if ml_intent == "STOP":
            return {
                "intent_type": "ACTION",
                "action_name": "stop",
                "normalized_target": "speech",
                "requires_confirmation": False,
            }
        if ml_intent == "UNKNOWN":
            return {
                "intent_type": "UNSUPPORTED",
                "action_name": "unknown",
                "normalized_target": "",
                "requires_confirmation": False,
            }
        return None

    @classmethod
    def _classify_intent_rules(cls, query, text):
        """Rule-based intent classification (original Jarvius heuristics)."""
        if text in cls.GREETING_PHRASES:
            return {
                "intent_type": "GREETING",
                "action_name": "greeting",
                "normalized_target": "jarvis",
                "requires_confirmation": False
            }

        text = cls._strip_wake_phrase(text)

        drive_command = re.fullmatch(
            r"(?:(?:open|go to)\s+)?(?:the\s+)?(?:([a-z])\s*drive|drive\s*([a-z])|drive)(?:\s+please)?",
            text,
        )
        if drive_command:
            drive_let = (drive_command.group(1) or drive_command.group(2) or "C").upper()
            return {
                "intent_type": "ACTION",
                "action_name": "open_drive",
                "normalized_target": drive_let,
                "requires_confirmation": False
            }

        if any(kw in text for kw in ["search file", "find file", "locate file", "search for file"]):
            target = re.sub(r'.*?(search file|find file|locate file|search for file)\s*', '', text).strip()
            return {
                "intent_type": "ACTION",
                "action_name": "search_file",
                "normalized_target": target,
                "requires_confirmation": False
            }

        folder_target = re.sub(r"^(?:open|launch|run|start|go to)\s+", "", text).strip()
        folder_target = re.sub(r"\s+folder$", "", folder_target)
        folder_target = re.sub(r"^(?:my|the)\s+", "", folder_target)
        folder_aliases = {
            "download": "downloads", "downloads": "downloads",
            "document": "documents", "documents": "documents",
            "desktop": "desktop", "picture": "pictures", "pictures": "pictures",
            "photo": "photos", "photos": "photos", "video": "videos", "videos": "videos",
            "music": "music",
        }
        if folder_target in folder_aliases:
            return {
                "intent_type": "ACTION",
                "action_name": "open_folder",
                "normalized_target": folder_aliases[folder_target],
                "requires_confirmation": False
            }

        if any(kw in text for kw in ["website", "site", ".com", ".org", ".io", ".net"]) or any(re.search(r'\b' + re.escape(s) + r'\b', text) for s in cls.SITE_SYNONYMS.keys()):
            target = cls._extract_website_target(text)
            if target:
                return {
                    "intent_type": "ACTION",
                    "action_name": "launch_website",
                    "normalized_target": target,
                    "requires_confirmation": False
                }

        if any(text.startswith(prefix) for prefix in ["open ", "launch ", "run ", "start ", "can you open ", "could you launch ", "please open ", "would you run "]):
            target = re.sub(r'^(can you open|could you launch|please open|would you run|open|launch|run|start)\s+(my\s+)?', '', text).strip()
            normalized = cls.APP_SYNONYMS.get(target, target)
            return {
                "intent_type": "ACTION",
                "action_name": "open_application",
                "normalized_target": normalized,
                "requires_confirmation": False
            }

        if "clear history" in text or "delete history" in text or "reset chat" in text:
            return {
                "intent_type": "ACTION",
                "action_name": "clear_history",
                "normalized_target": "history",
                "requires_confirmation": True
            }

        if any(kw in text for kw in ["analyze system", "system health", "diagnose", "pc status", "my pc", "hardware", "cpu", "ram", "battery", "storage"]):
            return {
                "intent_type": "INFO",
                "action_name": "system_health",
                "normalized_target": "system",
                "requires_confirmation": False
            }

        if any(kw in text for kw in ["location", "where am i", "my location", "ip address", "city", "country"]):
            return {
                "intent_type": "INFO",
                "action_name": "location",
                "normalized_target": "location",
                "requires_confirmation": False
            }

        if "news" in text:
            return {
                "intent_type": "INFO",
                "action_name": "real_time_news",
                "normalized_target": "news",
                "requires_confirmation": False
            }

        if any(kw in text for kw in ["time", "clock", "date", "day", "today"]):
            return {
                "intent_type": "INFO",
                "action_name": "time_date",
                "normalized_target": "time",
                "requires_confirmation": False
            }

        if any(kw in text for kw in ["history", "past chat", "previous conversation", "saved chat"]):
            return {
                "intent_type": "INFO",
                "action_name": "load_history",
                "normalized_target": "history",
                "requires_confirmation": False
            }

        if any(text.startswith(prefix) for prefix in ["what is ", "who is ", "tell me about ", "explain ", "how to ", "what are "]):
            return {
                "intent_type": "CONVERSATION",
                "action_name": "general_topic",
                "normalized_target": text,
                "requires_confirmation": False
            }

        return {
            "intent_type": "CONVERSATION",
            "action_name": "general_topic",
            "normalized_target": text,
            "requires_confirmation": False
        }

    @classmethod
    def _classify_intent_rules_non_ml(cls, query, text):
        """
        Rule-based routes for Jarvius features outside the 12-label ML model.
        Used when ML returns UNKNOWN or low confidence (avoid guessing OPEN_APP, etc.).
        """
        text = cls._strip_wake_phrase(text)

        drive_command = re.fullmatch(
            r"(?:(?:open|go to)\s+)?(?:the\s+)?(?:([a-z])\s*drive|drive\s*([a-z])|drive)(?:\s+please)?",
            text,
        )
        if drive_command:
            drive_let = (drive_command.group(1) or drive_command.group(2) or "C").upper()
            return {
                "intent_type": "ACTION",
                "action_name": "open_drive",
                "normalized_target": drive_let,
                "requires_confirmation": False,
            }

        if any(kw in text for kw in ["search file", "find file", "locate file", "search for file"]):
            target = re.sub(r'.*?(search file|find file|locate file|search for file)\s*', '', text).strip()
            return {
                "intent_type": "ACTION",
                "action_name": "search_file",
                "normalized_target": target,
                "requires_confirmation": False,
            }

        folder_target = re.sub(r"^(?:open|launch|run|start|go to)\s+", "", text).strip()
        folder_target = re.sub(r"\s+folder$", "", folder_target)
        folder_target = re.sub(r"^(?:my|the)\s+", "", folder_target)
        folder_aliases = {
            "download": "downloads", "downloads": "downloads",
            "document": "documents", "documents": "documents",
            "desktop": "desktop", "picture": "pictures", "pictures": "pictures",
            "photo": "photos", "photos": "photos", "video": "videos", "videos": "videos",
            "music": "music",
        }
        if folder_target in folder_aliases:
            return {
                "intent_type": "ACTION",
                "action_name": "open_folder",
                "normalized_target": folder_aliases[folder_target],
                "requires_confirmation": False,
            }

        if any(kw in text for kw in ["location", "where am i", "my location", "ip address", "city", "country"]):
            return {
                "intent_type": "INFO",
                "action_name": "location",
                "normalized_target": "location",
                "requires_confirmation": False,
            }

        if "news" in text:
            return {
                "intent_type": "INFO",
                "action_name": "real_time_news",
                "normalized_target": "news",
                "requires_confirmation": False,
            }

        if any(kw in text for kw in ["time", "clock", "date", "day", "today"]):
            return {
                "intent_type": "INFO",
                "action_name": "time_date",
                "normalized_target": "time",
                "requires_confirmation": False,
            }

        if any(kw in text for kw in ["history", "past chat", "previous conversation", "saved chat"]):
            return {
                "intent_type": "INFO",
                "action_name": "load_history",
                "normalized_target": "history",
                "requires_confirmation": False,
            }

        return None

    @classmethod
    def _looks_like_conversation_request(cls, text):
        return bool(str(text or "").strip())

    @classmethod
    def _classify_supported_command(cls, text):
        text = cls._strip_wake_phrase(text)
        clean = re.sub(r"[^\w\s.]", "", text).strip()

        if re.fullmatch(r"(?:please )?(?:open|launch|start) (?:the )?phone link", clean):
            return {"intent_type": "ACTION", "action_name": "open_phone_link",
                    "normalized_target": "phone_link", "requires_confirmation": False}

        if re.search(r"\bcontacts?\b", clean) and re.match(r"^(?:who|what|list|show|display)\b", clean):
            return {"intent_type": "INFO", "action_name": "list_contacts",
                    "normalized_target": "local_contacts", "requires_confirmation": False}

        # Calls remain a deterministic local action: targets never go to Ollama.
        call_text = re.sub(r"^(?:(?:using\s+)?phone\s+link)\s+(?:to\s+)?", "", clean)
        call = re.fullmatch(r"(?:please\s+)?(?:call|phone|dial)(?:\s+(?:this\s+)?number)?(?:\s+(.+))?", call_text)
        if call:
            return {"intent_type": "ACTION", "action_name": "call_contact",
                    "normalized_target": (call.group(1) or "").strip(),
                    "requires_confirmation": False}

        if clean in cls.GREETING_PHRASES:
            return {"intent_type": "GREETING", "action_name": "greeting", "normalized_target": "jarvis", "requires_confirmation": False}

        if re.fullmatch(r"(?:stop|quiet|shh|stop speaking|shut up|cancel|hush|be quiet|silence|stop talking)", clean):
            return {"intent_type": "ACTION", "action_name": "stop", "normalized_target": "speech", "requires_confirmation": False}
        if re.fullmatch(r"(?:exit|quit|goodbye|bye|shutdown)", clean):
            return {"intent_type": "ACTION", "action_name": "exit", "normalized_target": "", "requires_confirmation": False}
        if clean in {"microphones", "mics", "mic", "list mics"} or re.fullmatch(r"(?:list|show|select|change) (?:my )?(?:microphones|mics|mic)", clean):
            return {"intent_type": "ACTION", "action_name": "microphones", "normalized_target": "", "requires_confirmation": False}
        if re.fullmatch(r"(?:list|show) (?:supported )?languages", clean) or clean in {"languages", "multilingual support"}:
            return {"intent_type": "INFO", "action_name": "list_languages", "normalized_target": "", "requires_confirmation": False}
        if re.fullmatch(r"(?:set|switch|change) (?:speech )?language(?: to [\w-]+)?", clean):
            return {"intent_type": "ACTION", "action_name": "set_language", "normalized_target": clean, "requires_confirmation": False}
        if re.fullmatch(r"(?:show|view|load|open) (?:my )?(?:chat )?history|(?:show|view) (?:my )?(?:past chats|saved chats|previous conversations)", clean):
            return {"intent_type": "INFO", "action_name": "load_history", "normalized_target": "history", "requires_confirmation": False}
        if re.search(r"\b(?:clear|delete|reset) (?:my )?(?:chat )?history\b", clean):
            return {"intent_type": "ACTION", "action_name": "clear_history", "normalized_target": "history", "requires_confirmation": True}

        drive = re.fullmatch(r"(?:(?:open|go to) )?(?:the )?([a-z]) drive", clean)
        if drive:
            return {"intent_type": "ACTION", "action_name": "open_drive", "normalized_target": drive.group(1).upper(), "requires_confirmation": False}
        folders = cls._extract_folder_search_target(clean)
        if folders:
            return {"intent_type": "ACTION", "action_name": "search_folder", "normalized_target": folders, "requires_confirmation": False}
        drive_count = cls._extract_folder_count_target(clean)
        if drive_count:
            return {"intent_type": "ACTION", "action_name": "count_folders", "normalized_target": drive_count, "requires_confirmation": False}
        if re.search(r"\b(?:find|search for|locate)\b", clean) and re.search(r"\bfiles?\b", clean):
            target = re.sub(r".*?\b(?:search for|search|find|locate)\s+(?:a |the )?files?\s*", "", clean).strip()
            target = target or re.sub(r".*?\b(?:search for|find|locate)\s+", "", clean).strip()
            return {"intent_type": "ACTION", "action_name": "search_file", "normalized_target": target, "requires_confirmation": False}

        if clean in {"system health", "pc status"} or re.fullmatch(r"(?:run|check|show|analy[sz]e|diagnose) (?:the )?system health", clean):
            return {"intent_type": "INFO", "action_name": "system_health", "normalized_target": "system", "requires_confirmation": False}
        if re.match(r"^(?:please )?(?:check|show|analy[sz]e|diagnose|monitor)\b", clean) and re.search(r"\b(?:system|pc|computer|cpu|processor|ram|memory|battery|gpu|storage|disk)\b", clean):
            return {"intent_type": "INFO", "action_name": "system_health", "normalized_target": "system", "requires_confirmation": False}
        if re.search(r"\b(?:my|this) (?:system|pc|computer)\b", clean) and re.search(r"\b(?:health|status|performance|usage)\b", clean):
            return {"intent_type": "INFO", "action_name": "system_health", "normalized_target": "system", "requires_confirmation": False}
        if re.fullmatch(r"(?:what is|how much is|check) my (?:cpu|processor|ram|memory|battery|gpu|storage|disk)(?: usage| status| level)?", clean):
            return {"intent_type": "INFO", "action_name": "system_health", "normalized_target": "system", "requires_confirmation": False}
        if re.fullmatch(r"how much (?:cpu|processor|ram|memory|battery|gpu|storage|disk)(?: usage| is left)? (?:am i using|is left|do i have)", clean):
            return {"intent_type": "INFO", "action_name": "system_health", "normalized_target": "system", "requires_confirmation": False}
        if re.fullmatch(r"how much (?:battery|ram|memory|storage) (?:is|do i have|is left|am i using)(?: remaining| free| available| left| used)?", clean):
            return {"intent_type": "INFO", "action_name": "system_health", "normalized_target": "system", "requires_confirmation": False}
        if re.fullmatch(r"(?:battery|cpu|processor|ram|memory|gpu|storage|disk)(?: status| usage| level)", clean):
            return {"intent_type": "INFO", "action_name": "system_health", "normalized_target": "system", "requires_confirmation": False}
        if re.fullmatch(r"(?:what is the |what s the )?(?:time|date|day)(?: today)?|what time is it(?: now)?|what is (?:today s )?date|what day is it", clean):
            return {"intent_type": "INFO", "action_name": "time_date", "normalized_target": "time", "requires_confirmation": False}
        if re.fullmatch(r"(?:where am i|what is my location|show my location|check my location|my ip address)", clean):
            return {"intent_type": "INFO", "action_name": "location", "normalized_target": "location", "requires_confirmation": False}
        if re.fullmatch(r"(?:show|get|read|what is the latest) (?:the )?(?:latest )?news(?: about [\w -]+)?", clean):
            return {"intent_type": "INFO", "action_name": "real_time_news", "normalized_target": "news", "requires_confirmation": False}
        if re.fullmatch(r"(?:fetch|show|get|read|give me) (?:the )?(?:latest )?(?:technology |tech |business |science |sports |world )?news", clean):
            return {"intent_type": "INFO", "action_name": "real_time_news", "normalized_target": "news", "requires_confirmation": False}

        if re.fullmatch(r"play (?:some )?(?:music|a song)(?: on youtube)?|play .+ on youtube", clean):
            return {"intent_type": "ACTION", "action_name": "launch_website", "normalized_target": "youtube.com", "requires_confirmation": False}

        nav = re.fullmatch(r"(?:can you |please )?(open|launch|run|start|visit|go to|navigate to)\s+(.+)", clean)
        if nav:
            verb, target = nav.groups()
            target = target.strip()
            if target.startswith(("website ", "site ")):
                target = target.split(" ", 1)[1]
            if verb in {"visit", "go to", "navigate to"} or target in cls.SITE_SYNONYMS or re.search(r"\.(?:com|org|net|io|edu|gov|co|in|dev|app|ai|me)$", target):
                site = cls._extract_website_target(target)
                if site:
                    return {"intent_type": "ACTION", "action_name": "launch_website", "normalized_target": site, "requires_confirmation": False}
            if target in {"downloads", "documents", "desktop", "pictures", "photos", "videos", "music", "downloads folder", "documents folder", "desktop folder"}:
                return {"intent_type": "ACTION", "action_name": "open_folder", "normalized_target": target.replace(" folder", ""), "requires_confirmation": False}
            if target == "youtube" or target == "youtube.com":
                return {"intent_type": "ACTION", "action_name": "launch_website", "normalized_target": "youtube.com", "requires_confirmation": False}
            if target in cls.APP_SYNONYMS or target in {"chrome", "notepad", "calc", "cmd", "code"}:
                return {"intent_type": "ACTION", "action_name": "open_application", "normalized_target": cls.APP_SYNONYMS.get(target, target), "requires_confirmation": False}
            if not re.search(r"\b(?:folder|directory)\b", target):
                return {"intent_type": "ACTION", "action_name": "open_application", "normalized_target": target, "requires_confirmation": False}
            return {"intent_type": "UNSUPPORTED", "action_name": "clarify_action", "normalized_target": target, "requires_confirmation": False}
        return None

    @classmethod
    def classify_intent(cls, query):
        """
        Parses raw natural language text and returns structured intent analysis:
        {
          "intent_type": "GREETING" | "ACTION" | "INFO" | "CONVERSATION" | "UNSUPPORTED",
          "action_name": str,
          "normalized_target": str,
          "requires_confirmation": bool,
          "ml_intent": str | None,
          "ml_confidence": float | None
        }
        """
        if not query or not str(query).strip():
            return {
                "intent_type": "UNSUPPORTED",
                "action_name": "unknown",
                "normalized_target": "",
                "requires_confirmation": False,
                "ml_intent": "UNKNOWN",
                "ml_confidence": None,
            }

        raw_command = str(query).strip()
        path_command = re.match(r"^(?:open|launch)\s+(.+)$", raw_command, re.IGNORECASE)
        if path_command:
            candidate_path = path_command.group(1).strip().strip('"')
            candidate_path = os.path.expandvars(os.path.expanduser(candidate_path))
            if os.path.exists(candidate_path):
                return {
                    "intent_type": "ACTION",
                    "action_name": "open_folder",
                    "normalized_target": candidate_path,
                    "requires_confirmation": False,
                    "ml_intent": None,
                    "ml_confidence": None,
                }

        _raw_text, text = cls._normalize_text(query)

        deterministic = cls._classify_supported_command(text)
        if deterministic:
            return cls._attach_ml_metadata(deterministic, None, None)

        return cls._attach_ml_metadata({
            "intent_type": "CONVERSATION",
            "action_name": "general_topic",
            "normalized_target": raw_command,
            "requires_confirmation": False,
        }, None, None)


if __name__ == "__main__":
    router = NLPRouter()

    ml_intent_tests = [
        ("BATTERY_STATUS", "check my battery"),
        ("RAM_STATUS", "how much RAM am I using"),
        ("CPU_STATUS", "what is my CPU usage"),
        ("GPU_STATUS", "check my GPU"),
        ("STORAGE_STATUS", "how much storage is free"),
        ("OPEN_APP", "open chrome"),
        ("OPEN_WEBSITE", "open github.com"),
        ("PLAY_YOUTUBE", "play music on youtube"),
        ("WIKIPEDIA_SEARCH", "who is Albert Einstein"),
        ("GREETING", "hey Jarvis"),
        ("STOP", "stop speaking"),
        ("UNKNOWN", "asdfghjkl random noise"),
    ]

    natural_variation_tests = [
        ("BATTERY_STATUS", "how much juice is left on my laptop"),
        ("RAM_STATUS", "can you tell me my memory usage"),
        ("CPU_STATUS", "how busy is my processor"),
        ("OPEN_WEBSITE", "take me to github"),
        ("PLAY_YOUTUBE", "put on some music from youtube"),
        ("WIKIPEDIA_SEARCH", "tell me about quantum computing"),
    ]

    print("=== Trained model intent coverage (12 labels) ===")
    bundle = NLPRouter._load_intent_model()
    if not bundle:
        print("[!] Model not loaded; ML path unavailable.")
    else:
        for expected, phrase in ml_intent_tests + natural_variation_tests:
            pred = NLPRouter._predict_ml_intent(phrase)
            routed = router.classify_intent(phrase)
            pred_label, conf = pred if pred else ("N/A", 0.0)
            routed_ml = routed.get("ml_intent")
            ok = "OK" if pred_label == expected else "MISMATCH"
            print(
                f"{ok} [{expected}] query={phrase!r} -> predict={pred_label} ({conf:.2f}) "
                f"route_ml={routed_ml} -> {routed['intent_type']}/{routed['action_name']}"
            )

    print("\n=== Legacy regression checks ===")
    print("Test 1 (Greeting):", router.classify_intent("Hey, Jardvis."))
    print("Test 2 (Strip wake phrase):", router.classify_intent("Hey JARVIS open Chrome"))
