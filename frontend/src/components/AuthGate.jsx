import React, { useState } from 'react';
import { api, setAuthToken } from '../api/client.js';
import { ArrowLeftIcon, BrainIcon } from './Icons.jsx';

const DEFAULT_TRACKS = [
  'B.Tech (Engineering)',
  'GATE CS (2024 & 2025)',
  'Intermediate (Inter 11-12)',
  'School Foundation',
];

export default function AuthGate({ tracks = [], selectedRole = 'user', onBack, onAuthenticated }) {
  const trackOptions = tracks && tracks.length > 0 ? tracks : DEFAULT_TRACKS;
  const isAdminPortal = selectedRole === 'admin';
  const [mode, setMode] = useState('login'); // 'login' | 'register'
  const [identifier, setIdentifier] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [learningGoal, setLearningGoal] = useState('');
  const [preferredTrack, setPreferredTrack] = useState('All Tracks');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const res =
        mode === 'login'
          ? await api.login({ identifier: identifier.trim(), password })
          : await api.register({
              username: username.trim(),
              email: email.trim(),
              password,
              learning_goal: learningGoal.trim(),
              preferred_track: preferredTrack,
            });
      setAuthToken(res.token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err.message || 'Authentication failed');
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center bg-canvas px-6 py-12 text-ink-secondary">
      <div className="w-full max-w-sm">
        {onBack ? (
          <button
            type="button"
            onClick={onBack}
            className="mb-6 inline-flex items-center gap-1.5 text-xs font-medium text-ink-secondary transition-colors duration-150 ease-ui hover:text-ink"
          >
            <ArrowLeftIcon className="h-3.5 w-3.5" />
            <span>Back</span>
          </button>
        ) : null}

        <div className="mb-6">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg border border-hairline-strong bg-raised text-ink">
              <BrainIcon className="h-4 w-4" />
            </div>
            <span className="text-base font-medium text-ink">DiagnostiQ</span>
          </div>
          <h1 className="mt-5 text-2xl font-medium tracking-[-0.015em] text-ink">
            {isAdminPortal ? 'Admin sign in' : mode === 'login' ? 'Sign in' : 'Create account'}
          </h1>
          <p className="mt-1 text-sm text-ink-secondary">
            {isAdminPortal
              ? 'Use your administrator credentials to view cohort analytics'
              : mode === 'login'
                ? 'Continue your adaptive diagnostic session'
                : 'Register a learner profile to start'}
          </p>
        </div>

        <div className="card p-6">
          {!isAdminPortal ? (
            <div className="mb-5 grid grid-cols-2 gap-1 rounded-lg border border-hairline bg-deepest p-1">
              <button
                type="button"
                onClick={() => {
                  setMode('login');
                  setError('');
                }}
                className={`rounded-md py-1.5 text-xs font-medium transition-colors duration-150 ease-ui ${
                  mode === 'login' ? 'bg-raised text-ink' : 'text-ink-muted hover:text-ink-secondary'
                }`}
              >
                Sign in
              </button>
              <button
                type="button"
                onClick={() => {
                  setMode('register');
                  setError('');
                }}
                className={`rounded-md py-1.5 text-xs font-medium transition-colors duration-150 ease-ui ${
                  mode === 'register' ? 'bg-raised text-ink' : 'text-ink-muted hover:text-ink-secondary'
                }`}
              >
                Create account
              </button>
            </div>
          ) : null}

          <form onSubmit={handleSubmit} className="space-y-4">
            {mode === 'login' ? (
              <div>
                <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
                  Email or username
                </label>
                <input
                  type="text"
                  required
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  placeholder="name@example.com"
                  className="w-full rounded-lg border border-hairline bg-deepest px-3 py-2 text-sm text-ink placeholder-ink-muted outline-none transition-colors duration-150 ease-ui focus:border-accent"
                />
              </div>
            ) : (
              <>
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
                    Username
                  </label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="Rohit Sharma"
                    className="w-full rounded-lg border border-hairline bg-deepest px-3 py-2 text-sm text-ink placeholder-ink-muted outline-none transition-colors duration-150 ease-ui focus:border-accent"
                  />
                </div>
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
                    Email
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="name@college.edu"
                    className="w-full rounded-lg border border-hairline bg-deepest px-3 py-2 text-sm text-ink placeholder-ink-muted outline-none transition-colors duration-150 ease-ui focus:border-accent"
                  />
                </div>
              </>
            )}

            <div>
              <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
                Password
              </label>
              <input
                type="password"
                required
                minLength={mode === 'register' ? 6 : 1}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder={mode === 'register' ? 'Minimum 6 characters' : 'Password'}
                className="w-full rounded-lg border border-hairline bg-deepest px-3 py-2 text-sm text-ink placeholder-ink-muted outline-none transition-colors duration-150 ease-ui focus:border-accent"
              />
            </div>

            {mode === 'register' ? (
              <>
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
                    Target track
                  </label>
                  <select
                    value={preferredTrack}
                    onChange={(e) => setPreferredTrack(e.target.value)}
                    className="w-full rounded-lg border border-hairline bg-deepest px-3 py-2 text-sm text-ink outline-none transition-colors duration-150 ease-ui focus:border-accent"
                  >
                    <option value="All Tracks" className="bg-surface text-ink">
                      All Tracks
                    </option>
                    {trackOptions.map((t) => (
                      <option key={t} value={t} className="bg-surface text-ink">
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="mb-1.5 block text-xs font-medium text-ink-secondary">
                    Goal (optional)
                  </label>
                  <input
                    type="text"
                    value={learningGoal}
                    onChange={(e) => setLearningGoal(e.target.value)}
                    placeholder="GATE CS 2026"
                    className="w-full rounded-lg border border-hairline bg-deepest px-3 py-2 text-sm text-ink placeholder-ink-muted outline-none transition-colors duration-150 ease-ui focus:border-accent"
                  />
                </div>
              </>
            ) : null}

            {error ? (
              <div className="rounded-lg border border-danger-border bg-danger-soft px-3 py-2 text-xs text-danger">
                {error}
              </div>
            ) : null}

            <button
              type="submit"
              disabled={submitting}
              className="flex h-10 w-full items-center justify-center rounded-lg bg-ink px-4 text-sm font-medium text-deepest transition-opacity duration-150 ease-ui hover:opacity-90 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50"
            >
              {submitting ? 'Signing in...' : mode === 'login' ? 'Sign in' : 'Create account'}
            </button>
          </form>
        </div>

        <p className="mt-4 text-center text-xs text-ink-muted">
          {isAdminPortal ? 'Admin accounts are provisioned by server configuration' : 'New registrations create a learner account'}
        </p>
      </div>
    </div>
  );
}
