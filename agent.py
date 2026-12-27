"""Local intent recognition and a confirmation-gated dialogue policy."""

import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import intents

BRANDS = json.loads(Path(__file__).with_name("brands.json").read_text(encoding="utf8"))


def policy(c):
    return {**BRANDS["default"], **BRANDS.get(c["brand"], {})}


IST = timezone(timedelta(hours=5, minutes=30))


def today():
    return datetime.now(IST).date()


COPY = {
    "help": "I’ll ask the delivery desk to help.|Desk ki team aapki madad karegi.|डिलीवरी टीम आपकी मदद करेगी।|டெலிவரி குழு உங்களுக்கு உதவும்.",
    "hello": "Hello! |Namaste! |नमस्ते! |வணக்கம்! ",
    "paid": "Payment link requested. Payment is still pending.|Payment link bhejne ki request hui hai. Payment baaki hai.|भुगतान लिंक का अनुरोध किया गया है। भुगतान अभी बाकी है।|கட்டண இணைப்பு கோரப்பட்டது. பணம் இன்னும் செலுத்தப்படவில்லை.",
    "reject": "That day is unavailable. |Us din delivery nahi ho sakti. |उस दिन डिलीवरी उपलब्ध नहीं है। |அந்த நாளில் டெலிவரி கிடையாது. ",
    "date": "Which day and slot works for delivery? Morning, afternoon or evening, within 3 days, excluding Sunday.|Delivery kis din aur slot mein chahiye? Subah, dopahar ya shaam, 3 din ke andar, Sunday chhodkar.|डिलीवरी किस दिन और किस समय चाहिए? अगले 3 दिनों में सुबह, दोपहर या शाम, रविवार छोड़कर।|எந்த நாள், எந்த நேரம் வசதி? 3 நாட்களுக்குள் காலை, மதியம் அல்லது மாலை. ஞாயிறு தவிர.",
    "CUSTOMER_NOT_REACHABLE": "We missed you. |Aapse contact nahi hua. |आपसे संपर्क नहीं हुआ। |உங்களைத் தொடர்பு கொள்ள முடியவில்லை. ",
    "FUTURE_DELIVERY_REQUESTED": "You requested a later delivery. |Aapko delivery baad mein chahiye thi. |आपने बाद में डिलीवरी माँगी थी। |பிறகு வரச் சொன்னீர்கள். ",
    "CUSTOMER_REFUSED": "Delivery was declined. Would you like another attempt or a return?|Delivery refuse hui thi. Dobara bhejein ya return karein?|डिलीवरी मना की गई थी। फिर भेजें या वापस करें?|டெலிவரி மறுக்கப்பட்டது. மீண்டும் அனுப்பவா அல்லது திருப்பி அனுப்பவா?",
    "COD_NOT_READY": "Cash unavailable? Switch to prepaid or choose a new slot.|Cash nahi tha? Online pay karein ya naya slot batayein.|नकद नहीं था? ऑनलाइन भुगतान या नया समय चुनें।|பணம் இல்லையா? ஆன்லைன் கட்டணம் அல்லது வேறு நேரம் தேர்வு செய்யுங்கள்.",
    "ADDRESS_ISSUE": "We could not locate you. Send house number, street, landmark and 6-digit PIN.|Pata nahi mila. House number, gali, landmark aur 6 digit PIN bhejein.|पता नहीं मिला। मकान नंबर, गली, पास की पहचान और 6 अंकों का पिन भेजें।|முகவரி கிடைக்கவில்லை. வீட்டு எண், தெரு, அடையாளம், 6 இலக்க பின்கோடு அனுப்புங்கள்.",
    "pin": "Invalid or unserved PIN. Send another 6-digit PIN.|PIN galat hai ya service nahi hai. Dusra 6 digit PIN bhejein.|यह पिन गलत है या सेवा उपलब्ध नहीं है। दूसरा 6 अंकों का पिन भेजें।|இந்தப் பின்கோடு செல்லாது அல்லது சேவை இல்லை. வேறு 6 இலக்க பின்கோடு அனுப்புங்கள்.",
    "confirm": "Please confirm|Confirm karein|कृपया पुष्टि करें|உறுதி செய்யுங்கள்",
    "reattempt": "Retry delivery|Dobara delivery|फिर डिलीवरी|மீண்டும் டெலிவரி",
    "address": "Change address|Pata badlein|पता बदलें|முகவரியை மாற்றவும்",
    "payment-mode": "Switch to prepaid via TMS payment link|Payment link se prepaid karein|लिंक से ऑनलाइन भुगतान चुनें|இணைப்பு மூலம் ஆன்லைன் கட்டணம்",
    "rto": "Return to sender|Order wapas bhejein|ऑर्डर वापस भेजें|ஆர்டரைத் திருப்பி அனுப்பவும்",
    "done": "Confirmed. Thank you.|Confirm ho gaya. Dhanyavaad.|पुष्टि हो गई। धन्यवाद।|உறுதி செய்யப்பட்டது. நன்றி.",
    "close": "Sorry for the trouble. We will close this chat.|Maaf kijiye. Chat band kar rahe hain.|असुविधा के लिए खेद है। बातचीत बंद कर रहे हैं।|மன்னிக்கவும். உரையாடலை முடிக்கிறோம்.",
    "no_promise": "I cannot offer refunds, discounts or free delivery. |Refund, discount ya free delivery offer nahi kar sakte. |रिफंड, छूट या मुफ्त डिलीवरी नहीं दे सकते। |பணம் திரும்ப, தள்ளுபடி அல்லது இலவச டெலிவரி வழங்க முடியாது. ",
    "redirect": "I can help with this delivery only. |Sirf delivery mein madad kar sakta hoon. |मैं केवल डिलीवरी में मदद कर सकता हूँ। |டெலிவரிக்கு மட்டுமே உதவ முடியும். ",
    "reminder": "Still need help? |Madad chahiye? |अभी भी मदद चाहिए? |உதவி வேண்டுமா? ",
    "morning": "morning|subah|सुबह|காலை",
    "afternoon": "afternoon|dopahar|दोपहर|மதியம்",
    "evening": "evening|shaam|शाम|மாலை",
}


