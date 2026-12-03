import { device } from "@shared/device";
import { loadValues, type SettingsValues } from "@shared/settings";
import manifest from "./appmeta/manifest.json";

/** The name the app draws under; the device clears elements by this id. */
const APP = manifest.id;

const WHITE = "#FFFFFFFF";
const GRAY = "#8A8F9CFF";

/**
 * How long each one-shot section of the animations lasts, in ms (frames / 25 fps). They come from tools/make_art.py:
 * when the art changes, copy the durations it prints.
 */
const THROW_MS = { coin: 1600, dice: 1440, dice2: 1440, number: 1000 } as const;

type Mode = "coin" | "dice" | "dice2" | "number";
/** The wheel's order, and Coin, the first, is where the app opens. */
const MODES: Mode[] = ["coin", "dice", "dice2", "number"];
const TITLE: Record<Mode, string> = { coin: "COIN", dice: "DICE", dice2: "2 DICE", number: "NUMBER" };

/** Colors of the result words, matched to the art. */
const COLOR = { heads: "#FFD63AFF", tails: "#D6E2F4FF", dice: "#F4E6BEFF", diceOne: "#E8142CFF", number: "#62BEFFFF" };

/** The app's own sounds (tools/make_sounds.py): one as the throw leaves the hand, one as it lands. Dice and 2 Dice share theirs. */
const SOUND: Record<Mode, { throw: string; land: string }> = {
  coin: { throw: "sounds/coin_flip.snd", land: "sounds/coin_land.snd" },
  dice: { throw: "sounds/dice_roll.snd", land: "sounds/dice_land.snd" },
  dice2: { throw: "sounds/dice_roll.snd", land: "sounds/dice_land.snd" },
  number: { throw: "sounds/number_roll.snd", land: "sounds/number_ding.snd" },
};
const STORE_KEY = "state";
const HISTORY = 8;
const MIN_END = 2;
const MAX_END = 9999;

// ------------------------------------------------------------------------------------------------------- state

type Phase = "idle" | "charge" | "throw" | "rest";

type State = {
  mode: Mode;
  phase: Phase;
  /** Upper end of number mode's range, from 1. */
  end: number;
  /** The result of the latest throw in this mode: "heads"/"tails", "1".."6", "3+4" for two dice, or the number. */
  result: string;
  /** While a number is drawn, what the text area flickers through. */
  flicker: string;
  /** Number mode: the wheel sets the range end instead of changing the mode, until the wheel is pressed again. */
  editing: boolean;
  /** Counts throws, so each throw's animation is a new element and always starts again from its first frame. */
  throws: number;
  history: Record<Mode, string[]>;
};

type Settings = { end: number; sound: boolean };

function readSettings(values: SettingsValues | null): Settings {
  const end = typeof values?.range_end === "number" ? values.range_end : 100;
  return { end: clamp(Math.round(end), MIN_END, MAX_END), sound: values?.sound !== false };
}

const clamp = (n: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, n));
const randomInt = (lo: number, hi: number) => lo + Math.floor(Math.random() * (hi - lo + 1));

/** Throws a result for the mode. */
function draw(mode: Mode, end: number): string {
  if (mode === "coin") return Math.random() < 0.5 ? "heads" : "tails";
  if (mode === "dice") return String(randomInt(1, 6));
  if (mode === "dice2") return `${randomInt(1, 6)}+${randomInt(1, 6)}`;
  return String(randomInt(1, end));
}

/**
 * Saved between launches: the latest mode (not used at start: the app opens on Coin), the range end, and the settings' range end it was set against, so a new value
 * saved in the settings wins over the wheel's. Written only when something in it changed, when a throw lands or the app
 * quits.
 */
type Stored = { mode: Mode; end: number; setting: number };

function loadStored(): Stored | null {
  const [mode, end, setting] = (localStorage.getItem(STORE_KEY) ?? "").split(":").map((v, i) => (i === 0 ? v : Number(v))) as [string, number, number];
  if (!MODES.includes(mode as Mode) || !(end >= MIN_END && end <= MAX_END)) return null;
  return { mode: mode as Mode, end, setting };
}

