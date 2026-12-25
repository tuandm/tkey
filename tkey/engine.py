"""Vietnamese composition engine (VNI and Telex). Pure logic, no I/O.

Feed it one typed character at a time; `render()` is the text the word
should show on screen. The caller diffs old and new renders.

Behaviour is checked against bamboo-core in tests/test_against_bamboo.py.
"""

from .charmap import TONES

VOWELS = set(TONES)
INITIALS = {
    "", "b", "c", "ch", "d", "đ", "g", "gh", "gi", "h", "k", "kh", "l", "m",
    "n", "ng", "ngh", "nh", "p", "ph", "qu", "q", "r", "s", "t", "th", "tr",
    "v", "x", "z",
}
FINALS = {"", "c", "ch", "k", "m", "n", "ng", "nh", "p", "t"}
STOPS = {"c", "ch", "k", "p", "t"}      # these finals take only sắc and nặng

# Every vowel nucleus Vietnamese has (marks on, tones off).
NUCLEI = set(
    "a ă â e ê i o ô ơ u ư y "
    "ai ao au ay âu ây eo êu ia iê iu oa oă oe oi ôi ơi oo ua uâ uê ui uô uơ uy "
    "ưa ưi ươ ưu yê "
    "iêu oai oao oay oeo uây uôi uya uyê uyu ươi ươu yêu".split()
)
PLAIN = {"â": "a", "ă": "a", "ê": "e", "ô": "o", "ơ": "o", "ư": "u", "đ": "d"}


def _strip(s):
    return "".join(PLAIN.get(c, c) for c in s)


# Unmarked spellings on the way to a nucleus ("ie" before the 6 of "iê").
NUCLEI_PLAIN = {_strip(n) for n in NUCLEI}

