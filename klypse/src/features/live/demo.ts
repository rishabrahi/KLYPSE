export const transcript = [
  { at: 2, text: "You can hear the swell before you can see it." },
  { at: 8, text: "If you wait for the obvious frame, the moment has already passed." },
  { at: 14, text: "So I look for the water pulling back. That's the cue." },
  { at: 22, text: "This is where we switch from a wide shot to the detail." },
  { at: 31, text: "A little negative space gives the audience time to catch up." },
  { at: 40, text: "The best cut is usually the one you feel before you notice." },
] as const;

export const moments = [
  { at: 8, start: 0, title: "Before the frame", kind: "Opening hook" },
  { at: 22, start: 8, title: "Wide to detail", kind: "Scene change" },
  { at: 40, start: 22, title: "The cut you feel", kind: "Pull quote" },
] as const;

export const waveform = [24, 52, 32, 68, 44, 29, 62, 82, 36, 61, 28, 44, 74, 56, 32, 50, 70, 32, 59, 88, 64, 28, 45, 72, 36, 58, 88, 61, 37, 45, 72, 33, 79, 55, 39, 68, 28, 43, 87, 59, 34, 56, 75, 48, 30, 68, 42, 82, 58, 30, 50, 78, 42, 63, 27, 48, 72, 54, 34, 70, 51, 82, 44, 25];

export function clock(seconds: number) {
  return `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
}