/** How far one click of the wheel moves the range end: bigger steps for bigger numbers, and when turned fast. */
function wheelStep(end: number, fast: boolean): number {
  const base = end < 20 ? 1 : end < 100 ? 5 : end < 1000 ? 10 : 100;
  return fast ? base * 5 : base;
}

// ------------------------------------------------------------------------------------------------------- drawing

type Element = Record<string, unknown> & { id: string };

/**
 * Sends only the elements that changed since the last frame and removes the ones that are gone. One request runs at
 * a time; a frame asked for meanwhile replaces any frame still waiting.
 */
function createScreen() {
  const shown = new Map<string, string>();
  let busy = false;
  let stale = false;
  let next: Element[] | null = null;

  async function clearAll(): Promise<void> {
    // Refused (409) on 1.5.1 while a BUSY or CUSTOM timer runs: the draw that follows still goes ahead.
    await device.DisplayClear({ application_name: APP }).catch((err: unknown) => console.error(`${APP}: clear: ${errorText(err)}`));
  }

  function send(elements: Element[]) {
    // busy-lib's types are stricter about optional fields than the firmware; these shapes follow the firmware.
    return device.DisplayDraw({ application_name: APP, priority: 50, elements } as never);
  }

  async function once(elements: Element[]): Promise<void> {
    if (stale) {
      stale = false;
      shown.clear();
      await clearAll();
    }
    const changed = elements.filter((e) => shown.get(e.id) !== JSON.stringify(e));
    const present = new Set(elements.map((e) => e.id));
    const gone = [...shown.keys()].filter((id) => !present.has(id));
    try {
      // Draw first, then remove: the new animation is up before the old one goes, so nothing blinks.
      if (changed.length > 0) await send(changed);
      if (gone.length > 0) await device.DisplayClear({ application_name: APP, element_ids: gone });
    } catch (err) {
      console.error(`${APP}: redrawing everything: ${errorText(err)}`);
      await clearAll();
      await send(elements);
    }
    shown.clear();
    for (const e of elements) shown.set(e.id, JSON.stringify(e));
  }

  return {
    async show(elements: Element[]): Promise<void> {
      next = elements;
      if (busy) return;
      busy = true;
      while (next) {
        const frame: Element[] = next;
        next = null;
        await once(frame).catch((err: unknown) => console.error(`${APP}: ${errorText(err)}`));
      }
      busy = false;
    },
    /** The next frame clears the screen and sends every element again (after a short Back on firmware 1.3.1). */
    reset(): void {
      stale = true;
    },
  };
}

const errorText = (err: unknown) => (err instanceof Error ? err.message : String(err));

const text = (id: string, value: string, font: string, color: string, x: number, y: number, extra: object = {}): Element => ({
  id,
  type: "text",
  text: value,
  font,
  color,
  x,
  y,
  align: "top_left",
  ...extra,
});

/**
 * The animation section for the state: idle, charge, the throw that ends on the result, then its resting loop. Two
 * dice play one file each; `die` says which one's result ends the throw.
 */
function section(s: State, die = 0): { name: string; loop: boolean } {
  if (s.phase === "charge") return { name: "charge", loop: true };
  if (s.phase === "idle" || !s.result) return { name: "idle", loop: true };
  const tail = s.mode === "coin" || s.mode === "dice" ? s.result : s.mode === "dice2" ? s.result.split("+")[die]! : "";
  if (s.phase === "throw") {
    const verb = s.mode === "coin" ? "flip" : s.mode === "number" ? "draw" : "roll";
    return { name: tail ? `${verb}_${tail}` : verb, loop: false };
  }
  return { name: tail ? `rest_${tail}` : "rest", loop: true };
}

/** The result as words for the front display. */
function resultWord(s: State): { word: string; color: string } {
  if (s.mode === "coin") return { word: s.result.toUpperCase(), color: s.result === "heads" ? COLOR.heads : COLOR.tails };
  if (s.mode === "dice") return { word: s.result, color: s.result === "1" ? COLOR.diceOne : COLOR.dice };
  if (s.mode === "dice2") {
    const [a, b] = s.result.split("+").map(Number) as [number, number];
    // Doubles in gold.
    return { word: String(a + b), color: a === b ? COLOR.heads : COLOR.dice };
  }
  return { word: s.result, color: COLOR.number };
}