VNI_TONE = {"1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "0": 0}
TELEX_TONE = {"s": 1, "f": 2, "r": 3, "x": 4, "j": 5, "z": 0}

CIRC = {"a": "â", "ă": "â", "e": "ê", "o": "ô", "ơ": "ô"}
HORN = {"o": "ơ", "ô": "ơ", "u": "ư"}
BREVE = {"a": "ă", "â": "ă"}


class Engine:
    def __init__(self, method="vni", new_style=False, restore=False):
        self.method = method
        self.new_style = new_style
        self.restore = restore
        self.reset()

    def reset(self):
        self.raw = []
        self._no_restore = False
        self.letters = []    # [lowercase char without tone, is_upper]
        self.tone = 0
        self.plain = False   # an undo happened: the rest of the word is literal
        self._w_made = None  # index of a "ư" typed as a lone Telex w
        self._tone_at = None  # where the tone last sat; kept if the word stops parsing

    # ---- structure -------------------------------------------------------

    def _split(self):
        """Return (vowel_start, vowel_end), or None when not a Vietnamese shape."""
        s = "".join(c for c, _ in self.letters)
        n = len(s)
        i = 0
        while i < n and s[i] not in VOWELS:
            i += 1
        if s[:i] == "q" and s[i:i + 1] == "u":
            i += 1
        elif s[:i] == "g" and s[i:i + 1] == "i" and s[i + 1:i + 2] in VOWELS:
            i += 1
        j = i
        while j < n and s[j] in VOWELS:
            j += 1
        if s[:i] not in INITIALS or s[j:] not in FINALS or j - i > 3:
            return None
        return i, j

    def _cluster(self):
        span = self._split()
        return list(range(span[0], span[1])) if span else []

    def _text(self, idx):
        return "".join(self.letters[i][0] for i in idx)

    def _tone_index(self):
        idx = self._cluster()
        if not idx:
            return None
        vs = idx[0]
        cluster = self._text(idx)
        for marked in ("ơ", "ê", "â", "ô", "ă", "ư"):
            if marked in cluster:
                return vs + cluster.index(marked)
        has_final = idx[-1] + 1 < len(self.letters)
        if len(cluster) == 1:
            return vs
        if len(cluster) == 2:
            if has_final or (self.new_style and cluster in ("oa", "oe", "uy")):
                return vs + 1
            return vs
        return vs + (2 if has_final else 1)

    def render(self):
        ti = None
        if self.tone:
            ti = self._tone_index()
            if ti is None:
                ti = self._tone_at
            self._tone_at = ti
        out = []
        for i, (c, up) in enumerate(self.letters):
            if i == ti and c in TONES:
                c = TONES[c][self.tone]
            out.append(c.upper() if up else c)
        return "".join(out)

    # ---- input -----------------------------------------------------------

    def feed(self, ch):
        """Type one character (letter or digit). Returns the new render."""
        low = ch.lower()
        upper = ch != low
        self.raw.append([low, upper])
        if self.plain or not self._act(low, upper):
            self.letters.append([low, upper])
            self._close_uo()
        if (self.restore and not self.plain and not self._no_restore
                and not self._can_be_vietnamese()):
            if (upper and ch.isalpha() and len(self.raw) > 1
                    and self.raw[-2][0].isalpha() and not self.raw[-2][1]):
                self._no_restore = True
                return self.render()
            self.letters = [letter[:] for letter in self.raw]
            self.tone = 0
            self.plain = True
            self._w_made = None
            self._tone_at = None
        return self.render()

    def _can_be_vietnamese(self):
        if self._split() is None:
            return False
        cluster = self._text(self._cluster())
        if not cluster:
            return True
        # The following letter closes this pending horn pair in _close_uo.
        cluster = cluster.replace("ưo", "ươ")
        return any(len(cluster) == len(nucleus) and all(
            c == m or c not in PLAIN and PLAIN.get(m, m) == c
            for c, m in zip(cluster, nucleus)) for nucleus in NUCLEI)

    def backspace(self):
        if self.raw:
            self.raw.pop()
        if self.letters:
            self.letters.pop()
        if not self.letters:
            self.reset()
        elif self._tone_index() is None and not (
                self._split() is None and self._tone_at is not None
                and self._tone_at < len(self.letters)):
            self.tone = 0
        return self.render()

    def _close_uo(self):
        """"uơ" stands alone (thuở, huơ); once a letter follows it is "ươ"."""
        idx = self._cluster()
        s = self._text(idx)
        if "uơ" in s:
            k = idx[s.index("uơ")]
            if k + 2 < len(self.letters):
                self.letters[k][0] = "ư"
        # Only if the result is a real nucleus, so "buwoo" is not turned into "bươo".
        if "ưo" in s and s.replace("ưo", "ươ") in NUCLEI:
            k = idx[s.index("ưo")]
            if k + 2 < len(self.letters):
                self.letters[k + 1][0] = "ơ"

    def _act(self, key, upper):
        if self.method == "vni":
            if key in VNI_TONE:
                return self._tone(VNI_TONE[key], key, upper)
            if key == "6":
                return self._mark(CIRC, key, upper)
            if key == "7":
                return self._horn(key, upper)
            if key == "8":
                return self._mark(BREVE, key, upper)
            if key == "9":
                return self._dbar(key, upper)
            return False
        if key in TELEX_TONE:
            return self._tone(TELEX_TONE[key], key, upper)
        if key in "aeo":
            return self._mark(CIRC, key, upper, only=key)
        if key == "w":
            return self._telex_w(upper)
        if key == "d":
            return self._dbar(key, upper)
        return False

    def _undo(self, key, upper):
        """Second press of the same key: drop the mark, keep the key as text."""
        self.letters.append([key, upper])
        self.plain = True
        return True

    def _tone(self, tone, key, upper):
        idx = self._cluster()
        if not idx or _strip(self._text(idx)) not in NUCLEI_PLAIN:
            return False
        if tone == 0:
            if not self.tone:
                return False
            self.tone = 0
            return True
        if self.tone == tone:
            self.tone = 0
            return self._undo(key, upper)
        final = "".join(c for c, _ in self.letters[idx[-1] + 1:])
        if final in STOPS and tone not in (1, 5):
            return False
        self.tone = tone
        return True

    def _mark(self, table, key, upper, only=None):
        idx = self._cluster()

        def base_ok(c):
            return not only or PLAIN.get(c, c) == only

        for want_marked in (False, True):
            hits = [i for i in idx
                    if self.letters[i][0] in table and base_ok(self.letters[i][0])
                    and (self.letters[i][0] in PLAIN) == want_marked]
            for i in reversed(hits):
                before = self.letters[i][0]
                self.letters[i][0] = table[before]
                if self._text(idx) in NUCLEI:
                    return True
                self.letters[i][0] = before
        done = [i for i in idx
                if self.letters[i][0] in table.values() and base_ok(self.letters[i][0])]
        if done:
            self.letters[done[-1]][0] = PLAIN[self.letters[done[-1]][0]]
            return self._undo(key, upper)
        return False

    def _horn(self, key, upper):
        idx = self._cluster()
        s = self._text(idx)
        if "ươ" in s or "uơ" in s:
            for i in idx:
                if self.letters[i][0] in ("ư", "ơ"):
                    self.letters[i][0] = PLAIN[self.letters[i][0]]
            return self._undo(key, upper)
        for pair in ("uo", "uô", "ưo"):
            if pair in s:
                k = idx[s.index(pair)]
                alone = k + 2 == len(self.letters) and pair != "ưo"
                self.letters[k][0] = "u" if alone else "ư"
                self.letters[k + 1][0] = "ơ"
                return True
        if "u" in s and "o" not in s and "ô" not in s:
            k = idx[s.index("u")]                    # "uu" -> "ưu", "ua" -> "ưa"
            self.letters[k][0] = "ư"
            if self._text(idx) in NUCLEI:
                return True
            self.letters[k][0] = "u"
            return False
        return self._mark(HORN, key, upper)

    def _telex_w(self, upper):
        idx = self._cluster()
        if not idx:
            if self._split() is None:
                return False
            self.letters.append(["ư", upper])
            self._w_made = len(self.letters) - 1
            return True
        s = self._text(idx)
        if s == "ư" and idx[-1] + 1 == len(self.letters) and self._w_made == idx[0]:
            self.letters[idx[0]][0] = "w"   # "ww" -> "w"
            self.plain = True
            return True
        if any(c in s for c in "aâă") and "u" not in s and "ư" not in s:
            return self._mark(BREVE, "w", upper)
        return self._horn("w", upper)

    def _dbar(self, key, upper):
        if not self.letters:
            return False
        first = self.letters[0]
        if first[0] == "d":
            first[0] = "đ"
            return True
        if first[0] == "đ":
            first[0] = "d"
            return self._undo(key, upper)
        return False
