class HttpError extends Error {
  constructor(status, message, details) {
    super(message);
    this.status = status;
    this.details = details;
  }
}
const asyncHandler = (fn) => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);
const notFound = (what = 'Record') => new HttpError(404, `${what} not found`);

/** Parse and validate :id style params. */
function idParam(value) {
  const id = Number(value);
  if (!Number.isInteger(id) || id < 1) throw new HttpError(400, 'Invalid id');
  return id;
}

/** Pagination helper: ?page=1&limit=10 (max 100). */
function paging(query, defLimit = 10) {
  const limit = Math.min(Math.max(parseInt(query.limit, 10) || defLimit, 1), 100);
  const page = Math.max(parseInt(query.page, 10) || 1, 1);
  return { limit, page, offset: (page - 1) * limit };
}

module.exports = { HttpError, asyncHandler, notFound, idParam, paging };
