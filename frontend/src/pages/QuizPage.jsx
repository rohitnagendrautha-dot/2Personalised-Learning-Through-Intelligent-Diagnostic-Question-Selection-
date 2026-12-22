import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../api/client.js';
import MasterySidebar from '../components/MasterySidebar.jsx';
import QuestionCard from '../components/QuestionCard.jsx';
import SelectionRationale from '../components/SelectionRationale.jsx';
import { ArrowLeftIcon, ArrowRightIcon, SparkIcon } from '../components/Icons.jsx';

const STRATEGIES = [
  {
    id: 'active_eig',
    name: 'Active EIG (Recommended)',
    desc: 'Exact Mutual Information + uncertainty + misconception probe + topic coverage',
  },
  {
    id: 'uncertainty',
    name: 'Uncertainty Sampling',
    desc: 'Targets items closest to P(correct) = 0.5 and high concept entropy',
  },
  {
    id: 'linear',
    name: 'Linear Baseline',
    desc: 'Fixed sequential question order for controlled comparison',
  },
  {
    id: 'random',
    name: 'Random Baseline',
    desc: 'Uniform random sampling control condition',
  },
];

const TRACK_SUBTITLES = {
  'GATE CS (2024 & 2025)': 'Official GATE CS1 & CS2 papers: Aptitude, C/DSA, OS/DBMS, Networks & TOC',
  'B.Tech (Engineering)': 'DSA, OS & DBMS, Computer Networks, Engg Math & Digital Logic',
  'Intermediate (Inter 11-12)': 'Inter Maths, Physics, Chemistry & Biology (MPC / BiPC)',
  'School Foundation': 'Fractions, Algebra, Ratios & Percentages, Geometry',
};

