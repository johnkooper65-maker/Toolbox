"""The logic behind the Silly tool's micro apps (everything that doesn't need a window), so it can be tested alone."""
import contextlib
import ctypes
import io
import json
import math
import os
import random
import re
import subprocess
import sys
import threading
import time
import urllib.request
import wave
from collections import deque

USER_AGENT = "ToolboxApp/25.1 (https://github.com/johnkooper65-maker/Toolbox; desktop utility)"   # Wikimedia asks for contact info
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class SillyError(Exception):
    pass


# ------------------------------------------------------------------------------------------------ web helper
def _why(e):
    """A short plain reason for a failed download."""
    import urllib.error
    if isinstance(e, urllib.error.HTTPError):
        return f"the website said {e.code}"
    if isinstance(e, urllib.error.URLError):
        r = getattr(e, "reason", "")
        return "no internet connection" if isinstance(r, OSError) else "the website could not be reached"
    if isinstance(e, TimeoutError) or "timed out" in str(e).lower():
        return "it took too long"
    return "the download failed"


def http_get(url, timeout=15, max_bytes=80 * 1024 * 1024):
    """The bytes at `url`. Raises SillyError when it can't be fetched."""
    if not re.match(r"https?://", url):
        raise SillyError("Not a web address.")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(max_bytes + 1)
    except Exception as e:                                       # noqa: BLE001 - offline, blocked, 404...
        err = SillyError("Couldn't reach the internet.")
        err.reason = _why(e)
        raise err from e
    if len(data) > max_bytes:
        raise SillyError("That download is too big.")
    return data


def http_text(url, headers=None, timeout=20, max_bytes=6 * 1024 * 1024):
    """The page at `url` as text (headers: extra request headers). Raises SillyError when it can't be fetched."""
    if not re.match(r"https?://", url):
        raise SillyError("Not a web address.")
    hdr = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    hdr.update(headers or {})
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=timeout) as r:
            data = r.read(max_bytes)
    except Exception as e:                                       # noqa: BLE001
        err = SillyError("Couldn't reach the internet.")
        err.reason = _why(e)
        raise err from e
    return data.decode("utf-8", errors="replace")


def http_json(url, timeout=15):
    try:
        return json.loads(http_get(url, timeout).decode("utf-8", errors="replace"))
    except ValueError as e:
        raise SillyError("The website sent something unexpected.") from e


# ------------------------------------------------------------------------------------------------ Magic 8 Ball
ANSWERS = ("It is certain.", "It is decidedly so.", "Without a doubt.", "Yes, definitely.", "You may rely on it.",
           "As I see it, yes.", "Most likely.", "Outlook good.", "Yes.", "Signs point to yes.",
           "Reply hazy, try again.", "Ask again later.", "Better not tell you now.", "Cannot predict now.",
           "Concentrate and ask again.", "Don't count on it.", "My reply is no.", "My sources say no.",
           "Outlook not so good.", "Very doubtful.")


def pick_answer(rng=random, last=None):
    """One of the twenty answers, never the same one twice in a row."""
    options = [a for a in ANSWERS if a != last]
    return rng.choice(options)


class ShakeDetector:
    """Feed it mouse positions: says when the pointer has been jerked back and forth enough to count as a shake."""

    def __init__(self, reversals=4, window=1.0, min_move=14):
        self.reversals, self.window, self.min_move = reversals, window, min_move
        self.last = None
        self.dir = None
        self.turns = deque()

    def reset(self):
        self.last, self.dir = None, None
        self.turns.clear()

    def feed(self, x, y, t):
        if self.last is None:
            self.last = (x, y)
            return False
        dx, dy = x - self.last[0], y - self.last[1]
        if max(abs(dx), abs(dy)) < self.min_move:
            return False
        axis = "x" if abs(dx) >= abs(dy) else "y"
        sign = (dx if axis == "x" else dy) > 0
        self.last = (x, y)
        d = (axis, sign)
        if self.dir is not None and self.dir[0] == axis and self.dir[1] != sign:
            self.turns.append(t)
        self.dir = d
        while self.turns and t - self.turns[0] > self.window:
            self.turns.popleft()
        if len(self.turns) >= self.reversals:
            self.reset()
            return True
        return False


# ------------------------------------------------------------------------------------------------ fidget spinner
class Spinner:
    """A spinner with momentum: flick it, it slows down by itself (angles in radians)."""
    FRICTION = 0.35            # fraction of speed lost per second (viscous)
    DRAG = 0.6                 # radians per second squared that always slow it (so it stops at some point)
    MAX_SPEED = 90.0           # rad/s (~860 rpm)

    def __init__(self):
        self.angle = 0.0
        self.speed = 0.0

    def flick(self, delta_speed):
        self.speed = max(-self.MAX_SPEED, min(self.MAX_SPEED, self.speed + delta_speed))

    def grab(self):
        self.speed = 0.0

    def step(self, dt):
        dt = min(dt, 0.1)
        self.angle = (self.angle + self.speed * dt) % (2 * math.pi)
        if self.speed:
            s = abs(self.speed) * math.exp(-self.FRICTION * dt) - self.DRAG * dt
            self.speed = math.copysign(s, self.speed) if s > 0.02 else 0.0
        return self.angle

    @property
    def rpm(self):
        return abs(self.speed) * 60.0 / (2 * math.pi)


SPINNER_MODES = ("middle", "only")          # the picture sits in the middle of the spinner, or the picture alone spins (round)
PICTURE_KEEP_PX = 640


def prepare_spinner_picture(src, dest):
    """Keep a copy of the picture chosen for the spinner (centred square, at most 640 px, PNG) so the original may move or be
    deleted. Returns the path of the copy. Raises SillyError when the file is not a picture."""
    from PIL import Image, ImageOps
    try:
        with Image.open(src) as im:
            im.seek(0)
            im = ImageOps.exif_transpose(im.convert("RGBA"))
            side = min(im.size)
            left, top = (im.width - side) // 2, (im.height - side) // 2
            im = im.crop((left, top, left + side, top + side))
            if side > PICTURE_KEEP_PX:
                im = im.resize((PICTURE_KEEP_PX, PICTURE_KEEP_PX), Image.LANCZOS)
            os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
            im.save(dest, "PNG")
    except (OSError, ValueError) as e:
        raise SillyError("That file could not be used as a picture.") from e
    return dest


def spinner_disc(path, diameter):
    """The kept picture as a round RGBA disc of this size (corners transparent), or None when it cannot be read."""
    from PIL import Image, ImageDraw
    try:
        d = max(8, int(diameter))
        with Image.open(path) as im:
            im = im.convert("RGBA").resize((d, d), Image.LANCZOS)
        mask = Image.new("L", (d * 3, d * 3), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, d * 3 - 1, d * 3 - 1), fill=255)
        im.putalpha(Image.composite(im.getchannel("A"), Image.new("L", (d, d), 0), mask.resize((d, d), Image.LANCZOS)))
        return im
    except (OSError, ValueError):
        return None


def rotate_disc(disc, angle_rad):
    """The disc turned by the spinner's angle (it turns the same way the spinner does on the screen)."""
    from PIL import Image
    return disc.rotate(-math.degrees(angle_rad), resample=Image.BILINEAR)


def drag_speed(prev_angle, new_angle, dt):
    """Angular speed (rad/s) from two pointer angles around the centre, handling the wrap at +-pi."""
    d = (new_angle - prev_angle + math.pi) % (2 * math.pi) - math.pi
    return d / max(dt, 1e-3)


# ------------------------------------------------------------------------------------------------ the useless button
SNARK = ("Still nothing. Impressive dedication, though.",
         "I'm a button. I am not required to do anything.",
         "You could be drinking water right now.",
         "Fun fact: this button has never done anything. Not once.",
         "Do you press elevator buttons this many times too?",
         "That's a lot of clicking for zero results.",
         "I would work if I knew what I was supposed to do.",
         "Your mouse deserves better.",
         "Congratulations, you're now an expert at pressing nothing.",
         "Nope. Still nothing. Try again in 5 clicks.")
FIRST_MESSAGE = "why are u pressing me, i do legit nothing"

# What the button says and how it looks as the count grows: (from this many presses, label, colour, colour while hovered)
LOOKS = ((0, "PRESS ME", "#2e7d32", "#388e3c"), (5, "AGAIN?", "#2e7d32", "#388e3c"), (15, "SERIOUSLY?", "#f9a825", "#fbc02d"),
         (30, "STOP IT", "#ef6c00", "#fb8c00"), (60, "I'M TIRED", "#c62828", "#d32f2f"), (100, "CLUB 100", "#6a1b9a", "#7b1fa2"),
         (250, "LEGEND", "#1565c0", "#1976d2"), (500, "GO OUTSIDE", "#00838f", "#0097a7"), (1000, "NOTHING", "#212121", "#424242"))
