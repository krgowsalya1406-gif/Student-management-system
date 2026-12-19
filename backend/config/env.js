require('dotenv').config();

const env = {
  nodeEnv: process.env.NODE_ENV || 'development',
  port: parseInt(process.env.PORT, 10) || 3000,
  databaseUrl: process.env.DATABASE_URL || 'postgres://sms:sms@localhost:5432/sms',
  dbSsl: String(process.env.DB_SSL).toLowerCase() === 'true',
  jwtSecret: process.env.JWT_SECRET,
  jwtExpiresIn: process.env.JWT_EXPIRES_IN || '8h',
  admin: {
    name: process.env.ADMIN_NAME || 'Administrator',
    email: (process.env.ADMIN_EMAIL || '').toLowerCase(),
    password: process.env.ADMIN_PASSWORD || '',
  },
  seedDemo: String(process.env.SEED_DEMO_DATA).toLowerCase() === 'true',
};
env.isProd = env.nodeEnv === 'production';

if (!env.jwtSecret || env.jwtSecret.length < 16) {
  if (env.isProd) {
    throw new Error('JWT_SECRET must be set (16+ characters) in production');
  }
  env.jwtSecret = 'dev-only-insecure-secret-change-me';
  console.warn('[config] JWT_SECRET not set - using an insecure development secret');
}

module.exports = env;
