"""English words -> Devanagari spelling by sound (CMU dictionary), so an Indian-trained voice says them right."""
import re
import cmudict
_D = cmudict.dict()
V = {  # vowel: (independent, matra)
 "AA": ("आ", "ा"), "AE": ("ऐ", "ै"), "AH": ("अ", ""), "AO": ("ऑ", "ॉ"), "AW": ("आउ", "ाउ"), "AY": ("आइ", "ाइ"),
 "EH": ("ए", "े"), "ER": ("अर", "र"), "EY": ("ए", "े"), "IH": ("इ", "ि"), "IY": ("ई", "ी"), "OW": ("ओ", "ो"),
 "OY": ("ऑय", "ॉय"), "UH": ("उ", "ु"), "UW": ("ऊ", "ू")}
C = {"B": "ब", "CH": "च", "D": "ड", "DH": "द", "F": "फ", "G": "ग", "HH": "ह", "JH": "ज", "K": "क", "L": "ल", "M": "म",
     "N": "न", "NG": "ङ", "P": "प", "R": "र", "S": "स", "SH": "श", "T": "ट", "TH": "थ", "V": "व", "W": "व", "Y": "य",
     "Z": "ज़", "ZH": "ज़"}
HAL = "्"

def word(w: str) -> str:
    prons = _D.get(w.lower())
    if not prons:
        return w
    ph = [re.sub(r"\d", "", p) for p in prons[0]]
    out, prev_cons = "", False
    for i, p in enumerate(ph):
        if p in V:
            if p in ("IH", "IY") and i + 1 < len(ph) and ph[i + 1] == "R":
                out += "ियर"[0 if prev_cons else 0:] if prev_cons else "इयर"; prev_cons = False
                ph[i + 1] = "_"; continue
            if p == "ER" and not prev_cons:
                out += "अर"
            else:
                out += V[p][1] if prev_cons else V[p][0]
            prev_cons = False
        elif p == "_":
            continue
        else:
            if prev_cons:
                out += HAL
            if p == "NG":
                if i + 1 < len(ph) and ph[i + 1] in ("K", "G"):
                    out += "ं"; prev_cons = False; continue
                out = out[:-1] if out.endswith(HAL) else out
                out += "ंग"; prev_cons = True; continue
            out += "स" if p == "Z" and i == len(ph) - 1 and ph[i - 1] not in V else C[p]
            prev_cons = True
    return out

def convert(text: str) -> str:
    return re.sub(r"[A-Za-z]+(?:'[A-Za-z]+)?", lambda m: word(m.group(0)), text)

if __name__ == "__main__":
    for t in ["Want me to set a reminder for the gym?", "Your meeting with George is at four, and the gym closes at nine.",
              "I opened Chrome and YouTube for you.", "The weather is clear tonight, take a light jacket.",
              "जिम जाने का टाइम हो गया है, मैं तुम्हें reminder भेज दूँगा।"]:
        print(convert(t))
