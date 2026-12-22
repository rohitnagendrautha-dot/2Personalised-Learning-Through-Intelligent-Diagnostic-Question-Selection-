import React, { useEffect, useState } from 'react';
import { api } from './api/client.js';
import Navbar from './components/Navbar.jsx';
import QuizPage from './pages/QuizPage.jsx';
import ReportPage from './pages/ReportPage.jsx';
import BenchmarkPage from './pages/BenchmarkPage.jsx';
import DashboardPage from './pages/DashboardPage.jsx';

export default function App() {
  const [activeTab, setActiveTab] = useState('quiz');
  const [backendStatus, setBackendStatus] = useState('connecting');
  const [datasetSource, setDatasetSource] = useState('');
  const [subjects, setSubjects] = useState([]);
  const [concepts, setConcepts] = useState([]);
  const [seededSessionId, setSeededSessionId] = useState(null);
  const [reportSessionId, setReportSessionId] = useState(null);

  useEffect(() => {
    api
      .health()
      .then((h) => {
        setBackendStatus(h.status);
        setDatasetSource(h.dataset_source || '');
        setSubjects(h.subjects || []);
        setSeededSessionId(h.seeded_session_id || null);
      })
      .catch(() => setBackendStatus('offline'));

    api
      .getConcepts()
      .then((c) => {
        setConcepts(c.concepts || []);
      })
      .catch(() => {});
  }, []);

  function handleSessionComplete(sessionId) {
    setReportSessionId(sessionId);
    setActiveTab('report');
  }

  function handleOpenSeededReport() {
    if (!seededSessionId) return;
    setReportSessionId(seededSessionId);
    setActiveTab('report');
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        hasReport={Boolean(reportSessionId)}
        backendStatus={backendStatus}
        datasetSource={datasetSource}
        seededSessionId={seededSessionId}
        onOpenSeededReport={handleOpenSeededReport}
      />

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6 lg:px-8">
        {backendStatus === 'offline' ? (
          <div className="mb-5 rounded-2xl border border-amber-200 bg-amber-50 px-5 py-3.5 text-sm text-amber-800">
            Backend API is unreachable. Start FastAPI on port 8000:{' '}
            <code className="rounded bg-amber-100 px-1.5 py-0.5 font-mono text-xs">
              cd backend; .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
            </code>
          </div>
        ) : null}

        {activeTab === 'quiz' ? (
          <QuizPage
            subjects={subjects}
            concepts={concepts}
            onSessionComplete={handleSessionComplete}
            seededSessionId={seededSessionId}
            onOpenSeededReport={handleOpenSeededReport}
          />
        ) : null}

        {activeTab === 'report' ? (
          <ReportPage
            sessionId={reportSessionId || seededSessionId}
            onStartNew={() => setActiveTab('quiz')}
          />
        ) : null}

        {activeTab === 'benchmark' ? <BenchmarkPage /> : null}

        {activeTab === 'dashboard' ? <DashboardPage subjects={subjects} /> : null}
      </main>
    </div>
  );
}