export default function QuizPage({
  currentUser,
  tracks,
  trackSubjects,
  subjects,
  concepts,
  onSessionComplete,
  seededSessionId,
  onOpenSeededReport,
}) {
  const [learnerName, setLearnerName] = useState(currentUser?.username || 'Aarav Sharma');
  const [trackFilter, setTrackFilter] = useState(currentUser?.preferred_track || 'All Tracks');
  const [selectedSubjects, setSelectedSubjects] = useState(
    Array.isArray(currentUser?.preferred_subjects) ? currentUser.preferred_subjects : [],
  ); // empty = All Subjects in chosen track
  const [maxQuestions, setMaxQuestions] = useState(8);
  const [strategy, setStrategy] = useState('active_eig');

  const [sessionId, setSessionId] = useState(null);

  useEffect(() => {
    if (!currentUser || sessionId) return;
    if (currentUser.username) setLearnerName(currentUser.username);
    if (currentUser.preferred_track) setTrackFilter(currentUser.preferred_track);
    if (Array.isArray(currentUser.preferred_subjects)) {
      setSelectedSubjects(currentUser.preferred_subjects);
    }
  }, [currentUser, sessionId]);
  const [activeStrategy, setActiveStrategy] = useState('active_eig');
  const [activeTrack, setActiveTrack] = useState('All Tracks');
  const [activeScope, setActiveScope] = useState('All Subjects');
  const [activeSubjectList, setActiveSubjectList] = useState([]);
  const [totalQuestions, setTotalQuestions] = useState(8);
  const [question, setQuestion] = useState(null);
  const [pendingNext, setPendingNext] = useState(null);

  const [selectedOption, setSelectedOption] = useState(null);
  const [confidence, setConfidence] = useState('confident');
  const [feedback, setFeedback] = useState(null);
  const [stepHistory, setStepHistory] = useState([]);
  const [reviewIndex, setReviewIndex] = useState(null); // null = live active question

  const [theta, setTheta] = useState(0);
  const [se, setSe] = useState(1);
  const [entropyBits, setEntropyBits] = useState(3.8);
  const [questionsAnswered, setQuestionsAnswered] = useState(0);
  const [correctCount, setCorrectCount] = useState(0);
  const [thetaTrajectory, setThetaTrajectory] = useState([{ step: 0, theta: 0 }]);
  const [conceptMasteryMap, setConceptMasteryMap] = useState({});
  const [detectedMisconceptions, setDetectedMisconceptions] = useState([]);

  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');
  const [startedAt, setStartedAt] = useState(Date.now());
  const [elapsedSec, setElapsedSec] = useState(0);

  const availableSubjects = useMemo(() => {
    if (trackFilter === 'All Tracks') return subjects;
    return trackSubjects[trackFilter] || [];
  }, [trackFilter, trackSubjects, subjects]);

  const availableQuestionCount = useMemo(() => {
    return concepts
      .filter((c) => trackFilter === 'All Tracks' || c.track === trackFilter)
      .filter((c) => selectedSubjects.length === 0 || selectedSubjects.includes(c.subject))
      .reduce((acc, c) => acc + (c.question_count || 0), 0);
  }, [concepts, trackFilter, selectedSubjects]);

  const sliderMax = Math.max(3, Math.min(20, availableQuestionCount || 12));

  useEffect(() => {
    if (maxQuestions > sliderMax) setMaxQuestions(sliderMax);
  }, [sliderMax, maxQuestions]);

  // Elapsed timer
  useEffect(() => {
    if (!question || feedback) return undefined;
    const id = setInterval(() => {
      setElapsedSec(Math.max(0, Math.round((Date.now() - startedAt) / 1000)));
    }, 500);
    return () => clearInterval(id);
  }, [question, feedback, startedAt]);

  function handleSelectTrack(nextTrack) {
    setTrackFilter(nextTrack);
    setSelectedSubjects([]); // reset custom subject picks when changing track
  }

  function toggleSubject(subj) {
    setSelectedSubjects((prev) =>
      prev.includes(subj) ? prev.filter((s) => s !== subj) : [...prev, subj]
    );
  }

  const startDiagnostic = useCallback(
    async (opts = {}) => {
      const targetName = opts.learnerName ?? (learnerName.trim() || 'Guest Learner');
      const targetTrack = opts.trackFilter ?? trackFilter;
      const targetSubjects = opts.subjectFilters ?? selectedSubjects;
      const targetMax = opts.maxQuestions ?? Number(maxQuestions);
      const targetStrategy = opts.strategy ?? strategy;

      setLoading(true);
      setError('');
      try {
        const res = await api.startSession({
          learner_id: currentUser?.user_id || undefined,
          learner_name: targetName,
          track_filter: targetTrack,
          subject_filter: targetSubjects.length === 1 ? targetSubjects[0] : 'All Subjects',
          subject_filters: targetSubjects.length > 0 ? targetSubjects : null,
          max_questions: targetMax,
          strategy: targetStrategy,
        });
        setSessionId(res.session_id);
        setActiveStrategy(res.strategy);
        setActiveTrack(res.track_filter || targetTrack);
        setActiveScope(res.subject_filter);
        setActiveSubjectList(res.subject_filters || targetSubjects);
        setTotalQuestions(res.max_questions);
        setQuestion(res.next_question);
        setPendingNext(null);
        setSelectedOption(null);
        setConfidence('confident');
        setFeedback(null);
        setStepHistory([]);
        setReviewIndex(null);
        setTheta(res.ability_theta);
        setSe(res.ability_se);
        setEntropyBits(res.ability_entropy_bits);
        setQuestionsAnswered(0);
        setCorrectCount(0);
        setThetaTrajectory([
          { step: 0, theta: res.ability_theta, difficulty_b: res.next_question?.difficulty_b ?? 0 },
        ]);
        setConceptMasteryMap({});
        setDetectedMisconceptions([]);
        setStartedAt(Date.now());
        setElapsedSec(0);
      } catch (err) {
        setError(err.message);
      } finally {
        setLoading(false);
      }
    },
    [currentUser?.user_id, learnerName, trackFilter, selectedSubjects, maxQuestions, strategy]
  );

  const handleSubmit = useCallback(async () => {
    if (!selectedOption || !sessionId || !question || feedback || submitting) return;
    setSubmitting(true);
    setError('');
    try {
      const rtMs = Math.max(800, Date.now() - startedAt);
      const res = await api.submitAnswer(sessionId, {
        question_id: question.question_id,
        selected_option: selectedOption,
        response_time_ms: rtMs,
      });
      setFeedback(res);
      setPendingNext(res.next_question);
      setStepHistory((prev) => [
        ...prev,
        {
          question,
          selectedOption,
          confidence,
          feedback: res,
          elapsedSec,
        },
      ]);

      const d = res.diagnosis;
      setTheta(d.theta_after);
      setSe(d.se_after);
      setEntropyBits(d.ability_entropy_bits);
      setQuestionsAnswered(res.step);
      setCorrectCount((prev) => prev + (d.is_correct ? 1 : 0));
      setThetaTrajectory((prev) => [
        ...prev,
        {
          step: res.step,
          theta: d.theta_after,
          difficulty_b: res.next_question?.difficulty_b ?? question.difficulty_b,
        },
      ]);
      setConceptMasteryMap((prev) => ({
        ...prev,
        [d.concept_id]: {
          mastery: d.mastery_after,
          attempts: (prev[d.concept_id]?.attempts ?? 0) + 1,
        },
      }));
      if (d.detected_misconception) {
        setDetectedMisconceptions((prev) => {
          const filtered = prev.filter(
            (m) => m.misconception_id !== d.detected_misconception.misconception_id
          );
          return [d.detected_misconception, ...filtered];
        });
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }, [selectedOption, sessionId, question, feedback, submitting, startedAt]);

  const handleNext = useCallback(() => {
    if (!feedback || !sessionId) return;
    if (feedback.completed || !pendingNext) {
      onSessionComplete(sessionId);
      return;
    }
    setQuestion(pendingNext);
    setPendingNext(null);
    setSelectedOption(null);
    setConfidence('confident');
    setFeedback(null);
    setStartedAt(Date.now());
    setElapsedSec(0);
  }, [feedback, sessionId, pendingNext, onSessionComplete]);

  // Keyboard shortcuts (A-D to select, Enter to submit/advance)
  useEffect(() => {
    if (!sessionId || !question) return undefined;
    const onKeyDown = (e) => {
      if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return;
      const upper = e.key.toUpperCase();
      if (!feedback && ['A', 'B', 'C', 'D'].includes(upper)) {
        setSelectedOption(upper);
      } else if (e.key === 'Enter') {
        if (!feedback && selectedOption) handleSubmit();
        else if (feedback) handleNext();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [sessionId, question, feedback, selectedOption, handleSubmit, handleNext]);

  function resetSetup() {
    setSessionId(null);
    setQuestion(null);
    setPendingNext(null);
    setFeedback(null);
    setSelectedOption(null);
    setStepHistory([]);
    setReviewIndex(null);
    setError('');
  }

  function handleStepBack() {
    if (stepHistory.length === 0) {
      resetSetup();
      return;
    }
    if (reviewIndex === null) {
      // If current question already has feedback, step back to the one before it if available, else show setup
      if (feedback && stepHistory.length > 1) {
        setReviewIndex(stepHistory.length - 2);
      } else {
        setReviewIndex(stepHistory.length - 1);
      }
    } else if (reviewIndex > 0) {
      setReviewIndex(reviewIndex - 1);
    } else {
      resetSetup();
    }
  }

  const orderedTracks = [
    ...tracks.filter((t) => t.startsWith('GATE')),
    ...tracks.filter((t) => t.startsWith('B.Tech')),
    ...tracks.filter((t) => t.startsWith('Intermediate')),
    ...tracks.filter((t) => !t.startsWith('GATE') && !t.startsWith('B.Tech') && !t.startsWith('Intermediate')),
  ];

  if (!sessionId || !question) {
    return (
      <div className="mx-auto max-w-5xl">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-3 py-1 text-xs font-semibold text-accent ring-1 ring-accent-border">
              <SparkIcon className="h-3.5 w-3.5 text-brand-600" />
              Active Diagnostic Selection · B.Tech, Inter &amp; Foundation
            </span>
            <h1 className="mt-3 text-2xl font-medium tracking-tight text-white sm:text-3xl">
              Choose your track &amp; subjects, diagnose gaps fast.
            </h1>
            <p className="mt-1.5 max-w-2xl text-sm text-ink-secondary">
              Select <span className="font-semibold text-white">B.Tech</span>,{' '}
              <span className="font-semibold text-white">Intermediate (Inter 11–12)</span>, or{' '}
              <span className="font-semibold text-white">School Foundation</span>, pick any
              combination of subjects, and let Expected Information Gain pinpoint misconceptions.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={loading}
              onClick={() =>
                startDiagnostic({
                  learnerName: 'GATE CS Aspirant',
                  trackFilter: 'GATE CS (2024 & 2025)',
                  subjectFilters: [],
                  maxQuestions: 6,
                  strategy: 'active_eig',
                })
              }
              className="rounded-xl bg-ink text-deepest px-3.5 py-2 text-xs font-semibold  transition hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
            >
              Quick GATE CS Demo
            </button>
            <button
              type="button"
              disabled={loading}
              onClick={() =>
                startDiagnostic({
                  learnerName: 'B.Tech Demo Learner',
                  trackFilter: 'B.Tech (Engineering)',
                  subjectFilters: [],
                  maxQuestions: 6,
                  strategy: 'active_eig',
                })
              }
              className="rounded-xl bg-raised text-ink ring-1 ring-hairline-strong px-3.5 py-2 text-xs font-semibold  transition hover:bg-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
            >
              Quick B.Tech Demo
            </button>
            <button
              type="button"
              disabled={loading}
              onClick={() =>
                startDiagnostic({
                  learnerName: 'Inter MPC Demo',
                  trackFilter: 'Intermediate (Inter 11-12)',
                  subjectFilters: [],
                  maxQuestions: 6,
                  strategy: 'active_eig',
                })
              }
              className="rounded-xl border border-hairline-strong bg-deepest px-3.5 py-2 text-xs font-semibold text-ink transition hover:bg-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
            >
              Quick Inter Demo
            </button>
            {seededSessionId ? (
              <button
                type="button"
                onClick={onOpenSeededReport}
                className="rounded-xl border border-accent-border bg-accent-soft px-3.5 py-2 text-xs font-semibold text-accent hover:bg-raised focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400"
              >
                Sample Report
              </button>
            ) : null}
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            startDiagnostic();
          }}
          className="card space-y-6 p-6 sm:p-8"
        >
          {error ? (
            <div className="rounded-xl border border-danger-border bg-danger-soft px-4 py-3 text-sm text-danger">
              {error}
            </div>
          ) : null}

          {/* Track / Program Selector */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-ink-secondary">
              1. Select Program / Education Track
            </label>
            <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
              <button
                type="button"
                onClick={() => handleSelectTrack('All Tracks')}
                className={`rounded-xl border p-3.5 text-left transition ${
                  trackFilter === 'All Tracks'
                    ? 'border-accent bg-accent-soft ring-1 ring-accent'
                    : 'border-hairline bg-deepest hover:border-hairline-strong'
                }`}
              >
                <p className="text-sm font-semibold text-white">All Tracks</p>
                <p className="mt-0.5 text-[11px] text-ink-muted">
                  All {subjects.length} subjects across B.Tech, Inter &amp; Foundation
                </p>
              </button>
              {orderedTracks.map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => handleSelectTrack(t)}
                  className={`rounded-xl border p-3.5 text-left transition ${
                    trackFilter === t
                      ? 'border-accent bg-accent-soft ring-1 ring-accent'
                      : 'border-hairline bg-deepest hover:border-hairline-strong'
                  }`}
                >
                  <p className="text-sm font-semibold text-white">{t}</p>
                  <p className="mt-0.5 text-[11px] text-ink-muted">
                    {TRACK_SUBTITLES[t] || (trackSubjects[t] || []).join(', ')}
                  </p>
                </button>
              ))}
            </div>
          </div>

          {/* Multi-select Subject Chips */}
          <div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="block text-xs font-semibold uppercase tracking-wide text-ink-secondary">
                2. Choose Subjects ({selectedSubjects.length === 0 ? 'All in Track' : `${selectedSubjects.length} selected`})
              </label>
              {selectedSubjects.length > 0 ? (
                <button
                  type="button"
                  onClick={() => setSelectedSubjects([])}
                  className="text-xs font-semibold text-accent hover:underline"
                >
                  Reset to All Subjects
                </button>
              ) : null}
            </div>
            <div className="mt-2.5 flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => setSelectedSubjects([])}
                className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400 ${
                  selectedSubjects.length === 0
                    ? 'border-brand-900 bg-raised text-ink ring-1 ring-hairline-strong'
                    : 'border-hairline bg-deepest text-ink-secondary hover:border-hairline-strong'
                }`}
              >
                All ({availableSubjects.length})
              </button>
              {availableSubjects.map((subj) => {
                const active = selectedSubjects.includes(subj);
                return (
                  <button
                    key={subj}
                    type="button"
                    onClick={() => toggleSubject(subj)}
                    className={`rounded-full border px-3.5 py-1.5 text-xs font-semibold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-emerald-400 ${
                      active
                        ? 'border-accent bg-ink text-deepest '
                        : 'border-hairline bg-deepest text-ink hover:border-accent hover:bg-raised'
                    }`}
                  >
                    {subj}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Learner Name & Quiz Length */}
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-ink-secondary">
                3. Learner Name
              </label>
              <input
                type="text"
                required
                value={learnerName}
                onChange={(e) => setLearnerName(e.target.value)}
                className="mt-2 w-full rounded-xl border border-hairline px-3.5 py-2.5 text-sm focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent-border"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-ink-secondary">
                4. Diagnostic Length:{' '}
                <span className="text-accent tabular-nums">{maxQuestions} Questions</span>{' '}
                <span className="font-normal text-ink-muted">
                  ({availableQuestionCount} available in selection)
                </span>
              </label>
              <input
                type="range"
                min={3}
                max={sliderMax}
                value={maxQuestions}
                onChange={(e) => setMaxQuestions(Number(e.target.value))}
                className="mt-4 w-full accent-brand-600"
              />
              <div className="mt-1 flex justify-between text-[11px] text-ink-muted">
                <span>Fast (3)</span>
                <span>Deep ({sliderMax})</span>
              </div>
            </div>
          </div>

          {/* Strategy */}
          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-ink-secondary">
              5. Question Selection Strategy
            </label>
            <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
              {STRATEGIES.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setStrategy(s.id)}
                  className={`rounded-xl border p-3.5 text-left transition ${
                    strategy === s.id
                      ? 'border-accent bg-accent-soft ring-1 ring-accent'
                      : 'border-hairline bg-deepest hover:border-hairline-strong'
                  }`}
                >
                  <p className="text-sm font-semibold text-white">{s.name}</p>
                  <p className="mt-0.5 text-xs text-ink-muted">{s.desc}</p>
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline pt-5">
            <p className="text-xs text-ink-muted">
              Active selection:{' '}
              <span className="font-semibold text-ink">{trackFilter}</span> ·{' '}
              <span className="font-semibold text-ink">
                {selectedSubjects.length ? selectedSubjects.join(', ') : 'All Subjects'}
              </span>
            </p>
            <button
              type="submit"
              disabled={loading || availableQuestionCount === 0}
              className="inline-flex items-center gap-2 rounded-xl bg-ink text-deepest px-6 py-3 text-sm font-semibold  transition hover:opacity-90 disabled:bg-raised disabled:text-ink-muted"
            >
              <span>{loading ? 'Selecting First Question...' : 'Start Adaptive Quiz'}</span>
              <ArrowRightIcon className="h-4 w-4" />
            </button>
          </div>
        </form>
      </div>
    );
  }

  const accuracy = questionsAnswered > 0 ? correctCount / questionsAnswered : 0;
  const isReviewing = reviewIndex !== null && stepHistory[reviewIndex];
  const activeEntry = isReviewing ? stepHistory[reviewIndex] : null;
  const displayedQuestion = activeEntry ? activeEntry.question : question;
  const displayedSelected = activeEntry ? activeEntry.selectedOption : selectedOption;
  const displayedConfidence = activeEntry ? activeEntry.confidence : confidence;
  const displayedFeedback = activeEntry ? activeEntry.feedback : feedback;
  const displayedElapsed = activeEntry ? activeEntry.elapsedSec : elapsedSec;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={resetSetup}
            className="inline-flex items-center gap-1 rounded-lg border border-hairline bg-deepest px-2.5 py-1.5 text-xs font-semibold text-ink transition hover:border-accent hover:bg-raised hover:text-accent"
          >
            <ArrowLeftIcon className="h-3.5 w-3.5" />
            <span>Back to Setup</span>
          </button>
          {stepHistory.length > 0 ? (
            <button
              type="button"
              onClick={handleStepBack}
              className="inline-flex items-center gap-1 rounded-lg border border-hairline bg-deepest px-2.5 py-1.5 text-xs font-semibold text-ink transition hover:border-accent hover:bg-raised hover:text-accent"
            >
              <ArrowLeftIcon className="h-3.5 w-3.5" />
              <span>Previous Step</span>
            </button>
          ) : null}
          {isReviewing ? (
            <button
              type="button"
              onClick={() => setReviewIndex(null)}
              className="inline-flex items-center gap-1 rounded-lg bg-ink text-deepest px-3 py-1.5 text-xs font-semibold  hover:opacity-90"
            >
              <span>Return to Current Q{question.step_number}</span>
            </button>
          ) : null}
        </div>
        <div className="flex items-center gap-2">
          {questionsAnswered > 0 ? (
            <button
              type="button"
              onClick={() => onSessionComplete(sessionId)}
              className="rounded-lg border border-accent-border bg-accent-soft px-3 py-1.5 text-xs font-semibold text-accent hover:bg-raised"
            >
              End &amp; View Report
            </button>
          ) : null}
        </div>
      </div>

      <p className="text-xs font-medium text-ink-muted">
        Learner: <span className="font-semibold text-ink">{learnerName}</span> · Track:{' '}
        <span className="font-semibold text-ink">{activeTrack}</span> · Subjects:{' '}
        <span className="font-semibold text-ink">{activeScope}</span> · Strategy:{' '}
        <span className="rounded bg-accent-soft px-1.5 py-0.5 font-medium uppercase text-accent ring-1 ring-accent-border">
          {activeStrategy.replace('_', ' ')}
        </span>
        {isReviewing ? (
          <span className="ml-2 rounded bg-warn-soft px-2 py-0.5 font-semibold text-warn">
            Reviewing Step {displayedQuestion.step_number}
          </span>
        ) : null}
      </p>

      {error ? (
        <div className="rounded-xl border border-danger-border bg-danger-soft px-4 py-3 text-sm text-danger">
          {error}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-8">
          <QuestionCard
            question={displayedQuestion}
            selectedOption={displayedSelected}
            onSelectOption={isReviewing ? () => {} : setSelectedOption}
            confidence={displayedConfidence}
            onSelectConfidence={isReviewing ? () => {} : setConfidence}
            onSubmit={handleSubmit}
            onNext={
              isReviewing
                ? () => {
                    if (reviewIndex < stepHistory.length - 1) setReviewIndex(reviewIndex + 1);
                    else setReviewIndex(null);
                  }
                : handleNext
            }
            feedback={displayedFeedback}
            submitting={submitting}
            elapsedSec={displayedElapsed}
          />
          <SelectionRationale
            rationale={displayedQuestion.selection_rationale}
            predictedPCorrect={displayedQuestion.predicted_p_correct}
          />
        </div>

        <div className="lg:col-span-4">
          <MasterySidebar
            theta={theta}
            se={se}
            entropyBits={entropyBits}
            questionsAnswered={questionsAnswered}
            totalQuestions={totalQuestions}
            accuracy={accuracy}
            thetaTrajectory={thetaTrajectory}
            conceptMasteryMap={conceptMasteryMap}
            concepts={concepts}
            trackFilter={activeTrack}
            selectedSubjects={activeSubjectList}
            detectedMisconceptions={detectedMisconceptions}
          />
        </div>
      </div>
    </div>
  );
}