/** Front display, 72x16 in color: the animation on the left (and across, mid-throw), the result as words beside it. */
function front(s: State): Element[] {
  // The id changes with every throw and mode, so a new throw always plays its animation from the first frame.
  const anim = (id: string, file: string, die: number, z: number): Element => {
    const sec = section(s, die);
    return { id: `${id}_${s.throws % 2}`, type: "animation", path: `animations/${file}.anim`, section: sec.name, loop: sec.loop, x: 0, y: 0, z_index: z };
  };
  const elements: Element[] =
    s.mode === "dice2"
      ? [anim("anim_dice2l", "dice2_left", 0, 1), anim("anim_dice2r", "dice2_right", 1, 2)]
      : [anim(`anim_${s.mode}`, s.mode, 0, 1)];
  if (s.mode === "dice2") return [...elements, ...pairMiddle(s)];
  const X = 21;
  if (s.editing) {
    elements.push(text("word", `1-${s.end}`, "bold", COLOR.number, X, -2, { z_index: 3 }));
    elements.push(text("hint", "SET RANGE", "tiny", GRAY, X, 10, { z_index: 3 }));
  } else if (s.phase === "idle" || (s.phase === "rest" && !s.result)) {
    // The mode's name, so turning the wheel says where it went.
    elements.push(text("word", TITLE[s.mode], "bold", WHITE, X, -2, { z_index: 3 }));
    elements.push(text("hint", s.mode === "number" ? `1-${s.end}` : "HOLD START", "tiny", GRAY, X, 10, { z_index: 3 }));
  } else if (s.phase === "charge") {
    elements.push(text("word", "READY", "bold", WHITE, X, -2, { z_index: 3 }));
    elements.push(text("hint", "LET GO", "tiny", GRAY, X, 10, { z_index: 3 }));
  } else if (s.phase === "throw" && s.mode === "number") {
    elements.push(text("big", s.flicker, "extra_large", GRAY, X, 1, { z_index: 3 }));
  } else if (s.phase === "rest") {
    const { word, color } = resultWord(s);
    elements.push(text("big", word, "extra_large", color, X, 1, { z_index: 3 }));
  }
  return elements;
}

/** Back display, 160x80 in gray (the right 12 px are the firmware's status bar): the mode, the result, the history. */
function back(s: State): Element[] {
  const on = { display: "back" };
  const elements: Element[] = [];
  const modes = MODES.map((m) => (m === s.mode ? `[${TITLE[m]}]` : TITLE[m])).join("  ");
  elements.push(text("b_modes", modes, "small", WHITE, 74, 0, { display: "back", align: "top_mid" }));

  const landed = s.phase === "rest" && s.result !== "";
  if (s.mode === "dice2") {
    const [a, b] = landed ? s.result.split("+") : ["5", "2"];
    elements.push({ id: "b_image", type: "image", path: `images/back_dice_${a}.png`, x: 2, y: 14, ...on });
    elements.push({ id: "b_image2", type: "image", path: `images/back_dice_${b}.png`, x: 48, y: 14, ...on });
  } else {
    const image =
      s.mode === "coin" ? (landed ? `back_${s.result}` : "back_coin") : s.mode === "dice" ? `back_dice_${landed ? s.result : "5"}` : "back_number";
    elements.push({ id: "b_image", type: "image", path: `images/${image}.png`, x: 4, y: 14, ...on });
  }

  const right = s.mode === "dice2" ? 98 : 56;
  if (s.phase === "rest" && s.result) {
    const { word } = resultWord(s);
    elements.push(text("b_result", word, "extra_large", WHITE, right, 16, on));
  } else if (s.phase === "charge") {
    elements.push(text("b_result", "READY", "extra_large", WHITE, right, 16, on));
  } else if (s.phase === "throw") {
    elements.push(text("b_result", "...", "extra_large", WHITE, right, 16, on));
  } else {
    elements.push(text("b_result", s.mode === "number" ? `1-${s.end}` : "-", "extra_large", WHITE, right, 16, on));
  }
  if (s.mode === "dice2" && landed) elements.push(text("b_sum", s.result.replace("+", " + "), "tiny", GRAY, right, 34, on));
  // Two dice leave less room on the right: their sums, the latest few.
  const shown = s.mode === "dice2" ? s.history[s.mode].slice(0, 3).map(sumOf) : s.history[s.mode];
  const past = shown.map((r) => (s.mode === "coin" ? r[0]!.toUpperCase() : r)).join(" ");
  const pastLine = past ? `LAST: ${past}` : s.mode === "dice2" ? "NO ROLLS" : "NO THROWS YET";
  elements.push(text("b_history", pastLine, "tiny", GRAY, right, s.mode === "dice2" ? 44 : 36, on));
  if (s.mode === "number") elements.push(text("b_range", `RANGE 1-${s.end}`, "tiny", GRAY, right, 45, on));

  const hints = s.editing ? "TURN range   PRESS done" : s.mode === "number" ? "TURN mode   PRESS set range" : "TURN WHEEL  change mode";
  elements.push(text("b_hint1", "HOLD START, LET GO to throw", "tiny", GRAY, 74, 62, { display: "back", align: "top_mid" }));
  elements.push(text("b_hint2", hints, "tiny", GRAY, 74, 71, { display: "back", align: "top_mid" }));
  return elements;
}

