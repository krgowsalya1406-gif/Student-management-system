const env = require('../config/env');

const PG_MESSAGES = {
  '23505': [409, 'A record with the same unique value already exists'],
  '23503': [409, 'This record is linked to other data and cannot be changed or removed'],
  '23514': [400, 'A value is outside the allowed range'],
  '22P02': [400, 'Invalid value supplied'],
  '23502': [400, 'A required value is missing'],
};

function notFoundHandler(req, res, next) {
  if (req.path.startsWith('/api/')) return res.status(404).json({ error: 'Endpoint not found' });
  next();
}

// eslint-disable-next-line no-unused-vars
function errorHandler(err, req, res, _next) {
  let status = err.status || 500;
  let message = err.message || 'Server error';
  let details = err.details;

  if (err.code && PG_MESSAGES[err.code]) {
    [status, message] = PG_MESSAGES[err.code];
    if (err.code === '23505' && err.constraint) {
      const field = err.constraint.replace(/^[a-z]+_/, '').replace(/_key$/, '').replace(/_/g, ' ');
      message = `That ${field} is already in use`;
    }
  }
  if (err.type === 'entity.parse.failed') { status = 400; message = 'Malformed JSON body'; }
  if (status >= 500) {
    console.error('[error]', req.method, req.originalUrl, err);
    if (env.isProd) message = 'Internal server error';
  }
  res.status(status).json({ error: message, ...(details ? { details } : {}) });
}

module.exports = { notFoundHandler, errorHandler };
