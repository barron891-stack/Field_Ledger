"""Read Pokémon levels from the battle nameplates and attach them to EXP rows."""

from __future__ import annotations

import difflib
import os
import re
import subprocess
from collections import Counter
from functools import lru_cache
from pathlib import Path

from grabber.battle_exp import base_experience, infer_level, matching_bonus, species_key
from grabber.national_dex import NATIONAL_DEX

# Finds each HP bar by its frame colour, then turns the name and level above it
# into dark text on white. Sizes are in game pixels, so any battle scale works.
_PLATE_CS = r"""using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Imaging;
using System.Drawing.Drawing2D;
using System.Runtime.InteropServices;
public class GrabPlates {
  public class Plate { public int X, Y, W, H; public double U; public string Side; public Bitmap Text; }
  static byte[] px; static int stride, iw, ih;
  static int R(int x, int y) { return px[y * stride + x * 4 + 2]; }
  static int G(int x, int y) { return px[y * stride + x * 4 + 1]; }
  static int B(int x, int y) { return px[y * stride + x * 4]; }
  static bool Frame(int x, int y) {
    if (x < 0 || y < 0 || x >= iw || y >= ih) return false;
    int i = y * stride + x * 4;
    int b = px[i], g = px[i + 1], r = px[i + 2];
    return Math.Abs(r - 31) <= 8 && Math.Abs(g - 31) <= 8 && Math.Abs(b - 49) <= 8 && b - r >= 10;
  }
  static bool Black(int x, int y) {
    if (x < 0 || y < 0 || x >= iw || y >= ih) return false;
    int i = y * stride + x * 4;
    return px[i] < 16 && px[i + 1] < 16 && px[i + 2] < 16;
  }
  static bool Band(int x, int y) {
    if (x < 0 || y < 0 || x >= iw || y >= ih) return false;
    int r = R(x, y), g = G(x, y), b = B(x, y);
    return r >= 18 && r <= 50 && g >= 32 && g <= 64 && b >= 36 && b <= 66 && g - r >= 4;
  }
  // Height of the framed box whose top edge is at y, or 0.
  static int BoxHeight(int x, int y, int limit) {
    int yy = y;
    while (yy < ih && Frame(x, yy) && yy - y < 12) yy++;
    int t = yy - y;
    if (t == 0 || t >= 12) return 0;
    int start = yy;
    while (yy < ih && !Frame(x, yy) && yy - start < limit) yy++;
    if (yy >= ih || !Frame(x, yy) || yy == start) return 0;
    int bottom = yy;
    while (yy < ih && Frame(x, yy) && yy - bottom < t + 1) yy++;
    return yy - y;
  }
  public static List<Plate> Find(Bitmap bmp) {
    var found = new List<Plate>();
    iw = bmp.Width; ih = bmp.Height;
    var data = bmp.LockBits(new Rectangle(0, 0, iw, ih), ImageLockMode.ReadOnly, PixelFormat.Format32bppArgb);
    stride = data.Stride; px = new byte[stride * ih];
    Marshal.Copy(data.Scan0, px, 0, px.Length);
    bmp.UnlockBits(data);
    for (int y = 8; y < ih - 8; y++) {
      int x = 0;
      while (x < iw) {
        if (!Frame(x, y)) { x += 1; continue; }
        int x0 = x;
        // HP digits can cut through the top edge of the frame.
        while (x < iw) {
          if (Frame(x, y)) { x++; continue; }
          int gap = 1;
          while (gap <= 8 && !Frame(x + gap, y)) gap++;
          if (gap > 8) break;
          x += gap;
        }
        int w = x - x0;
        if (w < 60 || Frame(x0 + w / 2, y - 1)) continue;
        bool seen = false;
        foreach (var p in found) if (x0 < p.X + p.W && x > p.X && y >= p.Y && y < p.Y + p.H * 4) { seen = true; break; }
        if (seen) continue;
        int probe = x0 + (int)(w * 0.8);
        int h = BoxHeight(probe, y, 80);
        if (h < 8) continue;
        double u = h / 9.0;
        double units = w / u;
        if (units < 50 || units > 200) continue;
        int above = Math.Max(1, (int)Math.Round(u / 2));
        if (!Black(probe, y - above)) continue;
        int top = (int)Math.Round(y - 10 * u), bot = (int)Math.Round(y - u);
        int left = Math.Max(0, (int)Math.Round(x0 - 12 * u)), right = Math.Min(iw, (int)Math.Round(x0 + w - 16 * u));
        if (top < 0) continue;
        int band = 0, total = 0;
        int by = (int)Math.Round(top + u);
        for (int xx = left; xx < right; xx++) { total++; if (Band(xx, by)) band++; }
        if (total == 0 || band < total * 0.4) continue;
        var plate = new Plate { X = x0, Y = y, W = w, H = h, U = u };
        plate.Side = SideOf(plate);
        plate.Text = TextImage(left, top, right, bot, u);
        found.Add(plate);
        if (found.Count >= 8) return found;
      }
    }
    return found;
  }
  static string SideOf(Plate p) {
    double u = p.U;
    int probe = p.X + (int)(p.W * 0.8);
    int y = p.Y + p.H;
    int limit = y + (int)Math.Ceiling(6 * u);
    while (y < limit && !Frame(probe, y)) y++;
    if (y < limit) {
      double g = BoxHeight(probe, y, (int)(14 * u)) / u;
      if (g >= 3.5 && g <= 6.8) return "ally";
      if (g >= 7.5 && g <= 10.5) return "foe";
    }
    return (p.W / u) > 113 ? "ally" : "foe";
  }
  static Bitmap TextImage(int left, int top, int right, int bot, double u) {
    int w = right - left, h = bot - top;
    int pad = (int)Math.Ceiling(6 * u);
    var small = new Bitmap(w + 2 * pad, h + 2 * pad, PixelFormat.Format24bppRgb);
    using (var gr = Graphics.FromImage(small)) gr.Clear(Color.White);
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
      int r = R(left + x, top + y), g = G(left + x, top + y), b = B(left + x, top + y);
      int lo = Math.Min(r, Math.Min(g, b)), hi = Math.Max(r, Math.Max(g, b));
      if (hi - lo > 40 || lo <= 60) continue;
      int v = 255 - Math.Min(255, (lo - 60) * 255 / 90);
      small.SetPixel(x + pad, y + pad, Color.FromArgb(v, v, v));
    }
    double s = Math.Max(1.0, 5.0 / u);
    var big = new Bitmap((int)(small.Width * s), (int)(small.Height * s), PixelFormat.Format24bppRgb);
    using (var gr = Graphics.FromImage(big)) {
      gr.InterpolationMode = InterpolationMode.HighQualityBicubic;
      gr.PixelOffsetMode = PixelOffsetMode.Half;
      gr.DrawImage(small, 0, 0, big.Width, big.Height);
    }
    small.Dispose();
    return big;
  }
}
"""