# Things that happen at one particular press: name -> the text that is shown ("" = only the effect)
MILESTONES = {10: ("confetti", ""), 25: ("loading", ""), 42: ("text", "42. The answer to everything. Still not what this button does."),
              50: ("dodge", "Halfway to a hundred. The button is shy now: catch it."), 69: ("text", "nice."),
              100: ("toast", "100 presses. Your reward: nothing, but with confetti."), 150: ("selfdestruct", ""),
              200: ("rain", "It's raining emoji. This is the most the button has ever done."),
              300: ("dodge", "Catch it again. It really doesn't like you now."), 404: ("text", "Error 404: purpose not found."),
              500: ("toast", "500 presses. A button this useless deserves a medal. Here: \U0001F3C5 (it's imaginary)."),
              777: ("text", "777! Jackpot! The prize is this message."), 1000: ("rainbow", "1000. The button has seen the light."),
              7: ("text", "Lucky number 7. Luck is not a thing this button can offer, though."),
              20: ("spin", "20 presses. The button got dizzy."), 33: ("text", "33. Half of 66. A quarter of nothing."),
              66: ("text", "66. Almost the number of the beast. Almost a result."), 80: ("rain", "80 presses and it's snowing emoji. Don't ask."),
              111: ("flip", "111. Ones, ones, ones. The button flipped out."), 123: ("text", "1, 2, 3... and then? Nothing. Just nothing."),
              365: ("toast", "365 presses: one for every day of the year. Not a single one of them did anything."),
              420: ("text", "Nice try. This button is also unimpressed by that number."), 600: ("dodge", "600! The button needs some space. Catch it."),
              666: ("blink", "666. The button flickers. Nothing sinister, just nothing."), 750: ("rain", "750. More emoji. The rest of the app has been told to look away."),
              900: ("text", "900. Close to 1000. Close to something. Not very close."), 999: ("text", "999. One more and the button has seen the light."),
              1337: ("rainbow", "1337. You're elite. At pressing a button that does nothing."), 2000: ("toast", "2000 presses. Please see a doctor. Or go outside. Or both."),
              5000: ("rainbow", "5000. The button has retired. It just keeps working."),
              # V36
              15: ("orbit", "15 presses. The button is doing laps around nothing."), 55: ("bounce", "55! The button is bouncing off the walls. Not because of you. Probably."),
              175: ("tiny", "175. The button is hiding. Look closely."), 275: ("balloon", "275 and the button is full of hot air."),
              450: ("ring", "450. Ring ring. It's the button. It wants nothing."), 850: ("countdown", "")}
KEY_MESSAGES = ("The keyboard works here too. The result is the same: none.", "You pressed a key. The button saw it and shrugged.",
                "Space, Enter, any key. Zero difference.", "A key press. Another way of getting nothing.")
ESCAPE_MESSAGES = ("There's no escape. There's also nothing to escape from.", "Escape pressed. Nothing was closed. Nothing was open.")
MISS_MESSAGES = ("You missed. The button is right there.", "Not the button. That was just empty space.", "Clicking next to a button that does nothing. Bold.",
                 "That's the background. It does even less than the button.")
MISS_STREAK = 5                      # this many missed clicks in a row and the button comments on it
MISS_STREAK_MESSAGES = ("Five clicks next to the button. Are you OK?", "You keep missing on purpose. I can tell.")
RIGHT_STREAK = 5
RIGHT_STREAK_MESSAGES = ("Five right clicks. That's a lot of looking for a menu that doesn't exist.",)
PEEKABOO_MESSAGES = ("Hover, leave, hover, leave. Make up your mind.", "Peek-a-boo. I see you.", "In and out. In and out. Commit to something.")
PEEKABOO_COUNT = 3                   # this many quick visits (mouse comes and goes within PEEKABOO_SECONDS) and the button says something
PEEKABOO_SECONDS = 1.2
SCROLL_GROW = ("Scroll up and the button grows. Scroll down and it shrinks. Still does nothing.", "A bigger button. Equally useless.")
SCROLL_SHRINK = ("A smaller button. Equally useless.", "The button is shrinking. Its uselessness stays the same size.")
WEEKDAY_MESSAGES = {0: "It's Monday. The button doesn't want to work either.", 4: "It's Friday. The button has been doing nothing all week, and is proud of it.",
                    5: "It's the weekend. The button is off. (Not that it's ever on.)", 6: "It's Sunday. A day of rest for a button that never works."}
COUNTDOWN_STEPS = ("5", "4", "3", "2", "1", "NOTHING!")
BUTTON_SCALE = (12, 14, 16, 18, 20, 24, 28, 32, 36)   # the label sizes the mouse wheel steps through
BUTTON_SCALE_DEFAULT = 20
QUICK_EFFECTS = ("shake", "grow", "shrink", "wiggle")          # tiny reactions that now and then happen on any press
RIGHT_CLICK = ("Right-clicking does nothing either.", "There's no secret menu. I checked.", "Left-click was already useless, why try the other one?",
               "Context menu not found. Context not found either.")
HOLD_SECONDS = 2.0
HOLD_MESSAGES = ("Fully charged. Nothing happens.", "Charge complete. Result: nothing. Impressive patience.",
                 "You held me for two whole seconds. I felt nothing.")
HOVER_MESSAGES = ("Hovering over me does nothing either.", "I can feel you looking at me. Press me or leave.", "Going to press it? Take your time. I have none to give.",
                  "Hover all you like. I'm still just a button.", "That's the sound of a mouse deciding not to click.")
HOVER_SECONDS = 2.5
SHY_FROM = 30                        # from this many presses the button sometimes slips away when the mouse comes near
SHY_CHANCE = 0.1
SHY_MESSAGES = ("Nope. Not today.", "Too close! Personal space, please.", "You'll have to be quicker than that.", "Catch me if you can.")
WHEEL_MESSAGES = ("Scrolling does nothing here. It's a button, not a web page.", "Spin the wheel all you like. The button stays put.",
                  "Wheel noticed. Wheel ignored.")
MIDDLE_CLICK = ("Middle click: the click that is somehow even less useful.", "Nothing is on the middle button either. Not even a scroll.")
SHIFT_CLICK = ("Shift doesn't make it any more useful.", "Holding shift. Bold. Still nothing.")
CTRL_CLICK = ("Ctrl+Click does nothing. Ctrl+Z can't undo nothing either.", "Ctrl is not a power-up. Not here.")
ALT_CLICK = ("Alt-clicking a button. You've got a lot of free time, don't you?",)
DRAG_START = ("Put me down!", "Hey! Hands off! I'm a button, not a toy.", "Whoa, where are we going?")
DRAG_DROP = ("Thanks. Now I'm somewhere else and I still do nothing.", "Dropped. Still useless, new location.", "A new spot. Same nothing.")
IDLE_SECONDS = 25
IDLE_MESSAGES = ("...are you still there?", "Hello? I was about to do nothing without you.", "Zzz... zzz...")
WAKE_MESSAGES = ("Huh? I fell asleep. Still nothing happened while you were gone.", "I'm awake! Did I miss anything? (I didn't.)",
                 "Oh, hi. Nothing changed. Obviously.")
LONG_HOLD_SECONDS = 6.0
LONG_HOLD_MESSAGES = ("Six seconds. You just spent six seconds holding a button that does nothing.", "Are you OK? You can let go now.",
                      "Still holding? That's commitment. For nothing.")
NIGHT_MESSAGES = ("It's the middle of the night. Go to sleep. The button will still be useless tomorrow.",
                  "Pressing me at this hour? Even I'd rather be asleep.")
STRIKE_PRESSES = 12                  # this many presses within STRIKE_WINDOW seconds and the button goes on strike
STRIKE_WINDOW = 3.5
STRIKE_SECONDS = 6
DODGE_PRESSES = 6                    # how many times the button runs away after a "dodge" milestone
SELFDESTRUCT = ("This button will self-destruct in 3...", "2...", "1...", "...just kidding. It has no self-destruct. It has nothing.")


def button_look(count):
    """(label, colour, hover colour) of the button after `count` presses."""
    look = LOOKS[0]
    for entry in LOOKS:
        if count >= entry[0]:
            look = entry
    return look[1], look[2], look[3]


# ---- hints (now and then the button lets something slip). Nothing here is an instruction: they only point a direction.
HINT_CHANCE = 0.07                   # of the presses that have nothing else to say
HOVER_HINT_CHANCE = 0.12             # of the hovers
TESTER_HINTS = ("Psst. The version number at the top is lonely. Give it three quick clicks.",
                "Ever wondered who tested all this? The version number knows. Click it, then click it again, and again.",
                "The testers hang out behind the version number. Knock three times.",
                "Don't tell anyone, but the version number is a door.")
SECRET_HINTS = {
    "pickaxe": ("Moved the search bar somewhere else lately? Something red used to hide behind it.",
                "A red button, a pickaxe, and a menu that can't take a hit. The search bar's old spot is worth a look.",
                "If a big red button ever shows up, press it. Then bring something sharp."),
    "konami": ("Old cheat codes still work here. Think arrows first, then two letters, then Enter.",
               "30 lives. Up, up, down, down... you know the rest. Try it on the menu.",
               "Somewhere there is an arcade. It only opens for people who know the old code."),
    "matrix": ("The hidden apps window looks a bit fragile. Look in its corners.",
               "Windows crack when you poke a flaw in them. Hidden apps have one.",
               "Something is wrong with the glass in the hidden apps window."),
    "windy": ("Keep an eye on the screen. Now and then a cursor that isn't yours flies past.",
              "If a stray cursor zips by, catch it. If it falls, pick it up again.",
              "A cursor with a mind of its own sometimes blows across the Toolbox. Be quick."),
    "plus": ("The + button has feelings. Poke it a few times in a row and see how it reacts.",
             "Poke the + button over and over. When it starts to shake, it's close to something.",
             "The + button wants to leave its corner. Give it a little push. Then one more."),
    "colour": ("The title in the corner looks so plain. Give its letters a click.",
               "Every letter of the title wants its own colour. All of them.",
               "Toolbox by Pred: press the letters. All thirteen."),
    "perfect": ("The clock hides a stopwatch. Stopping it is all about the hundredths.",
                "A stopwatch is only impressive if you stop it right on the whole second. Two zeros after the dot.",
                "Hover over the clock's stopwatch. Then stop it at exactly the right moment."),
}
ALL_FOUND_HINTS = ("You've found every secret I know about. Suspicious. Or there are more.",
                   "Nothing left to hint at. The rest is up to you, detective.")


def hint_pool(found=()):
    """(text, weight) pairs: a hint for every secret that is not found yet (weight 3) and for the testers (weight 1)."""
    found = set(found)
    pool = [(h, 3) for sid, hs in SECRET_HINTS.items() if sid not in found for h in hs]
    pool += [(h, 1) for h in TESTER_HINTS]
    if len(found) >= len(SECRET_HINTS):
        pool += [(h, 2) for h in ALL_FOUND_HINTS]
    return pool


