import React, { useEffect, useState } from 'react';
import { api, getAuthToken, setAuthToken } from './api/client.js';
import AuthGate from './components/AuthGate.jsx';
import Navbar from './components/Navbar.jsx';
import RoleSelectPage from './components/RoleSelectPage.jsx';
import AdminDashboardPage from './pages/AdminDashboardPage.jsx';
import BenchmarkPage from './pages/BenchmarkPage.jsx';
import DashboardPage from './pages/DashboardPage.jsx';
import QuizPage from './pages/QuizPage.jsx';
import ReportPage from './pages/ReportPage.jsx';

export default function App() {
  const [authChecking, setAuthChecking] = useState(true);
  const [currentUser, setCurrentUser] = useState(null);
  const [selectedPortal, setSelectedPortal] = useState(null); // null | 'user' | 'admin'

  const [activeTab, setActiveTab] = useState('quiz');
  const [tabHistory, setTabHistory] = useState([]);
  const [backendStatus, setBackendStatus] = useState('connecting');
  const [datasetSource, setDatasetSource] = useState('');
  const [tracks, setTracks] = useState([]);
  const [trackSubjects, setTrackSubjects] = useState({});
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
        setTracks(h.tracks || []);
        setTrackSubjects(h.track_subjects || {});
        setSubjects(h.subjects || []);
        setSeededSessionId(h.seeded_session_id || null);
      })
      .catch(() => setBackendStatus('offline'));

    api
      .getConcepts()
      .then((c) => {
        setConcepts(c.concepts || []);
        if (c.tracks?.length) setTracks(c.tracks);
        if (c.track_subjects) setTrackSubjects(c.track_subjects);
        if (c.subjects?.length) setSubjects(c.subjects);
      })
      .catch(() => {});

    // Verify existing JWT token on startup
    const token = getAuthToken();
    if (!token) {
      setAuthChecking(false);
      return;
    }
    api
      .getMe()
      .then((user) => {
        setCurrentUser(user);
        setActiveTab(user.role === 'admin' ? 'admin' : 'quiz');
      })
      .catch(() => {
        setAuthToken('');
        setCurrentUser(null);
      })
      .finally(() => setAuthChecking(false));
  }, []);

  function handleAuthenticated(user) {
    setCurrentUser(user);
    setTabHistory([]);
    setActiveTab(user.role === 'admin' ? 'admin' : 'quiz');
  }

  function handleLogout() {
    setAuthToken('');
    setCurrentUser(null);
    setSelectedPortal(null);
    setTabHistory([]);
    setActiveTab('quiz');
  }

  function navigateTo(nextTab) {
    if (nextTab === 'admin' && currentUser?.role !== 'admin') return;
    if (nextTab === activeTab) return;
    setTabHistory((prev) => [...prev, activeTab]);
    setActiveTab(nextTab);
  }

  function handleGoBack() {
    const fallback = currentUser?.role === 'admin' ? 'admin' : 'quiz';
    setTabHistory((prev) => {
      if (prev.length === 0) {
        setActiveTab(fallback);
        return prev;
      }
      const next = prev[prev.length - 1];
      setActiveTab(next);
      return prev.slice(0, -1);
    });
  }

  function handleSessionComplete(sessionId) {
    setReportSessionId(sessionId);
    navigateTo('report');
  }

  function handleOpenSeededReport() {
    if (!seededSessionId) return;
    setReportSessionId(seededSessionId);
    navigateTo('report');
  }

  if (authChecking) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-canvas text-ink-muted">
        <p className="font-mono text-xs">Verifying session...</p>
      </div>
    );
  }

  if (!currentUser) {
    if (!selectedPortal) {
      return <RoleSelectPage onSelectRole={setSelectedPortal} />;
    }
    return (
      <AuthGate
        tracks={tracks}
        selectedRole={selectedPortal}
        onBack={() => setSelectedPortal(null)}
        onAuthenticated={handleAuthenticated}
      />
    );
  }

  const defaultTab = currentUser.role === 'admin' ? 'admin' : 'quiz';

  return (
    <div className="min-h-screen bg-canvas text-ink-secondary">
      <Navbar
        activeTab={activeTab}
        onSelectTab={navigateTo}
        canGoBack={tabHistory.length > 0 || activeTab !== defaultTab}
        onGoBack={handleGoBack}
        currentUser={currentUser}
        onLogout={handleLogout}
        hasReport={Boolean(reportSessionId)}
        backendStatus={backendStatus}
        datasetSource={datasetSource}
        seededSessionId={seededSessionId}
        onOpenSeededReport={handleOpenSeededReport}
      />

      <main className="mx-auto max-w-[1440px] px-6 py-6">
        {backendStatus === 'offline' ? (
          <div className="mb-5 rounded-lg border border-warn-border bg-warn-soft px-4 py-3 text-sm text-warn">
            Backend API is unreachable. Start FastAPI on port 8000:{' '}
            <code className="rounded bg-deepest px-1.5 py-0.5 font-mono text-xs text-ink">
              cd backend; .\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
            </code>
          </div>
        ) : null}

        {activeTab === 'admin' && currentUser.role === 'admin' ? (
          <AdminDashboardPage onBack={tabHistory.length > 0 ? handleGoBack : null} />
        ) : null}

        {activeTab === 'quiz' ? (
          <QuizPage
            currentUser={currentUser}
            tracks={tracks}
            trackSubjects={trackSubjects}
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
            onStartNew={() => navigateTo('quiz')}
            onBack={handleGoBack}
          />
        ) : null}

        {activeTab === 'benchmark' ? <BenchmarkPage onBack={handleGoBack} /> : null}

        {activeTab === 'dashboard' ? (
          <DashboardPage
            currentUser={currentUser}
            tracks={tracks}
            trackSubjects={trackSubjects}
            subjects={subjects}
            onBack={handleGoBack}
          />
        ) : null}
      </main>
    </div>
  );
}