/** Between the two dice, which rest in the corners: x 17..54. */
const MIDDLE = 36;

/** 2 Dice's front between its dice: the mode or READY as words, then each die's number and the total. */
function pairMiddle(s: State): Element[] {
  const center = { align: "top_mid", z_index: 3 };
  if (s.phase === "idle" || (s.phase === "rest" && !s.result)) {
    return [text("word", TITLE.dice2, "bold", WHITE, MIDDLE, -2, center), text("hint", "HOLD START", "tiny", GRAY, MIDDLE, 10, center)];
  }
  if (s.phase === "charge") {
    return [text("word", "READY", "bold", WHITE, MIDDLE, -2, center), text("hint", "LET GO", "tiny", GRAY, MIDDLE, 10, center)];
  }
  if (s.phase !== "rest") return [];
  const [a, b] = s.result.split("+").map(Number) as [number, number];
  // Each die's own number, smaller, beside its die in the corner; the total big in the middle.
  const dieColor = (n: number) => (n === 1 ? COLOR.diceOne : COLOR.dice);
  const own = [
    text("die_a", String(a), "bold", dieColor(a), 17, 2, { z_index: 3 }),
    text("die_b", String(b), "bold", dieColor(b), 55, 2, { align: "top_right", z_index: 3 }),
  ];
  // The total in the bar's biggest font, as the other modes show their results; gold for doubles.
  const total = [text("big", String(a + b), "extra_large", a === b ? COLOR.heads : COLOR.dice, MIDDLE, 1, { align: "top_mid", z_index: 3 })];
  return [...own, ...total];
}

/** "3+4" as its total, "7". */
function sumOf(pair: string): string {
  const [a, b] = pair.split("+").map(Number) as [number, number];
  return String(a + b);
}

// ------------------------------------------------------------------------------------------------------- the app

/**
 * Entry point, called at the end of the file: the device runs this script from top to bottom and starts nothing by itself.
 */
