const { z } = require('zod');
const { HttpError } = require('../utils/http');

// '' -> null for optional text fields
const optStr = (max = 255) =>
  z.preprocess(
    (v) => (v === '' || v === undefined ? null : v),
    z.string().trim().max(max).nullable()
  );
const optDate = () =>
  z.preprocess(
    (v) => (v === '' || v === undefined ? null : v),
    z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Use YYYY-MM-DD').nullable()
  );
const optInt = (min, max) =>
  z.preprocess(
    (v) => (v === '' || v === undefined || v === null ? null : Number(v)),
    z.number().int().min(min).max(max).nullable()
  );
const reqInt = (min = 1, max = 2147483647) =>
  z.preprocess((v) => (v === '' || v === null ? undefined : Number(v)), z.number().int().min(min).max(max));
const reqDate = () => z.string().regex(/^\d{4}-\d{2}-\d{2}$/, 'Use YYYY-MM-DD');
const phone = () =>
  z.preprocess(
    (v) => (v === '' || v === undefined ? null : v),
    z.string().trim().regex(/^[0-9+\-\s()]{7,20}$/, 'Enter a valid phone number').nullable()
  );
const email = () => z.string().trim().toLowerCase().email('Enter a valid email').max(160);
const password = () =>
  z
    .string()
    .min(8, 'Password must be at least 8 characters')
    .max(72)
    .regex(/[A-Za-z]/, 'Password needs a letter')
    .regex(/[0-9]/, 'Password needs a number');

/** Validate req.body against a zod schema; replaces body with parsed data. */
const validate = (schema) => (req, _res, next) => {
  const result = schema.safeParse(req.body ?? {});
  if (!result.success) {
    const details = {};
    for (const issue of result.error.issues) {
      const key = issue.path.join('.') || '_';
      if (!details[key]) details[key] = issue.message;
    }
    return next(new HttpError(400, 'Validation failed', details));
  }
  req.body = result.data;
  next();
};

module.exports = { z, validate, optStr, optDate, optInt, reqInt, reqDate, phone, email, password };