class UselessButton:
    """Does nothing. At 5 presses it complains; every 5 presses after that it makes a snarky comment. On top of that: the
    look of the button changes with the count, some presses start a small show (milestones), a few random presses make it
    shake or wiggle, and mashing it makes it go on strike."""

    def __init__(self, count=0, rng=random):
        self.count = max(0, int(count))
        self.rng = rng
        self.last = None
        self.times = deque(maxlen=STRIKE_PRESSES)
        self.strike_until = 0.0

    def press(self):
        self.count += 1
        if self.count % 5:
            return ""
        if self.count == 5:
            self.last = FIRST_MESSAGE
        else:
            options = [m for m in SNARK if m != self.last]
            self.last = self.rng.choice(options)
        return self.last

    def look(self):
        return button_look(self.count)

    def extras(self, now=None):
        """What else this press sets off (call after press()): {"milestone": (name, text) or None, "quick": effect name or "",
        "strike": True when the button just went on strike}."""
        now = time.time() if now is None else now
        out = {"milestone": MILESTONES.get(self.count), "quick": "", "strike": False}
        self.times.append(now)
        if len(self.times) == STRIKE_PRESSES and now - self.times[0] <= STRIKE_WINDOW and now >= self.strike_until:
            self.strike_until = now + STRIKE_SECONDS
            self.times.clear()
            out["strike"] = True
            out["milestone"] = None
        elif out["milestone"] is None and self.rng.random() < 0.12:
            out["quick"] = self.rng.choice(QUICK_EFFECTS)
        return out

    def right_click(self):
        return self.rng.choice(RIGHT_CLICK)

    def hold_message(self):
        return self.rng.choice(HOLD_MESSAGES)

    def _pick(self, options):
        """One of `options`, never the same twice in a row."""
        options = list(options)
        pool = [o for o in options if o != getattr(self, "_said", None)] or options
        self._said = self.rng.choice(pool)
        return self._said

    def hover_message(self):
        return self._pick(HOVER_MESSAGES)

    def shy(self):
        """Does the button slip away as the mouse comes near? (Only after SHY_FROM presses, and only now and then.) -> message or ''."""
        if self.count >= SHY_FROM and self.rng.random() < SHY_CHANCE:
            return self._pick(SHY_MESSAGES)
        return ""

    def wheel_message(self):
        return self._pick(WHEEL_MESSAGES)

    def hint(self, found=()):
        """A hint at a secret (or at the testers). `found`: the ids of the secrets already found; those are left out."""
        pool = hint_pool(found)
        texts = [t for t, _w in pool if t != getattr(self, "_hinted", None)] or [t for t, _w in pool]
        weights = [w for t, w in pool if t in texts]
        self._hinted = self.rng.choices(texts, weights=weights, k=1)[0]
        return self._hinted

    def maybe_hint(self, found=(), chance=HINT_CHANCE):
        """Now and then a hint, else ''."""
        return self.hint(found) if self.rng.random() < chance else ""

    def middle_message(self):
        return self._pick(MIDDLE_CLICK)

    def modifier_message(self, shift=False, ctrl=False, alt=False):
        """What a click with Shift, Ctrl or Alt held says ('' for a plain click)."""
        if ctrl:
            return self._pick(CTRL_CLICK)
        if shift:
            return self._pick(SHIFT_CLICK)
        if alt:
            return self._pick(ALT_CLICK)
        return ""

    def drag_start_message(self):
        return self._pick(DRAG_START)

    def drag_drop_message(self):
        return self._pick(DRAG_DROP)

    def idle_message(self):
        return self._pick(IDLE_MESSAGES)

    def wake_message(self):
        return self._pick(WAKE_MESSAGES)

    def long_hold_message(self):
        return self._pick(LONG_HOLD_MESSAGES)

    def key_message(self, keysym=""):
        """A comment on a key pressed while the button has the keyboard."""
        if keysym == "Escape":
            return self._pick(ESCAPE_MESSAGES)
        return self._pick(KEY_MESSAGES)

    def miss(self):
        """A click next to the button. Returns the comment (a longer one after MISS_STREAK misses in a row)."""
        self.misses = getattr(self, "misses", 0) + 1
        if self.misses % MISS_STREAK == 0:
            return self._pick(MISS_STREAK_MESSAGES)
        return self._pick(MISS_MESSAGES)

    def right_clicked(self):
        """A right click (counted: the comment after RIGHT_STREAK of them in a row is a longer one)."""
        self.rights = getattr(self, "rights", 0) + 1
        if self.rights % RIGHT_STREAK == 0:
            return self._pick(RIGHT_STREAK_MESSAGES)
        return self.right_click()

    def reset_streaks(self):
        """A real press: missed clicks and right clicks in a row start again."""
        self.misses = 0
        self.rights = 0

    def peekaboo(self, now=None):
        """The mouse came onto the button. After PEEKABOO_COUNT quick visits in a row: a comment, else ''."""
        now = time.time() if now is None else now
        visits = [t for t in getattr(self, "visits", []) if now - t <= PEEKABOO_SECONDS * PEEKABOO_COUNT] + [now]
        self.visits = visits
        if len(visits) >= PEEKABOO_COUNT and all(b - a <= PEEKABOO_SECONDS for a, b in zip(visits, visits[1:])):
            self.visits = []
            return self._pick(PEEKABOO_MESSAGES)
        return ""

    def wheel_scale(self, size, up):
        """The label size after one wheel step (up = bigger) and the comment when it first gets there."""
        sizes = list(BUTTON_SCALE)
        if size not in sizes:
            size = min(sizes, key=lambda x: abs(x - size))
        i = sizes.index(size) + (1 if up else -1)
        i = max(0, min(len(sizes) - 1, i))
        return sizes[i]

    def scale_message(self, up):
        return self._pick(SCROLL_GROW if up else SCROLL_SHRINK)

    def weekday_message(self, weekday):
        """A comment for Monday, Friday and the weekend (once in a while, by the caller); '' on other days."""
        return WEEKDAY_MESSAGES.get(int(weekday), "")

    def night_message(self, hour):
        """A comment when it is pressed in the small hours (1 to 4 o'clock), now and then; '' otherwise."""
        if 1 <= int(hour) <= 4 and self.count % 3 == 1 and not self.count % 5 == 0:
            return self._pick(NIGHT_MESSAGES)
        return ""


# ------------------------------------------------------------------------------------------------ snow and confetti
class Snow:
    def __init__(self, width, height, count=140, rng=random):
        self.rng = rng
        self.w, self.h = max(1, width), max(1, height)
        self.flakes = [self._new(True) for _ in range(count)]
        self.wind = 0.0
        self._t = 0.0

    def _new(self, anywhere=False):
        r = self.rng
        size = r.choice((1.5, 2, 2, 3, 3, 4, 5))
        return {"x": r.uniform(0, self.w), "y": r.uniform(0, self.h) if anywhere else r.uniform(-30, -2),
                "size": size, "speed": 25 + size * 14 + r.uniform(0, 20), "phase": r.uniform(0, 6.28),
                "sway": r.uniform(8, 30)}

    def resize(self, w, h):
        self.w, self.h = max(1, w), max(1, h)

    def step(self, dt):
        dt = min(dt, 0.1)
        self._t += dt
        self.wind = 14 * math.sin(self._t * 0.25)
        for i, f in enumerate(self.flakes):
            f["y"] += f["speed"] * dt
            f["x"] += (math.sin(self._t * 1.3 + f["phase"]) * f["sway"] + self.wind) * dt
            if f["y"] > self.h + 6:
                self.flakes[i] = self._new()
            elif f["x"] < -10:
                f["x"] = self.w + 8
            elif f["x"] > self.w + 10:
                f["x"] = -8


CONFETTI_COLORS = ("#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#6a4c93", "#ff924c", "#f15bb5", "#00f5d4")


class Confetti:
    GRAVITY = 520.0

    def __init__(self, width, height, rng=random):
        self.rng = rng
        self.w, self.h = max(1, width), max(1, height)
        self.pieces = []

    def burst(self, x, y, angle_deg, spread_deg=28, power=900, count=90):
        """Shoot `count` pieces from (x, y); angle 0 = right, 90 = up."""
        r = self.rng
        for _ in range(count):
            a = math.radians(angle_deg + r.uniform(-spread_deg, spread_deg))
            sp = power * r.uniform(0.45, 1.0)
            self.pieces.append({"x": x, "y": y, "vx": math.cos(a) * sp, "vy": -math.sin(a) * sp,
                                "rot": r.uniform(0, 6.28), "vrot": r.uniform(-9, 9), "w": r.uniform(5, 11),
                                "h": r.uniform(3, 7), "color": r.choice(CONFETTI_COLORS), "flip": r.uniform(0, 6.28)})

    def step(self, dt):
        dt = min(dt, 0.1)
        drag = math.exp(-1.6 * dt)
        keep = []
        for p in self.pieces:
            p["vx"] *= drag
            p["vy"] = p["vy"] * drag + self.GRAVITY * dt
            p["x"] += p["vx"] * dt
            p["y"] += p["vy"] * dt
            p["rot"] += p["vrot"] * dt
            p["flip"] += 7 * dt
            if p["y"] < self.h + 20 and -60 < p["x"] < self.w + 60:
                keep.append(p)
        self.pieces = keep
        return bool(keep)