function main(): void {
  const screen = createScreen();
  let settings = readSettings(null);
  const state: State = { mode: "coin", phase: "idle", end: 100, result: "", flicker: "", editing: false, throws: 0, history: { coin: [], dice: [], dice2: [], number: [] } };
  let saved = "";
  let ready = false;
  let stopped = false;
  let lastWheel = 0;
  let landTimer: ReturnType<typeof setTimeout> | undefined;
  let flickerTimer: ReturnType<typeof setInterval> | undefined;

  const report = (err: unknown) => console.error(`${APP}: ${errorText(err)}`);

  function render(): void {
    if (stopped || !ready) return;
    void screen.show([...front(state), ...back(state)]);
  }

  function stopTimers(): void {
    if (landTimer !== undefined) clearTimeout(landTimer);
    if (flickerTimer !== undefined) clearInterval(flickerTimer);
    landTimer = undefined;
    flickerTimer = undefined;
  }

  function save(): void {
    const value = `${state.mode}:${state.end}:${settings.end}`;
    if (value === saved) return;
    saved = value;
    localStorage.setItem(STORE_KEY, value);
  }

  function charge(): void {
    // A press mid-throw waits for the landing: the result is already decided.
    if (state.phase === "throw") return;
    state.editing = false;
    state.phase = "charge";
    state.throws += 1;
    render();
  }

  function release(): void {
    if (state.phase !== "charge") return;
    const mode = state.mode;
    state.result = draw(mode, state.end);
    state.phase = "throw";
    if (mode === "number") {
      state.flicker = draw(mode, state.end);
      flickerTimer = setInterval(() => {
        state.flicker = draw(mode, state.end);
        render();
      }, 300);
    }
    render();
    play(SOUND[mode].throw);
    landTimer = setTimeout(land, THROW_MS[mode]);
  }

  function land(): void {
    stopTimers();
    state.phase = "rest";
    const list = state.history[state.mode];
    list.unshift(state.result);
    if (list.length > HISTORY) list.length = HISTORY;
    console.log(`${APP}: ${state.mode} ${state.result}`);
    render();
    save();
    play(SOUND[state.mode].land);
  }

  function play(path: string): void {
    if (settings.sound) void device.AudioPlay({ application_name: APP, path } as never).catch(report);
  }

  /** The wheel walks through the modes, round and round: Coin, Dice, Number. */
  function changeMode(delta: number): void {
    stopTimers();
    state.mode = MODES[(MODES.indexOf(state.mode) + delta + MODES.length) % MODES.length]!;
    state.phase = "idle";
    state.result = "";
    render();
  }

  function turn(delta: number): void {
    if (state.phase === "throw" || state.phase === "charge") return;
    if (!state.editing) return changeMode(delta);
    const now = Date.now();
    const step = wheelStep(state.end, now - lastWheel < 120);
    lastWheel = now;
    // Snap to the step, so a fast spin lands on round numbers.
    const end = delta > 0 ? Math.floor(state.end / step) * step + step : Math.ceil(state.end / step) * step - step;
    state.end = clamp(end, MIN_END, MAX_END);
    state.phase = "idle";
    state.result = "";
    render();
  }

  function quit(): void {
    stopped = true;
    stopTimers();
    save();
    // The handler calling quit() is the last handle: detach it once that callback has returned.
    setTimeout(unbind, 0);
  }

  const unbind = listen("input", (event) => {
    if (stopped || !ready) return;
    if (event.key === "encoder") return turn(event.delta);
    if (event.key === "start") {
      if (event.action === "press") charge();
      else if (event.action === "release") release();
      return;
    }
    if (event.action !== "short") return;
    if (event.key === "ok") {
      // In Number mode a press opens the range for the wheel, and the next press closes it.
      if (state.mode === "number" && state.phase !== "throw" && state.phase !== "charge") {
        state.editing = !state.editing;
        if (!state.editing) save();
        render();
      }
    } else if (event.key === "back" && state.editing) {
      state.editing = false;
      screen.reset();
      render();
    } else if (event.key === "back") {
      // Firmware 1.3.1 clears the app's screen on a short Back.
      screen.reset();
      quit();
    }
  });

  void loadValues()
    .then((values) => {
      settings = readSettings(values);
    })
    .catch(report)
    .finally(() => {
      if (stopped) return;
      const stored = loadStored();
      state.end = stored && stored.setting === settings.end ? stored.end : settings.end;
      // Always opens on Coin, the main option; only the range end is carried over.
      state.mode = "coin";
      saved = stored ? `${stored.mode}:${stored.end}:${stored.setting}` : "";
      ready = true;
      render();
    });
}

main();