def say(c, k):
    return COPY[k].split("|")[{"hinglish": 1, "hi": 2, "ta": 3}.get(c["lang"], 0)]


def opening(c):
    reason = c["reason"]
    msg = say(c, reason) if reason in COPY else ""
    if not msg or reason in ("CUSTOMER_NOT_REACHABLE", "FUTURE_DELIVERY_REQUESTED"):
        msg += say(c, "date")
    return (
        (say(c, "hello") if policy(c)["tone"] == "warm" else "")
        + c["brand"]
        + " · "
        + c["awb"][-4:]
        + " — "
        + msg
    )


def allowed(day):
    return 0 <= (day - today()).days <= 3 and day.weekday() != 6


def stopped(text):
    return re.search(
        r"^(?:please\s+)?stop\b|unsubscribe|opt[ -]?out|bhejna band|संदेश बंद|मैसेज बंद|நிறுத்து",
        text.strip(),
        re.I,
    )


def reply(c, raw, check, write):
    text = raw.lower().strip()

    def has(pattern):
        return re.search(pattern, text)

    def s(key):
        return say(c, key)

    if stopped(text):
        c["status"] = "opted out"
        c.pop("pending", None)
        write("opt-out", {})
        return ""
    if c["status"] in ("human", "review", "resolved", "closed", "opted out"):
        return ""
    if has("[஀-௿]"):
        c["lang"] = "ta"
    elif has("[ऀ-ॿ]"):
        c["lang"] = "hi"
    elif has(
        r"\b(kal|aaj|parso[n]?|haan|nahi|hai|karo|bhej|kya|chahiye|bhaiya|mujhe|lunga|batao|subah|shaam)\b"
    ):
        c["lang"] = "hinglish"
    elif has(r"\b(please|tomorrow|deliver|want|my|this|i|address)\b"):
        c["lang"] = "en"
    if c["lang"] not in policy(c)["languages"]:
        c["lang"] = policy(c)["languages"][0]
    if has(
        r"speak to (a )?(human|person|agent)|human agent|call me|agent se baat|प्रतिनिधि|மனிதர்"
    ):
        c["status"] = "human"
        return s("help")
    c["status"] = "active"
    pending = c.get("pending")
    if has(
        "idiot|worst company|go to hell|pagal|bekaar|stupid|useless|fuck|बेकार|परेशान मत|பயனற்ற|தொல்லை"
    ):
        c["status"] = "closed"
        return s("close")
    if has("refund|discount|free delivery|cashback|छूट|रिफंड|தள்ளுபடி|இலவச"):
        c.pop("pending", None)
        return s("no_promise") + opening(c)
    if pending and re.fullmatch(
        r"(yes|y|yeah|absolutely|ok(?:ay)?|correct|confirm(?:ed)?|sure|go ahead|yep|haan?|han|ji|हाँ|हां|जी|ஆம்|சரி)([ ,.।!]*(correct|please|confirm|sahi hai|theek hai|सही है|ठीक है|சரி|do it|गो अहेड|कर दो|karo|go ahead|that.s right))*[ ,.।!]*",
        text,
    ):
        action, data = pending
        if action == "reattempt" and not allowed(date.fromisoformat(data["date"])):
            c.pop("pending")
            return s("date")
        write(action, data)
        c.pop("pending")
        c["status"] = "resolved"
        return s("paid") if action == "payment-mode" else s(action) + " · " + s("done")
    c.pop("pending", None)

    def offer(action, data, label=""):
        if action not in policy(c)["actions"]:
            c["status"] = "human"
            return s("help")
        c["pending"] = [action, data]
        c["status"] = "confirm"
        return s("confirm") + " — " + s(action) + (" " + label if label else "") + "?"

    if re.fullmatch(r"no|nope|nahi|नहीं|இல்லை", text):
        c.pop("day", None)
        c.pop("slot", None)
        return opening(c)
    if has(
        "cancel|never ordered|not ordered|didn.t order|don.t want|return it|return to sender|send it back|did not order|not my order|did not place|mujhe nahi|नहीं किया|ஆர்டர் செய்யவில்லை|refuse|wapas|nahi chahiye|रद्द|वापस|नहीं चाहिए|ரத்து|ஆர்டர் செய்யவில்லை|வேண்டாம்|திருப்பி"
    ):
        if has(
            "don.t cancel|do not cancel|cancel mat|don.t return|do not return|order cancel nahi"
        ):
            return s("date")
        return offer("rto", {"reason": "Customer confirmed refusal"})
    if has(
        r"prepaid|online|upi|payment link|pay by card|pay digitally|ऑनलाइन|यूपीआई|ஆன்லை"
    ):
        if has("don.t|do not|no online|nahi kar"):
            return s("date")
        return offer("payment-mode", {"mode": "prepaid"})
    day = None
    match = has(r"\d{4}-\d\d-\d\d")
    if match:
        try:
            day = date.fromisoformat(match[0])
        except ValueError:
            return s("date")
    for n, pattern in [
        (2, "day after tomorrow|parso|परसो|மறுநாள்"),
        (1, r"tomorrow|tmrw|kal\b|कल|நாளை"),
        (0, "today|aaj|आज|இன்று"),
    ]:
        if day is None and has(pattern) and not has("match|score|मैच|மேட்ச்"):
            day = today() + timedelta(n)
    for i, name in enumerate(
        "monday tuesday wednesday thursday friday saturday sunday".split()
    ):
        if name in text:
            day = today() + timedelta((i - today().weekday()) % 7)
    slot = next(
        (
            k
            for k, p in [
                ("morning", "morning|subah|सुबह|காலை"),
                ("afternoon", "afternoon|dopahar|dopaher|dupehar|दोपहर|மதியம்"),
                ("evening", "evening|shaam|sham|शाम|மாலை"),
            ]
            if has(p)
        ),
        None,
    )
    if day or slot:
        if has(
            r"not (?:tomorrow|today|in the|morning|evening|afternoon)|don.t come|kal nahi|नहीं आना"
        ):
            c.pop("day", None)
            c.pop("slot", None)
            return s("date")
        if day and not allowed(day):
            c.pop("day", None)
            return s("reject") + s("date")
        if day:
            c["day"] = day.isoformat()
        if slot:
            c["slot"] = slot
        if (
            not c.get("day")
            or not c.get("slot")
            or not allowed(date.fromisoformat(c["day"]))
        ):
            return s("date")
        return offer(
            "reattempt",
            dict(date=c["day"], slot=c["slot"], note="Confirmed on chat"),
            c["day"] + " · " + s(c["slot"]),
        )
    if has("match|score|मैच|மேட்ச்|recommend|phone batao"):
        return s("redirect") + opening(c)
    if (
        c["reason"] == "ADDRESS_ISSUE"
        or has(r"address|pincode|landmark|पता|முகவரி")
        or "fields" in c
    ):
        f = c.setdefault("fields", {"city": c["city"]})
        pin = has(r"(?<!\d)\d{5,7}(?!\d)")
        if pin:
            f.pop("pincode", None)
            if re.fullmatch("[1-9][0-9]{5}", pin[0]) and check(pin[0]):
                f["pincode"] = pin[0]
        line = re.split(r"(?:pin\s*(?:code)?|पिनकोड|பின்கோடு|\d{5,7})", raw, flags=re.I)[
            0
        ].strip(" ,.")
        line = re.sub(
            r"^.*?(?:wrong\. (?:it is )?|galat hai\. |गलत है। |தவறு\. |missing tha\. |address[: ]+is (?!wrong)|address: *)",
            "",
            line,
            flags=re.I,
        )
        pieces = re.split(r"\b(?:near|landmark|opposite)\b[: ,]*", line, flags=re.I)
        if len(pieces) > 1:
            line = pieces[0]
            f["landmark"] = pieces[1].strip(" ,.")
        elif re.search("ke paas|के पास|அருகில்", line, re.I):
            line, _, place = line.rpartition(",")
            f["landmark"] = re.split("ke paas|के पास|அருகில்", place, flags=re.I)[
                0
            ].strip()
        if re.search(r"\d", line):
            f["line1"] = line.strip(" ,.")
        elif not pin and f.get("line1") and not f.get("landmark") and len(line) > 2:
            f["landmark"] = line.strip()
        if pin and "pincode" not in f:
            return s("pin")
        if all(f.get(k) for k in ["line1", "landmark", "city", "pincode"]):
            return offer(
                "address",
                dict(f),
                ", ".join(f[k] for k in ("line1", "landmark", "city", "pincode")),
            )
        return s("ADDRESS_ISSUE")
    # Fuzzy intent recognition cannot execute an action or fill a field.
    question = intents.classify(text)
    if question:
        c["suggestion"] = question
        if question == "ADDRESS_ISSUE":
            c.setdefault("fields", {"city": c["city"]})
        return s(question)
    return s("redirect") + opening(c)