# ------------------------------------------------------------------------------------------------ random facts
# Every one of these is free and needs no account or key. A source marked {m}/{d} is asked about a random day of the year.
# (numbersapi.com used to be in this list; it no longer answers.)
FACT_SOURCES = (
    ("uselessfacts.jsph.pl", "https://uselessfacts.jsph.pl/api/v2/facts/random?language=en", "json:text"),
    ("catfact.ninja", "https://catfact.ninja/fact", "json:fact"),
    ("meowfacts.herokuapp.com", "https://meowfacts.herokuapp.com/?count=6", "list:data"),
    ("dogapi.dog", "https://dogapi.dog/api/v2/facts?limit=6", "dogapi"),
    ("history.muffinlabs.com", "https://history.muffinlabs.com/date/{m}/{d}", "history"),
    ("opentdb.com", "https://opentdb.com/api.php?amount=10&type=boolean", "trivia"),
)
MONTH_NAMES = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
MONTH_DAYS = (31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
MAX_FACTS = 3000


def clean_fact(text):
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if not (25 <= len(t) <= 400) or re.search(r"https?://|www\.", t):
        return ""
    return t


def _fact_key(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


class FactLibrary:
    """Real facts fetched from public fact websites and kept on disk, so the library grows every time it is used
    and still works offline. Nothing is made up here."""

    def __init__(self, path, get=http_get, rng=random, sources=None):
        self.path, self.get, self.rng = path, get, rng
        self.sources = tuple(sources) if sources else FACT_SOURCES
        self.facts = []
        self.keys = set()
        self.recent = deque(maxlen=25)
        self._turn = 0
        self.lock = threading.Lock()
        self.load()

    def load(self):
        try:
            data = json.loads(open(self.path, encoding="utf-8").read())
            items = data.get("facts", []) if isinstance(data, dict) else []
        except (OSError, ValueError):
            items = []
        for it in items:
            if isinstance(it, dict) and clean_fact(it.get("text")):
                self._add(clean_fact(it["text"]), str(it.get("source", ""))[:60])

    def _add(self, text, source):
        k = _fact_key(text)
        if k in self.keys:
            return False
        self.keys.add(k)
        self.facts.append({"text": text, "source": source})
        if len(self.facts) > MAX_FACTS:
            old = self.facts.pop(0)
            self.keys.discard(_fact_key(old["text"]))
        return True

    def add(self, text, source=""):
        t = clean_fact(text)
        if not t:
            return False
        with self.lock:
            return self._add(t, source)

    def save(self):
        try:
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".part"
            with self.lock:
                payload = json.dumps({"facts": self.facts}, ensure_ascii=False)
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(tmp, self.path)
        except OSError:
            pass

    @property
    def size(self):
        return len(self.facts)

    def _texts(self, url, kind):
        """The facts one website sent: [text, ...] (not yet cleaned or checked for repeats). Raises SillyError / ValueError."""
        label = ""
        if "{m}" in url:
            m = self.rng.randint(1, 12)
            d = self.rng.randint(1, MONTH_DAYS[m - 1])
            url, label = url.format(m=m, d=d), f"{MONTH_NAMES[m - 1]} {d}"
        raw = self.get(url)
        raw = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
        if kind == "text":
            return [raw]
        data = json.loads(raw)
        if kind.startswith("json:"):
            return [data.get(kind.split(":")[1])]
        if kind.startswith("list:"):
            return [str(x) for x in (data.get(kind.split(":")[1]) or [])][:10]
        if kind == "dogapi":
            return [str(x["attributes"]["body"]) for x in data["data"]][:10]
        if kind == "history":
            events = [e for e in data["data"]["Events"] if isinstance(e, dict) and e.get("text") and e.get("year")]
            picks = self.rng.sample(events, min(8, len(events)))
            return [f"{label}, {e['year']}: {str(e['text']).strip()}" for e in picks]
        if kind == "trivia":
            import html
            out = []
            for r in data["results"]:
                q = html.unescape(str(r.get("question", ""))).strip()
                if r.get("correct_answer") == "True" and len(q) >= 25 and not q.endswith("?"):
                    out.append(q)          # a true/false question the answer to which is "True" is a plain true statement
            return out
        raise ValueError("unknown kind")

    def _fetch_new(self):
        """Ask the next website in turn. (number of new facts added, text of the first one). Raises SillyError when no website gave one."""
        last = None
        for _ in range(len(self.sources)):
            name, url, kind = self.sources[self._turn % len(self.sources)]
            self._turn += 1
            try:
                texts = self._texts(url, kind)
            except (SillyError, ValueError, AttributeError, KeyError, TypeError, IndexError) as e:
                last = e
                continue
            added, first = 0, ""
            for t in texts:
                if self.add(t, name):
                    added += 1
                    first = first or clean_fact(t)
            if added:
                return added, first
            last = SillyError("Already known.")
        raise SillyError("Couldn't fetch a new fact.") from last

    def fetch_one(self):
        """One new fact from the next website in turn (a website that sends several adds them all). Raises SillyError when none could be fetched."""
        return self._fetch_new()[1]

    def fetch_more(self, n=10, cancel=None):
        """Grow the library by at least `n` facts if the websites answer; returns how many were added."""
        got = 0
        fails = 0
        while got < n and fails < 4 and not (cancel is not None and cancel.is_set()):
            try:
                got += self._fetch_new()[0]
            except SillyError:
                fails += 1
        if got:
            self.save()
        return got

    def next_fact(self):
        """A random fact that wasn't shown lately: {"text", "source"}, or None while the library is empty."""
        with self.lock:
            if not self.facts:
                return None
            pool = [f for f in self.facts if f["text"] not in self.recent] or self.facts
            f = self.rng.choice(pool)
            self.recent.append(f["text"])
            return dict(f)


# ------------------------------------------------------------------------------------------------ random Wikipedia
def valid_lang(code):
    return bool(re.fullmatch(r"[a-z]{2,3}(-[a-z]{2,8})?", str(code or "")))


def random_wiki(lang="en", get_json=http_json, tries=4):
    """A random Wikipedia article: {title, description, extract, thumb, url, lang}."""
    if not valid_lang(lang):
        raise SillyError("That language code isn't valid.")
    for _ in range(tries):
        d = get_json(f"https://{lang}.wikipedia.org/api/rest_v1/page/random/summary")
        if not isinstance(d, dict) or not d.get("title"):
            continue
        if d.get("type") == "disambiguation" or not (d.get("extract") or "").strip():
            continue
        page = ((d.get("content_urls") or {}).get("desktop") or {}).get("page") or \
            f"https://{lang}.wikipedia.org/wiki/" + str(d["title"]).replace(" ", "_")
        if not page.startswith("https://"):
            continue
        thumb = (d.get("thumbnail") or {}).get("source") or ""
        return {"title": d["title"], "description": d.get("description") or "", "extract": d["extract"].strip(),
                "thumb": thumb if thumb.startswith("https://") else "", "url": page, "lang": lang}
    raise SillyError("Couldn't find an article. Try again.")


# ------------------------------------------------------------------------------------------------ earthquake
def shake_offset(t, duration, strength=18, rng=random):
    """How far (dx, dy in pixels) to move the window `t` seconds into the quake: builds up, rumbles, dies away."""
    if t < 0 or t > duration:
        return 0, 0
    x = t / duration
    env = min(1.0, x / 0.15) * (1.0 if x < 0.7 else max(0.0, (1 - x) / 0.3))
    s = strength * env
    return int(rng.uniform(-s, s)), int(rng.uniform(-s, s))


def write_rumble(path, seconds=6.0, rate=22050, seed=7):
    """A low rumbling sound (a wav file) for the earthquake."""
    import numpy as np
    rng = np.random.default_rng(seed)
    n = int(seconds * rate)
    t = np.arange(n) / rate
    sig = np.zeros(n)
    for f in (23, 31, 41, 57, 73):
        sig += np.sin(2 * np.pi * f * t + rng.uniform(0, 6.28)) * rng.uniform(0.5, 1.0)
    noise = rng.standard_normal(n)
    k = int(rate / 120)
    noise = np.convolve(noise, np.ones(k) / k, mode="same")             # cheap low-pass: just deep noise
    sig = sig / 4 + noise * 2.5
    mod = 0.7 + 0.3 * np.sin(2 * np.pi * 4.3 * t + 1.0) * np.sin(2 * np.pi * 0.7 * t)
    env = np.minimum(1, np.minimum(t / 0.6, (seconds - t) / 1.2))
    sig = sig * mod * env
    sig = sig / max(1e-6, np.max(np.abs(sig))) * 0.9
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((sig * 32000).astype("<i2").tobytes())
    return path


# ------------------------------------------------------------------------------------------------ desktop icons
class DesktopError(Exception):
    pass


class MemoryDesktop:
    """A pretend desktop for tests: icon positions kept in a list."""

    def __init__(self, positions, area=(1920, 1040), auto_arrange=False, spacing=(75, 90)):
        self.pos = [tuple(p) for p in positions]
        self._area, self._auto, self._spacing = area, auto_arrange, spacing

    def count(self):
        return len(self.pos)

    def get(self, i):
        return self.pos[i]

    def set(self, i, x, y):
        self.pos[i] = (int(x), int(y))

    def area(self):
        return self._area

    def auto_arrange(self):
        return self._auto

    def spacing(self):
        return self._spacing

    batches = 0                      # how many times a batch (redraw switched off) was opened: the tests look at this
    open_batches = 0

    def begin_batch(self):
        self.batches += 1
        self.open_batches += 1

    def end_batch(self):
        self.open_batches -= 1


class WinDesktop:
    """The real desktop's icon list (a SysListView32 inside Explorer), moved with messages."""
    LVM_GETITEMCOUNT, LVM_SETITEMPOSITION, LVM_GETITEMPOSITION, LVM_GETITEMSPACING = 0x1004, 0x100F, 0x1010, 0x1033
    LVS_AUTOARRANGE, GWL_STYLE = 0x100, -16

    def __init__(self):
        if not sys.platform.startswith("win"):
            raise DesktopError("The desktop can only be rearranged on Windows.")
        from ctypes import wintypes
        self.w = wintypes
        self.user32, self.k32 = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
        u, k = self.user32, self.k32
        u.FindWindowW.restype = wintypes.HWND
        u.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        u.FindWindowExW.restype = wintypes.HWND
        u.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
        u.SendMessageW.restype = ctypes.c_ssize_t
        u.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.InvalidateRect.restype = wintypes.BOOL
        u.InvalidateRect.argtypes = [wintypes.HWND, ctypes.c_void_p, wintypes.BOOL]
        u.UpdateWindow.restype = wintypes.BOOL
        u.UpdateWindow.argtypes = [wintypes.HWND]
        u.GetWindowLongW.restype = ctypes.c_long
        u.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
        k.OpenProcess.restype = wintypes.HANDLE
        k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.VirtualAllocEx.restype = ctypes.c_void_p
        k.VirtualAllocEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD, wintypes.DWORD]
        k.VirtualFreeEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wintypes.DWORD]
        k.ReadProcessMemory.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
                                        ctypes.POINTER(ctypes.c_size_t)]
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        self.lv = self._find_list()
        if not self.lv:
            raise DesktopError("Couldn't find the desktop icons.")
        pid = wintypes.DWORD(0)
        u.GetWindowThreadProcessId(self.lv, ctypes.byref(pid))
        self.proc = k.OpenProcess(0x0008 | 0x0010 | 0x0020 | 0x0400, False, pid.value)   # VM_OPERATION|READ|WRITE|QUERY
        if not self.proc:
            raise DesktopError("Windows wouldn't let Toolbox look at the desktop icons.")
        self.remote = k.VirtualAllocEx(self.proc, None, 16, 0x3000, 0x04)
        if not self.remote:
            raise DesktopError("Windows wouldn't let Toolbox look at the desktop icons.")

    def _find_list(self):
        u = self.user32
        prog = u.FindWindowW("Progman", None)
        view = u.FindWindowExW(prog, None, "SHELLDLL_DefView", None) if prog else None
        if not view:
            worker = None
            while True:
                worker = u.FindWindowExW(None, worker, "WorkerW", None)
                if not worker:
                    break
                view = u.FindWindowExW(worker, None, "SHELLDLL_DefView", None)
                if view:
                    break
        return u.FindWindowExW(view, None, "SysListView32", None) if view else None

    def close(self):
        try:
            self.k32.VirtualFreeEx(self.proc, self.remote, 0, 0x8000)
            self.k32.CloseHandle(self.proc)
        except Exception:                                        # noqa: BLE001
            pass

    # A full desktop is slow when every single move repaints Explorer's icon list (and snaps to the grid, looking for a
    # free cell): switch the repainting and the snapping off while a whole batch of icons is moved, then back on.
    WM_SETREDRAW, LVM_SETEXTENDEDLISTVIEWSTYLE, LVM_GETEXTENDEDLISTVIEWSTYLE = 0x000B, 0x1036, 0x1037
    LVS_EX_SNAPTOGRID = 0x00080000

    def begin_batch(self):
        u = self.user32
        self._snap_was_on = False
        try:
            if int(u.SendMessageW(self.lv, self.LVM_GETEXTENDEDLISTVIEWSTYLE, 0, 0)) & self.LVS_EX_SNAPTOGRID:
                u.SendMessageW(self.lv, self.LVM_SETEXTENDEDLISTVIEWSTYLE, self.LVS_EX_SNAPTOGRID, 0)
                self._snap_was_on = True
        except Exception:                                        # noqa: BLE001 - just slower, never wrong
            self._snap_was_on = False
        try:
            u.SendMessageW(self.lv, self.WM_SETREDRAW, 0, 0)
        except Exception:                                        # noqa: BLE001
            pass

    def end_batch(self):
        u = self.user32
        try:
            u.SendMessageW(self.lv, self.WM_SETREDRAW, 1, 0)
        except Exception:                                        # noqa: BLE001
            pass
        try:
            if getattr(self, "_snap_was_on", False):
                u.SendMessageW(self.lv, self.LVM_SETEXTENDEDLISTVIEWSTYLE, self.LVS_EX_SNAPTOGRID, self.LVS_EX_SNAPTOGRID)
                self._snap_was_on = False
        except Exception:                                        # noqa: BLE001
            pass
        try:
            u.InvalidateRect(self.lv, None, True)
            u.UpdateWindow(self.lv)
        except Exception:                                        # noqa: BLE001
            pass

    def count(self):
        return int(self.user32.SendMessageW(self.lv, self.LVM_GETITEMCOUNT, 0, 0))

    def get(self, i):
        self.user32.SendMessageW(self.lv, self.LVM_GETITEMPOSITION, i, self.remote)
        buf = (ctypes.c_int32 * 2)()
        got = ctypes.c_size_t(0)
        if not self.k32.ReadProcessMemory(self.proc, self.remote, buf, 8, ctypes.byref(got)) or got.value != 8:
            raise DesktopError("Couldn't read an icon's place.")
        return int(buf[0]), int(buf[1])

    def set(self, i, x, y):
        self.user32.SendMessageW(self.lv, self.LVM_SETITEMPOSITION, i, ((int(y) & 0xFFFF) << 16) | (int(x) & 0xFFFF))

    def area(self):
        r = (self.w.RECT)()
        if self.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(r), 0):          # SPI_GETWORKAREA
            return r.right - r.left, r.bottom - r.top
        return self.user32.GetSystemMetrics(0), self.user32.GetSystemMetrics(1)

    def auto_arrange(self):
        return bool(self.user32.GetWindowLongW(self.lv, self.GWL_STYLE) & self.LVS_AUTOARRANGE)

    def spacing(self):
        v = int(self.user32.SendMessageW(self.lv, self.LVM_GETITEMSPACING, 0, 0))
        return max(40, v & 0xFFFF), max(40, (v >> 16) & 0xFFFF)


