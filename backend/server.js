const env = require('./config/env');
const { pool } = require('./config/db');
const migrate = require('./db/migrate');
const { run: seed } = require('./db/seed');
const app = require('./app');

async function start() {
  await migrate();   // idempotent: creates tables if they do not exist
  await seed();      // creates the first admin from env vars if none exists
  const server = app.listen(env.port, () => console.log(`[server] http://localhost:${env.port} (${env.nodeEnv})`));
  const shutdown = () => server.close(() => pool.end().then(() => process.exit(0)));
  process.on('SIGTERM', shutdown);
  process.on('SIGINT', shutdown);
}

start().catch((err) => {
  console.error('[server] failed to start:', err.message);
  process.exit(1);
});
