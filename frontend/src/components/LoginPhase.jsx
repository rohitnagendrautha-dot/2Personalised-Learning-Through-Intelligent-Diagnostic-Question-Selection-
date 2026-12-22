import React, { useMemo, useState } from 'react';
import { api } from '../api/client.js';
import { ArrowRightIcon, BrainIcon, SparkIcon } from './Icons.jsx';

export default function LoginPhase({
  tracks = [],
  trackSubjects = {},
  subjects = [],
  savedUsers = [],
  initialUser = null,
  onLoginSuccess,
  onQuestionAdded,
}) {
  const [username, setUsername] = useState(initialUser?.username || '');
  const [learningGoal, setLearningGoal] = useState(initialUser?.learning_goal || '');
  const [preferredTrack, setPreferredTrack] = useState(initialUser?.preferred_track || 'All Tracks');
  const [preferredSubjects, setPreferredSubjects] = useState(initialUser?.preferred_subjects || []);

  // Optional "Add Custom Question" drawer
  const [showAddQ, setShowAddQ] = useState(false);
  const [qTrack, setQTrack] = useState('B.Tech (Engineering)');
  const [qSubject, setQSubject] = useState('Data Structures & Algorithms');
  const [qConcept, setQConcept] = useState('');
  const [qText, setQText] = useState('');
  const [optA, setOptA] = useState('');
  const [optB, setOptB] = useState('');
  const [optC, setOptC] = useState('');
  const [optD, setOptD] = useState('');
  const [correctOpt, setCorrectOpt] = useState('A');
  const [qExplanation, setQExplanation] = useState('');
  const [qMisc, setQMisc] = useState('');
  const [qStatus, setQStatus] = useState('');

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const scopedSubjects = useMemo(() => {
    if (preferredTrack === 'All Tracks') return subjects;
    return trackSubjects[preferredTrack] || [];
  }, [preferredTrack, trackSubjects, subjects]);

  function toggleSubject(subj) {
    setPreferredSubjects((prev) =>
      prev.includes(subj) ? prev.filter((s) => s !== subj) : [...prev, subj]
    );
  }

  function pickSavedUser(u) {
    setUsername(u.username);
    setLearningGoal(u.learning_goal || '');
    setPreferredTrack(u.preferred_track || 'All Tracks');
    setPreferredSubjects(u.preferred_subjects || []);
  }

  async function handleLogin(e) {
    e.preventDefault();
    if (!username.trim()) {
      setError('Please enter your username.');
      return;
    }
    setSubmitting(true);
    setError('');
    try {
      const user = await api.login({
        username: username.trim(),
        learning_goal: learningGoal.trim(),
        preferred_track: preferredTrack,
        preferred_subjects: preferredSubjects,
      });
      onLoginSuccess(user);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function handleAddQuestion(e) {
    e.preventDefault();
    setQStatus('');
    setError('');
    try {
      const added = await api.addCustomQuestion({
        track: qTrack.trim() || 'Custom Track',
        subject: qSubject.trim() || 'Custom Subject',
        concept_name: qConcept.trim() || 'Custom Concept',
        question_text: qText.trim(),
        options: { A: optA.trim(), B: optB.trim(), C: optC.trim(), D: optD.trim() },
        correct_option: correctOpt,
        explanation: qExplanation.trim(),
        misconception_name: qMisc.trim(),
        created_by: username.trim() || 'user',
      });
      setQStatus(`Added "${added.question_id}" to ${added.subject}!`);
      setQText('');
      setOptA('');
      setOptB('');
      setOptC('');
      setOptD('');
      setQExplanation('');
      setQMisc('');
      if (onQuestionAdded) onQuestionAdded();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50 px-4 py-10 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-3xl">
        {/* Brand Header */}
        <div className="mb-6 flex items-center gap-3.5">
          <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-brand-900 to-brand-600 text-white shadow-sm">
            <BrainIcon className="h-6 w-6" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-2xl font-bold tracking-tight text-slate-900">DiagnostiQ</h1>
              <span className="rounded-full bg-brand-50 px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wide text-brand-900 ring-1 ring-brand-200">
                Sign In
              </span>
            </div>
            <p className="text-sm text-slate-600">
              Enter your username and tell us what you want to learn or add.
            </p>
          </div>
        </div>

        <form onSubmit={handleLogin} className="card space-y-6 p-6 sm:p-8">
          {error ? (
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          ) : null}

          {/* Returning Users */}
          {savedUsers.length > 0 ? (
            <div>
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
                Recent Learners (1-Click Sign In)
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                {savedUsers.map((u) => (
                  <button
                    key={u.user_id}
                    type="button"
                    onClick={() => pickSavedUser(u)}
                    className={`rounded-full border px-3 py-1 text-xs font-semibold transition ${
                      username.toLowerCase() === u.username.toLowerCase()
                        ? 'border-brand-600 bg-brand-50 text-brand-900'
                        : 'border-slate-200 bg-white text-slate-700 hover:border-brand-600'
                    }`}
                  >
                    {u.username}
                    {u.preferred_track && u.preferred_track !== 'All Tracks' ? ` · ${u.preferred_track.split(' ')[0]}` : ''}
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {/* Username & Goal */}
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Username *
              </label>
              <input
                type="text"
                required
                placeholder="e.g. rohit"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                What do you want to learn / add?
              </label>
              <input
                type="text"
                placeholder="e.g. Crack GATE CS 2025 OS & Networks"
                value={learningGoal}
                onChange={(e) => setLearningGoal(e.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm text-slate-900 focus:border-brand-600 focus:outline-none focus:ring-2 focus:ring-brand-100"
              />
            </div>
          </div>

          {/* Track Preference */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
              Preferred Track
            </label>
            <div className="mt-2 flex flex-wrap gap-2">
              {['All Tracks', ...tracks].map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => {
                    setPreferredTrack(t);
                    setPreferredSubjects([]);
                  }}
                  className={`rounded-xl border px-3.5 py-2 text-xs font-semibold transition ${
                    preferredTrack === t
                      ? 'border-brand-600 bg-brand-600 text-white shadow-sm'
                      : 'border-slate-200 bg-white text-slate-700 hover:border-brand-600 hover:bg-brand-50'
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
          </div>

          {/* Subject Preferences */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
              Subjects You Want ({preferredSubjects.length === 0 ? 'All in Track' : `${preferredSubjects.length} selected`})
            </label>
            <div className="mt-2 flex flex-wrap gap-2">
              {scopedSubjects.map((s) => {
                const active = preferredSubjects.includes(s);
                return (
                  <button
                    key={s}
                    type="button"
                    onClick={() => toggleSubject(s)}
                    className={`rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                      active
                        ? 'border-brand-900 bg-brand-900 text-white'
                        : 'border-slate-200 bg-white text-slate-700 hover:border-brand-600 hover:bg-brand-50'
                    }`}
                  >
                    {s}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-5">
            <button
              type="button"
              onClick={() => setShowAddQ((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-xl border border-brand-200 bg-brand-50 px-3.5 py-2 text-xs font-semibold text-brand-900 hover:bg-brand-100"
            >
              <SparkIcon className="h-3.5 w-3.5 text-brand-600" />
              <span>{showAddQ ? 'Hide Custom Question' : '+ Add Your Own Question'}</span>
            </button>

            <button
              type="submit"
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-600 disabled:bg-slate-300"
            >
              <span>{submitting ? 'Signing in...' : 'Continue to DiagnostiQ'}</span>
              <ArrowRightIcon className="h-4 w-4" />
            </button>
          </div>
        </form>

        {/* Optional Custom Question Builder */}
        {showAddQ ? (
          <form onSubmit={handleAddQuestion} className="card mt-5 space-y-4 p-6">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold text-slate-900">Add a Custom Diagnostic Question</h2>
              {qStatus ? (
                <span className="rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-800 ring-1 ring-brand-200">
                  {qStatus}
                </span>
              ) : null}
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <input
                type="text"
                placeholder="Track (e.g. B.Tech (Engineering))"
                value={qTrack}
                onChange={(e) => setQTrack(e.target.value)}
                required
                className="rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
              <input
                type="text"
                placeholder="Subject (e.g. Operating Systems & DBMS)"
                value={qSubject}
                onChange={(e) => setQSubject(e.target.value)}
                required
                className="rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
              <input
                type="text"
                placeholder="Concept (e.g. Deadlocks)"
                value={qConcept}
                onChange={(e) => setQConcept(e.target.value)}
                required
                className="rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <input
              type="text"
              placeholder="Question text..."
              value={qText}
              onChange={(e) => setQText(e.target.value)}
              required
              className="w-full rounded-xl border border-slate-200 px-3 py-2 text-xs"
            />
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <input type="text" placeholder="Option A" value={optA} onChange={(e) => setOptA(e.target.value)} required className="rounded-xl border border-slate-200 px-3 py-2 text-xs" />
              <input type="text" placeholder="Option B" value={optB} onChange={(e) => setOptB(e.target.value)} required className="rounded-xl border border-slate-200 px-3 py-2 text-xs" />
              <input type="text" placeholder="Option C" value={optC} onChange={(e) => setOptC(e.target.value)} required className="rounded-xl border border-slate-200 px-3 py-2 text-xs" />
              <input type="text" placeholder="Option D" value={optD} onChange={(e) => setOptD(e.target.value)} required className="rounded-xl border border-slate-200 px-3 py-2 text-xs" />
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <select value={correctOpt} onChange={(e) => setCorrectOpt(e.target.value)} className="rounded-xl border border-slate-200 bg-white px-3 py-2 text-xs">
                <option value="A">Correct: A</option>
                <option value="B">Correct: B</option>
                <option value="C">Correct: C</option>
                <option value="D">Correct: D</option>
              </select>
              <input
                type="text"
                placeholder="Misconception label (for wrong choices)"
                value={qMisc}
                onChange={(e) => setQMisc(e.target.value)}
                className="rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
              <input
                type="text"
                placeholder="Worked explanation"
                value={qExplanation}
                onChange={(e) => setQExplanation(e.target.value)}
                className="rounded-xl border border-slate-200 px-3 py-2 text-xs"
              />
            </div>
            <div className="flex justify-end">
              <button
                type="submit"
                className="rounded-xl bg-brand-900 px-4 py-2 text-xs font-semibold text-white hover:bg-brand-800"
              >
                Save Question to Bank
              </button>
            </div>
          </form>
        ) : null}
      </div>
    </div>
  );
}
