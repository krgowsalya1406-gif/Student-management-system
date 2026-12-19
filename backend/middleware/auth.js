const jwt = require('jsonwebtoken');
const env = require('../config/env');
const db = require('../config/db');
const { HttpError } = require('../utils/http');

const COOKIE = 'sms_token';

function cookieOptions() {
  return { httpOnly: true, sameSite: 'lax', secure: env.isProd, path: '/' };
}

function signToken(user) {
  return jwt.sign({ sub: user.id, role: user.role }, env.jwtSecret, { expiresIn: env.jwtExpiresIn });
}

function setAuthCookie(res, user) {
  res.cookie(COOKIE, signToken(user), { ...cookieOptions(), maxAge: 8 * 3600 * 1000 });
}
function clearAuthCookie(res) {
  res.clearCookie(COOKIE, cookieOptions());
}

/** Requires a valid session; loads the user (and linked student id) onto req.user. */
async function authenticate(req, _res, next) {
  try {
    const header = req.headers.authorization;
    const token = req.cookies?.[COOKIE] || (header?.startsWith('Bearer ') ? header.slice(7) : null);
    if (!token) throw new HttpError(401, 'Authentication required');
    let payload;
    try {
      payload = jwt.verify(token, env.jwtSecret);
    } catch {
      throw new HttpError(401, 'Session expired, please sign in again');
    }
    const { rows } = await db.query(
      `SELECT u.id, u.name, u.email, u.phone, u.role, s.id AS student_id
         FROM users u LEFT JOIN students s ON s.user_id = u.id WHERE u.id = $1`,
      [payload.sub]
    );
    if (!rows.length) throw new HttpError(401, 'Account no longer exists');
    req.user = rows[0];
    next();
  } catch (err) {
    next(err);
  }
}

/** Role-based authorization. Use after authenticate. */
const authorize = (...roles) => (req, _res, next) =>
  roles.includes(req.user?.role) ? next() : next(new HttpError(403, 'You do not have permission to do this'));

module.exports = { authenticate, authorize, setAuthCookie, clearAuthCookie };
