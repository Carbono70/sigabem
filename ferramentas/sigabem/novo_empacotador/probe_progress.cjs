'use strict';
const fs = require('fs');
const sleeper = new Int32Array(new SharedArrayBuffer(4));
// A concurrent Windows reader can briefly prevent atomic replacement. Keep the
// old complete progress visible; never unlink it or swallow persistent errors.
function writeProgress(file, value, io = fs, wait = ms => Atomics.wait(sleeper, 0, 0, ms)) {
  const temporary = file + '.tmp';
  io.writeFileSync(temporary, JSON.stringify(value));
  for (let attempt = 0; ; attempt++) {
    try { io.renameSync(temporary, file); return; }
    catch (error) {
      if (!['EPERM', 'EACCES', 'EBUSY'].includes(error.code) || attempt >= 7) throw error;
      wait(Math.min(10 * 2 ** attempt, 100));
    }
  }
}
module.exports = { writeProgress };