_PLATE_PS = r"""
function Read-Plates([System.Drawing.Bitmap]$shot, [string]$outPath) {
  $index = 0
  foreach ($plate in [GrabPlates]::Find($shot)) {
    $path = "$outPath$index.png"
    $index++
    $plate.Text.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $plate.Text.Dispose()
    $file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($path)) ([Windows.Storage.StorageFile])
    $stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
    $stream.Dispose()
    Remove-Item -LiteralPath $path -ErrorAction SilentlyContinue
    $words = @($result.Lines | ForEach-Object { $_.Words } | Sort-Object { $_.BoundingRect.X } | ForEach-Object { $_.Text })
    if ($words.Count -gt 0) { Write-Output ("LVL|$($plate.Side)|$($plate.X)|$($plate.Y)|" + ($words -join ' ')) }
  }
}
"""

_LIVE_PS = r"""
if ($battleText -match '(?i)battle\s*(log|start)|entered the battle|appeared|\bturn\s+\w') {
  try {
    Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @"
__CS__
"@
__PS__
    if (-not (Test-Covered $rect.Left $rect.Top $winW $winH)) {
      $full = New-Object System.Drawing.Bitmap $winW, $winH
      $fullGraphics = [System.Drawing.Graphics]::FromImage($full)
      $fullGraphics.CopyFromScreen($rect.Left, $rect.Top, 0, 0, (New-Object System.Drawing.Size $winW, $winH))
      $fullGraphics.Dispose()
      Read-Plates $full $env:GRAB_PLATES
      $full.Dispose()
    }
  } catch { }
}
"""


