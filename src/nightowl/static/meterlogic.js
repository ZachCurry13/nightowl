// How the live sound meter reads the camera's sound: one green light means "listening, and it is quiet"; no light at all means there is no sound to measure.
// The limits are a first guess (UNTESTED): talking is around -35 dB, crying is louder (0 dB is the maximum).
export const STEPS = [-44, -36, -28, -20];   // the level at which lights 2 to 5 come on

export const lights = (db) => (db == null ? 0 : 1 + STEPS.filter((l) => db >= l).length);

// The crying face shows while the latest crying score is at or above the limit and recent.
export const FACE_S = 30;
export const faceShown = (l) => !!(l && l.on && l.cry_on && l.cry != null && l.cry * 100 >= l.threshold && l.cry_age != null && l.cry_age < FACE_S);