def scatter_positions(n, area, spacing, rng=random):
    """`n` random places inside the screen, one icon-cell each, none on top of another (when there is room)."""
    w, h = area
    sx, sy = max(30, spacing[0]), max(30, spacing[1])
    cols, rows = max(1, w // sx), max(1, h // sy)
    cells = [(c, r) for c in range(cols) for r in range(rows)]
    rng.shuffle(cells)
    out = []
    for i in range(n):
        c, r = cells[i % len(cells)] if i < len(cells) else (rng.randrange(cols), rng.randrange(rows))
        out.append((c * sx + rng.randrange(0, max(1, sx // 4)), r * sy + rng.randrange(0, max(1, sy // 4))))
    return out


@contextlib.contextmanager
def batch(desk):
    """Moving many icons: the desktop stops repainting (and snapping) until the last one is placed, then catches up.
    Always switched back on, whatever happens in between."""
    begin = getattr(desk, "begin_batch", None)
    started = False
    if begin is not None:
        try:
            begin()
            started = True
        except Exception:                                        # noqa: BLE001 - the moves still work, just slower
            started = False
    try:
        yield
    finally:
        end = getattr(desk, "end_batch", None)
        if started and end is not None:
            try:
                end()
            except Exception:                                    # noqa: BLE001
                pass


def scramble_icons(desk, backup_path, rng=random, should_stop=None):
    """Put the desktop icons in random places. The original places are saved first (and an older save is never
    overwritten, so the true originals can always be restored). Returns how many were moved. `should_stop()` is asked
    before every icon: when it says yes the moving stops at once (the caller then puts the icons back)."""
    if desk.auto_arrange():
        raise DesktopError("Your desktop is set to arrange icons automatically, so they can't be moved. (Right-click "
                           "the desktop > View > Auto arrange icons, to turn that off.)")
    n = desk.count()
    if n <= 0:
        raise DesktopError("There are no icons on the desktop.")
    original = [list(desk.get(i)) for i in range(n)]
    if not os.path.exists(backup_path):
        os.makedirs(os.path.dirname(backup_path) or ".", exist_ok=True)
        tmp = backup_path + ".part"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"count": n, "positions": original, "saved": time.time()}, f)
        os.replace(tmp, backup_path)
    places = scatter_positions(n, desk.area(), desk.spacing(), rng)
    with batch(desk):
        for i, (x, y) in enumerate(places):
            if should_stop is not None and should_stop():
                break
            desk.set(i, x, y)
    return n


def has_icon_backup(backup_path):
    return os.path.exists(backup_path)


def restore_icons(desk, backup_path):
    """Put the icons back where they were. The save is only removed once everything was put back."""
    try:
        data = json.loads(open(backup_path, encoding="utf-8").read())
        pos = data["positions"]
        saved = int(data["count"])
    except (OSError, ValueError, KeyError, TypeError):
        raise DesktopError("There is no saved arrangement to go back to.") from None
    if desk.count() != saved:
        raise DesktopError("The number of icons on your desktop has changed since, so Toolbox can't be sure which is "
                           "which. Right-click the desktop > Sort by to tidy them instead.")
    with batch(desk):
        for i, (x, y) in enumerate(pos):
            desk.set(i, x, y)
    try:
        os.remove(backup_path)
    except OSError:
        pass
    return saved


def pending_path(backup_path):
    """A small marker next to the saved icon places: it exists while an earthquake is moving the icons (and is removed when it
    finished properly). If it is found later, the earthquake was cut short and the icons are put back at once."""
    return backup_path + ".quake"


def mark_pending(backup_path):
    try:
        os.makedirs(os.path.dirname(backup_path) or ".", exist_ok=True)
        with open(pending_path(backup_path), "w", encoding="utf-8") as f:
            f.write(str(time.time()))
    except OSError:
        pass


def clear_pending(backup_path):
    try:
        os.remove(pending_path(backup_path))
    except OSError:
        pass


def has_pending(backup_path):
    return os.path.exists(pending_path(backup_path))


def revert_quake(desktop_factory, backup_path):
    """The earthquake was cut short (the person left, the window closed, the program stopped): put the icons back where they
    were. Returns how many were put back, or None when there was nothing to put back. Never raises."""
    try:
        if not has_icon_backup(backup_path):
            return None
        desk = desktop_factory()
        try:
            return restore_icons(desk, backup_path)
        finally:
            getattr(desk, "close", lambda: None)()
    except Exception:                                            # noqa: BLE001 - a failsafe must never make things worse
        return None
    finally:
        clear_pending(backup_path)


# ------------------------------------------------------------------------------------------------ fake Windows update
UPDATE_STYLES = {
    "win10": {"name": "Windows 10 (blue)", "bg": "#0078d7", "fg": "#ffffff", "spinner": "dots",
              "lines": ("Working on updates", "{pct}% complete", "Don't turn off your computer"),
              "footer": "Your PC will restart several times. This might take a while."},
    "win11": {"name": "Windows 11 (black)", "bg": "#000000", "fg": "#ffffff", "spinner": "ring",
              "lines": ("Working on updates", "{pct}% complete", "Don't turn off your computer"), "footer": ""},
    "win8": {"name": "Windows 8 (blue)", "bg": "#1a6fb5", "fg": "#ffffff", "spinner": "ring",
             "lines": ("Getting Windows ready", "Don't turn off your computer"), "footer": ""},
    "win7": {"name": "Windows 7 (black)", "bg": "#000000", "fg": "#c0c0c0", "spinner": "none",
             "lines": ("Please do not turn off your computer.", "Installing update {n} of {total}... {pct}%"),
             "footer": "Configuring Windows Updates"},
}


def progress_at(elapsed, duration):
    """Percent 0..100 after `elapsed` seconds of a `duration` seconds update. Like the real thing it hurries up, stalls
    and crawls toward the end, but never goes backwards."""
    if duration <= 0:
        return 100
    x = max(0.0, min(1.0, elapsed / duration))
    steps = 40
    smooth = x * x * (3 - 2 * x) * 0.4 + x * 0.6
    stalled = math.floor(smooth * steps) / steps if x < 1 else 1.0
    return int(min(100, stalled * 100))


def update_text(style, pct, n=1, total=3, custom=""):
    s = UPDATE_STYLES.get(style) or UPDATE_STYLES["win10"]
    lines = [ln.format(pct=pct, n=n, total=total) for ln in s["lines"]]
    if custom.strip():
        lines[0] = custom.strip()
    return lines, s["footer"]


class RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_int32), ("top", ctypes.c_int32), ("right", ctypes.c_int32), ("bottom", ctypes.c_int32)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", ctypes.c_uint32)]


def pressed_keys(user32=None):
    """The set of keyboard keys (virtual-key codes) that are held down right now. Mouse buttons are left out.
    Empty on anything but Windows."""
    if user32 is None:
        if sys.platform != "win32":
            return set()
        try:
            user32 = ctypes.windll.user32
        except Exception:                                        # noqa: BLE001
            return set()
    down = set()
    for vk in range(0x08, 0xFF):
        try:
            if user32.GetAsyncKeyState(vk) & 0x8000:
                down.add(vk)
        except Exception:                                        # noqa: BLE001
            return down
    return down


def list_monitors(user32=None, fallback=None):
    """Every screen as {x, y, w, h, primary}. Without Windows the `fallback` (one screen) is used."""
    if user32 is None:
        if not sys.platform.startswith("win"):
            return [dict(fallback or {"x": 0, "y": 0, "w": 1920, "h": 1080}, primary=True)]
        user32 = ctypes.WinDLL("user32")
    out = []
    from ctypes import wintypes
    PROC = getattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE)(wintypes.BOOL, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(RECT),
                                                          wintypes.LPARAM)

    def cb(hmon, _hdc, _rect, _lp):
        info = MONITORINFO()
        info.cbSize = ctypes.sizeof(MONITORINFO)
        if user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
            r = info.rcMonitor
            out.append({"x": r.left, "y": r.top, "w": r.right - r.left, "h": r.bottom - r.top,
                        "primary": bool(info.dwFlags & 1)})
        return True

    user32.EnumDisplayMonitors(None, None, PROC(cb), 0)
    if not out:
        return [dict(fallback or {"x": 0, "y": 0, "w": 1920, "h": 1080}, primary=True)]
    if not any(m["primary"] for m in out):
        out[0]["primary"] = True
    return out


# ------------------------------------------------------------------------------------------------ the fireplace
# Free media from Wikimedia Commons (a real fireplace video and a real crackling campfire), downloaded once and kept.
# While that downloads, or when it can't (offline), the built-in fire below is shown, so the fireplace always works.
def commons_urls(filename):
    """The two web addresses a Wikimedia Commons file can be had from (direct, and through the redirect page)."""
    import hashlib
    from urllib.parse import quote
    name = filename.replace(" ", "_")
    h = hashlib.md5(name.encode("utf-8")).hexdigest()
    q = quote(name, safe="()_.-,")
    return [f"https://upload.wikimedia.org/wikipedia/commons/{h[0]}/{h[:2]}/{q}",
            f"https://commons.wikimedia.org/wiki/Special:FilePath/{q}"]


_FIRE_VIDEO_FILES = (
    ("fire1.webm", "Fantastic-fireplace-fire-chimney-hearth- background - texture - motion graphics - free video library.webm",
     "Fireplace video: \"free video library\", CC BY 3.0 (Wikimedia Commons)"),
    ("fire2.webm", "ABOedit2015-Video-Fire.webm", "Fireplace video: BrillLyle, CC0 (Wikimedia Commons)"),
    ("fire3.ogv", "Fire.ogv", "Campfire video: Cary Bass, public domain (Wikimedia Commons)"),
)
_FIRE_SOUND_FILES = (
    ("crackle1.wav", "Campfire sound ambience.ogg", "Fire sound: Glaneur de sons, CC BY 3.0 (Freesound via Wikimedia Commons)"),
    ("crackle2.wav", "Bones breaking wood fire ice crackling.ogg", "Fire crackling: stephan, public domain (PDSounds via Wikimedia Commons)"),
)
FIRE_VIDEOS = tuple({"file": f, "url": commons_urls(n)[0], "urls": commons_urls(n), "credit": c}
                    for f, n, c in _FIRE_VIDEO_FILES)
FIRE_SOUNDS = tuple({"file": f, "url": commons_urls(n)[0], "urls": commons_urls(n), "credit": c}
                    for f, n, c in _FIRE_SOUND_FILES)


def _ffmpeg(ffmpeg=None):
    if ffmpeg:
        return ffmpeg
    from toolbox_app.core import find_ffmpeg
    return find_ffmpeg()


def probe_media(path, ffmpeg=None):
    """(has_video, has_audio) as ffmpeg sees the file."""
    exe = _ffmpeg(ffmpeg)
    if not exe:
        raise SillyError("The video component (ffmpeg) is missing from this copy of Toolbox.")
    try:
        r = subprocess.run([exe, "-hide_banner", "-i", path], capture_output=True, text=True, timeout=30,
                           creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise SillyError("The video component (ffmpeg) couldn't be started.") from e
    text = r.stderr or ""
    return bool(re.search(r"Stream #.*Video:", text)), bool(re.search(r"Stream #.*Audio:", text))


def to_wav(src, dst, ffmpeg=None, seconds=None):
    """Convert any sound (or a video's sound) to a plain 16-bit wav that Windows can loop."""
    exe = _ffmpeg(ffmpeg)
    if not exe:
        raise SillyError("The video component (ffmpeg) is missing from this copy of Toolbox.")
    cmd = [exe, "-y", "-hide_banner", "-loglevel", "error", "-i", src, "-vn", "-ac", "1", "-ar", "22050",
           "-c:a", "pcm_s16le"] + (["-t", str(seconds)] if seconds else []) + [dst]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, creationflags=_NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as e:
        raise SillyError("The sound couldn't be converted.") from e
    if r.returncode != 0 or not os.path.exists(dst) or os.path.getsize(dst) < 2000:
        raise SillyError("The sound couldn't be converted.")
    return dst


class FireMedia:
    """Downloads (once) and remembers the free fireplace video and crackling sound."""

    def __init__(self, folder, get=http_get, ffmpeg=None, videos=FIRE_VIDEOS, sounds=FIRE_SOUNDS):
        self.dir, self.get, self.ffmpeg, self.videos, self.sounds = folder, get, ffmpeg, videos, sounds
        self.last_why = []

    def _meta(self):
        try:
            return json.loads(open(os.path.join(self.dir, "media.json"), encoding="utf-8").read())
        except (OSError, ValueError):
            return {}

    def _save_meta(self, meta):
        os.makedirs(self.dir, exist_ok=True)
        with open(os.path.join(self.dir, "media.json"), "w", encoding="utf-8") as f:
            json.dump(meta, f)

    def ready(self):
        """(video path or None, sound path or None, credits)"""
        m = self._meta()
        v, s = m.get("video"), m.get("sound")
        v = os.path.join(self.dir, v["file"]) if v and os.path.exists(os.path.join(self.dir, v["file"])) else None
        s = os.path.join(self.dir, s["file"]) if s and os.path.exists(os.path.join(self.dir, s["file"])) else None
        credits = [c for c in (m.get("video", {}).get("credit") if v else None, m.get("sound", {}).get("credit") if s else None) if c]
        return v, s, credits

    def _download(self, url, name):
        os.makedirs(self.dir, exist_ok=True)
        dest = os.path.join(self.dir, name)
        data = self.get(url)
        if len(data) < 2000:
            raise SillyError("That download was empty.")
        tmp = dest + ".part"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, dest)
        return dest

    def _download_any(self, cand, name, why):
        """Try each address of a candidate in turn. Returns the saved path; raises SillyError if none worked."""
        last = None
        for url in cand.get("urls") or [cand["url"]]:
            try:
                return self._download(url, name)
            except SillyError as e:
                last = e
                why.append(getattr(e, "reason", None) or str(e))
            except OSError as e:
                last = SillyError("The file could not be saved.")
                why.append("the file could not be saved (" + (e.strerror or "disk error") + ")")
        raise last or SillyError("No address to try.")

    def fetch(self, progress=None, cancel=None):
        """Download whatever is missing. Returns a note about what could not be had (empty when all is fine)."""
        meta = self._meta()
        v, s, _c = self.ready()
        problems, why = [], []
        if v is None:
            meta.pop("video", None)
            for cand in self.videos:
                if cancel is not None and cancel.is_set():
                    return "Stopped."
                if progress:
                    progress("Downloading the fireplace video...")
                try:
                    path = self._download_any(cand, cand["file"], why)
                    has_v, _a = probe_media(path, self.ffmpeg)
                    if not has_v:
                        raise SillyError("not a video")
                    meta["video"] = {"file": cand["file"], "credit": cand["credit"]}
                    break
                except SillyError as e:
                    if str(e).startswith("The video component"):
                        why.append("the video component is missing")
                    self._rm(os.path.join(self.dir, cand["file"]))
            else:
                problems.append("the fireplace video")
        if s is None:
            meta.pop("sound", None)
            for cand in self.sounds:
                if cancel is not None and cancel.is_set():
                    return "Stopped."
                if progress:
                    progress("Downloading the crackling sound...")
                try:
                    raw = self._download_any(cand, cand["file"] + ".src", why)
                    wav = to_wav(raw, os.path.join(self.dir, cand["file"]), self.ffmpeg)
                    self._rm(raw)
                    meta["sound"] = {"file": os.path.basename(wav), "credit": cand["credit"]}
                    break
                except SillyError as e:
                    if str(e).startswith("The video component"):
                        why.append("the video component is missing")
                    self._rm(os.path.join(self.dir, cand["file"] + ".src"))
            else:
                problems.append("the crackling sound")
        self._save_meta(meta)
        self.last_why = sorted(set(why))
        if not problems:
            return ""
        note = "Couldn't download " + " and ".join(problems) + ". Check your internet connection and try again."
        if self.last_why:
            note += " (" + "; ".join(self.last_why[:3]) + ")"
        return note

    @staticmethod
    def _rm(path):
        try:
            os.remove(path)
        except OSError:
            pass


# ------------------------------------------------------------------------------------------------ built-in fire
class VideoStream:
    """Plays a video in a loop through ffmpeg, giving raw RGB frames at the video's own pace."""

    def __init__(self, path, width, height, fps=24, ffmpeg=None):
        exe = _ffmpeg(ffmpeg)
        if not exe:
            raise SillyError("The video component (ffmpeg) is missing from this copy of Toolbox.")
        self.w, self.h = int(width), int(height)
        self.frames = deque(maxlen=3)
        self.stopping = False
        vf = (f"scale={self.w}:{self.h}:force_original_aspect_ratio=increase,crop={self.w}:{self.h},fps={fps}")
        cmd = [exe, "-hide_banner", "-loglevel", "error", "-re", "-stream_loop", "-1", "-i", path, "-an", "-vf", vf,
               "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        try:
            self.proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                                         creationflags=_NO_WINDOW)
        except OSError as e:
            raise SillyError("The video component (ffmpeg) couldn't be started.") from e
        self.thread = threading.Thread(target=self._read, daemon=True)
        self.thread.start()

    def _read(self):
        size = self.w * self.h * 3
        try:
            while not self.stopping:
                buf = self.proc.stdout.read(size)
                if not buf or len(buf) < size:
                    break
                self.frames.append(buf)
        except (OSError, ValueError):
            pass

    def latest(self):
        """The newest frame (bytes) or None."""
        try:
            return self.frames.pop()
        except IndexError:
            return None

    @property
    def alive(self):
        return self.thread.is_alive() and self.proc.poll() is None

    def stop(self):
        self.stopping = True
        try:
            self.proc.kill()
        except OSError:
            pass
        try:
            self.proc.wait(timeout=3)
        except Exception:                                        # noqa: BLE001
            pass
        for stream in (self.proc.stdout,):
            try:
                stream.close()
            except Exception:                                    # noqa: BLE001
                pass


# ------------------------------------------------------------------------------------------------ random GIF
CAT_GIF_URL = "https://cataas.com/cat/gif"
REACTION_API = "https://nekos.best/api/v2/"
# every reaction nekos.best has as a GIF (the "Random reaction" choice picks any of them)
REACTIONS = ("happy", "laugh", "dance", "wave", "smile", "wink", "blush", "smug", "hug", "pat", "highfive", "thumbsup",
             "clap", "shrug", "facepalm", "cry", "angry", "bored", "yawn", "sleep", "think", "shocked", "confused",
             "stare", "nom", "bonk", "poke", "tickle", "cuddle", "run", "spin", "nod", "nope", "salute", "tableflip", "yeet",
             "bleh", "pout", "teehee", "lurk", "baka", "wag", "blowkiss", "sip", "feed", "carry", "handshake", "kick",
             "punch", "slap", "bite", "shoot", "peck", "kiss", "handhold", "lappillow", "kabedon")
TRUE_RANDOM_LABEL = "True random (any source)"
GIF_SOURCES = (("cats", "Random cat"), ("reaction", "Random reaction"))


def gif_true_random(rng=random):
    """('cats', None) or ('reaction', one of REACTIONS): every kind of GIF has the same chance (cats count as one of the
    reactions' worth, so half the picks are cats and half a random reaction)."""
    if rng.random() < 0.5:
        return "cats", None
    return "reaction", rng.choice(REACTIONS)
MAX_GIF_FRAMES = 150
MAX_GIF_SIDE = 480


def reaction_url(name=None, rng=random):
    """The nekos.best address of one reaction GIF (a random reaction when `name` is not one of REACTIONS)."""
    name = name if name in REACTIONS else rng.choice(REACTIONS)
    return REACTION_API + name, name


def parse_reaction(data):
    """(gif address, caption) from nekos.best's answer, or raises SillyError."""
    try:
        item = data["results"][0]
        url = str(item["url"])
    except (KeyError, IndexError, TypeError):
        raise SillyError("The GIF website sent something unexpected.") from None
    if url.lower().startswith("http://"):
        url = "https://" + url[7:]
    if not url.lower().startswith("https://"):
        raise SillyError("The GIF website sent something unexpected.")
    note = str(item.get("anime_name") or "").strip()
    return url, note


def is_gif_data(data):
    return bool(data) and data[:6] in (b"GIF87a", b"GIF89a")


def gif_frames(data, max_side=MAX_GIF_SIDE, max_frames=MAX_GIF_FRAMES):
    """(PIL frames, delays in ms) of a GIF's bytes, scaled to fit max_side. A still picture gives one frame."""
    from PIL import Image, ImageSequence
    frames, delays = [], []
    try:
        im = Image.open(io.BytesIO(data))
        for fr in ImageSequence.Iterator(im):
            delay = int(fr.info.get("duration", 100) or 100)
            f = fr.convert("RGBA")
            scale = min(1.0, max_side / float(max(f.size)))
            if scale < 1.0:
                f = f.resize((max(1, int(f.width * scale)), max(1, int(f.height * scale))))
            frames.append(f)
            delays.append(max(20, min(delay, 2000)))
            if len(frames) >= max_frames:
                break
    except Exception:                                    # noqa: BLE001 - a broken or cut-off file (a page of text, half a GIF...)
        if not frames:
            raise SillyError("That GIF could not be read.") from None
    if not frames:
        raise SillyError("That GIF could not be read.")
    return frames, delays


# ------------------------------------------------------------------------------------------------ random Rule 34
R34_PAGE = 100
R34_MAX_PAGES = 1999                    # the site stops listing after 200,000 posts
R34_PAGE_URL = "https://rule34.xxx/index.php?page=post&s=view&id="
R34_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp")


R34_VIDEO_EXTS = (".mp4", ".webm", ".mov", ".m4v", ".mkv", ".avi")


def _ext(url):
    return os.path.splitext(str(url or "").split("?")[0])[1].lower()


def r34_media(post):
    """('image', address) for a picture or GIF, ('video', preview address) for a video, or (None, None).
    A GIF post's own .gif file is used (its sample is only a still picture)."""
    full = str(post.get("file_url") or "")
    if _ext(full) == ".gif":
        return "image", full
    for key in ("sample_url", "file_url"):
        url = str(post.get(key) or "")
        if url and _ext(url) in R34_IMAGE_EXTS:
            return "image", url
    if full:
        return "video", str(post.get("preview_url") or "")
    return None, None


def r34_is_video(post):
    """True for a post whose file is a video (mp4, webm, ...)."""
    return _ext(post.get("file_url")) in R34_VIDEO_EXTS


def r34_file_ext(post):
    """The extension to save the post's own file under."""
    full = str(post.get("file_url") or "")
    ext = _ext(full)
    if ext == ".gif" or ext in R34_VIDEO_EXTS:
        return ext
    return _ext(post.get("sample_url") or full) or ".jpg"


# ---- the other two sites (used when the tags are empty and the person ticked them)
ADULT_SITES = (("xvideos", "Xvideos"), ("pornhub", "Pornhub"))
ADULT_MAX_PAGE = {"xvideos": 400, "pornhub": 150}
ADULT_HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                               "Chrome/124.0 Safari/537.36",
                 "Accept-Language": "en-US,en;q=0.9",
                 "Cookie": "age_verified=1; accessAgeDisclaimerPH=1; accessAgeDisclaimerUK=1; accessPH=1; "
                           "platform=pc; cookiesBannerSeen=1"}