def with_plate_reader(script: str) -> str:
    """Extend the capture script so it also reads nameplates while a battle log is open."""
    script = script.replace(
        "foreach ($line in $result.Lines) { Write-Output ($prefix + $line.Text) }",
        "foreach ($line in $result.Lines) { Write-Output ($prefix + $line.Text); "
        "if ($prefix -eq 'BAT|') { $script:battleText += ' ' + $line.Text } }",
    )
    live = _LIVE_PS.replace("__CS__", _PLATE_CS).replace("__PS__", _PLATE_PS)
    return "$battleText = ''\n" + script + live


_LOG_OPEN = re.compile(r"battle\s*(?:log|start)|entered the battle|\bturn\s+[\dIl|]+\b", re.IGNORECASE)
_LOG_START = re.compile(r"battle\s*start", re.IGNORECASE)
_LOG_TURN = re.compile(r"\bturn\s+[\dIl|]+\b", re.IGNORECASE)
_APPEARED = re.compile(r"\bwild\s+(?:enraged\s+)?([A-Za-z][A-Za-z'.-]*)\s+appeared", re.IGNORECASE)
_ENRAGED = re.compile(r"\bwild\s+(?:enraged|hordes?)\b", re.IGNORECASE)
_ENTERED = re.compile(r"([A-Za-z][A-Za-z']*)\s+entered the battle|\bGo!\s*([A-Za-z][A-Za-z']*)", re.IGNORECASE)
_WILD = re.compile(r"\b(?:the\s+wild(?:\s+enraged)?|wild\s+enraged)\s+([A-Za-z][A-Za-z'.-]*)", re.IGNORECASE)
_STEP = re.compile(
    r"(?P<faint>[A-Za-z][A-Za-z'.-]*)\s+'?fainted"
    r"|(?P<who>[A-Za-z][A-Za-z']*)\s+gained\s+(?P<amount>\d+)\s+exp"
    r"|(?P<grow>[A-Za-z][A-Za-z']*)\s+grew\s+to\s+l[vy]\.?\s*(?P<grown>\d{1,3})",
    re.IGNORECASE,
)
_PLATE_LEVEL = re.compile(r"(?<![A-Za-z])[lI1|][vyu]\s*[.,:]?\s*([0-9OoIlS]{1,3})(?![0-9A-Za-z])", re.IGNORECASE)
_BARE_LEVEL = re.compile(r"\s(\d{1,3})\s*$")
_DIGITS = str.maketrans("OoIlS", "00115")
_NOT_NAMES = {"horde", "hordes", "pokemon", "pokémon", "enraged"}
_CLOSE_AFTER = 8

_USED = re.compile(r"(\bwild\s+(?:enraged\s+)?)?\b([A-Za-z][A-Za-z']*)\s+used\s+([A-Za-z][A-Za-z' -]{1,24}?)\s*!", re.IGNORECASE)

LEVEL_FIELDS = ("level", "foe", "foe_level", "foe_levels", "foe_level_estimated", "exp_bonus",
                "grew_to", "share", "moves_used")


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").casefold().replace("é", "e"))


_DEX = {_key(name): name for name in NATIONAL_DEX if "♀" not in name and "♂" not in name}


def _similar(a: str, b: str) -> float:
    a, b = _key(a), _key(b)
    if not a or not b:
        return 0.0
    return 1.0 if a == b else difflib.SequenceMatcher(None, a, b).ratio()


def _closest(name: str, candidates, cutoff: float = 0.7) -> str:
    best, score = "", cutoff
    for candidate in candidates:
        ratio = _similar(name, candidate)
        if ratio > score or (ratio == score and not best):
            best, score = candidate, ratio
    return best


