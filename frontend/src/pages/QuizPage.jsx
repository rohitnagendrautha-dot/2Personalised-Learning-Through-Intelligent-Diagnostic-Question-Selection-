import React, { useCallback, useEffect, useState } from 'react';
import { api } from '../api/client.js';
import MasterySidebar from '../components/MasterySidebar.jsx';
import QuestionCard from '../components/QuestionCard.jsx';
import SelectionRationale from '../components/SelectionRationale.jsx';
import { ArrowRightIcon, SparkIcon } from '../components/Icons.jsx';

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

export default function QuizPage({ subjects, concepts, onSessionComplete, seededSessionId, onOpenSeededReport }) {
  const [learnerName, setLearnerName] = useState('Aarav Sharma');
  const [subjectFilter, setSubjectFilter] = useState('All Subjects');
  const [maxQuestions, setMaxQuestions] = useState(8);
  const [strategy, setStrategy] = useState('active_eig');

  const [sessionId, setSessionId] = useState(null);
  const [activeStrategy, setActiveStrategy] = useState('active_eig');
  const [activeScope, setActiveScope] = useState('All Subjects');
  const [totalQuestions, setTotalQuestions] = useState(8);
  const [question, setQuestion] = useState(null);
  const [pendingNext, setPendingNext] = useState(null);

  const [selectedOption, setSelectedOption] = useState(null);
  const [confidence, setConfidence] = useState('confident');
  const [feedback, setFeedback] = useState(null);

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

  // Elapsed timer
  useEffect(() => {
    if (!question || feedback) return undefined;
    const id = setInterval(() => {
      setElapsedSec(Math.max(0, Math.round((Date.now() - startedAt) / 1000)));
    }, 500);
    return () => clearInterval(id);
  }, [question, feedback, startedAt]);

  const startDiagnostic = useCallback(
    async (opts = {}) => {
      const targetName = opts.learnerName ?? (learnerName.trim() || 'Guest Learner');
      const targetScope = opts.subjectFilter ?? subjectFilter;
      const targetMax = opts.maxQuestions ?? Number(maxQuestions);
      const targetStrategy = opts.strategy ?? strategy;

      setLoading(true);
      setError('');
      try {
        const res = await api.startSession({
          learner_name: targetName,
          subject_filter: targetScope,
          max_questions: targetMax,
          strategy: targetStrategy,
        });
        setSessionId(res.session_id);
        setActiveStrategy(res.strategy);
        setActiveScope(res.subject_filter);
        setTotalQuestions(res.max_questions);
        setQuestion(res.next_question);
        setPendingNext(null);
        setSelectedOption(null);
        setConfidence('confident');
        setFeedback(null);
        setTheta(res.ability_theta);
        setSe(res.ability_se);
        setEntropyBits(res.ability_entropy_bits);
        setQuestionsAnswered(0);
        setCorrectCount(0);
        setThetaTrajectory([{ step: 0, theta: res.ability_theta }]);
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
    [learnerName, subjectFilter, maxQuestions, strategy]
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

      const d = res.diagnosis;
      setTheta(d.theta_after);
      setSe(d.se_after);
      setEntropyBits(d.ability_entropy_bits);
      setQuestionsAnswered(res.step);
      setCorrectCount((prev) => prev + (d.is_correct ? 1 : 0));
      setThetaTrajectory((prev) => [...prev, { step: res.step, theta: d.theta_after }]);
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
    setError('');
  }

  if (!sessionId || !question) {
    return (
      <div className="mx-auto max-w-4xl">
        <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
              <SparkIcon className="h-3.5 w-3.5" />
              Active Diagnostic Selection · Eedi-Inspired
            </span>
            <h1 className="mt-3 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">
              Diagnose misconceptions in half the questions.
            </h1>
            <p className="mt-1.5 max-w-2xl text-sm text-slate-600">
              Every question is chosen to maximize Bayesian{' '}
              <span className="font-semibold text-slate-800">Expected Information Gain</span>,
              and every distractor reveals the exact misconception behind a wrong answer.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={loading}
              onClick={() =>
                startDiagnostic({
                  learnerName: 'Live Demo Learner',
                  subjectFilter: 'All Subjects',
                  maxQuestions: 5,
                  strategy: 'active_eig',
                })
              }
              className="rounded-xl bg-slate-900 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-slate-800"
            >
              Quick 5-Q Demo
            </button>
            {seededSessionId ? (
              <button
                type="button"
                onClick={onOpenSeededReport}
                className="rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-xs font-semibold text-slate-700 hover:bg-slate-50"
              >
                View Seeded Report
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
            <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {error}
            </div>
          ) : null}

          <div className="grid grid-cols-1 gap-5 sm:grid-cols-3">
            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Learner Name
              </label>
              <input
                type="text"
                required
                value={learnerName}
                onChange={(e) => setLearnerName(e.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-200 px-3.5 py-2.5 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Subject Scope
              </label>
              <select
                value={subjectFilter}
                onChange={(e) => setSubjectFilter(e.target.value)}
                className="mt-2 w-full rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-sm focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100"
              >
                <option value="All Subjects">All Subjects (Cross-Topic)</option>
                {subjects.map((subj) => (
                  <option key={subj} value={subj}>
                    {subj}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
                Length: <span className="text-brand-700 tabular-nums">{maxQuestions} Questions</span>
              </label>
              <input
                type="range"
                min={3}
                max={subjectFilter === 'All Subjects' ? 16 : 12}
                value={maxQuestions}
                onChange={(e) => setMaxQuestions(Number(e.target.value))}
                className="mt-4 w-full accent-brand-600"
              />
              <div className="mt-1 flex justify-between text-[11px] text-slate-400">
                <span>Fast (3)</span>
                <span>Deep</span>
              </div>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold uppercase tracking-wide text-slate-600">
              Question Selection Strategy
            </label>
            <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
              {STRATEGIES.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setStrategy(s.id)}
                  className={`rounded-xl border p-3.5 text-left transition ${
                    strategy === s.id
                      ? 'border-brand-600 bg-brand-50/70 ring-1 ring-brand-600'
                      : 'border-slate-200 bg-white hover:border-slate-300'
                  }`}
                >
                  <p className="text-sm font-semibold text-slate-900">{s.name}</p>
                  <p className="mt-0.5 text-xs text-slate-500">{s.desc}</p>
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-5">
            <p className="text-xs text-slate-500">
              Includes confidence calibration tracking and instant distractor explanations.
            </p>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-brand-700 disabled:bg-slate-300"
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

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-xs font-medium text-slate-500">
          Learner: <span className="font-semibold text-slate-800">{learnerName}</span> · Scope:{' '}
          <span className="font-semibold text-slate-800">{activeScope}</span> · Strategy:{' '}
          <span className="rounded bg-indigo-50 px-1.5 py-0.5 font-bold uppercase text-indigo-700">
            {activeStrategy.replace('_', ' ')}
          </span>
        </p>
        <div className="flex items-center gap-2">
          {questionsAnswered > 0 ? (
            <button
              type="button"
              onClick={() => onSessionComplete(sessionId)}
              className="rounded-lg border border-brand-200 bg-brand-50 px-3 py-1.5 text-xs font-semibold text-brand-700 hover:bg-brand-100"
            >
              End & View Report
            </button>
          ) : null}
          <button
            type="button"
            onClick={resetSetup}
            className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            New Session
          </button>
        </div>
      </div>

      {error ? (
        <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700">
          {error}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="space-y-4 lg:col-span-8">
          <QuestionCard
            question={question}
            selectedOption={selectedOption}
            onSelectOption={setSelectedOption}
            confidence={confidence}
            onSelectConfidence={setConfidence}
            onSubmit={handleSubmit}
            onNext={handleNext}
            feedback={feedback}
            submitting={submitting}
            elapsedSec={elapsedSec}
          />
          <SelectionRationale
            rationale={question.selection_rationale}
            predictedPCorrect={question.predicted_p_correct}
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
            detectedMisconceptions={detectedMisconceptions}
          />
        </div>
      </div>
    </div>
  );
}