def adult_listing_url(site, page):
    """The address of one page of the site's newest videos (page counts from 0)."""
    if site == "xvideos":
        return "https://www.xvideos.com/new/%d/" % (page + 1) if page else "https://www.xvideos.com/"
    return "https://www.pornhub.com/video?page=%d" % (page + 1)


def adult_parse_listing(site, html):
    """[(video page address, title)] found on a listing page (no duplicates)."""
    html = str(html or "")
    out, seen = [], set()
    if site == "xvideos":
        pat = re.compile(r'href="(/video\.?[A-Za-z0-9]+/[^"#?\s]+)"', re.I)
        for m in pat.finditer(html):
            path = m.group(1)
            if "THUMBNUM" in path or path in seen:
                continue
            seen.add(path)
            slug = path.rsplit("/", 1)[-1].replace("_", " ").strip()
            out.append(("https://www.xvideos.com" + path, slug))
    else:
        for m in re.finditer(r'viewkey=([0-9a-z]{6,})', html):
            key = m.group(1)
            if key in seen:
                continue
            seen.add(key)
            out.append(("https://www.pornhub.com/view_video.php?viewkey=" + key, ""))
    return out


def adult_site_for(url):
    host = re.sub(r"^https?://", "", str(url or "").lower()).split("/")[0]
    for key, _label in ADULT_SITES:
        if key in host:
            return key
    return None


