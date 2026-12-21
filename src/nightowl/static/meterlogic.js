// How the live sound meter reads the camera's sound. The limits are a first guess (UNTESTED): a quiet room is well below -50 dB, talking is around -35, crying is louder.
export const LIMITS = [-52, -44, -36, -28, -20];   // dB (0 is the maximum): the level at which light 1 to 5 comes on

export const lights = (db) => (db == null ? 0 : LIMITS.filter((l) => db >= l).length);

// The crying face shows while the latest crying score is at or above the limit and recent.
export const FACE_S = 30;
export const faceShown = (l) => !!(l && l.on && l.cry_on && l.cry != null && l.cry * 100 >= l.threshold && l.cry_age != null && l.cry_age < FACE_S);