@lru_cache(maxsize=512)
def _dex_name(name: str) -> str:
    key = _key(name)
    if key in _DEX:
        return _DEX[key]
    hit = difflib.get_close_matches(key, _DEX, n=1, cutoff=0.8)
    return _DEX[hit[0]] if hit else ""


def parse_plate(text: str) -> tuple[str, int] | None:
    """Split nameplate text such as 'Stantler Lv. 26' into a name and a level."""
    text = " ".join((text or "").split())
    matches = [m for m in _PLATE_LEVEL.finditer(text) if any(c.isdigit() for c in m.group(1))]
    match = matches[-1] if matches else _BARE_LEVEL.search(text)
    if match is None:
        return None
    level = int(match.group(1).translate(_DIGITS))
    if not 1 <= level <= 100:
        return None
    words = [w.strip(",:;*&$!|'\"") for w in text[: match.start()].split()]
    words = [w for w in words if w]
    # The gender icon can leave a stray character after the name.
    while len(words) > 1 and (len(_key(words[-1])) <= 1 or not re.search(r"[A-Za-z]", words[-1])):
        words.pop()
    name = " ".join(words)
    if len(_key(name)) < 2:
        return None
    return name, level


def parse_plate_lines(stdout: str) -> list[dict]:
    plates = []
    for line in stdout.splitlines():
        if not line.startswith("LVL|"):
            continue
        parts = line.split("|", 4)
        if len(parts) < 5:
            continue
        parsed = parse_plate(parts[4])
        if parsed is None:
            continue
        plates.append({"side": parts[1], "x": int(parts[2]), "y": int(parts[3]), "name": parsed[0], "level": parsed[1]})
    return plates