def adult_pick(sites, get_text, rng=random, tries=4):
    """(site key, video page address, title) of one random recent video from one of `sites` (keys of ADULT_SITES).
    get_text(address) -> the page's HTML. Raises SillyError when nothing could be found."""
    sites = [x for x in sites if x in dict(ADULT_SITES)]
    if not sites:
        raise SillyError("Pick a site first.")
    last = None
    for _ in range(tries):
        site = rng.choice(sites)
        page = rng.randrange(ADULT_MAX_PAGE[site])
        try:
            found = adult_parse_listing(site, get_text(adult_listing_url(site, page)))
        except SillyError as e:
            last = e
            continue
        if found:
            url, title = rng.choice(found)
            return site, url, title
    raise last or SillyError("Nothing usable turned up. Try again.")


def adult_info_options():
    return {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True, "socket_timeout": 20}


def adult_video_options(dest_dir, ffmpeg=None):
    """yt-dlp options that fetch one video file (up to 720p, mp4) into dest_dir."""
    return {"outtmpl": os.path.join(dest_dir, "%(id)s.%(ext)s"), "quiet": True, "no_warnings": True, "noprogress": True,
            "noplaylist": True, "retries": 3, "fragment_retries": 3, "concurrent_fragment_downloads": 4,
            "windowsfilenames": True, "ffmpeg_location": ffmpeg, "merge_output_format": "mp4",
            "format": "bv*[height<=720][vcodec^=avc1]+ba[ext=m4a]/bv*[height<=720]+ba/b[height<=720]/b",
            "socket_timeout": 30}


def http_download(url, dest, timeout=30, max_bytes=2 * 1024 * 1024 * 1024, stop=None):
    """Save `url` to the file `dest`. Raises SillyError when it can't be fetched."""
    if not re.match(r"https?://", url):
        raise SillyError("Not a web address.")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    got = 0
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
            while True:
                if stop is not None and stop():
                    raise SillyError("Stopped.")
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                got += len(chunk)
                if got > max_bytes:
                    raise SillyError("That video is too big.")
                f.write(chunk)
    except SillyError:
        raise
    except Exception as e:                                       # noqa: BLE001
        err = SillyError("Couldn't reach the internet.")
        err.reason = _why(e)
        raise err from e
    return dest


def clean_view_dir(folder, keep=12):
    """Keep only the newest `keep` files in the folder that holds pictures and videos opened for a closer look."""
    try:
        files = sorted((os.path.join(folder, n) for n in os.listdir(folder)), key=os.path.getmtime, reverse=True)
    except OSError:
        return
    for path in files[keep:]:
        try:
            if os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass


def r34_pick(query, total_fn, page_fn, allowed, rng=random, tries=5):
    """One random allowed post for the tags in `query`. total_fn(query) -> how many posts match; page_fn(query, page) ->
    the posts of that page. Raises SillyError when there are none."""
    try:
        total = int(total_fn(query))
    except (ValueError, TypeError):
        raise SillyError("The website did not answer the way it should. Check your user ID and key.") from None
    if total <= 0:
        raise SillyError("Nothing was found for those tags.")
    pages = max(1, min(R34_MAX_PAGES, (total + R34_PAGE - 1) // R34_PAGE))
    seen = set()
    for _ in range(tries):
        page = rng.randrange(pages)
        if page in seen and len(seen) < pages:
            continue
        seen.add(page)
        posts = [p for p in page_fn(query, page) if allowed(p)]
        if posts:
            return rng.choice(posts)
    raise SillyError("Nothing usable turned up. Try again, or use other tags.")


# ------------------------------------------------------------------------------------------------ the wheel
WHEEL_MAX_ENTRIES = 300
WHEEL_MAX_TEXT = 80
WHEEL_MAX_WHEELS = 60
WHEEL_NAME_MAX = 40
WHEEL_SCHEMES = {
    "Vivid": ("#ef4444", "#f59e0b", "#eab308", "#22c55e", "#14b8a6", "#3b82f6", "#8b5cf6", "#ec4899"),
    "Pastel": ("#fca5a5", "#fdba74", "#fde047", "#86efac", "#5eead4", "#93c5fd", "#c4b5fd", "#f9a8d4"),
    "Ocean": ("#0ea5e9", "#0284c7", "#06b6d4", "#14b8a6", "#38bdf8", "#2563eb", "#22d3ee", "#0d9488"),
    "Sunset": ("#f97316", "#ef4444", "#ec4899", "#a855f7", "#f59e0b", "#e11d48", "#fb923c", "#c026d3"),
    "Mono": ("#475569", "#64748b", "#334155", "#94a3b8"),
}
WHEEL_DEFAULT = ("Pizza", "Burgers", "Sushi", "Tacos", "Pasta", "Salad")


def wheel_entries(text):
    """The wheel's names from a box with one name per line (blank lines dropped, long names cut, at most 300)."""
    out = []
    for line in str(text or "").splitlines():
        line = " ".join(line.split())[:WHEEL_MAX_TEXT]
        if line:
            out.append(line)
        if len(out) >= WHEEL_MAX_ENTRIES:
            break
    return out


def wheel_colors(scheme, count, accent=None):
    """One colour per slice. Neighbours never match (the last slice also differs from the first)."""
    base = list(WHEEL_SCHEMES.get(scheme) or WHEEL_SCHEMES["Vivid"])
    if scheme == "Theme" and accent:
        base = [_shade(accent, f) for f in (1.0, 0.72, 1.25, 0.55, 0.9, 1.4)]
    out = []
    for i in range(count):
        c = base[i % len(base)]
        if out and c == out[-1]:
            c = base[(i + 1) % len(base)]
        out.append(c)
    if count > 2 and out[-1] == out[0]:                                  # the last slice touches the first
        out[-1] = next((c for c in base if c != out[0] and c != out[-2]), out[-1])
    return out


def _shade(hexcolor, f):
    h = hexcolor.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * f))) for v in (r, g, b))


WHEEL_WEIGHT_MIN = 0.01
WHEEL_WEIGHT_MAX = 1000.0


def wheel_item(line):
    """(name, odds weight) of one line of the names box. A line may end in "| 3" to give that name 3 times the
    chance of a plain name (decimals are fine); anything else after the bar is simply part of the name."""
    line = " ".join(str(line or "").split())
    if "|" in line:
        head, _, tail = line.rpartition("|")
        try:
            w = float(tail.strip().replace(",", "."))
        except ValueError:
            w = None
        if w is not None and w == w and head.strip() and w not in (float("inf"), float("-inf")):
            return head.strip(), max(WHEEL_WEIGHT_MIN, min(WHEEL_WEIGHT_MAX, w))
    return line, 1.0


def wheel_items(lines):
    """[(name, weight)] for the lines of the names box."""
    return [wheel_item(x) for x in lines]


def wheel_weight_text(w):
    """A weight as it is typed back into the box: 3 rather than 3.0."""
    return ("%g" % round(float(w), 2))


def wheel_line(name, weight):
    """The box line for a name and its weight (a plain name when the weight is 1)."""
    return name if abs(float(weight) - 1.0) < 1e-9 else "%s | %s" % (name, wheel_weight_text(weight))


def wheel_percents(weights):
    """Each weight's share of the wheel, in percent."""
    total = float(sum(weights)) or 1.0
    return [100.0 * w / total for w in weights]


def wheel_spans(weights):
    """[(start, extent)] in degrees, from the pointer on: each slice is as wide as its odds."""
    total = float(sum(weights)) or 1.0
    out, at = [], 0.0
    for w in weights:
        ext = 360.0 * w / total
        out.append((at, ext))
        at += ext
    return out


def wheel_index_weighted(rotation, weights):
    """Which slice is under the pointer when slices are as wide as their odds (equal odds match wheel_index)."""
    if not weights:
        return None
    spot = (-rotation) % 360.0
    total = float(sum(weights)) or 1.0
    at = 0.0
    for i, w in enumerate(weights):
        at += 360.0 * w / total
        if spot < at - 1e-9:
            return i
    return len(weights) - 1


def wheel_index(rotation, count):
    """Which slice is under the pointer when the wheel has turned `rotation` degrees (slice 0 starts at the pointer)."""
    if count <= 0:
        return None
    return int(((-rotation) % 360.0) // (360.0 / count)) % count


def wheel_plan(rng=random, fast=False):
    """(degrees to turn, seconds it takes): several full turns and an ending anywhere on the wheel."""
    turns = rng.uniform(4, 6) if fast else rng.uniform(6, 11)
    return turns * 360.0 + rng.uniform(0, 360.0), (3.0 if fast else rng.uniform(5.0, 8.0))


def wheel_rotation_at(start, total, seconds, elapsed):
    """The wheel's angle `elapsed` seconds into a spin: quick at first, slowing down smoothly to a stop."""
    if seconds <= 0 or elapsed >= seconds:
        return start + total
    x = max(0.0, elapsed) / seconds
    return start + total * wheel_ease(x)


def wheel_ease(x):
    """0..1 progress of a spin: a soft push-off, then a long glide that slows smoothly to a stop. The speed starts at 0,
    peaks early and falls back to 0, so there is no jolt at the start or at the end."""
    x = max(0.0, min(1.0, x))
    a = 0.05                                                  # the push-off lasts this share of the spin
    ramp = 2 * a / math.pi                                    # distance covered while the speed rises (speed 1 at the top)
    glide = (1 - a) / 4.0                                     # distance of the decay (speed 1 -> 0 as a cubic)
    total = ramp + glide
    if x < a:
        return (2 * a / math.pi) * (1 - math.cos(math.pi * x / (2 * a))) / total
    return (ramp + glide * (1 - ((1 - x) / (1 - a)) ** 4)) / total


def clean_wheels(raw):
    """The saved wheels ({name: {"entries": [...], "scheme": "Vivid"}}) made safe."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for name, item in raw.items():
        if len(out) >= WHEEL_MAX_WHEELS or not isinstance(name, str) or not isinstance(item, dict):
            continue
        name = " ".join(name.split())[:WHEEL_NAME_MAX]
        ents = item.get("entries")
        if not name or not isinstance(ents, list):
            continue
        ents = [" ".join(str(e).split())[:WHEEL_MAX_TEXT] for e in ents][:WHEEL_MAX_ENTRIES]
        ents = [e for e in ents if e]
        scheme = item.get("scheme") if item.get("scheme") in list(WHEEL_SCHEMES) + ["Theme"] else "Vivid"
        out[name] = {"entries": ents, "scheme": scheme}
    return out