def read_plates_from_image(path: Path) -> list[dict]:
    """Read nameplates from a saved full-screen picture."""
    from grabber.xp_watch import _OCR_FILE_SCRIPT, decode_powershell

    setup = _OCR_FILE_SCRIPT.split("$file = Await")[0]
    script = (
        setup
        + 'Add-Type -AssemblyName System.Drawing\nAdd-Type -ReferencedAssemblies System.Drawing -TypeDefinition @"\n'
        + _PLATE_CS
        + '\n"@\n'
        + _PLATE_PS
        + "$shot = [System.Drawing.Bitmap]::FromFile($env:OCR_PATH)\n"
        + "Read-Plates $shot (Join-Path $env:TEMP ('grabber-plate-' + [guid]::NewGuid()))\n"
    )
    done = subprocess.run(
        ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", script],
        capture_output=True,
        env={**os.environ, "OCR_PATH": str(path)},
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    return parse_plate_lines(decode_powershell(done.stdout))


def _vote(readings: list[int]) -> int | None:
    """The most common reading. Ties go to the earliest one."""
    if not readings:
        return None
    counts = Counter(readings)
    return max(readings, key=lambda value: counts[value])


def _log_text(lines: list[str]) -> str:
    return " ".join(" ".join(line.split()) for line in lines)


def _wild_names(text: str) -> list[str]:
    """Wild Pokémon named by the combat log, ignoring chat lines that mention 'wild'."""
    return [m.group(1) for m in _APPEARED.finditer(text)] + [m.group(1) for m in _WILD.finditer(text)]


class BattleLevels:
    """Remember the levels seen during one fight."""

    def __init__(self, base_exp: dict[str, int] | None = None) -> None:
        self._base_exp = base_exp
        # Kept between fights: each of your Pokémon's latest level and EXP bonus.
        self.party: dict[str, int] = {}
        self.bonus: dict[str, int] = {}
        self.allies = []
        self.awards = []
        self.ally_names = []
        self.grown = {}
        self.reset()

    def reset(self) -> None:
        for name in self.ally_names:
            level = self.ally_level(name)
            if level:
                self.party[_key(name)] = max([level, *self._growth(name)])
        self.misses = 0
        self.opening = ""
        self.progressed = False
        self.horde = False
        self.wild = False
        self.allies: list[dict] = []
        self.foes: list[dict] = []
        self.ally_names: list[str] = []
        self.foe_names: list[str] = []
        self.fainted_allies: set[str] = set()
        self.grown: dict[str, set[int]] = {}
        # One entry per EXP line, in the order they were first seen.
        self.awards: list[dict] = []
        self.moves: dict[str, list[str]] = {}
        self.knockouts = 0

    def _base(self, name: str) -> int:
        table = self._base_exp if self._base_exp is not None else base_experience()
        return table.get(species_key(name)) or table.get(species_key(_dex_name(name))) or 0

    @staticmethod
    def _remember(names: list[str], name: str) -> str:
        name = name.strip(" .-'")
        if not name or name.casefold() in _NOT_NAMES:
            return ""
        known = _closest(name, names, 0.8)
        if known:
            return known
        names.append(name)
        return name

    def observe(self, lines: list[str], plates: list[dict]) -> None:
        text = _log_text(lines)
        if not _LOG_OPEN.search(text) and not plates:
            self.misses += 1
            if self.misses >= _CLOSE_AFTER:
                self.reset()
            return
        self.misses = 0
        appeared = _APPEARED.search(text)
        opening = _key(appeared.group(1)) if appeared else ""
        turns = _LOG_TURN.findall(text)
        stepped = bool(_STEP.search(text))
        progressed = bool(turns) or stepped
        restarted = bool(self.awards) and len(turns) == 1 and turns[0][-1] in "1Il|" and not stepped
        fresh = bool(_LOG_START.search(text)) and (not progressed or restarted)
        if fresh and self.progressed:
            self.reset()
        elif opening and self.opening and _similar(opening, self.opening) < 0.7:
            self.reset()
        if opening:
            self.opening = opening
        self.horde = self.horde or bool(_ENRAGED.search(text))
        self.wild = self.wild or bool(opening) or self.horde
        self.progressed = self.progressed or progressed

        for name in _wild_names(text):
            self.wild = True
            self._remember(self.foe_names, name)
        for match in _ENTERED.finditer(text):
            self._remember(self.ally_names, match.group(1) or match.group(2))
        self._read_steps(text)
        for match in _USED.finditer(text):
            who = "" if match.group(1) else _closest(match.group(2), self.ally_names, 0.8)
            move = " ".join(match.group(3).split())
            if who and move not in self.moves.setdefault(who, []):
                self.moves[who].append(move)

        for side, known in (("ally", self.allies), ("foe", self.foes)):
            used: set[int] = set()
            for plate in plates:
                if self._side(plate) == side:
                    self._record(known, plate, side, used)

    def _side(self, plate: dict) -> str:
        """Trust the combat log when it clearly puts this name on the other side."""
        ally = _closest(plate["name"], self.ally_names, 0.8)
        foe = _closest(plate["name"], self.foe_names, 0.8)
        if ally and not foe:
            return "ally"
        if foe and not ally:
            return "foe"
        return plate["side"]

    def _read_steps(self, text: str) -> None:
        fainted = ""
        group = None
        counts: Counter = Counter()
        by_key = {a["key"]: a for a in self.awards}
        last: dict[str, dict] = {}
        for match in _STEP.finditer(text):
            if match.group("faint"):
                name = match.group("faint")
                wild = "wild" in text[max(0, match.start() - 14): match.start()].casefold()
                ally = "" if wild else _closest(name, self.ally_names, 0.8)
                if ally:
                    self.fainted_allies.add(_key(ally))
                else:
                    fainted, group = self._remember(self.foe_names, name), None
            elif match.group("who"):
                raw, amount = match.group("who"), int(match.group("amount"))
                who = self._remember(self.ally_names, raw)
                counts[(raw.casefold(), amount)] += 1
                key = f"exp|{raw.casefold()}|{amount}|{counts[(raw.casefold(), amount)]}"
                award = by_key.get(key)
                if award is None:
                    if group is None:
                        tail = self.awards[-1] if self.awards else None
                        # The faint line can scroll away between two shares of one knockout.
                        joins = (
                            not fainted and tail is not None
                            and not any(a["group"] == tail["group"] and a["who"] == who for a in self.awards)
                        )
                        if joins:
                            group = tail["group"]
                        else:
                            self.knockouts += 1
                            group = self.knockouts
                    award = {"key": key, "who": who, "amount": amount, "group": group,
                             "foe": fainted or next((a["foe"] for a in self.awards if a["group"] == group), ""),
                             "after": max(self._growth(who), default=None)}
                    self.awards.append(award)
                    by_key[key] = award
                group = award["group"]
                last[award["who"]] = award
            else:
                grown = int(match.group("grown"))
                if 2 <= grown <= 100:
                    who = self._remember(self.ally_names, match.group("grow"))
                    seen = self.grown.setdefault(who, set())
                    if grown not in seen:
                        seen.add(grown)
                        mine = [a for a in self.awards if a["who"] == who]
                        owner = last.get(who) or (mine[-1] if mine else None)
                        if owner is not None:
                            owner["grew_to"] = max(grown, owner.get("grew_to") or 0)

    def _growth(self, name: str) -> set[int]:
        hit = _closest(name, self.grown, 0.8)
        return self.grown.get(hit, set())

    def _record(self, known: list[dict], plate: dict, side: str, used: set[int]) -> None:
        names = self.ally_names if side == "ally" else self.foe_names
        name = _closest(plate["name"], names) or _dex_name(plate["name"]) or plate["name"]
        same = [e for e in known if id(e) not in used and _similar(e["name"], name) >= 0.75]
        entry = None
        if same:
            if side == "ally":
                entry = same[0]
            else:
                # Two opponents of one species are told apart by where their plate sits.
                entry = min(same, key=lambda e: abs(e["x"] - plate["x"]) + abs(e["y"] - plate["y"]))
                far = abs(entry["x"] - plate["x"]) + abs(entry["y"] - plate["y"]) > 60
                if far and (self.horde or len(self.foe_names) > 1) and _vote(entry["readings"]) != plate["level"]:
                    entry = None
        late = side == "ally" and bool(_closest(name, [a["who"] for a in self.awards], 0.8))
        if entry is None:
            entry = {"name": name, "x": plate["x"], "y": plate["y"], "readings": [], "late": []}
            known.append(entry)
        used.add(id(entry))
        entry["late" if late else "readings"].append(plate["level"])
        if len(entry["readings"]) > 30:
            del entry["readings"][10]

    def _ally_entry(self, name: str) -> dict | None:
        hit = _closest(name, [e["name"] for e in self.allies])
        if hit:
            return next(e for e in self.allies if e["name"] == hit)
        # A badly read name still belongs to the one Pokémon left without a plate.
        loose = [e for e in self.allies if not _closest(e["name"], self.ally_names)]
        missing = [n for n in self.ally_names if not _closest(n, [e["name"] for e in self.allies])]
        if len(loose) == 1 and len(missing) <= 1:
            return loose[0]
        return None

    def ally_level(self, name: str) -> int | None:
        """This Pokémon's level when the fight began."""
        entry = self._ally_entry(name)
        seen = _vote(entry["readings"]) if entry else None
        if seen is not None:
            return seen
        growth = self._growth(name)
        if growth:
            return min(growth) - 1
        late = _vote(entry["late"]) if entry else None
        return late if late is not None else self.party.get(_key(name))

    def _level_at(self, award: dict) -> int | None:
        return award["after"] or self.ally_level(award["who"])

    def foe_list(self) -> list[dict]:
        found = []
        for entry in self.foes:
            name = _closest(entry["name"], self.foe_names) or entry["name"]
            if len(self.foes) == 1 and len(self.foe_names) == 1:
                name = self.foe_names[0]
            found.append({"name": name, "level": _vote(entry["readings"])})
        return found

    def _share(self, group: list[dict]) -> int:
        fighting = {_key(n) for n in self.ally_names} - self.fainted_allies
        return max(len(group), len(fighting))

    def _solve(self, group: list[dict], foe: str, seen: int | None) -> tuple[int | None, dict[str, int]]:
        """Learn bonuses from a known level, or work out the level from the awards."""
        base = self._base(foe) if foe and self.wild else 0
        if not base:
            return None, {}
        share = self._share(group)
        known = [(a, self._level_at(a)) for a in group]
        known = [(a, level) for a, level in known if level]
        if seen:
            learned = {}
            for award, level in known:
                bonus = matching_bonus(base, seen, level, share, award["amount"])
                if bonus is not None:
                    learned[award["key"]] = bonus
                    self.bonus[_key(award["who"])] = bonus
            return seen, learned
        awards = [(level, a["amount"], self.bonus.get(_key(a["who"]))) for a, level in known]
        return infer_level(base, awards, share), {}

    def attach(self, events: list[dict]) -> list[dict]:
        """Copy events with the levels known for this fight."""
        foes = self.foe_list()
        single = not self.horde and len(foes) <= 1 and self.knockouts <= 1
        by_key = {a["key"]: a for a in self.awards}
        solved: dict[int, tuple] = {}
        out = []
        for event in events:
            row = dict(event)
            if event.get("amount") is not None and not event.get("item"):
                award = by_key.get(str(event.get("key")))
                level = self._level_at(award) if award else self.ally_level(str(event.get("subject") or ""))
                if level:
                    row["level"] = level
                if foes:
                    row["foe_levels"] = foes
                if award:
                    row["share"] = self._share([a for a in self.awards if a["group"] == award["group"]])
                    if award.get("grew_to"):
                        row["grew_to"] = award["grew_to"]
                    if self.moves.get(award["who"]):
                        row["moves_used"] = list(self.moves[award["who"]])
                source = award["foe"] if award else ""
                if single:
                    source = foes[0]["name"] if foes else source or (self.foe_names[0] if len(self.foe_names) == 1 else "")
                match = _closest(source, [f["name"] for f in foes]) if source else ""
                levels = {f["level"] for f in foes if match and _key(f["name"]) == _key(match)}
                seen = levels.pop() if len(levels) == 1 else None
                if seen:
                    row["foe"], row["foe_level"] = match, seen
                elif source and not single:
                    row["foe"] = source
                if award and source and (seen or not foes):
                    group = award["group"]
                    if group not in solved:
                        solved[group] = self._solve([a for a in self.awards if a["group"] == group], source, seen)
                    guess, learned = solved[group]
                    if award["key"] in learned:
                        row["exp_bonus"] = learned[award["key"]]
                    if guess and not seen:
                        row["foe"], row["foe_level"], row["foe_level_estimated"] = source, guess, True
            elif event.get("caught") and foes:
                levels = {f["level"] for f in foes} if single else {
                    f["level"] for f in foes if _similar(f["name"], str(event.get("species") or "")) >= 0.8
                }
                if len(levels) == 1:
                    row["level"] = levels.pop()
            out.append(row)
        return out


def with_level(name: str, level, estimated: bool = False) -> str:
    if not isinstance(level, int) or level <= 0:
        return name
    return f"{'~' if estimated else ''}Lv {level} {name}"


def foe_labels(names: list[str], fields: dict) -> list[str]:
    """Opponent names with their levels, such as 'Lv 13 Venonat' or '~Lv 28 Duskull' when estimated."""
    foes = [f for f in fields.get("foe_levels") or [] if isinstance(f, dict)]
    if fields.get("foe_level_estimated") and fields.get("foe"):
        foe = str(fields["foe"])
        label = with_level(foe, fields.get("foe_level"), True)
        hit = _closest(foe, [str(n) for n in names])
        if hit:
            return [label if str(n) == hit else n for n in names]
        return [label] if len(names) == 1 else [label, *names]
    if not foes:
        return list(names)
    labels = []
    for name in names:
        levels = sorted({f.get("level") for f in foes if _similar(str(f.get("name")), str(name)) >= 0.7 and f.get("level")})
        if not levels and len(names) == 1 and len(foes) == 1 and fields.get("foe_level"):
            levels = [fields["foe_level"]]
        if len(levels) == 1:
            labels.append(with_level(name, levels[0]))
        elif levels:
            labels.append(f"Lv {'/'.join(str(v) for v in levels)} {name}")
        else:
            labels.append(name)
    return labels
